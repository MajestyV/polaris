#!/usr/bin/env python3
"""Unified POLARIS CLI: lint, init, doctor, citation, promotion, run-ledger, and adapter tools."""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import sys
from pathlib import Path
from typing import Any, Sequence

from . import DEFAULT_EXCLUDES, FileReport, audit_paths, discover_markdown_files
from .citations import (
    DEFAULT_LEDGER_RELPATH,
    EXPECTED_LEDGER_SCHEMA,
    load_citation_ledger,
    match_ledger_record,
    normalize_arxiv_id,
    normalize_doi,
    normalize_url,
)
from .derivation import (
    DEFAULT_DERIVATION_LEDGER_RELPATH,
    EXPECTED_DERIVATION_LEDGER_SCHEMA,
    load_derivation_ledger,
)
from .invariants import EXPECTED_CONFIG_SCHEMA, load_project_config
from .runs import DEFAULT_RUN_LEDGER_RELPATH, EXPECTED_RUN_LEDGER_SCHEMA, load_run_ledger
from .scaffold import (
    VALID_TIERS,
    render_project_config,
    render_template,
    write_lf,
)

_TIER_CHOICES = ("auto",) + VALID_TIERS
_REPO_MARKERS = (".amc", ".git", "pyproject.toml", "AGENTS.md")
_DOI_SHAPE_RE = re.compile(r"^10\.\d{4,9}/\S+$")
_ARXIV_SHAPE_RE = re.compile(r"^(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[a-z]{2})?/\d{7})$", re.IGNORECASE)


def _ensure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError, AttributeError):
                pass


def detect_repo_root(start: Path | None = None) -> Path:
    """Walk ancestors for `.amc`, `.git`, `pyproject.toml`, or `AGENTS.md`."""
    current = (start or Path.cwd()).resolve()
    if current.is_file():
        current = current.parent
    for candidate in (current, *current.parents):
        for marker in _REPO_MARKERS:
            if (candidate / marker).exists():
                return candidate
    return Path.cwd().resolve()


def _detect_wsl() -> bool:
    if sys.platform != "linux":
        return False
    try:
        version_text = Path("/proc/version").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    lowered = version_text.lower()
    return "microsoft" in lowered or "wsl" in lowered


def _stdio_encoding(stream: Any) -> str:
    encoding = getattr(stream, "encoding", None)
    return str(encoding) if encoding else ""


def _encoding_is_utf8(encoding: str) -> bool:
    if not encoding:
        # Redirected streams such as io.StringIO may omit encoding; treat as ready.
        return True
    normalized = encoding.lower().replace("_", "-")
    return normalized == "utf-8" or normalized.startswith("utf-8")


def _utf8_ready() -> bool:
    return _encoding_is_utf8(_stdio_encoding(sys.stdout)) and _encoding_is_utf8(_stdio_encoding(sys.stderr))


def _citation_metadata_status(reports: Sequence[FileReport]) -> str:
    total_refs = sum(int(r.citation_stats.get("total_refs", 0)) for r in reports)
    verified_refs = sum(int(r.citation_stats.get("verified_refs", 0)) for r in reports)
    if total_refs == 0:
        return "none"
    if verified_refs == total_refs:
        return f"ledger-verified ({verified_refs}/{total_refs})"
    if verified_refs > 0:
        return f"partial-ledger ({verified_refs}/{total_refs})"
    return "unchecked (offline)"


def _derivation_chain_status(reports: Sequence[FileReport]) -> str:
    active = [r.derivation_status for r in reports if r.derivation_status != "undeclared"]
    if not active:
        return "undeclared"
    active_set = set(active)
    if "fail" in active_set:
        return "fail"
    if "stale" in active_set:
        return "stale"
    if "open" in active_set:
        return "open"
    if "skipped" in active_set:
        return "skipped"
    if "struct-pass" in active_set:
        return "struct-pass"
    if "falsify-pass" in active_set:
        return "falsify-pass"
    if active_set == {"kernel-pass"}:
        return "kernel-pass"
    return active[0]


def _format_human(
    reports: Sequence[FileReport],
    *,
    strict: bool,
    citation_metadata: str,
    derivation_chain: str,
) -> str:
    lines: list[str] = []
    total_errors = 0
    total_warnings = 0
    for report in reports:
        total_errors += report.error_count
        total_warnings += report.warning_count
        if not report.findings:
            lines.append(f"{report.file}: clean ({report.tier or 'unknown'}, {report.tier_source})")
            continue
        for finding in report.findings:
            lines.append(
                f"{finding.file}:{finding.line}: {finding.severity} {finding.rule_id}: {finding.message}"
            )
    ok = total_errors == 0 and (not strict or total_warnings == 0)
    status = "PASS" if ok else "FAIL"
    lines.append(f"citation_metadata: {citation_metadata}")
    lines.append(f"derivation_chain: {derivation_chain}")
    lines.append(
        f"{status}: {len(reports)} file(s), {total_errors} error(s), {total_warnings} warning(s)"
    )
    return "\n".join(lines) + "\n"


def _format_json(
    reports: Sequence[FileReport],
    *,
    strict: bool,
    citation_metadata: str,
    derivation_chain: str,
) -> str:
    total_errors = sum(report.error_count for report in reports)
    total_warnings = sum(report.warning_count for report in reports)
    findings: list[dict[str, Any]] = []
    for report in reports:
        findings.extend(finding.to_dict() for finding in report.findings)
    payload = {
        "ok": total_errors == 0 and (not strict or total_warnings == 0),
        "summary": {
            "files": len(reports),
            "errors": total_errors,
            "warnings": total_warnings,
            "citation_metadata": citation_metadata,
            "derivation_chain": derivation_chain,
        },
        "files": [report.to_dict() for report in reports],
        "findings": findings,
    }
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def _lint_exit_code(reports: Sequence[FileReport], *, strict: bool) -> int:
    total_errors = sum(report.error_count for report in reports)
    total_warnings = sum(report.warning_count for report in reports)
    if total_errors == 0 and (not strict or total_warnings == 0):
        return 0
    return 1


def _cmd_lint(args: argparse.Namespace) -> int:
    missing = [raw for raw in args.paths if not Path(raw).exists()]
    if missing:
        for raw in missing:
            print(f"error: path does not exist: {raw}", file=sys.stderr)
        return 2

    repo_root = (
        Path(args.repo_root).resolve()
        if args.repo_root
        else detect_repo_root(Path(args.paths[0]))
    )
    excludes: list[str]
    if args.no_default_excludes:
        excludes = []
    else:
        excludes = list(DEFAULT_EXCLUDES)
    if args.exclude:
        excludes.extend(args.exclude)

    try:
        reports = audit_paths(
            args.paths,
            repo_root=repo_root,
            tier_override=None if args.tier == "auto" else args.tier,
            excludes=tuple(excludes),
            config_path=args.config,
            skip_invariants=args.skip_invariants,
            advisory=args.advisory,
            require_docs_tier=args.require_docs_tier,
            citations_path=args.citations,
            require_verified_citations=args.require_verified_citations,
            require_claim_audit=args.require_claim_audit,
            derivations_path=args.derivations,
            require_derivation_chain=args.require_derivation_chain,
            require_verified_derivations=args.require_verified_derivations,
        )
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    citation_metadata = _citation_metadata_status(reports)
    derivation_chain = _derivation_chain_status(reports)
    rendered = (
        _format_json(
            reports,
            strict=args.strict,
            citation_metadata=citation_metadata,
            derivation_chain=derivation_chain,
        )
        if args.json
        else _format_human(
            reports,
            strict=args.strict,
            citation_metadata=citation_metadata,
            derivation_chain=derivation_chain,
        )
    )
    sys.stdout.write(rendered)
    return _lint_exit_code(reports, strict=args.strict)


def _cmd_init(args: argparse.Namespace) -> int:
    try:
        if args.config_mode:
            content = render_project_config(
                require_docs_tier=args.require_docs_tier,
                require_verified_citations=args.require_verified_citations,
                require_claim_audit=args.require_claim_audit,
                require_derivation_chain=args.require_derivation_chain,
                require_verified_derivations=args.require_verified_derivations,
            )
            output = Path(args.output) if args.output else Path(".amc") / "config.json"
            write_lf(output, content, force=args.force)
            print(f"wrote {output.as_posix()}")
            return 0

        content = render_template(
            args.tier,
            title=args.title,
            module_path=args.module,
            callable_name=args.callable_name,
            with_derivation=args.with_derivation,
        )
        if not args.output:
            sys.stdout.write(content)
            return 0
        write_lf(Path(args.output), content, force=args.force)
        print(f"wrote {Path(args.output).as_posix()}")
        return 0
    except FileExistsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def _config_status(repo_root: Path) -> dict[str, Any]:
    target = repo_root / ".amc" / "config.json"
    info: dict[str, Any] = {
        "path": target.as_posix() if target.is_file() else None,
        "present": target.is_file(),
        "valid": False,
        "schema": None,
    }
    if not target.is_file():
        return info
    cfg, findings = load_project_config(repo_root, None)
    info["schema"] = cfg.get("schema")
    info["valid"] = not findings and cfg.get("schema") == EXPECTED_CONFIG_SCHEMA
    if findings:
        info["errors"] = [finding.message for finding in findings]
    return info


def _ledger_status(repo_root: Path) -> dict[str, Any]:
    target = repo_root / DEFAULT_LEDGER_RELPATH
    info: dict[str, Any] = {
        "path": target.as_posix(),
        "present": target.is_file(),
        "valid": False,
        "schema": None,
        "records": 0,
    }
    if not target.is_file():
        return info
    ledger, findings = load_citation_ledger(repo_root, None)
    if ledger is None or findings:
        info["errors"] = [finding.message for finding in findings] or ["Citation ledger is invalid."]
        return info
    records = ledger.get("records")
    info["schema"] = ledger.get("schema")
    info["records"] = len(records) if isinstance(records, list) else 0
    info["valid"] = ledger.get("schema") == EXPECTED_LEDGER_SCHEMA
    return info


def _derivation_ledger_status(repo_root: Path) -> dict[str, Any]:
    target = repo_root / DEFAULT_DERIVATION_LEDGER_RELPATH
    info: dict[str, Any] = {
        "path": target.as_posix(),
        "present": target.is_file(),
        "valid": False,
        "schema": None,
        "records": 0,
    }
    if not target.is_file():
        return info
    ledger, findings = load_derivation_ledger(repo_root, None)
    if ledger is None or findings:
        info["errors"] = [finding.message for finding in findings] or ["Derivation ledger is invalid."]
        return info
    records = ledger.get("records")
    info["schema"] = ledger.get("schema")
    info["records"] = len(records) if isinstance(records, list) else 0
    info["valid"] = ledger.get("schema") == EXPECTED_DERIVATION_LEDGER_SCHEMA
    return info


def _run_ledger_status(repo_root: Path) -> dict[str, Any]:
    target = repo_root / DEFAULT_RUN_LEDGER_RELPATH
    info: dict[str, Any] = {
        "path": target.as_posix(),
        "present": target.is_file(),
        "valid": False,
        "schema": None,
        "runs": 0,
    }
    if not target.is_file():
        return info
    ledger, findings = load_run_ledger(repo_root, None)
    if ledger is None or findings:
        info["errors"] = [finding.message for finding in findings] or ["Run ledger is invalid."]
        return info
    runs = ledger.get("runs")
    info["schema"] = ledger.get("schema")
    info["runs"] = len(runs) if isinstance(runs, list) else 0
    info["valid"] = ledger.get("schema") == EXPECTED_RUN_LEDGER_SCHEMA
    return info


def _resolve_skill_root(repo_root: Path | None = None) -> Path:
    """Resolve `polaris-compose` skill root from env, source tree, installed host layouts, or wheel bundle."""
    env_home = os.environ.get("POLARIS_HOME", "").strip()
    if env_home:
        base = Path(env_home).expanduser().resolve()
        for env_cand in (base / "skills" / "polaris-compose", base):
            if (env_cand / "SKILL.md").is_file():
                return env_cand

    local_candidate = Path(__file__).resolve().parents[2]
    if (local_candidate / "SKILL.md").is_file():
        return local_candidate

    cwd = Path.cwd().resolve()
    home = Path.home()
    candidates: list[Path] = []
    if repo_root is not None:
        candidates.extend(
            [
                repo_root / ".agents" / "skills" / "polaris-compose",
                repo_root / "skills" / "polaris-compose",
            ]
        )
    candidates.extend(
        [
            cwd / ".agents" / "skills" / "polaris-compose",
            cwd / "skills" / "polaris-compose",
            home / ".gemini" / "config" / "plugins" / "polaris" / "skills" / "polaris-compose",
            home / ".gemini" / "config" / "skills" / "polaris-compose",
            home / ".claude" / "skills" / "polaris-compose",
            home / ".codex" / "skills" / "polaris-compose",
            home / ".agents" / "skills" / "polaris-compose",
        ]
    )
    for candidate in candidates:
        if (candidate / "SKILL.md").is_file():
            return candidate

    try:
        import importlib.resources as importlib_resources

        bundle_compose = Path(
            str(importlib_resources.files("polaris_cli").joinpath("_bundle", "skills", "polaris-compose"))
        )
        if (bundle_compose / "SKILL.md").is_file():
            return bundle_compose
    except (ImportError, OSError, TypeError, ValueError):
        pass

    return local_candidate


def _cmd_doctor(args: argparse.Namespace) -> int:
    from .research_profile import probe_research_environment
    from .verify_derivation import probe_optional_backends

    repo_root = Path(args.repo_root).resolve() if args.repo_root else detect_repo_root()
    skill_root = _resolve_skill_root(repo_root)
    skill_md = skill_root / "SKILL.md"
    python_ok = sys.version_info >= (3, 10)
    utf8_ready = _utf8_ready()
    config_info = _config_status(repo_root)
    ledger_info = _ledger_status(repo_root)
    deriv_ledger_info = _derivation_ledger_status(repo_root)
    run_ledger_info = _run_ledger_status(repo_root)
    backends = probe_optional_backends(repo_root=repo_root)
    profile = getattr(args, "profile", "core")
    research_info = probe_research_environment(repo_root) if profile == "research" else None
    if args.strict:
        research_gate_ok = True
        if research_info is not None:
            art = research_info.get("research_artifacts", {})
            depth_warnings = [
                w for w in (art.get("warnings") or []) if str(w).startswith("LOCATOR_DEPTH_INSUFFICIENT:")
            ]
            artifacts_ok = (not art.get("present")) or (bool(art.get("valid")) and not depth_warnings)
            security_ok = not research_info.get("security_warnings")
            compliance_ok = not research_info.get("compliance_warnings")
            research_gate_ok = bool(artifacts_ok and security_ok and compliance_ok)
        ok = bool(
            python_ok
            and utf8_ready
            and skill_md.is_file()
            and (not config_info["present"] or config_info["valid"])
            and (not ledger_info["present"] or ledger_info["valid"])
            and (not deriv_ledger_info["present"] or deriv_ledger_info["valid"])
            and (not run_ledger_info["present"] or run_ledger_info["valid"])
            and research_gate_ok
        )
    else:
        ok = bool(python_ok and utf8_ready)
    payload: dict[str, Any] = {
        "ok": ok,
        "profile": profile,
        "python": {
            "version": platform.python_version(),
            "ok": python_ok,
            "required": ">=3.10",
        },
        "os": {
            "platform": sys.platform,
            "system": platform.system(),
            "wsl": _detect_wsl(),
        },
        "stdio": {
            "stdout_encoding": _stdio_encoding(sys.stdout),
            "stderr_encoding": _stdio_encoding(sys.stderr),
            "utf8_ready": utf8_ready,
        },
        "skill_root": skill_root.as_posix(),
        "skill_md_present": skill_md.is_file(),
        "repo_root": repo_root.as_posix(),
        "config": config_info,
        "ledger": ledger_info,
        "derivation_ledger": deriv_ledger_info,
        "run_ledger": run_ledger_info,
        "backends": backends,
        "network_probe": "skipped (offline default; use verify-citations --online)",
    }
    if research_info is not None:
        payload["research_profile"] = research_info
    if args.json:
        sys.stdout.write(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    else:
        lines = [
            f"ok: {payload['ok']}",
            f"profile: {profile}",
            f"python: {payload['python']['version']} ({'ok' if python_ok else 'too old'})",
            f"os: {payload['os']['system']} platform={payload['os']['platform']} wsl={payload['os']['wsl']}",
            f"stdio: stdout={payload['stdio']['stdout_encoding']} stderr={payload['stdio']['stderr_encoding']} utf8_ready={utf8_ready}",
            f"skill_root: {payload['skill_root']}",
            f"SKILL.md: {'present' if payload['skill_md_present'] else 'missing'}",
            f"repo_root: {payload['repo_root']}",
            f"config: {config_info['path'] or 'not found'} valid={config_info['valid']}",
            (
                f"ledger: {ledger_info['path'] if ledger_info['present'] else 'not found'} "
                f"valid={ledger_info['valid']} records={ledger_info['records']}"
            ),
            (
                f"derivation_ledger: {deriv_ledger_info['path'] if deriv_ledger_info['present'] else 'not found'} "
                f"valid={deriv_ledger_info['valid']} records={deriv_ledger_info['records']}"
            ),
            (
                f"run_ledger: {run_ledger_info['path'] if run_ledger_info['present'] else 'not found'} "
                f"valid={run_ledger_info['valid']} runs={run_ledger_info['runs']}"
            ),
            f"backends: {json.dumps(backends, ensure_ascii=False, sort_keys=True)}",
            f"network_probe: {payload['network_probe']}",
        ]
        if research_info is not None:
            host_deps = research_info.get("stage1_host_dependencies", {})
            if isinstance(host_deps, dict) and host_deps:
                lines.append(
                    "research_stage1_host_skills: "
                    f"status={host_deps.get('status')} "
                    f"({host_deps.get('available_count', 0)}/{host_deps.get('total_checked', 0)})"
                )
                if host_deps.get("absent"):
                    lines.append(f"research_stage1_host_note: {host_deps.get('note', '')}")
            adapters = research_info["optional_adapters"]
            avail = [k for k, v in adapters.items() if v["available"]]
            missing_opt = [k for k, v in adapters.items() if not v["available"]]
            lines.append(f"research_adapters_available: {', '.join(avail) if avail else 'none (core works offline)'}")
            lines.append(f"research_adapters_optional_absent: {', '.join(missing_opt) if missing_opt else 'none'}")
            lines.append(f"research_download_policy: {research_info['download_policy_default']}")
            dp = research_info.get("download_policy", {})
            if isinstance(dp, dict) and dp.get("status"):
                lines.append(f"research_download_policy_status: {dp['status']}")
            lines.append(
                f"research_artifacts: present={research_info['research_artifacts']['present']} "
                f"valid={research_info['research_artifacts']['valid']}"
            )
            for err in research_info["research_artifacts"].get("errors", []):
                lines.append(f"research_artifact_error: {err}")
            for warn in research_info["research_artifacts"].get("warnings", []):
                lines.append(f"research_artifact_warning: {warn}")
            for warn in research_info.get("security_warnings", []):
                lines.append(f"security_warning: {warn}")
            for warn in research_info.get("compliance_warnings", []):
                lines.append(f"compliance_warning: {warn}")
        sys.stdout.write("\n".join(lines) + "\n")
    return 0 if payload["ok"] else 1


def _cmd_research_init(args: argparse.Namespace) -> int:
    from .research_profile import scaffold_research_workspace

    repo_root = Path(args.repo_root).resolve() if args.repo_root else detect_repo_root()
    try:
        written = scaffold_research_workspace(repo_root, topic=args.topic, force=args.force)
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    payload = {
        "ok": True,
        "repo_root": repo_root.as_posix(),
        "research_dir": (repo_root / ".amc" / "research").as_posix(),
        "written": [p.as_posix() for p in written],
    }
    if args.json:
        sys.stdout.write(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    else:
        print(f"research_dir: {payload['research_dir']}")
        if written:
            for item in payload["written"]:
                print(f"  wrote: {item}")
        else:
            print("  unchanged: starter files already exist (pass --force to overwrite)")
    return 0


def _cmd_promote(args: argparse.Namespace) -> int:
    from .promote import promote_evidence

    repo_root = Path(args.repo_root).resolve() if args.repo_root else detect_repo_root()
    ev_path = Path(args.evidence) if args.evidence else None
    ledger_path = Path(args.ledger) if args.ledger else None
    out_path = Path(args.claim_audit_out) if args.claim_audit_out else None
    try:
        res = promote_evidence(
            repo_root,
            evidence_path=ev_path,
            ledger_path=ledger_path,
            entry_ids=args.ids or None,
            online=bool(args.online),
            write_ledger=bool(args.online and not args.no_write),
            claim_audit_out=out_path,
            lang=args.lang,
            force=bool(args.force),
            timeout=args.timeout,
        )
    except (FileExistsError, FileNotFoundError, OSError, UnicodeDecodeError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    counts = res.get("counts", {})
    ok = bool(res.get("ok"))
    if args.strict and (int(counts.get("rejected", 0)) > 0 or int(counts.get("pending_online", 0)) > 0):
        ok = False
    payload = dict(res)
    payload["ok"] = ok
    if args.json:
        sys.stdout.write(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    else:
        lines = [
            f"evidence: {payload['evidence_path']}",
            f"ledger: {payload['ledger_path']} (written={payload['ledger_written']})",
            f"online: {payload['online']}",
            (
                "counts: "
                f"promoted={counts.get('promoted', 0)} rejected={counts.get('rejected', 0)} "
                f"verified={counts.get('verified', 0)} pending_online={counts.get('pending_online', 0)}"
            ),
            f"ok: {ok}",
        ]
        for rej in payload.get("rejected", []):
            lines.append(f"  rejected {rej['id']}: {rej['reason']} ({rej['detail']})")
        if payload.get("claim_audit_written"):
            lines.append(f"claim_audit_out: {payload['claim_audit_written']}")
        elif payload.get("promoted"):
            lines.append("")
            lines.append(str(payload.get("claim_audit_markdown", "")).rstrip())
        sys.stdout.write("\n".join(lines) + "\n")
    return 0 if ok else 1


def _cmd_record_run(args: argparse.Namespace) -> int:
    from .runs import record_run

    repo_root = Path(args.repo_root).resolve() if args.repo_root else detect_repo_root()
    seed_val: int | str | None = None
    if args.seed is not None:
        raw_seed = str(args.seed).strip()
        if raw_seed:
            try:
                seed_val = int(raw_seed)
            except ValueError:
                seed_val = raw_seed
    try:
        res = record_run(
            repo_root,
            run_id=args.id,
            result_path=args.path,
            command=args.command,
            seed=seed_val,
            split=args.split,
            corner=args.corner,
            runs_path=args.runs_ledger,
        )
    except (FileNotFoundError, OSError, UnicodeDecodeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.json:
        sys.stdout.write(json.dumps(res, indent=2, ensure_ascii=False) + "\n")
    else:
        rec = res["record"]
        lines = [
            f"ledger: {res['ledger_path']}",
            f"id: {rec['id']}",
            f"path: {rec['path']}",
            f"sha256: {rec['sha256']}",
            f"total_runs: {res['total_runs']}",
            f"ok: {res['ok']}",
        ]
        sys.stdout.write("\n".join(lines) + "\n")
    return 0


def _cmd_verify_citations(args: argparse.Namespace) -> int:
    from .verify_citations import verify_document_citations

    doc_path = Path(args.path)
    if not doc_path.exists():
        print(f"error: path does not exist: {args.path}", file=sys.stderr)
        return 2
    repo_root = Path(args.repo_root).resolve() if args.repo_root else detect_repo_root(doc_path)
    ledger_path = Path(args.ledger) if args.ledger else None
    try:
        res = verify_document_citations(
            doc_path,
            repo_root=repo_root,
            ledger_path=ledger_path,
            online=args.online,
            write_ledger=not args.no_write,
            timeout=args.timeout,
        )
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    counts = res.get("counts") if isinstance(res.get("counts"), dict) else {}
    unverified = int(counts.get("unverified", 0))
    ok = bool(res.get("ok")) and (not args.strict or unverified == 0)
    if args.json:
        payload = dict(res)
        payload["ok"] = ok
        sys.stdout.write(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    else:
        lines = [
            f"file: {res.get('file', doc_path.as_posix())}",
            f"online: {bool(res.get('online'))}",
            f"ledger: {res.get('ledger_path', '')}",
            (
                "counts: "
                f"total={counts.get('total', 0)} ok={counts.get('ok', 0)} "
                f"mismatch={counts.get('mismatch', 0)} unverified={unverified} "
                f"error={counts.get('error', 0)} retracted={counts.get('retracted', 0)}"
            ),
            f"ok: {ok}",
        ]
        sys.stdout.write("\n".join(lines) + "\n")
    return 0 if ok else 1


def _cmd_verify_derivation(args: argparse.Namespace) -> int:
    from .verify_derivation import verify_document_derivation

    doc_path = Path(args.path)
    if not doc_path.exists() or not doc_path.is_file():
        print(f"error: path does not exist: {args.path}", file=sys.stderr)
        return 2
    try:
        doc_path.read_bytes()
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    repo_root = Path(args.repo_root).resolve() if args.repo_root else detect_repo_root(doc_path)
    ledger_path = Path(args.ledger) if args.ledger else None
    sidecar_path = Path(args.sidecar) if args.sidecar else None
    try:
        res = verify_document_derivation(
            doc_path,
            repo_root=repo_root,
            ledger_path=ledger_path,
            python_exe=args.python,
            sidecar_path=sidecar_path,
            exec_sidecar=args.exec_sidecar,
            write_ledger=not args.no_write,
            seed=args.seed,
            samples=args.samples,
            h=args.h,
            tol=args.tol,
            timeout=args.timeout,
        )
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    ok = bool(res.get("ok")) and (
        not args.strict
        or (
            res.get("status") in {"falsify-pass", "kernel-pass", "struct-pass", "undeclared"}
            and not res.get("open_obligations")
        )
    )
    if args.json:
        payload = dict(res)
        payload["ok"] = ok
        sys.stdout.write(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    else:
        open_obs = res.get("open_obligations") or []
        lines = [
            f"file: {res.get('file', doc_path.as_posix())}",
            f"status: {res.get('status', '')}",
            (
                "seed/samples/h/tol: "
                f"{res.get('seed', args.seed)}/{res.get('samples', args.samples)}/"
                f"{res.get('h', args.h)}/{res.get('tol', args.tol)}"
            ),
            f"open_obligations: {open_obs}",
            f"ledger: {res.get('ledger_path', '')}",
            f"ok: {ok}",
        ]
        sys.stdout.write("\n".join(lines) + "\n")
    return 0 if ok else 1


def _lookup_citation_record(ledger: dict[str, Any], ident: str) -> dict[str, Any] | None:
    records = ledger.get("records")
    if isinstance(records, list):
        for record in records:
            if isinstance(record, dict) and str(record.get("id") or "") == ident:
                return record
    raw = ident.strip()
    doi: str | None = None
    arxiv: str | None = None
    url: str | None = None
    lowered = raw.lower()
    if lowered.startswith("doi:"):
        doi = normalize_doi(raw[4:])
    elif lowered.startswith("arxiv:"):
        arxiv = normalize_arxiv_id(raw[6:])
    elif lowered.startswith("http://") or lowered.startswith("https://"):
        url = raw
        if "doi.org/" in lowered:
            doi = normalize_doi(raw)
        if "arxiv.org/" in lowered:
            m_arxiv = re.search(r"arxiv\.org/(?:abs|pdf)/([^?#\s]+)", raw, re.IGNORECASE)
            if m_arxiv:
                arxiv = normalize_arxiv_id(m_arxiv.group(1))
            else:
                tail = raw.rstrip("/").rsplit("/", 1)[-1]
                arxiv = normalize_arxiv_id(tail)
    else:
        doi_candidate = normalize_doi(raw)
        arxiv_candidate = normalize_arxiv_id(raw)
        if _DOI_SHAPE_RE.match(doi_candidate):
            doi = doi_candidate
        elif _ARXIV_SHAPE_RE.match(arxiv_candidate):
            arxiv = arxiv_candidate
        else:
            url = raw
    return match_ledger_record(doi=doi, arxiv=arxiv, url=normalize_url(url) if url else None, ledger=ledger)


def _cmd_cite_format(args: argparse.Namespace) -> int:
    from .verify_citations import format_citation_from_record

    if getattr(args, "superscript", False):
        print(
            "error: superscript/subscript citations are forbidden by policy; omit --superscript",
            file=sys.stderr,
        )
        return 2
    repo_root = Path(args.repo_root).resolve() if args.repo_root else detect_repo_root()
    ledger, findings = load_citation_ledger(repo_root, args.ledger)
    if ledger is None or findings:
        print(
            "error: citation ledger is missing or invalid; run verify-citations --online first",
            file=sys.stderr,
        )
        return 2
    record = _lookup_citation_record(ledger, args.id)
    if record is None:
        print(
            f"error: no ledger record for `{args.id}`; run verify-citations --online first",
            file=sys.stderr,
        )
        return 2
    try:
        formatted = format_citation_from_record(
            record,
            ref_num=args.ref_num,
            lang=args.lang,
            output_format=args.format,
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.json:
        sys.stdout.write(json.dumps(formatted, indent=2, ensure_ascii=False) + "\n")
    else:
        sys.stdout.write(f"intext: {formatted.get('intext', '')}\nreference: {formatted.get('reference_line', '')}\n")
    return 0


def _cmd_fix(args: argparse.Namespace) -> int:
    from .fixer import fix_file

    missing = [raw for raw in args.paths if not Path(raw).exists()]
    if missing:
        for raw in missing:
            print(f"error: path does not exist: {raw}", file=sys.stderr)
        return 2
    try:
        files = discover_markdown_files(args.paths)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    results = [fix_file(md, write=bool(args.write), style_refs=args.style_refs) for md in files]
    mode = "wrote" if args.write else "dry-run"
    if args.json:
        payload = {"mode": mode, "files": results}
        sys.stdout.write(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    else:
        lines = [f"mode: {mode}"]
        for item in results:
            action = "wrote" if item.get("wrote") else ("dry-run" if item.get("changed") else "unchanged")
            lines.append(f"{item.get('path')}: {action} changed={item.get('changed')}")
        sys.stdout.write("\n".join(lines) + "\n")
    return 0


def _cmd_export_bib(args: argparse.Namespace) -> int:
    from .verify_citations import export_bibtex

    doc_path = Path(args.path)
    if not doc_path.exists():
        print(f"error: path does not exist: {args.path}", file=sys.stderr)
        return 2
    repo_root = Path(args.repo_root).resolve() if args.repo_root else detect_repo_root(doc_path)
    ledger, _findings = load_citation_ledger(repo_root, args.ledger)
    try:
        bib = export_bibtex(doc_path, ledger=ledger)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.output:
        try:
            write_lf(Path(args.output), bib, force=args.force)
        except FileExistsError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        except OSError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    else:
        sys.stdout.write(bib if bib.endswith("\n") else bib + "\n")
    return 0


def _repo_root_from_args(args: argparse.Namespace, start: Path | None = None) -> Path:
    raw = getattr(args, "repo_root", None)
    if raw:
        return Path(raw).resolve()
    return detect_repo_root(start)


def _emit_payload(payload: dict[str, Any], *, as_json: bool) -> None:
    if as_json:
        sys.stdout.write(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
        return
    lines = [f"ok: {payload.get('ok')}"]
    for key in (
        "adapter",
        "adapter_command",
        "mode",
        "run_mode",
        "decision",
        "path",
        "error",
    ):
        if payload.get(key) not in (None, ""):
            lines.append(f"{key}: {payload[key]}")
    if payload.get("security_warnings"):
        for warn in payload["security_warnings"]:
            lines.append(f"security_warning: {warn}")
    if payload.get("compliance_warnings"):
        for warn in payload["compliance_warnings"]:
            lines.append(f"compliance_warning: {warn}")
    sys.stdout.write("\n".join(lines) + "\n")


def _payload_exit(payload: dict[str, Any]) -> int:
    return 0 if payload.get("ok", False) else 1


def _cmd_adapter(args: argparse.Namespace) -> int:
    from .adapters import (
        build_scansci_queue,
        emit_safe_scansci_config,
        execute_scansci_queue,
        extract_candidate_claims,
        ingest_contracrow_results,
        ingest_mineru_content_list,
        ingest_note_graph_bridges,
        plan_or_run_code_graph,
        plan_or_run_contracrow,
        plan_or_run_note_graph,
        run_mineru_escalation,
    )
    from .research_profile import probe_research_environment

    command = getattr(args, "adapter_command", None)
    repo_root = _repo_root_from_args(args)
    as_json = bool(getattr(args, "json", False))

    try:
        if command == "status":
            probe = probe_research_environment(repo_root)
            payload = {
                "ok": not probe.get("security_warnings") and not probe.get("compliance_warnings"),
                "adapter_command": "status",
                "repo_root": repo_root.as_posix(),
                "optional_adapters": probe.get("optional_adapters"),
                "parse_ladder": probe.get("parse_ladder"),
                "download_policy": probe.get("download_policy"),
                "download_policy_default": probe.get("download_policy_default"),
                "research_artifacts": probe.get("research_artifacts"),
                "security_warnings": probe.get("security_warnings") or [],
                "compliance_warnings": probe.get("compliance_warnings") or [],
            }
            if as_json:
                sys.stdout.write(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
            else:
                adapters = payload.get("optional_adapters") or {}
                avail = [name for name, info in adapters.items() if isinstance(info, dict) and info.get("available")]
                missing = [name for name, info in adapters.items() if isinstance(info, dict) and not info.get("available")]
                lines = [
                    f"ok: {payload['ok']}",
                    f"repo_root: {payload['repo_root']}",
                    f"adapters_available: {', '.join(avail) if avail else 'none'}",
                    f"adapters_optional_absent: {', '.join(missing) if missing else 'none'}",
                    f"download_policy_default: {payload.get('download_policy_default')}",
                ]
                for warn in payload["security_warnings"]:
                    lines.append(f"security_warning: {warn}")
                for warn in payload["compliance_warnings"]:
                    lines.append(f"compliance_warning: {warn}")
                sys.stdout.write("\n".join(lines) + "\n")
            return 0 if (not getattr(args, "strict", False) or payload["ok"]) else 1

        if command == "parse-escalate":
            if args.ingest:
                if not args.doc_id:
                    print("error: --doc-id is required with --ingest", file=sys.stderr)
                    return 2
                payload = ingest_mineru_content_list(
                    Path(args.ingest),
                    repo_root=repo_root,
                    doc_id=args.doc_id,
                    tier=args.tier,
                )
            else:
                if not args.input_path:
                    print("error: input_path is required unless --ingest is set", file=sys.stderr)
                    return 2
                payload = run_mineru_escalation(
                    Path(args.input_path),
                    output_dir=Path(args.output_dir) if args.output_dir else None,
                    backend=args.backend,
                    remote=bool(args.remote),
                    allow_remote=bool(args.allow_remote),
                    reason=args.reason,
                    execute=bool(args.execute),
                )
            payload.setdefault("adapter_command", "parse-escalate")
            _emit_payload(payload, as_json=as_json)
            return _payload_exit(payload)

        if command == "scansci-queue":
            payload: dict[str, Any] = {"ok": True, "adapter_command": "scansci-queue", "steps": []}
            if args.emit_safe_config:
                written = emit_safe_scansci_config(Path(args.emit_safe_config), force=bool(args.force))
                payload["steps"].append({"action": "emit-safe-config", "path": written.as_posix()})
                payload["safe_config"] = written.as_posix()
            if args.add:
                queued = build_scansci_queue(
                    repo_root,
                    identifiers=list(args.add),
                    source_channel=args.channel,
                    queue_path=Path(args.queue_file) if args.queue_file else None,
                    force=bool(args.force),
                )
                payload["steps"].append({"action": "build-queue", "result": queued})
                payload["queue"] = queued
                if not queued.get("ok", False):
                    payload["ok"] = False
                    payload["error"] = queued.get("error")
            if args.execute or args.confirm or (args.queue_file and not args.add and not args.emit_safe_config):
                executed = execute_scansci_queue(
                    repo_root,
                    queue_path=Path(args.queue_file) if args.queue_file else None,
                    confirm=bool(args.confirm),
                    extra_args=list(args.extra_arg) if args.extra_arg else None,
                    output_dir=Path(args.output_dir) if args.output_dir else None,
                    execute=bool(args.execute),
                    cwd=Path.cwd(),
                )
                payload["steps"].append({"action": "execute-queue", "result": executed})
                payload["execution"] = executed
                if not executed.get("ok", False):
                    payload["ok"] = False
                    payload["error"] = executed.get("error")
            if not payload["steps"]:
                print(
                    "error: scansci-queue requires --emit-safe-config, --add, --queue-file, --confirm, and/or --execute",
                    file=sys.stderr,
                )
                return 2
            _emit_payload(payload, as_json=as_json)
            return _payload_exit(payload)

        if command == "contracrow":
            if args.ingest:
                payload = ingest_contracrow_results(Path(args.ingest), repo_root=repo_root)
            else:
                if not args.paper_dir:
                    print("error: --paper-dir is required unless --ingest is set", file=sys.stderr)
                    return 2
                claims = extract_candidate_claims(
                    repo_root,
                    explicit_claims=list(args.claim) if args.claim else None,
                    claims_file=Path(args.claims_file) if args.claims_file else None,
                )
                payload = plan_or_run_contracrow(
                    repo_root,
                    paper_dir=Path(args.paper_dir),
                    claims=claims,
                    execute=bool(args.execute),
                )
            payload.setdefault("adapter_command", "contracrow")
            _emit_payload(payload, as_json=as_json)
            return _payload_exit(payload)

        if command == "code-graph":
            payload = plan_or_run_code_graph(
                repo_root,
                target_dir=Path(args.target_dir) if args.target_dir else None,
                spec_paths=[Path(item) for item in args.spec] if args.spec else None,
                graph_json=Path(args.graph_json) if args.graph_json else None,
                execute=bool(args.execute),
            )
            payload.setdefault("adapter_command", "code-graph")
            _emit_payload(payload, as_json=as_json)
            return _payload_exit(payload)

        if command == "note-graph":
            if args.ingest_graph:
                payload = ingest_note_graph_bridges(
                    Path(args.ingest_graph),
                    repo_root=repo_root,
                    min_confidence=float(args.min_confidence),
                )
            else:
                if not args.notes_dir:
                    print("error: notes_dir is required unless --ingest-graph is set", file=sys.stderr)
                    return 2
                payload = plan_or_run_note_graph(
                    repo_root,
                    notes_dir=Path(args.notes_dir),
                    mode=args.mode,
                    opt_in=bool(args.opt_in),
                    execute=bool(args.execute),
                    min_confidence=float(args.min_confidence),
                    ingest_to_evidence=bool(args.ingest_to_evidence),
                )
            payload.setdefault("adapter_command", "note-graph")
            _emit_payload(payload, as_json=as_json)
            return _payload_exit(payload)
    except FileExistsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(f"error: unknown adapter command: {command}", file=sys.stderr)
    return 2


def _cmd_eval_rag(args: argparse.Namespace) -> int:
    import shutil

    from .benchmark_v32 import (
        evaluate_lightrag_falsifier,
        render_eval_markdown,
        scaffold_benchmark_template,
    )

    out_format = "json" if getattr(args, "json", False) else args.format
    if args.scaffold_dir:
        try:
            written = scaffold_benchmark_template(Path(args.scaffold_dir), force=bool(args.force))
        except FileExistsError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        except OSError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        payload = {
            "ok": True,
            "scaffold_dir": Path(args.scaffold_dir).as_posix(),
            "written": [path.as_posix() for path in written],
        }
        rendered = (
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
            if out_format == "json"
            else "".join(f"wrote {path.as_posix()}\n" for path in written)
        )
        if args.output:
            try:
                write_lf(Path(args.output), rendered, force=bool(args.force))
            except (FileExistsError, OSError) as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 2
        else:
            sys.stdout.write(rendered)
        return 0

    missing = [name for name in ("manifest", "baseline", "candidate") if not getattr(args, name)]
    if missing:
        print(
            "error: eval-rag requires --scaffold-dir or --manifest, --baseline, and --candidate",
            file=sys.stderr,
        )
        return 2

    repo_root = Path(args.repo_root).resolve() if args.repo_root else detect_repo_root()
    report = evaluate_lightrag_falsifier(
        Path(args.manifest),
        Path(args.baseline),
        Path(args.candidate),
        repo_root=repo_root,
        cwd=Path.cwd(),
        lightrag_binary_available=shutil.which("lightrag-server") is not None,
        min_papers=int(args.min_papers),
        allow_smoke_test=bool(args.smoke_test),
    )
    if out_format == "json":
        rendered = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    elif out_format == "md":
        rendered = render_eval_markdown(report)
    else:
        lines = [
            f"decision: {report.get('decision')}",
            f"ok: {report.get('ok')}",
            f"eligible_for_gate: {report.get('eligible_for_gate')}",
            f"smoke_test: {report.get('smoke_test')}",
            f"would_pass_thresholds: {report.get('would_pass_thresholds')}",
            f"failed_gates: {', '.join(report.get('failed_gates') or []) or 'none'}",
        ]
        for err in report.get("errors") or []:
            lines.append(f"error: {err}")
        rendered = "\n".join(lines) + "\n"

    if args.output:
        try:
            write_lf(Path(args.output), rendered, force=bool(args.force))
        except (FileExistsError, OSError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    else:
        sys.stdout.write(rendered)

    if args.strict and report.get("decision") != "APPROVE_LIGHTRAG_ADAPTER":
        return 1
    if not report.get("ok") and report.get("decision") not in {
        "REJECT_KEEP_SIMPLE_STACK",
        "SMOKE_TEST_ONLY_NOT_ELIGIBLE_FOR_GATE",
        "APPROVE_LIGHTRAG_ADAPTER",
    }:
        return 1
    return 0


def _cmd_graph(args: argparse.Namespace) -> int:
    import webbrowser
    from .graph import build_graph_ir, create_live_server, validate_graph_ir
    from .graph_ui import render_graph_html

    target = getattr(args, "workspace", None)
    if args.repo_root:
        repo_root = Path(args.repo_root).resolve()
    elif target:
        repo_root = Path(target).resolve()
    else:
        repo_root = detect_repo_root()

    if not repo_root.is_dir():
        print(f"error: workspace directory not found: {repo_root}", file=sys.stderr)
        return 2

    ir = build_graph_ir(repo_root, title=args.title)
    ok, violations = validate_graph_ir(ir)
    has_inputs = bool((ir.get("meta") or {}).get("input_hashes"))

    if args.check:
        if not has_inputs:
            violations = [*violations, "EMPTY_WORKSPACE:no .amc/ or docs/*.md inputs found"]
            ok = False
        if not ok:
            if args.json:
                sys.stdout.write(json.dumps({"ok": False, "violations": violations, "meta": ir["meta"]}, indent=2, ensure_ascii=False) + "\n")
            else:
                print(f"FAIL: polaris graph --check ({len(violations)} violation(s))", file=sys.stderr)
                for v in violations:
                    print(f"  violation: {v}", file=sys.stderr)
            return 1

    if args.json_out:
        out_json = Path(args.json_out)
        write_lf(out_json, json.dumps(ir, indent=2, ensure_ascii=False) + "\n", force=True)

    out_html_path = args.out or args.output
    if out_html_path:
        rendered = render_graph_html(ir, live_mode=False, poll_ms=int(args.poll_ms))
        write_lf(Path(out_html_path), rendered, force=True)

    if args.serve:
        try:
            server = create_live_server(
                repo_root,
                host=str(args.host),
                port=int(args.port),
                title=args.title,
                poll_ms=int(args.poll_ms),
                debounce_ms=int(args.debounce_ms),
            )
        except (ValueError, OSError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2

        host_display, actual_port = server.server_address[:2]
        url = f"http://{host_display}:{actual_port}/"
        print(f"POLARIS live provenance explorer serving {repo_root}")
        print(f"  URL:  {url}  (loopback-only; polls every {int(args.poll_ms)} ms; Ctrl+C to stop)")
        if args.open:
            try:
                webbrowser.open(url)
            except Exception:
                pass
        try:
            server.serve_forever(poll_interval=0.25)
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
        return 0

    if args.json:
        sys.stdout.write(json.dumps(ir, indent=2, ensure_ascii=False) + "\n")
    else:
        counts = ir["meta"]["counts"]
        print(f"workspace: {repo_root}")
        print(f"hash: {ir['meta']['workspace_hash'][:16]}")
        print(
            f"graph: {counts['nodes']} nodes, {counts['edges']} edges "
            f"({counts['blocked_edges']} firewall-blocked)"
        )
        print(f"invariants_ok: {ok}")
        if out_html_path:
            print(f"html: {Path(out_html_path)}")
        if args.json_out:
            print(f"json: {Path(args.json_out)}")
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="polaris",
        description="POLARIS (Provenance-Oriented Literature, Argument, Research, Ideation & Synthesis): lint, scaffold, citation, derivation, and research-profile CLI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    lint = sub.add_parser("lint", help="Audit Markdown files against the AMC specification.")
    lint.add_argument("paths", nargs="+", help="Markdown files or directories to audit.")
    lint.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")
    lint.add_argument("--strict", action="store_true", help="Treat warnings as failures.")
    lint.add_argument("--tier", choices=_TIER_CHOICES, default="auto", help="Override document tier.")
    lint.add_argument("--repo-root", default=None, help="Repository root for contract and config resolution.")
    lint.add_argument("--config", default=None, help="Path to .amc/config.json.")
    lint.add_argument("--citations", default=None, help="Override path to .amc/citations.json.")
    lint.add_argument("--exclude", action="append", default=[], help="Exclude a path fragment (repeatable).")
    lint.add_argument("--no-default-excludes", action="store_true", help="Do not apply built-in exclude defaults.")
    lint.add_argument("--skip-invariants", action="store_true", help="Skip pluggable project invariants.")
    lint.add_argument("--advisory", action="store_true", help="Enable advisory writing diagnostics.")
    lint.add_argument("--require-docs-tier", action="store_true", help="Error when docs/ files omit a tier fence.")
    lint.add_argument(
        "--require-verified-citations",
        action="store_true",
        help="Error when governed citations lack a verified ledger record.",
    )
    lint.add_argument(
        "--require-claim-audit",
        action="store_true",
        help="Require a claim-audit table on manuscript/theory docs with references.",
    )
    lint.add_argument("--derivations", default=None, help="Override path to .amc/derivations.json.")
    lint.add_argument(
        "--require-derivation-chain",
        action="store_true",
        help="Error when theory docs omit derivation.",
    )
    lint.add_argument(
        "--require-verified-derivations",
        action="store_true",
        help="Error when a declared derivation lacks a verified fresh ledger pass.",
    )
    lint.set_defaults(func=_cmd_lint)

    init = sub.add_parser("init", help="Write a tier template or project config.")
    mode = init.add_mutually_exclusive_group(required=True)
    mode.add_argument("--tier", choices=VALID_TIERS, help="Scaffold a Markdown document for this tier.")
    mode.add_argument("--config", dest="config_mode", action="store_true", help="Write .amc/config.json.")
    init.add_argument("--output", default=None, help="Destination path. Tier templates print to stdout if omitted.")
    init.add_argument("--title", default=None, help="Document title.")
    init.add_argument("--module", default="src/module.py", help="Spec module path.")
    init.add_argument("--callable", dest="callable_name", default="step_update", help="Spec callable name.")
    init.add_argument("--require-docs-tier", action="store_true", help="Set require_docs_tier in generated config.")
    init.add_argument(
        "--require-verified-citations",
        action="store_true",
        help="Set require_verified_citations in generated config.",
    )
    init.add_argument(
        "--require-claim-audit",
        action="store_true",
        help="Set require_claim_audit in generated config.",
    )
    init.add_argument(
        "--with-derivation",
        action="store_true",
        help="Include a starter 2-step derivation DAG in a theory template.",
    )
    init.add_argument(
        "--require-derivation-chain",
        action="store_true",
        help="Set require_derivation_chain in generated config.",
    )
    init.add_argument(
        "--require-verified-derivations",
        action="store_true",
        help="Set require_verified_derivations in generated config.",
    )
    init.add_argument("--force", action="store_true", help="Overwrite an existing output file.")
    init.set_defaults(func=_cmd_init)

    doctor = sub.add_parser("doctor", help="Report interpreter, encoding, skill, config, ledger, and optional research adapter readiness.")
    doctor.add_argument("--repo-root", default=None, help="Repository root used to locate .amc/config.json.")
    doctor.add_argument(
        "--profile",
        choices=("core", "research"),
        default="core",
        help="Readiness profile: `core` (default offline kernel) or `research` (probe optional literature/parse/QA/KG adapters).",
    )
    doctor.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")
    doctor.add_argument("--strict", action="store_true", help="Require skill, config, and present ledger readiness.")
    doctor.set_defaults(func=_cmd_doctor)

    rinit = sub.add_parser("research-init", help="Scaffold starter .amc/research/ workspace artifacts.")
    rinit.add_argument("--repo-root", default=None, help="Repository root where .amc/research/ will be created.")
    rinit.add_argument("--topic", default=None, help="Working research topic title.")
    rinit.add_argument("--force", action="store_true", help="Overwrite existing .amc/research/ starter files.")
    rinit.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")
    rinit.set_defaults(func=_cmd_research_init)

    promote = sub.add_parser(
        "promote",
        help="Promote eligible EXTRACTED full-text evidence entries into .amc/citations.json and scaffold Claim Audit rows.",
    )
    promote.add_argument("--repo-root", default=None, help="Repository root containing .amc/research/evidence.json.")
    promote.add_argument("--evidence", default=None, help="Override path to evidence.json.")
    promote.add_argument("--ledger", default=None, help="Override path to .amc/citations.json.")
    promote.add_argument(
        "--id",
        dest="ids",
        action="append",
        default=[],
        help="Specific evidence entry id(s) to promote (repeatable).",
    )
    promote.add_argument(
        "--online",
        action="store_true",
        help="Allow online Crossref/OpenAlex/arXiv lookup and write verified entries to .amc/citations.json.",
    )
    promote.add_argument("--no-write", action="store_true", help="Do not write ledger updates even with --online.")
    promote.add_argument(
        "--claim-audit-out",
        default=None,
        help="Write scaffolded Layer-4 Claim Audit Markdown table to this path.",
    )
    promote.add_argument("--lang", choices=("en", "zh"), default="en", help="Language for formatted citation previews.")
    promote.add_argument("--force", action="store_true", help="Overwrite an existing --claim-audit-out file.")
    promote.add_argument("--timeout", type=float, default=15.0, help="Network timeout in seconds.")
    promote.add_argument(
        "--strict",
        action="store_true",
        help="Exit 1 if any evidence entry is rejected or remains pending online verification.",
    )
    promote.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")
    promote.set_defaults(func=_cmd_promote)

    rec_run = sub.add_parser(
        "record-run",
        help="Record an experiment output artifact SHA-256 and command provenance into .amc/runs.json.",
    )
    rec_run.add_argument("--id", required=True, help="Unique run identifier referenced by results[].run_id.")
    rec_run.add_argument("--path", required=True, help="Result artifact file inside repository root (JSON/CSV/etc.).")
    rec_run.add_argument("--command", required=True, help="Reproducible command string that generated the result.")
    rec_run.add_argument("--seed", default=None, help="Optional RNG seed (integer or string).")
    rec_run.add_argument("--split", default=None, help="Optional dataset split (e.g. test, val).")
    rec_run.add_argument("--corner", default=None, help="Optional PVT/operating corner (e.g. TT_25C_0p8V).")
    rec_run.add_argument("--repo-root", default=None, help="Repository root containing the result file.")
    rec_run.add_argument("--runs-ledger", default=None, help="Override path to .amc/runs.json.")
    rec_run.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")
    rec_run.set_defaults(func=_cmd_record_run)

    verify = sub.add_parser("verify-citations", help="Verify document references against the citation ledger.")
    verify.add_argument("path", help="Markdown file whose references should be verified.")
    verify.add_argument("--online", action="store_true", help="Allow network lookups.")
    verify.add_argument("--ledger", default=None, help="Override path to the citation ledger.")
    verify.add_argument("--repo-root", default=None, help="Repository root for ledger resolution.")
    verify.add_argument("--no-write", action="store_true", help="Do not write ledger updates.")
    verify.add_argument("--timeout", type=float, default=15.0, help="Network timeout in seconds.")
    verify.add_argument("--strict", action="store_true", help="Fail if any reference remains unverified.")
    verify.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")
    verify.set_defaults(func=_cmd_verify_citations)

    verify_deriv = sub.add_parser(
        "verify-derivation",
        help="Numerically falsify a declared derivation and optionally run a sidecar.",
    )
    verify_deriv.add_argument("path", help="Markdown file whose derivation should be verified.")
    verify_deriv.add_argument("--python", default=None, help="Project interpreter used for sidecar execution.")
    verify_deriv.add_argument("--sidecar", default=None, help="Override path to a project sidecar script.")
    verify_deriv.add_argument(
        "--exec-sidecar",
        action="store_true",
        default=False,
        help="Execute the declared sidecar in an isolated subprocess.",
    )
    verify_deriv.add_argument("--ledger", default=None, help="Override path to the derivation ledger.")
    verify_deriv.add_argument("--repo-root", default=None, help="Repository root for ledger resolution.")
    verify_deriv.add_argument("--no-write", action="store_true", default=False, help="Do not write ledger updates.")
    verify_deriv.add_argument("--seed", type=int, default=42, help="Numeric falsifier RNG seed.")
    verify_deriv.add_argument("--samples", type=int, default=64, help="Target finite evaluation samples.")
    verify_deriv.add_argument("--h", type=float, default=1e-6, help="Finite-difference step.")
    verify_deriv.add_argument("--tol", type=float, default=1e-5, help="Relative residual tolerance.")
    verify_deriv.add_argument("--timeout", type=float, default=15.0, help="Worker and sidecar timeout in seconds.")
    verify_deriv.add_argument(
        "--strict",
        action="store_true",
        help="Fail if any obligation remains open or skipped.",
    )
    verify_deriv.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")
    verify_deriv.set_defaults(func=_cmd_verify_derivation)

    cite = sub.add_parser("cite-format", help="Format a verified ledger record as a Markdown or plain-text citation.")
    cite.add_argument("--id", required=True, help="DOI, arXiv ID, URL, or ledger record id.")
    cite.add_argument("--ledger", default=None, help="Override path to the citation ledger.")
    cite.add_argument("--repo-root", default=None, help="Repository root for ledger resolution.")
    cite.add_argument("--lang", choices=("zh", "en"), default="zh", help="In-text parenthesis language.")
    cite.add_argument(
        "--format",
        choices=("md", "text"),
        default="md",
        help="Output format: clickable Markdown (`md`) or plain-text Springer Nature (`text`).",
    )
    cite.add_argument(
        "--superscript",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    cite.add_argument("--ref-num", type=int, default=1, help="Reference number used in the jump target.")
    cite.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")
    cite.set_defaults(func=_cmd_cite_format)

    fix = sub.add_parser("fix", help="Apply mechanical Markdown repairs.")
    fix.add_argument("paths", nargs="+", help="Markdown files or directories to repair.")
    fix_mode = fix.add_mutually_exclusive_group()
    fix_mode.add_argument("--dry-run", action="store_true", help="Report repairs without writing (default).")
    fix_mode.add_argument("--write", action="store_true", help="Write repaired files.")
    fix.add_argument(
        "--style-refs",
        action="store_true",
        help="Opt-in en-dash normalization for page ranges in ## References.",
    )
    fix.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")
    fix.set_defaults(func=_cmd_fix)

    export_bib = sub.add_parser("export-bib", help="Export document references as BibTeX.")
    export_bib.add_argument("path", help="Markdown file whose references should be exported.")
    export_bib.add_argument("--output", default=None, help="Write BibTeX to this path; stdout if omitted.")
    export_bib.add_argument("--ledger", default=None, help="Override path to the citation ledger.")
    export_bib.add_argument("--repo-root", default=None, help="Repository root for ledger resolution.")
    export_bib.add_argument("--force", action="store_true", help="Overwrite an existing output file.")
    export_bib.set_defaults(func=_cmd_export_bib)

    adapter = sub.add_parser(
        "adapter",
        help="Plan, inspect, or ingest optional research adapters (MinerU, ScanSci, PaperQA, Graphify).",
    )
    adapter_sub = adapter.add_subparsers(dest="adapter_command", required=True)

    adapter_status = adapter_sub.add_parser(
        "status",
        help="Report optional adapter availability and compliance posture.",
    )
    adapter_status.add_argument("--repo-root", default=None, help="Repository root for research-profile probing.")
    adapter_status.add_argument("--strict", action="store_true", help="Exit 1 when security or compliance warnings exist.")
    adapter_status.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")
    adapter_status.set_defaults(func=_cmd_adapter)

    parse_escalate = adapter_sub.add_parser(
        "parse-escalate",
        help="Plan MinerU parse escalation or ingest a MinerU content list.",
    )
    parse_escalate.add_argument("input_path", nargs="?", default=None, help="PDF or source path to escalate.")
    parse_escalate.add_argument("--output-dir", default=None, help="MinerU output directory.")
    parse_escalate.add_argument("--backend", default="pipeline", help="MinerU backend (default: pipeline).")
    parse_escalate.add_argument("--remote", action="store_true", help="Request MinerU remote mode.")
    parse_escalate.add_argument(
        "--allow-remote",
        action="store_true",
        help="Explicit consent for MinerU remote/network mode.",
    )
    parse_escalate.add_argument(
        "--reason",
        choices=("dense-math", "scanned", "chinese", "complex-table"),
        default=None,
        help="Escalation reason used by the parse-ladder assessment.",
    )
    parse_escalate.add_argument("--ingest", default=None, help="Path to MinerU content_list.json to ingest.")
    parse_escalate.add_argument("--doc-id", default=None, help="Document id used when ingesting MinerU output.")
    parse_escalate.add_argument("--tier", default="mineru", help="Evidence tier label for ingested MinerU locators.")
    parse_escalate.add_argument("--repo-root", default=None, help="Repository root for evidence ingest.")
    parse_escalate.add_argument("--execute", action="store_true", help="Run MinerU instead of dry-run planning.")
    parse_escalate.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")
    parse_escalate.set_defaults(func=_cmd_adapter)

    scansci = adapter_sub.add_parser(
        "scansci-queue",
        help="Emit a fail-closed ScanSci config and/or manage a legal-only download queue.",
    )
    scansci.add_argument("--repo-root", default=None, help="Repository root for the download queue.")
    scansci.add_argument("--queue-file", default=None, help="Override path to the ScanSci download queue.")
    scansci.add_argument("--add", action="append", default=[], help="DOI, arXiv id, or other identifier (repeatable).")
    scansci.add_argument("--channel", default="oa_or_institutional", help="Source channel recorded on queued items.")
    scansci.add_argument("--emit-safe-config", default=None, help="Write a legal_only ScanSci config to this path.")
    scansci.add_argument("--output-dir", default=None, help="Download output directory for queue execution.")
    scansci.add_argument("--confirm", action="store_true", help="Human confirmation required before queue execution.")
    scansci.add_argument("--execute", action="store_true", help="Execute the confirmed download queue.")
    scansci.add_argument("--extra-arg", action="append", default=[], help="Extra ScanSci CLI argument (repeatable).")
    scansci.add_argument("--force", action="store_true", help="Overwrite an existing queue or safe config.")
    scansci.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")
    scansci.set_defaults(func=_cmd_adapter)

    contracrow = adapter_sub.add_parser(
        "contracrow",
        help="Plan PaperQA contracrow queries or ingest contradiction results.",
    )
    contracrow.add_argument("--repo-root", default=None, help="Repository root for claims and evidence ingest.")
    contracrow.add_argument("--paper-dir", default=None, help="Directory of papers queried by contracrow.")
    contracrow.add_argument("--claim", action="append", default=[], help="Candidate claim to test (repeatable).")
    contracrow.add_argument("--claims-file", default=None, help="File of candidate claims, one per line.")
    contracrow.add_argument("--ingest", default=None, help="Path to PaperQA/contracrow result JSON.")
    contracrow.add_argument("--execute", action="store_true", help="Run contracrow instead of dry-run planning.")
    contracrow.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")
    contracrow.set_defaults(func=_cmd_adapter)

    code_graph = adapter_sub.add_parser(
        "code-graph",
        help="Plan Graphify --code-only analysis or audit a graph against spec callables.",
    )
    code_graph.add_argument("--repo-root", default=None, help="Repository root scanned when --target-dir is omitted.")
    code_graph.add_argument("--target-dir", default=None, help="Directory to scan for the code graph.")
    code_graph.add_argument("--spec", action="append", default=[], help="Spec Markdown path to audit (repeatable).")
    code_graph.add_argument("--graph-json", default=None, help="Existing Graphify JSON to audit against specs.")
    code_graph.add_argument("--execute", action="store_true", help="Run Graphify instead of dry-run planning.")
    code_graph.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")
    code_graph.set_defaults(func=_cmd_adapter)

    note_graph = adapter_sub.add_parser(
        "note-graph",
        help="Plan an opt-in curated note graph or ingest advisory note-graph bridges.",
    )
    note_graph.add_argument("notes_dir", nargs="?", default=None, help="Directory of curated Markdown notes.")
    note_graph.add_argument("--repo-root", default=None, help="Repository root for evidence ingest.")
    note_graph.add_argument(
        "--mode",
        choices=("graphify", "local-links"),
        default="graphify",
        help="Note-graph backend (default: graphify).",
    )
    note_graph.add_argument("--opt-in", action="store_true", help="Confirm Graphify note-graph token-cost opt-in.")
    note_graph.add_argument("--execute", action="store_true", help="Run Graphify instead of dry-run planning.")
    note_graph.add_argument("--ingest-graph", default=None, help="Path to note-graph JSON to ingest as advisory evidence.")
    note_graph.add_argument(
        "--ingest-to-evidence",
        action="store_true",
        help="Write local-links bridges into .amc/research/evidence.json.",
    )
    note_graph.add_argument(
        "--min-confidence",
        type=float,
        default=0.65,
        help="Minimum bridge confidence for local-links or ingest (default: 0.65).",
    )
    note_graph.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")
    note_graph.set_defaults(func=_cmd_adapter)

    eval_rag = sub.add_parser(
        "eval-rag",
        help="Scaffold or run the pre-registered LightRAG falsifier harness.",
    )
    eval_rag.add_argument("--scaffold-dir", default=None, help="Write starter benchmark JSON templates to this directory.")
    eval_rag.add_argument("--force", action="store_true", help="Overwrite existing scaffold templates.")
    eval_rag.add_argument("--manifest", default=None, help="Path to polaris.rag_corpus/v1 manifest JSON.")
    eval_rag.add_argument("--baseline", default=None, help="Path to baseline polaris.rag_run/v1 JSON.")
    eval_rag.add_argument("--candidate", default=None, help="Path to candidate polaris.rag_run/v1 JSON.")
    eval_rag.add_argument("--repo-root", default=None, help="Repository root for LightRAG security checks.")
    eval_rag.add_argument(
        "--min-papers",
        type=int,
        default=200,
        help="Minimum corpus size (clamped to >=200 for gate approval).",
    )
    eval_rag.add_argument(
        "--smoke-test",
        action="store_true",
        help="Allow a <200-paper corpus; decision is stamped SMOKE_TEST_ONLY_NOT_ELIGIBLE_FOR_GATE.",
    )
    eval_rag.add_argument(
        "--format",
        choices=("text", "json", "md"),
        default="text",
        help="Report format (default: text).",
    )
    eval_rag.add_argument("--json", action="store_true", help="Alias for --format json.")
    eval_rag.add_argument("--output", default=None, help="Write the report to this path instead of stdout (pass --force to overwrite).")
    eval_rag.add_argument(
        "--strict",
        action="store_true",
        help="Exit 1 unless decision is APPROVE_LIGHTRAG_ADAPTER.",
    )
    eval_rag.set_defaults(func=_cmd_eval_rag)

    graph_p = sub.add_parser(
        "graph",
        help="Build, validate, export, or live-serve an interactive epistemic provenance constellation.",
    )
    graph_p.add_argument("workspace", nargs="?", default=None, help="Target POLARIS workspace directory (default: auto-detected repo root).")
    graph_p.add_argument("--repo-root", default=None, help="Explicit repository root override.")
    graph_p.add_argument("--out", default=None, help="Write self-contained offline interactive HTML to this path.")
    graph_p.add_argument("--output", default=None, help="Alias for --out.")
    graph_p.add_argument("--json-out", default=None, help="Write canonical polaris.graph/v1 IR JSON to this path.")
    graph_p.add_argument("--title", default=None, help="Custom title displayed in the interactive viewer.")
    graph_p.add_argument("--check", action="store_true", help="Fail closed (exit 1) on Epistemic Firewall or schema violations.")
    graph_p.add_argument("--serve", action="store_true", help="Start a loopback-only live-reloading local web server (127.0.0.1).")
    graph_p.add_argument("--host", default="127.0.0.1", help="Loopback bind address for --serve (127.0.0.1 or localhost only).")
    graph_p.add_argument("--port", type=int, default=8765, help="Port for --serve (default: 8765; 0 picks an ephemeral port).")
    graph_p.add_argument("--poll-ms", type=int, default=500, help="Client poll interval in ms for --serve (default: 500).")
    graph_p.add_argument("--debounce-ms", type=int, default=150, help="Server write-stability debounce in ms (default: 150).")
    graph_p.add_argument("--open", action="store_true", help="Open the local browser automatically when --serve starts.")
    graph_p.add_argument("--json", action="store_true", help="Emit canonical polaris.graph/v1 IR JSON to stdout.")
    graph_p.set_defaults(func=_cmd_graph)

    return parser


def main(argv: list[str] | None = None) -> int:
    _ensure_utf8_stdio()
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        code = exc.code
        if code is None:
            return 0
        return int(code) if isinstance(code, int) else 2
    return int(args.func(args))


def run_lint_argv(argv: list[str] | None = None) -> int:
    forwarded = [] if argv is None else list(argv)
    return main(["lint", *forwarded])


if __name__ == "__main__":
    raise SystemExit(main())
