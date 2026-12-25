"""Pure-stdlib optional research adapters for POLARIS (offline-testable, fail-closed).

Adapters may write only `.amc/research/evidence.json` or
`.amc/research/download-queue.json`. They never touch `.amc/citations.json`
or Markdown `## References`.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from .research_profile import (
    EVIDENCE_SCHEMA,
    QUESTIONS_SCHEMA,
    VALID_PROVENANCE,
    VALID_SUPPORT,
    _check_scansci_compliance,
)
from .scaffold import write_lf

DOWNLOAD_QUEUE_SCHEMA = "polaris.download_queue/v1"
MINERU_LOCATOR_RE = re.compile(r"^doc:[^/\s]+/tier:[^/\s]+/page:\d+/block:\d+$")
CODE_GRAPH_ADVISORY_LANGUAGES = frozenset(
    {
        ".py",
        ".pyi",
        ".c",
        ".cc",
        ".cpp",
        ".cxx",
        ".h",
        ".hh",
        ".hpp",
        ".hxx",
        ".cu",
        ".cuh",
        ".v",
        ".sv",
        ".svh",
        ".f",
        ".for",
        ".f90",
        ".f95",
        ".f03",
        ".f08",
        ".jl",
        ".rs",
        ".ts",
        ".tsx",
        ".js",
        ".jsx",
        ".mjs",
        ".cjs",
    }
)
POLARIS_EXCLUSIVE_CONTRACT_LANGUAGES = frozenset(
    {".vhd", ".vhdl", ".sp", ".cir", ".spice", ".spi", ".scs", ".tcl"}
)
FORBIDDEN_SCANSCI_FLAGS = frozenset({"--scihub", "--sci-hub", "--libgen", "--tor", "--shadow", "--unsafe", "--config", "-c"})
ALLOWED_SCANSCI_EXTRA_FLAGS = frozenset(
    {
        "--timeout",
        "--retries",
        "--concurrency",
        "--workers",
        "--format",
        "--proxy",
        "--verbose",
        "-v",
        "--quiet",
        "-q",
        "--dry-run",
        "--overwrite",
        "--skip-existing",
    }
)

_ESCALATION_REASONS = frozenset({"dense-math", "scanned", "chinese", "complex-table"})
_REMOTE_BACKEND_MARKERS = ("http", "remote", "api", "vlm-http")
_SKIP_DIR_NAMES = frozenset({".git", "__pycache__", ".venv", "node_modules", "build", "dist"})
_AUTHORITY_BOUNDARY = (
    "`polaris lint` (`amc-spec`) is the sole authority for contracts, signs, numeric literal "
    "drift, VHDL, SPICE, and Tcl. Graphify `--code-only` output is advisory Track B only."
)
_WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]")
_MD_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
_CJK_RE = re.compile(r"[\u3400-\u9fff]")
_MATH_RE = re.compile(r"(\$\$|\\[A-Za-z]+|[=+\-*/^_]|[∑∫∂∇√∞≈≠≤≥±×÷∈∉⊂⊃∪∩])")
_CID_RE = re.compile(r"\(cid:\d+\)", re.IGNORECASE)
_PAGE_SPLIT_RE = re.compile(r"\f|(?:\n|^)\s*(?:---+|===+)\s*page\s+\d+", re.IGNORECASE)
_NOTE_GRAPH_DISCLOSURE = (
    "Curated Markdown note-graph analysis estimates tokens as total_chars // 4. "
    "`mode=graphify` may consume LLM credits; `mode=local-links` is zero-LLM and stdlib-only. "
    "Raw PDFs are forbidden."
)

WhichFn = Callable[[str], str | None]
Runner = Callable[..., Any]


def _resolve_which(which_fn: WhichFn | None) -> WhichFn:
    return which_fn or shutil.which


def _binary_available(name: str, which_fn: WhichFn | None) -> bool:
    return _resolve_which(which_fn)(name) is not None


def _invoke_runner(
    runner: Runner | None,
    command: Sequence[str],
    *,
    env: Mapping[str, str] | None = None,
    require_env: bool = False,
) -> Any:
    cmd = list(command)
    if runner is None:
        kwargs: dict[str, Any] = {
            "stdin": subprocess.DEVNULL,
            "capture_output": True,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "check": False,
        }
        if env is not None:
            kwargs["env"] = dict(env)
        return subprocess.run(cmd, **kwargs)
    try:
        if env is not None:
            return runner(cmd, env=dict(env))
        return runner(cmd)
    except TypeError:
        if require_env and env is not None:
            raise
        return runner(cmd)


def _runner_payload(result: Any) -> dict[str, Any]:
    if isinstance(result, dict):
        return {
            "returncode": int(result.get("returncode", 0) or 0),
            "stdout": str(result.get("stdout") or ""),
            "stderr": str(result.get("stderr") or ""),
        }
    return {
        "returncode": int(getattr(result, "returncode", 0) or 0),
        "stdout": str(getattr(result, "stdout", "") or ""),
        "stderr": str(getattr(result, "stderr", "") or ""),
    }


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _sanitize_locator_part(value: str) -> str:
    cleaned = re.sub(r"[/\s]+", "-", str(value).strip())
    cleaned = cleaned.strip("-")
    return cleaned or "unknown"


def _evidence_path(repo_root: Path) -> Path:
    return Path(repo_root) / ".amc" / "research" / "evidence.json"


def _queue_path(repo_root: Path, queue_path: Path | None) -> Path:
    if queue_path is not None:
        return Path(queue_path)
    return Path(repo_root) / ".amc" / "research" / "download-queue.json"


def _load_or_init_evidence(repo_root: Path, *, topic: str | None) -> dict[str, Any]:
    path = _evidence_path(repo_root)
    if path.is_file():
        try:
            data = _read_json(path)
        except (OSError, json.JSONDecodeError):
            data = None
        if isinstance(data, dict):
            data.setdefault("schema", EVIDENCE_SCHEMA)
            data.setdefault("topic", topic or data.get("topic") or "Untitled Research Investigation")
            data.setdefault(
                "note",
                "Advisory evidence candidate pool only. Never copy directly into ## References; "
                "verify identifiers into .amc/citations.json first.",
            )
            if not isinstance(data.get("entries"), list):
                data["entries"] = []
            return data
    return {
        "schema": EVIDENCE_SCHEMA,
        "topic": (topic or "Untitled Research Investigation").strip(),
        "note": (
            "Advisory evidence candidate pool only. Never copy directly into ## References; "
            "verify identifiers into .amc/citations.json first."
        ),
        "entries": [],
    }


def _normalize_evidence_entry(raw: Mapping[str, Any], *, index: int) -> dict[str, Any] | None:
    claim = str(raw.get("claim") or "").strip()
    if not claim:
        return None
    provenance = str(raw.get("provenance") or "UNKNOWN").strip().upper()
    if provenance not in VALID_PROVENANCE:
        provenance = "UNKNOWN"
    locator = str(raw.get("locator") or "").strip()
    if provenance == "EXTRACTED" and not locator:
        provenance = "INFERRED"
    support = str(raw.get("support") or "advisory").strip()
    if support not in VALID_SUPPORT:
        support = "advisory"
    citation_eligible = bool(raw.get("citation_eligible", provenance == "EXTRACTED"))
    if provenance != "EXTRACTED":
        citation_eligible = False
    entry_id = str(raw.get("id") or "").strip() or f"ev-{index}"
    entry: dict[str, Any] = {
        "id": entry_id,
        "claim": claim,
        "provenance": provenance,
        "locator": locator,
        "support": support,
        "source": str(raw.get("source") or "").strip(),
        "adapter": str(raw.get("adapter") or "").strip(),
        "citation_eligible": citation_eligible,
        "requires_citation_verification": True,
    }
    for extra_key in ("excerpt", "score", "confidence", "source_community", "target_community"):
        if raw.get(extra_key) is not None and raw.get(extra_key) != "":
            entry[extra_key] = raw[extra_key]
    return entry


def append_evidence_entries(
    repo_root: Path,
    new_entries: list[dict[str, Any]],
    *,
    topic: str | None = None,
) -> dict[str, Any]:
    """Append normalized advisory evidence to `.amc/research/evidence.json` only."""
    root = Path(repo_root)
    path = _evidence_path(root)
    payload = _load_or_init_evidence(root, topic=topic)
    existing = [item for item in payload.get("entries", []) if isinstance(item, dict)]
    seen = {
        (
            str(item.get("provenance") or "").strip().upper(),
            str(item.get("locator") or "").strip(),
            str(item.get("claim") or "").strip(),
        )
        for item in existing
    }
    added = 0
    skipped = 0
    next_index = len(existing) + 1
    for raw in new_entries:
        if not isinstance(raw, dict):
            skipped += 1
            continue
        normalized = _normalize_evidence_entry(raw, index=next_index)
        if normalized is None:
            skipped += 1
            continue
        key = (normalized["provenance"], normalized["locator"], normalized["claim"])
        if key in seen:
            skipped += 1
            continue
        existing.append(normalized)
        seen.add(key)
        added += 1
        next_index += 1
    payload["entries"] = existing
    if topic:
        payload["topic"] = topic
    write_lf(path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n", force=True)
    return {
        "path": path.as_posix(),
        "added": added,
        "skipped_duplicates": skipped,
        "total": len(existing),
    }


def format_mineru_locator(doc_id: str, page: int, block: int, tier: str = "mineru") -> str:
    """Return a MinerU evidence locator `doc:.../tier:.../page:N/block:M`."""
    if page < 1 or block < 1:
        raise ValueError("MinerU locator page and block must be >= 1")
    locator = (
        f"doc:{_sanitize_locator_part(doc_id)}/tier:{_sanitize_locator_part(tier)}"
        f"/page:{int(page)}/block:{int(block)}"
    )
    if not MINERU_LOCATOR_RE.match(locator):
        raise ValueError(f"Invalid MinerU locator: {locator}")
    return locator


def _iter_text_sources(input_path: Path) -> list[tuple[Path, str]]:
    path = Path(input_path)
    blobs: list[tuple[Path, str]] = []
    if path.is_file():
        try:
            blobs.append((path, path.read_text(encoding="utf-8", errors="replace")))
        except OSError:
            return blobs
        return blobs
    if not path.is_dir():
        return blobs
    for child in sorted(path.rglob("*")):
        if not child.is_file():
            continue
        if any(part in _SKIP_DIR_NAMES for part in child.parts):
            continue
        if child.suffix.lower() not in {".md", ".txt", ".json", ".html"}:
            continue
        try:
            blobs.append((child, child.read_text(encoding="utf-8", errors="replace")))
        except OSError:
            continue
    return blobs


def _page_chunks(text: str) -> list[str]:
    chunks = [part.strip() for part in _PAGE_SPLIT_RE.split(text) if part and part.strip()]
    return chunks or ([text] if text else [])


def _broken_table_signal(text: str) -> bool:
    table_lines = [line for line in text.splitlines() if line.count("|") >= 2]
    if len(table_lines) < 2:
        return False
    widths = {line.count("|") for line in table_lines}
    if len(widths) > 1:
        return True
    return any(re.search(r"\|\s*\|", line) and line.count("|") >= 3 for line in table_lines)


def assess_parse_escalation(input_path: Path, *, reason: str | None = None) -> dict[str, Any]:
    """Recommend `mineru` vs `paper-processing` from an explicit reason or degradation signals."""
    path = Path(input_path)
    signals: list[str] = []
    explicit = (reason or "").strip().lower()
    if explicit:
        if explicit not in _ESCALATION_REASONS:
            signals.append(f"unknown_reason:{explicit}")
        else:
            signals.append(f"explicit_reason:{explicit}")
            return {
                "recommended_parser": "mineru",
                "signals": signals,
                "input_path": path.as_posix(),
            }

    blobs = _iter_text_sources(path)
    if not blobs and path.suffix.lower() == ".pdf":
        signals.append("pdf_requires_parser_inspection")
    for src, text in blobs:
        label = src.as_posix()
        if "\ufffd" in text:
            signals.append(f"replacement_char:{label}")
        if _CID_RE.search(text):
            signals.append(f"cid_glyph:{label}")
        for idx, page in enumerate(_page_chunks(text), start=1):
            density = len(re.sub(r"\s+", "", page))
            if 0 < density < 80:
                signals.append(f"low_char_density:{label}:page:{idx}:{density}")
        cjk_count = len(_CJK_RE.findall(text))
        math_count = len(_MATH_RE.findall(text))
        if cjk_count >= 20 and math_count >= 8:
            signals.append(f"dense_cjk_math:{label}")
        elif math_count >= 24:
            signals.append(f"dense_math:{label}")
        if cjk_count >= 40:
            signals.append(f"chinese:{label}")
        if _broken_table_signal(text):
            signals.append(f"broken_table:{label}")

    recommended = "mineru" if signals else "paper-processing"
    return {
        "recommended_parser": recommended,
        "signals": signals,
        "input_path": path.as_posix(),
    }


def _backend_is_remote(backend: str, remote: bool) -> bool:
    lowered = (backend or "").strip().lower()
    return bool(remote) or any(marker in lowered for marker in _REMOTE_BACKEND_MARKERS)


def run_mineru_escalation(
    input_path: Path,
    *,
    output_dir: Path | None = None,
    backend: str = "pipeline",
    remote: bool = False,
    allow_remote: bool = False,
    reason: str | None = None,
    execute: bool = False,
    which_fn: WhichFn | None = None,
    runner: Runner | None = None,
) -> dict[str, Any]:
    """Plan or run MinerU escalation with a hard remote-consent gate."""
    path = Path(input_path)
    out_dir = Path(output_dir) if output_dir is not None else path.parent / "mineru-out"
    assessment = assess_parse_escalation(path, reason=reason)
    remote_mode = _backend_is_remote(backend, remote)
    if remote_mode and not allow_remote:
        return {
            "ok": False,
            "consent_required": True,
            "adapter": "mineru",
            "remote": True,
            "consent_granted": False,
            "assessment": assessment,
            "error": "MinerU remote mode requires explicit --allow-remote consent before any network call.",
        }

    command = ["mineru", "-p", str(path), "-o", str(out_dir), "-b", backend]
    if remote and allow_remote:
        command.append("--remote")
    available = _binary_available("mineru", which_fn)
    plan = {
        "ok": True,
        "mode": "dry-run",
        "adapter": "mineru",
        "binary_available": available,
        "assessment": assessment,
        "command": command,
        "remote": remote_mode,
        "consent_granted": bool(allow_remote) if remote_mode else True,
        "output_dir": out_dir.as_posix(),
    }
    if not execute:
        return plan
    if not available:
        plan.update({"ok": False, "mode": "execute", "error": "`mineru` binary is not available on PATH."})
        return plan
    result = _runner_payload(_invoke_runner(runner, command))
    plan.update(
        {
            "ok": result["returncode"] == 0,
            "mode": "execute",
            "returncode": result["returncode"],
            "stdout": result["stdout"],
            "stderr": result["stderr"],
        }
    )
    if result["returncode"] != 0:
        plan["error"] = "mineru exited with a non-zero status."
    return plan


def _mineru_blocks(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("blocks", "content_list"):
            value = payload.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
    return []


def _block_text(block: Mapping[str, Any]) -> str:
    for key in ("text", "latex", "table_body", "content"):
        value = block.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, list):
            joined = " ".join(str(item).strip() for item in value if str(item).strip())
            if joined:
                return joined
    return ""


def _block_page(block: Mapping[str, Any]) -> int:
    if block.get("page_idx") is not None:
        try:
            return int(block["page_idx"]) + 1
        except (TypeError, ValueError):
            pass
    if block.get("page") is not None:
        try:
            page = int(block["page"])
            return page if page >= 1 else 1
        except (TypeError, ValueError):
            pass
    return 1


def ingest_mineru_content_list(
    content_list_path: Path,
    *,
    repo_root: Path,
    doc_id: str,
    tier: str = "mineru",
    max_entries: int = 200,
    topic: str | None = None,
) -> dict[str, Any]:
    """Convert MinerU content-list JSON into EXTRACTED evidence entries."""
    path = Path(content_list_path)
    try:
        payload = _read_json(path)
    except (OSError, json.JSONDecodeError) as exc:
        return {"ok": False, "adapter": "mineru", "error": f"Failed to read MinerU content list: {exc}"}
    blocks = _mineru_blocks(payload)
    per_page_index: dict[int, int] = {}
    entries: list[dict[str, Any]] = []
    sample_locators: list[str] = []
    for block in blocks:
        text = _block_text(block)
        if not text:
            continue
        page = _block_page(block)
        per_page_index[page] = per_page_index.get(page, 0) + 1
        locator = format_mineru_locator(doc_id, page, per_page_index[page], tier=tier)
        entries.append(
            {
                "id": f"mineru-{doc_id}-{page}-{per_page_index[page]}",
                "claim": text[:500],
                "provenance": "EXTRACTED",
                "locator": locator,
                "support": "source_backed",
                "source": path.as_posix(),
                "adapter": "mineru",
                "citation_eligible": False,
                "requires_citation_verification": True,
            }
        )
        if len(sample_locators) < 5:
            sample_locators.append(locator)
        if len(entries) >= max_entries:
            break
    summary = append_evidence_entries(Path(repo_root), entries, topic=topic)
    summary.update(
        {
            "ok": True,
            "adapter": "mineru",
            "content_list_path": path.as_posix(),
            "parsed_blocks": len(blocks),
            "sample_locators": sample_locators,
        }
    )
    return summary


def emit_safe_scansci_config(path: Path, *, force: bool = False) -> Path:
    """Write a fail-closed ScanSci config with `legal_only` and Sci-Hub disabled."""
    return write_lf(Path(path), "download_strategy: legal_only\nscihub_enabled: false\n", force=force)


def build_scansci_queue(
    repo_root: Path,
    *,
    identifiers: list[str],
    source_channel: str = "oa_or_institutional",
    queue_path: Path | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Write a human-gated legal-only download queue. Does not fetch papers."""
    path = _queue_path(Path(repo_root), queue_path)
    if path.exists() and not force:
        existing = _read_json(path) if path.is_file() else {}
        return {
            "ok": False,
            "path": path.as_posix(),
            "error": "download queue already exists; pass force=True to overwrite.",
            "queue": existing if isinstance(existing, dict) else {},
        }
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in identifiers:
        ident = str(raw).strip()
        if not ident:
            continue
        if ident.startswith("-"):
            return {
                "ok": False,
                "path": path.as_posix(),
                "error": f"Invalid ScanSci identifier `{ident}`: identifiers must not start with `-`.",
            }
        if ident in seen:
            continue
        seen.add(ident)
        items.append(
            {
                "id": f"dl-{len(items) + 1}",
                "identifier": ident,
                "channel": source_channel,
                "approved": False,
                "status": "queued",
            }
        )
    payload = {
        "schema": DOWNLOAD_QUEUE_SCHEMA,
        "download_strategy": "legal_only",
        "scihub_enabled": False,
        "requires_human_confirmation": True,
        "items": items,
    }
    write_lf(path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n", force=True)
    return {"ok": True, "path": path.as_posix(), "queued": len(items), "queue": payload}


_SCANSCI_VALUE_FLAGS = frozenset({"--timeout", "--retries", "--concurrency", "--workers", "--format", "--proxy"})
_SCANSCI_BOOL_FLAGS = ALLOWED_SCANSCI_EXTRA_FLAGS - _SCANSCI_VALUE_FLAGS


def _forbidden_scansci_args(extra_args: Sequence[str] | None) -> str | None:
    args = [str(item) for item in (extra_args or [])]
    idx = 0
    while idx < len(args):
        token = args[idx]
        if not token.startswith("-"):
            return f"Unexpected positional ScanSci extra argument `{token}` is rejected by the legal_only allowlist."
        flag = token.split("=", 1)[0].lower()
        if flag in FORBIDDEN_SCANSCI_FLAGS or flag in ("--strategy", "--download-strategy", "--scihub-enabled", "--scihub_enabled"):
            return f"Forbidden ScanSci flag `{token}` is rejected by the legal_only wrapper."
        if flag not in ALLOWED_SCANSCI_EXTRA_FLAGS:
            return (
                f"Unlisted ScanSci flag `{token}` is rejected by the legal_only allowlist; "
                f"allowed flags: {', '.join(sorted(ALLOWED_SCANSCI_EXTRA_FLAGS))}."
            )
        if flag in _SCANSCI_BOOL_FLAGS:
            if "=" in token:
                return f"Boolean ScanSci flag `{token}` does not accept an inline value."
            idx += 1
            continue
        # Value-taking allowed flag: require an explicit non-flag value (blocks `--timeout --scihub` smuggling).
        if "=" in token:
            val = token.split("=", 1)[1].strip()
            if not val or val.startswith("-"):
                return f"ScanSci flag `{flag}` requires a non-flag value; got `{val}`."
            idx += 1
            continue
        if idx + 1 >= len(args):
            return f"ScanSci flag `{flag}` is missing its value."
        val = args[idx + 1].strip()
        if not val or val.startswith("-"):
            return f"ScanSci flag `{flag}` requires a non-flag value; rejected `{args[idx + 1]}`."
        idx += 2
    return None


def _scansci_active_noncompliant(policy: Mapping[str, Any]) -> bool:
    if policy.get("scihub_enabled") is True:
        return True
    strategy = policy.get("effective_strategy")
    return strategy is not None and str(strategy).strip().lower() != "legal_only"


def execute_scansci_queue(
    repo_root: Path,
    *,
    queue_path: Path | None = None,
    confirm: bool = False,
    extra_args: list[str] | None = None,
    output_dir: Path | None = None,
    execute: bool = False,
    home_dir: Path | None = None,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
    which_fn: WhichFn | None = None,
    runner: Runner | None = None,
) -> dict[str, Any]:
    """Plan or execute a confirmed legal-only ScanSci queue with locked subprocess env."""
    root = Path(repo_root)
    forbidden = _forbidden_scansci_args(extra_args)
    if forbidden:
        return {"ok": False, "adapter": "scansci-pdf", "error": forbidden}

    available = _binary_available("scansci-pdf", which_fn)
    policy, warnings = _check_scansci_compliance(
        root,
        binary_available=available,
        home_dir=home_dir,
        cwd=cwd,
        env=env,
    )
    env_locks = {
        "SCANSCI_DOWNLOAD_STRATEGY": "legal_only",
        "SCANSCI_SCIHUB_ENABLED": "false",
        "SCANSCI_LEGAL_ONLY": "true",
    }
    lock_note = (
        "Wrapper locks subprocess env to SCANSCI_DOWNLOAD_STRATEGY=legal_only, "
        "SCANSCI_SCIHUB_ENABLED=false, SCANSCI_LEGAL_ONLY=true and passes `--strategy legal_only`."
    )
    if warnings and _scansci_active_noncompliant(policy):
        return {
            "ok": False,
            "adapter": "scansci-pdf",
            "compliance_warnings": warnings,
            "download_policy": policy,
            "env_locks": env_locks,
            "error": "Active ScanSci config/env is not legal_only; refusing to run.",
        }

    path = _queue_path(root, queue_path)
    if not path.is_file():
        return {"ok": False, "adapter": "scansci-pdf", "error": f"Download queue not found: {path.as_posix()}"}
    try:
        queue = _read_json(path)
    except (OSError, json.JSONDecodeError) as exc:
        return {"ok": False, "adapter": "scansci-pdf", "error": f"Invalid download queue JSON: {exc}"}
    if not isinstance(queue, dict) or queue.get("schema") != DOWNLOAD_QUEUE_SCHEMA:
        return {
            "ok": False,
            "adapter": "scansci-pdf",
            "error": f"Download queue schema must be `{DOWNLOAD_QUEUE_SCHEMA}`.",
        }
    queue_strategy = str(queue.get("download_strategy") or "").strip().lower()
    if queue_strategy != "legal_only" or queue.get("scihub_enabled") is not False:
        return {
            "ok": False,
            "adapter": "scansci-pdf",
            "error": (
                "Download queue is non-compliant: require `download_strategy: legal_only` "
                "and `scihub_enabled: false` before planning or executing."
            ),
        }

    items = [item for item in queue.get("items", []) if isinstance(item, dict)]
    has_explicit_approvals = any(item.get("approved") is True for item in items)
    selected_items = [
        item
        for item in items
        if str(item.get("status") or "queued").strip().lower() != "skipped"
        and (not has_explicit_approvals or item.get("approved") is True)
    ]
    out_dir = Path(output_dir) if output_dir is not None else root / ".amc" / "research" / "downloads"
    commands: list[list[str]] = []
    for item in selected_items:
        ident = str(item.get("identifier") or "").strip()
        if not ident:
            continue
        if ident.startswith("-"):
            return {
                "ok": False,
                "adapter": "scansci-pdf",
                "error": f"Queue identifier `{ident}` starts with `-` and is rejected to prevent flag injection.",
            }
        command = ["scansci-pdf", "download", "-o", str(out_dir)]
        if extra_args:
            command.extend(str(arg) for arg in extra_args)
        command.extend(["--strategy", "legal_only", "--", ident])
        commands.append(command)

    plan = {
        "ok": True,
        "adapter": "scansci-pdf",
        "mode": "dry-run",
        "binary_available": available,
        "queue_path": path.as_posix(),
        "commands": commands,
        "env_locks": env_locks,
        "env_lock_note": lock_note,
        "download_policy": policy,
        "compliance_warnings": warnings,
        "requires_human_confirmation": True,
    }
    if not execute:
        return plan
    if not confirm:
        return {
            "ok": False,
            "adapter": "scansci-pdf",
            "confirmation_required": True,
            "queue_path": path.as_posix(),
            "commands": commands,
            "error": "Inspect the download queue and pass --confirm before executing scansci-pdf.",
        }
    if not available:
        plan.update({"ok": False, "mode": "execute", "error": "`scansci-pdf` binary is not available on PATH."})
        return plan

    base_env = dict(os.environ if env is None else env)
    base_env.update(env_locks)
    results: list[dict[str, Any]] = []
    ok = True
    for command in commands:
        payload = _runner_payload(_invoke_runner(runner, command, env=base_env, require_env=True))
        payload["command"] = command
        results.append(payload)
        if payload["returncode"] != 0:
            ok = False
    plan.update({"ok": ok, "mode": "execute", "results": results})
    if not ok:
        plan["error"] = "One or more scansci-pdf downloads failed."
    return plan


def _dedupe_claims(items: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for raw in items:
        claim = str(raw).strip()
        if len(claim) < 8 or claim in seen:
            continue
        seen.add(claim)
        out.append(claim)
    return out


def _claims_from_file(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8", errors="replace")
    suffix = path.suffix.lower()
    claims: list[str] = []
    if suffix == ".json":
        data = json.loads(text)
        if isinstance(data, list):
            claims.extend(str(item) for item in data)
        elif isinstance(data, dict):
            for key in ("claims", "cards"):
                value = data.get(key)
                if isinstance(value, list):
                    for item in value:
                        if isinstance(item, str):
                            claims.append(item)
                        elif isinstance(item, dict):
                            for field in ("claim", "research_question", "core_assumption_challenged", "text"):
                                if item.get(field):
                                    claims.append(str(item[field]))
                                    break
        return claims
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith(("- ", "* ")):
            claims.append(stripped[2:].strip())
            continue
        numbered = re.match(r"^\d+[.)]\s+(.+)$", stripped)
        if numbered:
            claims.append(numbered.group(1).strip())
            continue
        claims.append(stripped)
    return claims


def _claims_from_workspace(repo_root: Path) -> list[str]:
    claims: list[str] = []
    questions = Path(repo_root) / ".amc" / "research" / "questions.json"
    if questions.is_file():
        try:
            data = _read_json(questions)
        except (OSError, json.JSONDecodeError):
            data = None
        if isinstance(data, dict) and data.get("schema") == QUESTIONS_SCHEMA:
            for card in data.get("cards", []):
                if not isinstance(card, dict):
                    continue
                assumption = card.get("core_assumption_challenged")
                if assumption:
                    claims.append(str(assumption))
                hyps = card.get("competing_hypotheses")
                if isinstance(hyps, list):
                    claims.extend(str(item) for item in hyps)
    brief = Path(repo_root) / ".amc" / "research" / "domain-brief.md"
    if brief.is_file():
        try:
            text = brief.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith(("- ", "* ")) and (
                "Source-backed" in stripped or "Inference" in stripped
            ):
                body = stripped[2:].strip()
                body = re.sub(r"^\*\*(Source-backed|Inference):\*\*\s*", "", body)
                claims.append(body)
    return claims


def extract_candidate_claims(
    repo_root: Path,
    *,
    explicit_claims: list[str] | None = None,
    claims_file: Path | None = None,
) -> list[str]:
    """Collect candidate claims from explicit input, a claims file, or the research workspace."""
    collected: list[str] = []
    if explicit_claims:
        collected.extend(explicit_claims)
    if claims_file is not None:
        collected.extend(_claims_from_file(Path(claims_file)))
    if not explicit_claims and claims_file is None:
        collected.extend(_claims_from_workspace(Path(repo_root)))
    return _dedupe_claims(collected)


def plan_or_run_contracrow(
    repo_root: Path,
    *,
    paper_dir: Path,
    claims: list[str],
    execute: bool = False,
    which_fn: WhichFn | None = None,
    runner: Runner | None = None,
) -> dict[str, Any]:
    """Plan or run claim-conditioned `pqa --settings contracrow` queries."""
    cleaned = _dedupe_claims(claims)
    if not cleaned:
        return {
            "ok": False,
            "adapter": "paper-qa",
            "error": "contracrow requires explicit candidate claims.",
        }
    commands = [["pqa", "--settings", "contracrow", "-d", str(paper_dir), "ask", claim] for claim in cleaned]
    available = _binary_available("pqa", which_fn)
    plan = {
        "ok": True,
        "adapter": "paper-qa",
        "mode": "dry-run",
        "binary_available": available,
        "paper_dir": Path(paper_dir).as_posix(),
        "claims": cleaned,
        "commands": commands,
        "repo_root": Path(repo_root).as_posix(),
    }
    if not execute:
        return plan
    if not available:
        plan.update({"ok": False, "mode": "execute", "error": "`pqa` binary is not available on PATH."})
        return plan
    results: list[dict[str, Any]] = []
    ok = True
    for command in commands:
        payload = _runner_payload(_invoke_runner(runner, command))
        payload["command"] = command
        payload["claim"] = command[-1]
        results.append(payload)
        if payload["returncode"] != 0:
            ok = False
    plan.update({"ok": ok, "mode": "execute", "results": results})
    if not ok:
        plan["error"] = "One or more contracrow queries failed."
    return plan


def _contracrow_items(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        results = payload.get("results")
        if isinstance(results, list):
            return [item for item in results if isinstance(item, dict)]
        return [payload]
    return []


def ingest_contracrow_results(
    results_path: Path,
    *,
    repo_root: Path,
    topic: str | None = None,
) -> dict[str, Any]:
    """Ingest contracrow JSON into evidence, downgrading locator-free claims to INFERRED."""
    path = Path(results_path)
    try:
        payload = _read_json(path)
    except (OSError, json.JSONDecodeError) as exc:
        return {"ok": False, "adapter": "paper-qa", "error": f"Failed to read contracrow results: {exc}"}
    warnings: list[str] = []
    entries: list[dict[str, Any]] = []
    for idx, item in enumerate(_contracrow_items(payload), start=1):
        claim = str(item.get("claim") or "").strip()
        excerpt = str(item.get("excerpt") or item.get("evidence") or item.get("answer") or "").strip()
        if not claim and excerpt:
            claim = excerpt[:240]
        if not claim:
            continue
        locator = str(item.get("locator") or item.get("page") or "").strip()
        support_raw = str(item.get("support") or item.get("verdict") or "advisory").strip()
        support = support_raw if support_raw in VALID_SUPPORT else "advisory"
        if support_raw and support_raw not in VALID_SUPPORT:
            warnings.append(f"results[{idx}] unknown support `{support_raw}` normalized to advisory.")
        if locator:
            provenance = "EXTRACTED"
            citation_eligible = False
        else:
            provenance = "INFERRED"
            citation_eligible = False
            warnings.append(f"results[{idx}] missing locator; downgraded to INFERRED and citation_eligible=false.")
        entry = {
            "id": str(item.get("id") or f"contracrow-{idx}"),
            "claim": claim,
            "provenance": provenance,
            "locator": locator,
            "support": support,
            "source": str(item.get("source") or path.as_posix()),
            "adapter": "paper-qa",
            "citation_eligible": citation_eligible,
            "requires_citation_verification": True,
        }
        if excerpt:
            entry["excerpt"] = excerpt
        if item.get("score") is not None:
            entry["score"] = item.get("score")
        entries.append(entry)
    summary = append_evidence_entries(Path(repo_root), entries, topic=topic)
    summary.update({"ok": True, "adapter": "paper-qa", "warnings": warnings, "results_path": path.as_posix()})
    return summary


def _walk_files(root: Path) -> list[Path]:
    files: list[Path] = []
    if not root.exists():
        return files
    if root.is_file():
        return [root]
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [name for name in dirnames if name not in _SKIP_DIR_NAMES]
        for name in filenames:
            files.append(Path(dirpath) / name)
    return files


def _parse_amc_spec_callables(spec_path: Path) -> list[str]:
    text = spec_path.read_text(encoding="utf-8", errors="replace")
    callables: list[str] = []
    try:
        from .lex import lex_markdown

        lexed = lex_markdown(text)
        fences = [fence.content for fence in lexed.fences if fence.lang == "amc-spec"]
    except Exception:
        fences = re.findall(r"```amc-spec\n(.*?)```", text, flags=re.DOTALL)
    for content in fences:
        try:
            obj = json.loads(content)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue
        modules = obj.get("modules")
        if not isinstance(modules, list):
            continue
        for module in modules:
            if not isinstance(module, dict):
                continue
            for item in module.get("callables") or []:
                name = str(item).strip()
                if name:
                    callables.append(name)
    return callables


def _graph_nodes_and_edges(payload: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if not isinstance(payload, dict):
        return [], []
    nodes = [item for item in payload.get("nodes", []) if isinstance(item, dict)]
    edges_raw = payload.get("links")
    if not isinstance(edges_raw, list):
        edges_raw = payload.get("edges")
    edges = [item for item in (edges_raw or []) if isinstance(item, dict)]
    return nodes, edges


def _node_names(node: Mapping[str, Any]) -> set[str]:
    names: set[str] = set()
    for key in ("id", "name", "label", "callable", "symbol"):
        value = node.get(key)
        if value is not None and str(value).strip():
            names.add(str(value).strip())
    return names


def audit_code_graph_against_spec(graph_json: Path, spec_paths: list[Path]) -> dict[str, Any]:
    """Read-only advisory match of Graphify nodes against `amc-spec` bound callables."""
    try:
        payload = _read_json(Path(graph_json))
    except (OSError, json.JSONDecodeError) as exc:
        return {
            "ok": False,
            "error": f"Failed to read code graph JSON: {exc}",
            "authority_boundary": _AUTHORITY_BOUNDARY,
        }
    nodes, edges = _graph_nodes_and_edges(payload)
    bound: list[str] = []
    for spec in spec_paths:
        bound.extend(_parse_amc_spec_callables(Path(spec)))
    bound_unique = list(dict.fromkeys(bound))
    matched: list[dict[str, Any]] = []
    matched_ids: set[str] = set()
    for node in nodes:
        names = _node_names(node)
        hits = [
            name
            for name in bound_unique
            if name in names
            or any(
                n.endswith(f".{name}")
                or n.endswith(f"::{name}")
                or name.endswith(f".{n}")
                or name.endswith(f"::{n}")
                for n in names
            )
        ]
        if hits:
            node_id = str(node.get("id") or next(iter(names), ""))
            matched.append({"node": node_id, "callables": hits})
            matched_ids.add(node_id)
            matched_ids.update(names)
    neighbors: list[str] = []
    for edge in edges:
        src = str(edge.get("source") or edge.get("from") or "")
        dst = str(edge.get("target") or edge.get("to") or "")
        if src in matched_ids and dst and dst not in matched_ids:
            neighbors.append(dst)
        elif dst in matched_ids and src and src not in matched_ids:
            neighbors.append(src)
    return {
        "bound_callables": bound_unique,
        "matched_nodes": matched,
        "advisory_impact_neighbors": list(dict.fromkeys(neighbors)),
        "authority_boundary": _AUTHORITY_BOUNDARY,
    }


def plan_or_run_code_graph(
    repo_root: Path,
    *,
    target_dir: Path | None = None,
    spec_paths: list[Path] | None = None,
    graph_json: Path | None = None,
    execute: bool = False,
    which_fn: WhichFn | None = None,
    runner: Runner | None = None,
) -> dict[str, Any]:
    """Plan or run Graphify `--code-only` and optionally audit against spec callables."""
    root = Path(repo_root)
    scan_dir = Path(target_dir) if target_dir is not None else root
    advisory_files: list[str] = []
    exclusive_files: list[str] = []
    for path in _walk_files(scan_dir):
        suffix = path.suffix.lower()
        rel = path.as_posix()
        if suffix in CODE_GRAPH_ADVISORY_LANGUAGES:
            advisory_files.append(rel)
        elif suffix in POLARIS_EXCLUSIVE_CONTRACT_LANGUAGES:
            exclusive_files.append(rel)
    command = ["graphify", str(scan_dir), "--code-only"]
    available = _binary_available("graphify", which_fn)
    mcp_available = _binary_available("graphify-mcp", which_fn)
    plan: dict[str, Any] = {
        "ok": True,
        "adapter": "graphify",
        "mode": "dry-run",
        "binary_available": available,
        "command": command,
        "llm_credits": 0,
        "graphify_code_only_files": advisory_files,
        "polaris_exclusive_files": exclusive_files,
        "authority_boundary": _AUTHORITY_BOUNDARY,
        "graphify_mcp_config": {
            "command": "graphify-mcp",
            "args": ["--stdio"],
            "available": mcp_available,
            "advisory": True,
        },
    }
    if graph_json is not None and spec_paths:
        plan["spec_audit"] = audit_code_graph_against_spec(Path(graph_json), [Path(p) for p in spec_paths])
    if not execute:
        return plan
    if not available:
        plan.update({"ok": False, "mode": "execute", "error": "`graphify` binary is not available on PATH."})
        return plan
    result = _runner_payload(_invoke_runner(runner, command))
    plan.update(
        {
            "ok": result["returncode"] == 0,
            "mode": "execute",
            "returncode": result["returncode"],
            "stdout": result["stdout"],
            "stderr": result["stderr"],
        }
    )
    if result["returncode"] != 0:
        plan["error"] = "graphify --code-only exited with a non-zero status."
    return plan


def scan_note_graph_inputs(notes_dir: Path) -> dict[str, Any]:
    """Reject raw PDFs and estimate token cost for a curated Markdown notes directory."""
    path = Path(notes_dir)
    pdf_files: list[str] = []
    if path.suffix.lower() == ".pdf" or path.name.lower().endswith(".pdf"):
        pdf_files.append(path.as_posix())
    if path.is_file() and path.suffix.lower() == ".pdf":
        return {
            "ok": False,
            "pdf_files": pdf_files or [path.as_posix()],
            "error": "Note-graph adapter forbids raw PDFs and pypdf; supply curated Markdown notes only.",
        }
    all_files = _walk_files(path) if path.is_dir() else ([path] if path.is_file() else [])
    for candidate in sorted(all_files):
        if candidate.suffix.lower() == ".pdf":
            posix = candidate.as_posix()
            if posix not in pdf_files:
                pdf_files.append(posix)
    if pdf_files:
        return {
            "ok": False,
            "pdf_files": pdf_files,
            "error": "Note-graph adapter forbids raw PDFs and pypdf; supply curated Markdown notes only.",
        }
    md_files: list[Path] = [
        candidate
        for candidate in sorted(all_files)
        if candidate.is_file() and candidate.suffix.lower() in {".md", ".markdown"}
    ]
    total_chars = 0
    for md in md_files:
        try:
            total_chars += len(md.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
    approx = 0 if not md_files else max(1, total_chars // 4)
    return {
        "ok": True,
        "notes_dir": path.as_posix(),
        "md_files": [p.as_posix() for p in md_files],
        "md_count": len(md_files),
        "total_chars": total_chars,
        "approx_input_tokens": approx,
        "token_cost_disclosure": _NOTE_GRAPH_DISCLOSURE,
        "pdf_files": [],
    }


def _note_community(notes_dir: Path, note_path: Path) -> str:
    try:
        rel = note_path.resolve().relative_to(notes_dir.resolve())
    except ValueError:
        rel = Path(note_path.name)
    if len(rel.parts) > 1:
        return rel.parts[0]
    return notes_dir.name or note_path.stem


def _resolve_note_target(notes_dir: Path, source: Path, raw_target: str, index: dict[str, Path]) -> Path | None:
    target = raw_target.strip().split("#", 1)[0].strip()
    if not target or re.match(r"^[a-z]+://", target, flags=re.IGNORECASE):
        return None
    candidate = (source.parent / target).resolve() if target.endswith(".md") or "/" in target or "\\" in target else None
    if candidate is not None and candidate.is_file():
        return candidate
    stem = Path(target).stem.lower()
    return index.get(stem) or index.get(target.lower())


def _local_link_bridges(notes_dir: Path, *, min_confidence: float) -> list[dict[str, Any]]:
    all_files = [notes_dir] if notes_dir.is_file() else _walk_files(notes_dir)
    md_files = sorted(
        p for p in all_files if p.is_file() and p.suffix.lower() in {".md", ".markdown"}
    )
    index: dict[str, Path] = {}
    for md in md_files:
        index[md.stem.lower()] = md
        index[md.name.lower()] = md
    bridges: list[dict[str, Any]] = []
    for source in md_files:
        try:
            text = source.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        targets: list[str] = []
        targets.extend(match.group(1).strip() for match in _WIKILINK_RE.finditer(text))
        for match in _MD_LINK_RE.finditer(text):
            href = match.group(1).strip()
            href_base = href.lower().split("#", 1)[0]
            if href_base.endswith((".md", ".markdown")):
                targets.append(href)
        src_comm = _note_community(notes_dir, source)
        for raw in targets:
            resolved = _resolve_note_target(notes_dir, source, raw, index)
            unresolved = resolved is None
            dst_comm = _note_community(notes_dir, resolved) if resolved is not None else "unresolved"
            if not unresolved and dst_comm == src_comm:
                continue
            confidence = 0.4 if unresolved else 0.9
            provenance = "AMBIGUOUS" if unresolved or confidence < min_confidence else "INFERRED"
            claim = (
                f"Note `{source.stem}` links to `{raw}` across communities `{src_comm}` -> `{dst_comm}`."
            )
            locator = f"{source.as_posix()} -> {(resolved.as_posix() if resolved is not None else raw)}"
            bridges.append(
                {
                    "id": f"note-bridge-{len(bridges) + 1}",
                    "claim": claim,
                    "provenance": provenance,
                    "locator": locator,
                    "support": "advisory",
                    "source": source.as_posix(),
                    "adapter": "graphify-note-graph",
                    "citation_eligible": False,
                    "requires_citation_verification": True,
                    "confidence": confidence,
                    "source_community": src_comm,
                    "target_community": dst_comm,
                }
            )
    return bridges


def plan_or_run_note_graph(
    repo_root: Path,
    *,
    notes_dir: Path,
    mode: str = "graphify",
    opt_in: bool = False,
    execute: bool = False,
    min_confidence: float = 0.65,
    ingest_to_evidence: bool = False,
    which_fn: WhichFn | None = None,
    runner: Runner | None = None,
) -> dict[str, Any]:
    """Plan or run an opt-in curated Markdown note graph. Raw PDFs are rejected."""
    scan = scan_note_graph_inputs(Path(notes_dir))
    if not scan.get("ok"):
        return scan
    if int(scan.get("md_count") or 0) <= 0:
        return {
            "ok": False,
            "error": "Note-graph adapter requires at least one curated `.md` file.",
            "scan": scan,
        }
    selected = (mode or "graphify").strip().lower()
    plan: dict[str, Any] = {
        "ok": True,
        "adapter": "graphify-note-graph",
        "mode": selected,
        "scan": scan,
        "token_cost_disclosure": scan.get("token_cost_disclosure"),
        "opt_in": bool(opt_in),
    }
    if selected == "local-links":
        bridges = _local_link_bridges(Path(notes_dir), min_confidence=min_confidence)
        plan["bridges"] = bridges
        plan["llm_credits"] = 0
        if ingest_to_evidence:
            plan["evidence"] = append_evidence_entries(Path(repo_root), bridges)
        return plan
    if selected != "graphify":
        return {"ok": False, "error": f"Unknown note-graph mode `{mode}`.", "scan": scan}

    command = ["graphify", str(notes_dir)]
    plan.update(
        {
            "command": command,
            "binary_available": _binary_available("graphify", which_fn),
            "token_cost_disclosure": (
                f"{_NOTE_GRAPH_DISCLOSURE} Estimated input tokens: {scan.get('approx_input_tokens')}."
            ),
        }
    )
    if not execute:
        plan["run_mode"] = "dry-run"
        return plan
    if not opt_in:
        return {
            "ok": False,
            "opt_in_required": True,
            "adapter": "graphify-note-graph",
            "scan": scan,
            "token_cost_disclosure": plan["token_cost_disclosure"],
            "error": "Graphify note-graph execution requires explicit opt_in=True after reviewing token cost.",
        }
    if not plan["binary_available"]:
        plan.update({"ok": False, "run_mode": "execute", "error": "`graphify` binary is not available on PATH."})
        return plan
    result = _runner_payload(_invoke_runner(runner, command))
    plan.update(
        {
            "ok": result["returncode"] == 0,
            "run_mode": "execute",
            "returncode": result["returncode"],
            "stdout": result["stdout"],
            "stderr": result["stderr"],
        }
    )
    if result["returncode"] != 0:
        plan["error"] = "graphify note-graph run exited with a non-zero status."
    return plan


def _node_community(node: Mapping[str, Any]) -> str:
    for key in ("community", "cluster", "group"):
        value = node.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def _edge_confidence(edge: Mapping[str, Any]) -> float | None:
    for key in ("confidence", "weight", "score"):
        if edge.get(key) is None:
            continue
        try:
            return float(edge[key])
        except (TypeError, ValueError):
            continue
    return None


def ingest_note_graph_bridges(
    graph_json: Path,
    *,
    repo_root: Path,
    min_confidence: float = 0.65,
    topic: str | None = None,
) -> dict[str, Any]:
    """Ingest cross-community note-graph bridges as INFERRED/AMBIGUOUS advisory evidence."""
    path = Path(graph_json)
    try:
        payload = _read_json(path)
    except (OSError, json.JSONDecodeError) as exc:
        return {"ok": False, "adapter": "graphify-note-graph", "error": f"Failed to read note graph JSON: {exc}"}
    nodes, edges = _graph_nodes_and_edges(payload)
    node_by_id = {str(node.get("id") or node.get("name") or ""): node for node in nodes}
    surprising = payload.get("surprising_connections") if isinstance(payload, dict) else None
    surprising_keys: set[tuple[str, str]] = set()
    extra_edges: list[dict[str, Any]] = []
    if isinstance(surprising, list):
        for item in surprising:
            if isinstance(item, dict):
                extra_edges.append(item)
                src = str(item.get("source") or item.get("from") or item.get("a") or "")
                dst = str(item.get("target") or item.get("to") or item.get("b") or "")
                if src and dst:
                    surprising_keys.add((src, dst))
            elif isinstance(item, (list, tuple)) and len(item) >= 2:
                surprising_keys.add((str(item[0]), str(item[1])))

    entries: list[dict[str, Any]] = []
    for edge in list(edges) + extra_edges:
        src = str(edge.get("source") or edge.get("from") or edge.get("a") or "")
        dst = str(edge.get("target") or edge.get("to") or edge.get("b") or "")
        if not src or not dst:
            continue
        src_node = node_by_id.get(src, {})
        dst_node = node_by_id.get(dst, {})
        src_comm = _node_community(src_node)
        dst_comm = _node_community(dst_node)
        relation = str(edge.get("relation") or edge.get("provenance") or "").strip().upper()
        cross = bool(src_comm and dst_comm and src_comm != dst_comm)
        flagged = (src, dst) in surprising_keys or (dst, src) in surprising_keys
        inferred_rel = relation in {"INFERRED", "AMBIGUOUS"}
        if not (cross or flagged or inferred_rel):
            continue
        confidence = _edge_confidence(edge)
        ambiguous = relation == "AMBIGUOUS" or (confidence is not None and confidence < min_confidence)
        provenance = "AMBIGUOUS" if ambiguous else "INFERRED"
        claim = str(edge.get("claim") or edge.get("label") or f"Cross-community bridge between `{src}` and `{dst}`.")
        entries.append(
            {
                "id": f"note-graph-{len(entries) + 1}",
                "claim": claim,
                "provenance": provenance,
                "locator": f"{src} -> {dst}",
                "support": "advisory",
                "source": path.as_posix(),
                "adapter": "graphify-note-graph",
                "citation_eligible": False,
                "requires_citation_verification": True,
            }
        )
    summary = append_evidence_entries(Path(repo_root), entries, topic=topic)
    summary.update(
        {
            "ok": True,
            "adapter": "graphify-note-graph",
            "graph_json": path.as_posix(),
            "bridges": len(entries),
        }
    )
    return summary


__all__ = [
    "ALLOWED_SCANSCI_EXTRA_FLAGS",
    "CODE_GRAPH_ADVISORY_LANGUAGES",
    "DOWNLOAD_QUEUE_SCHEMA",
    "FORBIDDEN_SCANSCI_FLAGS",
    "MINERU_LOCATOR_RE",
    "POLARIS_EXCLUSIVE_CONTRACT_LANGUAGES",
    "append_evidence_entries",
    "assess_parse_escalation",
    "audit_code_graph_against_spec",
    "build_scansci_queue",
    "emit_safe_scansci_config",
    "execute_scansci_queue",
    "extract_candidate_claims",
    "format_mineru_locator",
    "ingest_contracrow_results",
    "ingest_mineru_content_list",
    "ingest_note_graph_bridges",
    "plan_or_run_code_graph",
    "plan_or_run_contracrow",
    "plan_or_run_note_graph",
    "run_mineru_escalation",
    "scan_note_graph_inputs",
]
