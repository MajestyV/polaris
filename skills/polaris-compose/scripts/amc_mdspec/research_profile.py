"""Zero-dependency research profile probing, scaffolding, and artifact validation for POLARIS."""

from __future__ import annotations

import json
import os
import re
import shutil
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from urllib.parse import unquote

QUESTIONS_SCHEMA = "polaris.questions/v1"
EVIDENCE_SCHEMA = "polaris.evidence/v1"
VALID_PROVENANCE = frozenset({"EXTRACTED", "INFERRED", "AMBIGUOUS", "UNKNOWN"})
VALID_SUPPORT = frozenset(
    {
        "explicit_agreement",
        "strong_agreement",
        "agreement",
        "nuanced_agreement",
        "possibly_agreement",
        "lack_of_evidence",
        "possibly_contradiction",
        "nuanced_contradiction",
        "contradiction",
        "strong_contradiction",
        "explicit_contradiction",
        "source_backed",
        "provisional",
        "advisory",
    }
)

_PLACEHOLDER_LOCATOR_RE = re.compile(
    r"^(?:-|—|–|--+|n/?a|none|null|tbd|todo|pending|unknown|placeholder|\?+)$",
    re.IGNORECASE,
)
_ADVISORY_SCHEME_RE = re.compile(
    r"(?:^|[\s;,(\[])(?:synthesis:|note-graph:|graphify:|evidence:)",
    re.IGNORECASE,
)
_BARE_EVIDENCE_ID_RE = re.compile(
    r"^\[?ev-\d+(?:\s*[+,;&]\s*ev-\d+)*\]?$",
    re.IGNORECASE,
)
_ABSTRACT_FRAGMENT_RE = re.compile(
    r"(?:#(?:(?:section|sec)\s*[:.#-]?\s*)?abstract(?:[-_]only)?\b|"
    r"\b(?:section|sec\.?)\s*[:#-]?\s*abstract\b)",
    re.IGNORECASE,
)
_ABSTRACT_STANDALONE_RE = re.compile(
    r"^(?:abstract(?:\s+only)?|摘要|仅摘要)(?:\s*\([^)]*\))?$",
    re.IGNORECASE,
)
_FULLTEXT_LOCATOR_RE = re.compile(
    r"(?:#(?:section|sec)\s*[:.#-]\s*(?!abstract\b)[A-Za-z0-9]|"
    r"#(?:page|pp?|fig(?:ure)?|table|tbl|eq(?:uation)?|block|appendix|supp|"
    r"theorem|lemma|prop|method|result|discussion|intro)\b|"
    r"\b(?:page|pp?\.|fig(?:ure)?\.?|table|tbl\.?|eq(?:uation)?\.?|block|"
    r"appendix|supplement|theorem|lemma|§)(?:\s+|[:#.-]\s*)[A-Za-z0-9]|"
    r"\b(?:section(?:\s+|[:#-]\s*)|sec\.(?:\s*|[:#-]\s*)|sec(?:\s+|[:#-]\s*))(?!abstract\b)[A-Za-z0-9]|"
    r"/page:\d+|/block:\d+|第\s*\d+\s*[页节图表])",
    re.IGNORECASE,
)
_EVIDENCE_DOI_RE = re.compile(
    r"(?:doi:\s*|https?://(?:dx\.)?doi\.org/)(10\.\d{4,9}/[^\s;,\])\"'#]+)",
    re.IGNORECASE,
)
_EVIDENCE_BARE_DOI_RE = re.compile(r"^10\.\d{4,9}/[^\s;,\])\"'#]+$")
_EVIDENCE_ARXIV_RE = re.compile(
    r"(?:arxiv:\s*|https?://arxiv\.org/(?:abs|pdf)/)"
    r"((?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[a-z]{2})?/\d{7})(?:v\d+)?)",
    re.IGNORECASE,
)
_EVIDENCE_BARE_ARXIV_RE = re.compile(
    r"^(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[a-z]{2})?/\d{7})(?:v\d+)?$",
    re.IGNORECASE,
)
_EVIDENCE_TOKEN_SPLIT_RE = re.compile(r"[\s;,]+")


def _clean_locator_text(raw: str) -> str:
    text = str(raw or "").strip()
    while len(text) >= 2 and text[0] == text[-1] and text[0] in ("`", '"', "'", "*", "_"):
        text = text[1:-1].strip()
    return text


def is_placeholder_locator(locator: str) -> bool:
    """Return True when a locator or status cell is empty or a placeholder token."""
    cleaned = _clean_locator_text(locator)
    return not cleaned or bool(_PLACEHOLDER_LOCATOR_RE.fullmatch(cleaned))


def is_advisory_locator(locator: str) -> bool:
    """Return True when a locator or URL is an advisory `.amc/research/` token."""
    cleaned = _clean_locator_text(locator)
    if not cleaned:
        return False
    return bool(_ADVISORY_SCHEME_RE.search(cleaned) or _BARE_EVIDENCE_ID_RE.fullmatch(cleaned))


def has_fulltext_locator_depth(locator: str) -> bool:
    """Return True when a locator carries a non-abstract full-text anchor (page/section/fig/table/eq/block)."""
    cleaned = _clean_locator_text(locator)
    if not cleaned or is_placeholder_locator(cleaned) or is_advisory_locator(cleaned):
        return False
    return bool(_FULLTEXT_LOCATOR_RE.search(cleaned))


def is_abstract_only_locator(locator: str) -> bool:
    """Return True when a locator points only to an abstract without full-text depth."""
    cleaned = _clean_locator_text(locator)
    if not cleaned or is_placeholder_locator(cleaned) or is_advisory_locator(cleaned):
        return False
    if _FULLTEXT_LOCATOR_RE.search(cleaned):
        return False
    return bool(_ABSTRACT_FRAGMENT_RE.search(cleaned) or _ABSTRACT_STANDALONE_RE.fullmatch(cleaned))


def _norm_evidence_doi(raw: str) -> str:
    val = unquote(raw).strip().split("?", 1)[0].split("#", 1)[0].strip()
    while val and val[-1] in ".,;/":
        val = val[:-1]
    while val.endswith(")") and val.count(")") > val.count("("):
        val = val[:-1]
    while val and val[-1] in ".,;/":
        val = val[:-1]
    return val.lower()


def _norm_evidence_arxiv(raw: str) -> str:
    val = unquote(raw).strip().split("?", 1)[0].split("#", 1)[0].strip().rstrip("/")
    if val.lower().endswith(".pdf"):
        val = val[:-4]
    val = re.sub(r"v\d+$", "", val, flags=re.IGNORECASE)
    return val.lower()


def extract_evidence_identifiers(entry: Mapping[str, Any]) -> tuple[list[str], list[str]]:
    """Extract normalized `(dois, arxivs)` from an `evidence.json` entry (prefixed or bare)."""
    dois: list[str] = []
    arxivs: list[str] = []
    seen_dois: set[str] = set()
    seen_arxivs: set[str] = set()

    def _add_doi(raw: str) -> None:
        norm = _norm_evidence_doi(raw)
        if norm and _EVIDENCE_BARE_DOI_RE.fullmatch(norm) and norm not in seen_dois:
            seen_dois.add(norm)
            dois.append(norm)

    def _add_arxiv(raw: str) -> None:
        norm = _norm_evidence_arxiv(raw)
        if norm and _EVIDENCE_BARE_ARXIV_RE.fullmatch(norm) and norm not in seen_arxivs:
            seen_arxivs.add(norm)
            arxivs.append(norm)

    direct_doi = entry.get("doi")
    if isinstance(direct_doi, str) and direct_doi.strip():
        cand = re.sub(r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)", "", direct_doi.strip(), flags=re.IGNORECASE)
        _add_doi(cand)

    direct_arxiv = entry.get("arxiv")
    if isinstance(direct_arxiv, str) and direct_arxiv.strip():
        cand = re.sub(
            r"^(?:arxiv:\s*|https?://arxiv\.org/(?:abs|pdf)/)",
            "",
            direct_arxiv.strip(),
            flags=re.IGNORECASE,
        )
        _add_arxiv(cand)

    for key in ("locator", "url"):
        raw = entry.get(key)
        if not isinstance(raw, str) or not raw.strip():
            continue
        for match in _EVIDENCE_DOI_RE.finditer(raw):
            _add_doi(match.group(1))
        for match in _EVIDENCE_ARXIV_RE.finditer(raw):
            _add_arxiv(match.group(1))
        # Also detect bare DOI / arXiv tokens (e.g. `10.1000/foo#section:results` or `2401.12345#p.3`).
        for token in _EVIDENCE_TOKEN_SPLIT_RE.split(raw.strip()):
            cleaned_tok = _clean_locator_text(token).strip("()[]<>")
            if not cleaned_tok:
                continue
            head = cleaned_tok.split("#", 1)[0].split("?", 1)[0].strip()
            if _EVIDENCE_BARE_DOI_RE.fullmatch(head):
                _add_doi(head)
            elif _EVIDENCE_BARE_ARXIV_RE.fullmatch(head):
                _add_arxiv(head)

    return dois, arxivs
GRADUATED_CARD_FIELDS = (
    "working_title",
    "research_question",
    "why_it_matters",
    "core_assumption_challenged",
    "competing_hypotheses",
    "discriminating_test",
    "falsifier",
    "two_week_pilot",
    "strongest_rejection_risk",
)

_OPTIONAL_ADAPTERS: tuple[tuple[str, str, str], ...] = (
    ("mineru", "mineru", "Escalation PDF parser for dense LaTeX equations, scanned/Chinese PDFs, and complex tables"),
    ("scansci-pdf", "scansci-pdf", "Optional institutional/Chinese literature fetcher (enforce legal_only)"),
    ("paper-qa", "pqa", "Optional pre-writing multi-PDF synthesis and contracrow claim-conditioned contradiction tester"),
    ("graphify", "graphify", "Optional 0-LLM tree-sitter AST code graph (--code-only) and opt-in note analogy graph"),
    ("graphify-mcp", "graphify-mcp", "Optional MCP stdio server for local Graphify code/note graph"),
    ("lightrag", "lightrag-server", "Optional external user-managed service for >200-paper corpora (require 127.0.0.1 + API key)"),
    ("uv", "uv", "Fast Python runner used by installed Antigravity scientific-literature skills"),
    ("grok", "grok", "Optional dual-model adversarial review counterpart via /gemini-grok-collab"),
)

_ANTIGRAVITY_LIT_SKILLS: tuple[str, ...] = (
    "literature-search-openalex",
    "literature-search-arxiv",
    "pubmed-database",
    "paper-finder",
    "paper-processing",
    "citation-checker",
)

_WIDE_BIND_HOSTS = frozenset({"", "0.0.0.0", "::", "*"})
_LIGHTRAG_STRONG_KEYS = frozenset({"EMBEDDING_BINDING", "LLM_BINDING_HOST", "EMBEDDING_BINDING_HOST"})
_LIGHTRAG_COMPANION_KEYS = frozenset(
    {
        "EMBEDDING_DIM",
        "WORKING_DIR",
        "INPUT_DIR",
        "MAX_ASYNC",
        "AUTH_ACCOUNTS",
        "EMBEDDING_MODEL",
    }
)


def _strip_quotes_and_comment(raw: str) -> str:
    """Parse a dotenv/YAML/TOML scalar value, handling quotes and trailing `# comments`."""
    s = raw.strip()
    if not s:
        return ""
    if s[0] in ("'", '"'):
        quote = s[0]
        out: list[str] = []
        escaped = False
        for ch in s[1:]:
            if escaped:
                out.append(ch)
                escaped = False
                continue
            if ch == "\\" and quote == '"':
                escaped = True
                continue
            if ch == quote:
                return "".join(out)
            out.append(ch)
        return "".join(out).strip()
    # Unquoted scalar: drop trailing `# comment` when preceded by whitespace or at start.
    if s.startswith("#"):
        return ""
    return re.split(r"\s+#", s, maxsplit=1)[0].strip()


def _parse_dotenv(text: str) -> dict[str, str]:
    """Parse KEY=VALUE lines from a `.env` file using pure stdlib."""
    parsed: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, raw_val = line.split("=", 1)
        key = key.strip()
        if not key:
            continue
        parsed[key] = _strip_quotes_and_comment(raw_val)
    return parsed


def _parse_bool_flag(raw: Any) -> bool | None:
    if isinstance(raw, bool):
        return raw
    if raw is None:
        return None
    s = str(raw).strip().lower()
    if s in ("true", "1", "yes", "on"):
        return True
    if s in ("false", "0", "no", "off"):
        return False
    return None


def _is_populated(value: Any) -> bool:
    """Return True only when a field contains meaningful non-whitespace data."""
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, list):
        return len(value) > 0 and all(_is_populated(item) for item in value)
    if isinstance(value, dict):
        return len(value) > 0
    return bool(value)


def _lightrag_env_has_marker(kv: Mapping[str, str], *, lightrag_binary_available: bool) -> bool:
    """Return True when a `.env` mapping looks like LightRAG rather than a generic LLM file."""
    if any(k.startswith("LIGHTRAG") for k in kv):
        return True
    if any(k in _LIGHTRAG_STRONG_KEYS for k in kv):
        return True
    if "LLM_BINDING" in kv and (
        lightrag_binary_available or any(k in _LIGHTRAG_COMPANION_KEYS for k in kv)
    ):
        return True
    return False


def _check_lightrag_env_security(
    repo_root: Path,
    *,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
    lightrag_binary_available: bool = False,
) -> list[str]:
    """Warn if LightRAG config/env binds wide (or omits HOST, defaulting to 0.0.0.0) without auth."""
    warnings: list[str] = []
    active_env = os.environ if env is None else env

    env_files: list[Path] = []
    seen_paths: set[Path] = set()
    for base in (repo_root, cwd):
        if base is None:
            continue
        candidate = (base / ".env").resolve()
        if candidate not in seen_paths and candidate.is_file():
            seen_paths.add(candidate)
            env_files.append(candidate)

    inspected_lightrag_file = False
    for env_file in env_files:
        try:
            text = env_file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        kv = _parse_dotenv(text)
        has_marker = _lightrag_env_has_marker(kv, lightrag_binary_available=lightrag_binary_available)
        if not has_marker:
            continue
        inspected_lightrag_file = True
        host_explicit = ("LIGHTRAG_HOST" in kv) or ("HOST" in kv) or bool(
            (active_env.get("LIGHTRAG_HOST") or active_env.get("HOST") or "").strip()
        )
        effective_host = (
            kv.get("LIGHTRAG_HOST")
            if "LIGHTRAG_HOST" in kv
            else kv.get("HOST")
            if "HOST" in kv
            else (active_env.get("LIGHTRAG_HOST") or active_env.get("HOST") or "")
        )
        effective_host = (effective_host or "").strip()
        has_auth = bool((kv.get("LIGHTRAG_API_KEY") or active_env.get("LIGHTRAG_API_KEY") or "").strip()) or bool(
            (kv.get("AUTH_ACCOUNTS") or active_env.get("AUTH_ACCOUNTS") or "").strip()
        )
        if effective_host in _WIDE_BIND_HOSTS and not has_auth:
            if not host_explicit or not effective_host:
                warnings.append(
                    f"{env_file.as_posix()} configures LightRAG without an explicit local HOST (upstream defaults to 0.0.0.0) "
                    "and without LIGHTRAG_API_KEY/AUTH_ACCOUNTS; set HOST=127.0.0.1 and an API key."
                )
            else:
                warnings.append(
                    f"{env_file.as_posix()} binds LightRAG on {effective_host} without LIGHTRAG_API_KEY/AUTH_ACCOUNTS; "
                    "bind HOST=127.0.0.1 or configure authentication."
                )

    if not inspected_lightrag_file:
        has_env_marker = any(
            k.startswith("LIGHTRAG_") and k not in ("LIGHTRAG_API_KEY",) for k in active_env
        )
        if has_env_marker:
            effective_host = (active_env.get("LIGHTRAG_HOST") or active_env.get("HOST") or "").strip()
            has_auth = bool((active_env.get("LIGHTRAG_API_KEY") or "").strip()) or bool(
                (active_env.get("AUTH_ACCOUNTS") or "").strip()
            )
            if effective_host in _WIDE_BIND_HOSTS and not has_auth:
                shown = effective_host or "0.0.0.0 (implicit default)"
                warnings.append(
                    f"Process environment sets LightRAG variables with host={shown} and no LIGHTRAG_API_KEY/AUTH_ACCOUNTS; "
                    "bind LIGHTRAG_HOST=127.0.0.1 and set an API key."
                )

    return warnings


def _extract_scansci_fields_from_file(path: Path) -> tuple[str | None, bool | None]:
    """Read `download_strategy` and `scihub_enabled` from a ScanSci JSON/YAML/TOML config file."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None, None

    strategy: str | None = None
    scihub: bool | None = None

    if path.suffix.lower() == ".json":
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            data = None
        if isinstance(data, dict):
            # Look at top level and common nested section names.
            dicts: list[dict[str, Any]] = [data]
            for sec in ("download", "downloads", "scansci", "settings", "policy"):
                if isinstance(data.get(sec), dict):
                    dicts.append(data[sec])
            for d in dicts:
                if strategy is None and d.get("download_strategy") is not None:
                    strategy = str(d["download_strategy"]).strip()
                if scihub is None and d.get("scihub_enabled") is not None:
                    scihub = _parse_bool_flag(d["scihub_enabled"])
                if strategy is None and _parse_bool_flag(d.get("legal_only")) is True:
                    strategy = "legal_only"
            return strategy, scihub

    # YAML / TOML / INI-style line parser (pure stdlib, works on Python 3.10+ without tomllib).
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        m_strat = re.match(r"^(?:download_strategy)\s*[:=]\s*(.+)$", line, re.IGNORECASE)
        if m_strat:
            strategy = _strip_quotes_and_comment(m_strat.group(1))
            continue
        m_sci = re.match(r"^(?:scihub_enabled)\s*[:=]\s*(.+)$", line, re.IGNORECASE)
        if m_sci:
            scihub = _parse_bool_flag(_strip_quotes_and_comment(m_sci.group(1)))
            continue
        m_leg = re.match(r"^(?:legal_only)\s*[:=]\s*(.+)$", line, re.IGNORECASE)
        if m_leg and strategy is None:
            if _parse_bool_flag(_strip_quotes_and_comment(m_leg.group(1))) is True:
                strategy = "legal_only"
    return strategy, scihub


def _iter_dotenv_files(repo_root: Path, cwd: Path | None) -> list[Path]:
    """Return existing `.env` files from repo_root then cwd, deduplicated by resolve()."""
    env_files: list[Path] = []
    seen_paths: set[Path] = set()
    for base in (repo_root, cwd):
        if base is None:
            continue
        candidate = (base / ".env").resolve()
        if candidate not in seen_paths and candidate.is_file():
            seen_paths.add(candidate)
            env_files.append(candidate)
    return env_files


def _read_dotenv_file(path: Path) -> dict[str, str]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    return _parse_dotenv(text)


def _apply_scansci_override_layer(
    kv: Mapping[str, str],
    *,
    source_label: str,
    checked_sources: list[str],
    effective_strategy: str | None,
    effective_scihub: bool | None,
) -> tuple[str | None, bool | None]:
    """Apply one ScanSci override layer (`dotenv` or process `env`) with fail-closed LEGAL_ONLY."""
    strategy = (kv.get("SCANSCI_DOWNLOAD_STRATEGY") or "").strip()
    if strategy:
        checked_sources.append(f"{source_label}:SCANSCI_DOWNLOAD_STRATEGY")
        effective_strategy = strategy
    scihub = _parse_bool_flag(kv.get("SCANSCI_SCIHUB_ENABLED"))
    if scihub is not None:
        checked_sources.append(f"{source_label}:SCANSCI_SCIHUB_ENABLED")
        effective_scihub = scihub
    legal = _parse_bool_flag(kv.get("SCANSCI_LEGAL_ONLY"))
    if legal is not None:
        checked_sources.append(f"{source_label}:SCANSCI_LEGAL_ONLY")
        if legal is False:
            # Fail-closed: an explicit false always wins over a lower-layer or same-layer legal_only.
            effective_strategy = "non_legal_only"
        elif effective_strategy is None:
            # True only fills a missing strategy; it does not hide an explicit non-legal strategy.
            effective_strategy = "legal_only"
    return effective_strategy, effective_scihub


def _check_scansci_compliance(
    repo_root: Path,
    *,
    binary_available: bool,
    home_dir: Path | None = None,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Inspect ScanSci config/env offline so `legal_only` is genuinely verified when present."""
    active_env = os.environ if env is None else env
    home = home_dir or Path.home()
    dotenv_files = _iter_dotenv_files(repo_root, cwd)
    dotenv_maps: list[tuple[Path, dict[str, str]]] = [
        (path, _read_dotenv_file(path)) for path in dotenv_files
    ]

    candidates: list[Path] = []
    explicit_cfg = (active_env.get("SCANSCI_CONFIG") or "").strip()
    if explicit_cfg:
        candidates.append(Path(explicit_cfg).expanduser())
    else:
        for env_file, kv in dotenv_maps:
            dotenv_cfg = (kv.get("SCANSCI_CONFIG") or "").strip()
            if not dotenv_cfg:
                continue
            cfg_path = Path(dotenv_cfg).expanduser()
            if not cfg_path.is_absolute():
                cfg_path = env_file.parent / cfg_path
            candidates.append(cfg_path)
    for name in (
        "scansci.json",
        "scansci.yaml",
        "scansci.yml",
        "scansci.toml",
        ".scansci.json",
        ".scansci.yaml",
        ".scansci.yml",
        ".scansci.toml",
    ):
        candidates.append(repo_root / name)
    for rel in (
        Path(".config") / "scansci-pdf" / "config.json",
        Path(".config") / "scansci-pdf" / "config.yaml",
        Path(".config") / "scansci-pdf" / "config.yml",
        Path(".config") / "scansci-pdf" / "config.toml",
        Path(".scansci") / "config.json",
        Path(".scansci") / "config.yaml",
        Path(".scansci") / "config.yml",
        Path(".scansci") / "config.toml",
        Path(".scansci-pdf") / "config.json",
        Path(".scansci-pdf") / "config.yaml",
        Path(".scansci-pdf") / "config.yml",
        Path(".scansci-pdf") / "config.toml",
    ):
        candidates.append(home / rel)

    checked_sources: list[str] = []
    effective_strategy: str | None = None
    effective_scihub: bool | None = None

    seen: set[Path] = set()
    for cfg in candidates:
        resolved = cfg.resolve()
        if resolved in seen or not resolved.is_file():
            continue
        seen.add(resolved)
        checked_sources.append(resolved.as_posix())
        strat, sci = _extract_scansci_fields_from_file(resolved)
        if strat is not None and effective_strategy is None:
            effective_strategy = strat
        if sci is not None and effective_scihub is None:
            effective_scihub = sci

    # Precedence: config files < `.env` files < process env.
    for env_file, kv in dotenv_maps:
        effective_strategy, effective_scihub = _apply_scansci_override_layer(
            kv,
            source_label=f"dotenv:{env_file.as_posix()}",
            checked_sources=checked_sources,
            effective_strategy=effective_strategy,
            effective_scihub=effective_scihub,
        )

    effective_strategy, effective_scihub = _apply_scansci_override_layer(
        active_env,
        source_label="env",
        checked_sources=checked_sources,
        effective_strategy=effective_strategy,
        effective_scihub=effective_scihub,
    )

    warnings: list[str] = []
    if effective_scihub is True:
        warnings.append(
            "ScanSci configuration enables grey sources (`scihub_enabled=true`); set `scihub_enabled=false` and `download_strategy=legal_only`."
        )
    if effective_strategy is not None and effective_strategy.lower() != "legal_only":
        warnings.append(
            f"ScanSci `download_strategy` is `{effective_strategy}` instead of `legal_only`; set `download_strategy=legal_only`."
        )
    if binary_available and not warnings and (effective_strategy or "").lower() != "legal_only":
        warnings.append(
            "`scansci-pdf` is installed on PATH without a verified `download_strategy=legal_only` config/env "
            "(upstream defaults permit grey sources); configure `download_strategy: legal_only` and `scihub_enabled: false`."
        )

    if warnings:
        status = "non_compliant"
    elif (effective_strategy or "").lower() == "legal_only":
        status = "verified_legal_only"
    elif not binary_available:
        status = "not_installed_default_legal_only"
    else:
        status = "unverified"

    policy_info = {
        "default": "legal_only",
        "status": status,
        "scansci_binary_available": binary_available,
        "effective_strategy": effective_strategy,
        "scihub_enabled": effective_scihub,
        "checked_sources": checked_sources,
    }
    return policy_info, warnings


def validate_research_artifacts(repo_root: Path) -> dict[str, Any]:
    """Validate optional project-local `.amc/research/` artifacts without failing when absent."""
    research_dir = repo_root / ".amc" / "research"
    info: dict[str, Any] = {
        "dir": research_dir.as_posix(),
        "present": research_dir.is_dir(),
        "valid": True,
        "files": {},
        "errors": [],
        "warnings": [],
    }
    if not research_dir.is_dir():
        return info

    for name in ("domain-brief.md", "story.md"):
        p = research_dir / name
        info["files"][name] = {"present": p.is_file()}

    q_path = research_dir / "questions.json"
    info["files"]["questions.json"] = {"present": q_path.is_file(), "valid": True, "cards": 0}
    if q_path.is_file():
        try:
            q_data = json.loads(q_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            info["valid"] = False
            info["files"]["questions.json"]["valid"] = False
            info["errors"].append(f".amc/research/questions.json invalid JSON: {exc}")
        else:
            if not isinstance(q_data, dict) or q_data.get("schema") != QUESTIONS_SCHEMA:
                info["valid"] = False
                info["files"]["questions.json"]["valid"] = False
                info["errors"].append(f".amc/research/questions.json schema must be `{QUESTIONS_SCHEMA}`.")
            else:
                cards = q_data.get("cards", [])
                if not isinstance(cards, list):
                    info["valid"] = False
                    info["files"]["questions.json"]["valid"] = False
                    info["errors"].append(".amc/research/questions.json `cards` must be a list.")
                else:
                    info["files"]["questions.json"]["cards"] = len(cards)
                    for idx, card in enumerate(cards):
                        if not isinstance(card, dict):
                            info["valid"] = False
                            info["files"]["questions.json"]["valid"] = False
                            info["errors"].append(f"questions.json cards[{idx}] must be an object.")
                            continue
                        status = str(card.get("status", "candidate")).strip().lower()
                        if status == "graduated":
                            missing = [
                                field
                                for field in GRADUATED_CARD_FIELDS
                                if not _is_populated(card.get(field))
                            ]
                            hyps = card.get("competing_hypotheses")
                            valid_hyps = (
                                isinstance(hyps, list)
                                and len([h for h in hyps if isinstance(h, str) and h.strip()]) >= 2
                            )
                            if not valid_hyps and "competing_hypotheses" not in missing:
                                missing.append("competing_hypotheses(list>=2)")
                            if missing:
                                info["valid"] = False
                                info["files"]["questions.json"]["valid"] = False
                                info["errors"].append(
                                    f"questions.json graduated card[{idx}] missing required fields: {', '.join(missing)}."
                                )

    e_path = research_dir / "evidence.json"
    info["files"]["evidence.json"] = {
        "present": e_path.is_file(),
        "valid": True,
        "entries": 0,
        "provisional_abstract_only": 0,
    }
    if e_path.is_file():
        try:
            e_data = json.loads(e_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            info["valid"] = False
            info["files"]["evidence.json"]["valid"] = False
            info["errors"].append(f".amc/research/evidence.json invalid JSON: {exc}")
        else:
            if not isinstance(e_data, dict) or e_data.get("schema") != EVIDENCE_SCHEMA:
                info["valid"] = False
                info["files"]["evidence.json"]["valid"] = False
                info["errors"].append(f".amc/research/evidence.json schema must be `{EVIDENCE_SCHEMA}`.")
            else:
                entries = e_data.get("entries", [])
                if not isinstance(entries, list):
                    info["valid"] = False
                    info["files"]["evidence.json"]["valid"] = False
                    info["errors"].append(".amc/research/evidence.json `entries` must be a list.")
                else:
                    info["files"]["evidence.json"]["entries"] = len(entries)
                    for idx, item in enumerate(entries):
                        if not isinstance(item, dict):
                            info["valid"] = False
                            info["files"]["evidence.json"]["valid"] = False
                            info["errors"].append(f"evidence.json entries[{idx}] must be an object.")
                            continue
                        prov = str(item.get("provenance", "")).strip().upper()
                        if prov not in VALID_PROVENANCE:
                            info["valid"] = False
                            info["files"]["evidence.json"]["valid"] = False
                            info["errors"].append(
                                f"evidence.json entries[{idx}] provenance `{prov}` must be one of {sorted(VALID_PROVENANCE)}."
                            )
                        locator = str(item.get("locator", "")).strip()
                        support = item.get("support")
                        support_str = str(support).strip() if support is not None else ""
                        if prov == "EXTRACTED" and is_placeholder_locator(locator):
                            info["valid"] = False
                            info["files"]["evidence.json"]["valid"] = False
                            info["errors"].append(
                                f"evidence.json entries[{idx}] with provenance EXTRACTED requires a non-empty `locator`."
                            )
                        elif prov == "EXTRACTED" and is_abstract_only_locator(locator):
                            if support_str.lower() == "provisional":
                                info["files"]["evidence.json"]["provisional_abstract_only"] += 1
                            else:
                                eid = str(item.get("id") or idx)
                                info["warnings"].append(
                                    f"LOCATOR_DEPTH_INSUFFICIENT: evidence.json entries[{idx}] ({eid}) "
                                    f"uses abstract-only locator `{locator}` without `support: \"provisional\"`; "
                                    "upgrade to a full-text page/section/figure/block locator or mark provisional."
                                )
                        if support is not None and support_str not in VALID_SUPPORT:
                            info["warnings"].append(
                                f"evidence.json entries[{idx}] uses non-standard support label `{support}`."
                            )

    return info


def probe_research_environment(
    repo_root: Path,
    *,
    config_root: Path | None = None,
    home_dir: Path | None = None,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
    which_fn: Any = None,
) -> dict[str, Any]:
    """Read-only probe of optional research skills, CLIs, credentials presence, and safety posture."""
    home = home_dir or Path.home()
    cfg_root = config_root or (home / ".gemini" / "config")
    active_env = os.environ if env is None else env
    resolver = which_fn or shutil.which

    lit_skills_dir = cfg_root / "plugins" / "scientific-literature" / "skills"
    installed_lit: dict[str, bool] = {}
    for skill_name in _ANTIGRAVITY_LIT_SKILLS:
        underscore_name = skill_name.replace("-", "_")
        found = (lit_skills_dir / skill_name / "SKILL.md").is_file() or (
            lit_skills_dir / underscore_name / "SKILL.md"
        ).is_file()
        installed_lit[skill_name] = found

    adapters: dict[str, dict[str, Any]] = {}
    for label, binary, purpose in _OPTIONAL_ADAPTERS:
        resolved = resolver(binary)
        adapters[label] = {
            "binary": binary,
            "available": resolved is not None,
            "path": Path(resolved).as_posix() if resolved else None,
            "purpose": purpose,
        }

    parse_ladder = ["paper-processing (default built-in)"]
    if adapters["mineru"]["available"]:
        parse_ladder.append("mineru CLI (available for dense formulas/scans/Chinese PDFs)")
    else:
        parse_ladder.append("mineru CLI (not installed; optional escalation)")

    security_warnings = _check_lightrag_env_security(
        repo_root,
        cwd=cwd if cwd is not None else Path.cwd(),
        env=active_env,
        lightrag_binary_available=bool(adapters["lightrag"]["available"]),
    )
    download_policy, compliance_warnings = _check_scansci_compliance(
        repo_root,
        binary_available=bool(adapters["scansci-pdf"]["available"]),
        home_dir=home,
        cwd=cwd if cwd is not None else Path.cwd(),
        env=active_env,
    )
    artifacts = validate_research_artifacts(repo_root)

    lit_present = sorted(name for name, found in installed_lit.items() if found)
    lit_absent = sorted(name for name, found in installed_lit.items() if not found)
    if len(lit_present) == len(installed_lit):
        host_lit_status = "ready"
        host_lit_note = "All checked Antigravity scientific-literature host skills detected."
    elif lit_present:
        host_lit_status = "partial"
        host_lit_note = (
            "Stage 1 literature search and full-text PDF acquisition rely on host literature "
            "skills (e.g. Antigravity scientific-literature or user-supplied retrieval tools). "
            "Missing host skills do not affect POLARIS offline core (`lint` / `verify-derivation` / `doctor --strict`)."
        )
    else:
        host_lit_status = "host_skills_absent"
        host_lit_note = (
            "Stage 1 literature search and full-text PDF acquisition are a host dependency "
            "(Antigravity scientific-literature skills or user-supplied retrieval tools). "
            "POLARIS offline core (`lint` / `verify-derivation` / `doctor --strict`) remains 100% functional."
        )
    stage1_host_dependencies = {
        "provider": "antigravity/scientific-literature (or user-supplied retrieval tools)",
        "status": host_lit_status,
        "available_count": len(lit_present),
        "total_checked": len(installed_lit),
        "present": lit_present,
        "absent": lit_absent,
        "blocks_core_doctor": False,
        "note": host_lit_note,
    }

    return {
        "profile": "research",
        "offline_core_intact": True,
        "antigravity_scientific_literature": installed_lit,
        "stage1_host_dependencies": stage1_host_dependencies,
        "credentials_present": {
            "OPENALEX_API_KEY": bool(active_env.get("OPENALEX_API_KEY")),
        },
        "optional_adapters": adapters,
        "parse_ladder": parse_ladder,
        "download_policy_default": "legal_only (OA/preprint/institutional entitlement; grey sources disabled by default)",
        "download_policy": download_policy,
        "research_artifacts": artifacts,
        "security_warnings": security_warnings,
        "compliance_warnings": compliance_warnings,
    }


def scaffold_research_workspace(
    repo_root: Path,
    *,
    topic: str | None = None,
    force: bool = False,
) -> list[Path]:
    """Create starter `.amc/research/` workspace files with valid schemas and Unix LF."""
    from .scaffold import write_lf

    research_dir = repo_root / ".amc" / "research"
    research_dir.mkdir(parents=True, exist_ok=True)
    title = (topic or "Untitled Research Investigation").strip()

    domain_brief = (
        f"# Domain Brief: {title}\n\n"
        "## Scope & Constraints\n\n"
        "- Field / subfield: <declare>\n"
        "- Working mode: Mentor | Reviewer | Collaborator | Grant\n"
        "- Available resources & hard constraints: <declare>\n\n"
        "## Evidence Ledger\n\n"
        "- **Source-backed:** (none yet — run retrieval before claiming literature gaps)\n"
        "- **Inference:** (label every synthesis explicitly)\n"
        "- **Unknown / needs verification:** (list claims requiring primary full-text check)\n\n"
        "## Source Audit\n\n"
        "| Claim | Source / Identifier | Depth Read (full-text / abstract-only) | Directly Supported? |\n"
        "| --- | --- | --- | --- |\n"
        "| Replace before graduating a question card | Pending | pending | pending |\n"
    )

    questions_payload = {
        "schema": QUESTIONS_SCHEMA,
        "topic": title,
        "cards": [
            {
                "id": "Q1",
                "status": "candidate",
                "working_title": f"Candidate question for {title}",
                "research_question": "State a sharp, falsifiable scientific question.",
                "why_it_matters": "State theoretical or practical stake.",
                "core_assumption_challenged": "Name the default assumption attacked.",
                "competing_hypotheses": ["H1: ...", "H2: ..."],
                "discriminating_test": "Name the observation or experiment separating H1 vs H2.",
                "falsifier": "State what result kills this question.",
                "two_week_pilot": "Minimal 2-week test with decision gate.",
                "strongest_rejection_risk": "Strongest desk-reject or reviewer objection.",
                "provenance_seeds": [],
            }
        ],
        "killed_candidates": [],
    }

    evidence_payload = {
        "schema": EVIDENCE_SCHEMA,
        "topic": title,
        "note": "Advisory evidence candidate pool only. Never copy directly into ## References; verify identifiers into .amc/citations.json first.",
        "entries": [],
    }

    story_md = (
        f"# Story Framing: {title}\n\n"
        "> Priority hierarchy: Evidence integrity > Claim calibration > Research argument > Narrative arc > Style.\n\n"
        "## Audience Contract\n\n"
        "- **Editor:** Why this contribution matters now.\n"
        "- **Reviewer:** Why every claim is warranted by evidence, controls, and qualifiers.\n"
        "- **Field reader:** The single change in what they can think, measure, predict, or build.\n\n"
        "## Best Honest Story (6-Beat Resolved Tension)\n\n"
        "1. Field belief or need:\n"
        "2. Important gap:\n"
        "3. Decisive approach:\n"
        "4. Clarifying evidence:\n"
        "5. Calibrated claim/model:\n"
        "6. Scoped consequence:\n\n"
        "## Evidence Map\n\n"
        "| Claim | Verb Strength (1-5) | Orthogonal Qualifiers (Mechanism / Generality / Application) | Evidence & Locator | Caveat |\n"
        "| --- | --- | --- | --- | --- |\n"
        "| Pending | 1 (suggests) | none | Pending | Pending |\n"
    )

    targets: list[tuple[Path, str]] = [
        (research_dir / "domain-brief.md", domain_brief),
        (research_dir / "questions.json", json.dumps(questions_payload, indent=2, ensure_ascii=False) + "\n"),
        (research_dir / "evidence.json", json.dumps(evidence_payload, indent=2, ensure_ascii=False) + "\n"),
        (research_dir / "story.md", story_md),
    ]
    written: list[Path] = []
    for path, content in targets:
        if path.exists() and not force:
            continue
        write_lf(path, content, force=True)
        written.append(path)
    return written
