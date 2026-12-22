"""Pluggable project-config loader and clause-local invariant checker for `amc_mdspec`."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from . import Finding
from .lex import LexedDoc

EXPECTED_CONFIG_SCHEMA = "amc.config/v1"
DEFAULT_CONFIG: dict[str, Any] = {
    "schema": EXPECTED_CONFIG_SCHEMA,
    "require_docs_tier": False,
    "require_verified_citations": False,
    "require_claim_audit": False,
    "require_derivation_chain": False,
    "require_verified_derivations": False,
    "citation_cache_ttl_days": 180,
    "excludes": [],
    "invariants": [],
}

_PROTECT_DOT_RE = re.compile(
    r"(?:(?<=\d)\.(?=\d)|"
    r"\b(?:e\.g|i\.e|et\s+al|vs|Fig|Eq|Sec|Ref|Nat|Mater|Phys|Rev|Lett|Chem|Comput|Adv|Dr|"
    r"Trans|Appl|Electron|Nanotechnol|IEEE|IEDM|ISSCC)\.|"
    r"\.(?:py|md|json|toml|txt|yml|yaml|csv|tsv|pdf|svg|png|jpg|jpeg|gif|html|css|js|ts|rs|jl|"
    r"cpp|hpp|cu|h|sv|vhdl|vhd|scs|tcl|cir|spice|sp|v)\b)",
    re.IGNORECASE,
)
_CLAUSE_SPLIT_RE = re.compile(r"[。；;]|(?:\.\s+)|<br\s*/?>", re.IGNORECASE)


def _default_config() -> dict[str, Any]:
    return {
        "schema": EXPECTED_CONFIG_SCHEMA,
        "require_docs_tier": False,
        "require_verified_citations": False,
        "require_claim_audit": False,
        "require_derivation_chain": False,
        "require_verified_derivations": False,
        "citation_cache_ttl_days": 180,
        "excludes": [],
        "invariants": [],
    }


def _invalid_config_finding(file_label: str, message: str) -> Finding:
    return Finding(
        file=file_label,
        line=1,
        severity="error",
        rule_id="INVALID_CONFIG",
        message=message,
    )


def load_project_config(
    repo_root: Path,
    config_path: str | Path | None = None,
) -> tuple[dict[str, Any], list[Finding]]:
    """Load `.amc/config.json` or an explicit config path.

    Missing default config is silent. An explicit path that is missing or invalid
    yields the default config plus an `INVALID_CONFIG` error finding.
    """
    findings: list[Finding] = []
    explicit = config_path is not None
    resolved_root = repo_root.resolve()
    if explicit:
        target = Path(config_path)
        if not target.is_absolute():
            target = (resolved_root / target).resolve()
        else:
            target = target.resolve()
        try:
            file_label = target.relative_to(resolved_root).as_posix()
        except ValueError:
            file_label = target.name
        if not target.is_file():
            findings.append(
                _invalid_config_finding(file_label, f"Config path `{file_label}` does not exist.")
            )
            return _default_config(), findings
    else:
        target = (resolved_root / ".amc" / "config.json")
        file_label = ".amc/config.json"
        if not target.is_file():
            return _default_config(), []

    try:
        raw = target.read_text(encoding="utf-8")
        data = json.loads(raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        findings.append(
            _invalid_config_finding(file_label, f"Could not parse project config `{file_label}`: {exc}.")
        )
        return _default_config(), findings

    if not isinstance(data, dict):
        findings.append(
            _invalid_config_finding(file_label, f"Project config `{file_label}` must decode to a JSON object.")
        )
        return _default_config(), findings

    if data.get("schema") != EXPECTED_CONFIG_SCHEMA:
        findings.append(
            _invalid_config_finding(
                file_label,
                f"Project config requires `\"schema\": \"{EXPECTED_CONFIG_SCHEMA}\"`; got {data.get('schema')!r}.",
            )
        )
        return _default_config(), findings

    cfg = _default_config()
    cfg["require_docs_tier"] = bool(data.get("require_docs_tier", False))
    excludes = data.get("excludes", [])
    cfg["excludes"] = list(excludes) if isinstance(excludes, list) else []
    invariants = data.get("invariants", [])
    cfg["invariants"] = list(invariants) if isinstance(invariants, list) else []
    if "excludes" in data and not isinstance(excludes, list):
        findings.append(
            _invalid_config_finding(file_label, "Project config `excludes` must be a list of strings.")
        )
    if "invariants" in data and not isinstance(invariants, list):
        findings.append(
            _invalid_config_finding(file_label, "Project config `invariants` must be a list of rule objects.")
        )
    if "require_verified_citations" in data:
        val = data.get("require_verified_citations")
        if not isinstance(val, bool):
            findings.append(
                _invalid_config_finding(
                    file_label,
                    "Project config `require_verified_citations` must be a boolean.",
                )
            )
        else:
            cfg["require_verified_citations"] = val
    if "require_claim_audit" in data:
        val = data.get("require_claim_audit")
        if not isinstance(val, bool):
            findings.append(
                _invalid_config_finding(
                    file_label,
                    "Project config `require_claim_audit` must be a boolean.",
                )
            )
        else:
            cfg["require_claim_audit"] = val
    if "require_derivation_chain" in data:
        val = data.get("require_derivation_chain")
        if not isinstance(val, bool):
            findings.append(
                _invalid_config_finding(
                    file_label,
                    "Project config `require_derivation_chain` must be a boolean.",
                )
            )
        else:
            cfg["require_derivation_chain"] = val
    if "require_verified_derivations" in data:
        val = data.get("require_verified_derivations")
        if not isinstance(val, bool):
            findings.append(
                _invalid_config_finding(
                    file_label,
                    "Project config `require_verified_derivations` must be a boolean.",
                )
            )
        else:
            cfg["require_verified_derivations"] = val
    if "citation_cache_ttl_days" in data:
        val = data.get("citation_cache_ttl_days")
        if isinstance(val, bool) or not isinstance(val, int) or val < 1:
            findings.append(
                _invalid_config_finding(
                    file_label,
                    "Project config `citation_cache_ttl_days` must be an integer >= 1.",
                )
            )
        else:
            cfg["citation_cache_ttl_days"] = val
    return cfg, findings


def split_clauses(text: str) -> list[str]:
    """Split a Markdown prose line into clause-local units protecting decimals and abbreviations."""
    segments = [seg.strip() for seg in text.split("|") if seg.strip()] if text.lstrip().startswith("|") else [text]
    placeholder = "\u0001"
    clauses: list[str] = []
    for seg in segments:
        protected = _PROTECT_DOT_RE.sub(lambda m: m.group(0).replace(".", placeholder), seg)
        for raw_clause in _CLAUSE_SPLIT_RE.split(protected):
            cleaned = raw_clause.replace(placeholder, ".").strip()
            if cleaned:
                clauses.append(cleaned)
    return clauses


def _compile_rule_regex(pattern: str, *, case_sensitive: bool) -> re.Pattern[str]:
    flags = 0 if case_sensitive else re.IGNORECASE
    return re.compile(pattern, flags)


def _has_negation_guard(guard_text: str, guards: list[str]) -> bool:
    low = guard_text.lower()
    return any(str(g).lower() in low for g in guards if str(g))


def _check_clause_against_rule(
    clause: str,
    *,
    rel_path: str,
    line_no: int,
    rule: dict[str, Any],
    match_re: re.Pattern[str],
    context_re: re.Pattern[str] | None,
    findings: list[Finding],
    context_clause: str = "",
) -> None:
    if not match_re.search(clause):
        return
    if context_re is not None and not context_re.search(clause):
        return
    guards = rule.get("negation_guards") or []
    if not isinstance(guards, list):
        guards = []
    guard_text = f"{context_clause} {clause}" if context_clause else clause
    if guards and _has_negation_guard(guard_text, [str(g) for g in guards]):
        return
    severity = rule.get("severity", "error")
    if severity not in {"error", "warning"}:
        severity = "error"
    findings.append(
        Finding(
            file=rel_path,
            line=line_no,
            severity=severity,
            rule_id=str(rule["id"]),
            message=str(rule["message"]),
        )
    )


def check_invariants(
    lexed: LexedDoc,
    *,
    rel_path: str,
    config: dict[str, Any],
) -> list[Finding]:
    """Run pluggable clause-local invariant rules from project config."""
    findings: list[Finding] = []
    rules = config.get("invariants", [])
    if not isinstance(rules, list):
        findings.append(
            _invalid_config_finding(rel_path, "Project config `invariants` must be a list of rule objects.")
        )
        return findings

    compiled: list[tuple[dict[str, Any], re.Pattern[str], re.Pattern[str] | None, str]] = []
    for idx, rule in enumerate(rules):
        if not isinstance(rule, dict):
            findings.append(
                _invalid_config_finding(rel_path, f"Invariant rule at index {idx} must be a JSON object.")
            )
            continue
        rule_id = rule.get("id")
        match_regex = rule.get("match_regex")
        message = rule.get("message")
        if not isinstance(rule_id, str) or not rule_id.strip():
            findings.append(
                _invalid_config_finding(rel_path, f"Invariant rule at index {idx} is missing a non-empty `id`.")
            )
            continue
        if not isinstance(match_regex, str) or not match_regex:
            findings.append(
                _invalid_config_finding(rel_path, f"Invariant `{rule_id}` is missing `match_regex`.")
            )
            continue
        if not isinstance(message, str) or not message:
            findings.append(
                _invalid_config_finding(rel_path, f"Invariant `{rule_id}` is missing `message`.")
            )
            continue
        case_sensitive = bool(rule.get("case_sensitive", False))
        scope = rule.get("scope", "both")
        if scope not in {"prose", "display_math", "both"}:
            findings.append(
                _invalid_config_finding(
                    rel_path,
                    f"Invariant `{rule_id}` has invalid `scope` {scope!r}; use `prose`, `display_math`, or `both`.",
                )
            )
            continue
        try:
            match_re = _compile_rule_regex(match_regex, case_sensitive=case_sensitive)
            context_re = None
            context_regex = rule.get("context_regex")
            if context_regex:
                if not isinstance(context_regex, str):
                    findings.append(
                        _invalid_config_finding(rel_path, f"Invariant `{rule_id}` `context_regex` must be a string.")
                    )
                    continue
                context_re = _compile_rule_regex(context_regex, case_sensitive=case_sensitive)
        except re.error as exc:
            findings.append(
                _invalid_config_finding(rel_path, f"Invariant `{rule_id}` has a malformed regex: {exc}.")
            )
            continue
        compiled.append((rule, match_re, context_re, str(scope)))

    for rule, match_re, context_re, scope in compiled:
        if scope in {"prose", "both"}:
            for pl in lexed.prose_lines:
                for clause in split_clauses(pl.raw):
                    _check_clause_against_rule(
                        clause,
                        rel_path=rel_path,
                        line_no=pl.line_no,
                        rule=rule,
                        match_re=match_re,
                        context_re=context_re,
                        findings=findings,
                    )
        if scope in {"display_math", "both"}:
            for block in lexed.display_blocks:
                if not block.expr.strip():
                    continue
                prev_prose = ""
                for prev_idx in range(block.start_line - 2, -1, -1):
                    candidate = lexed.lines[prev_idx].strip()
                    if candidate:
                        prev_prose = candidate
                        break
                _check_clause_against_rule(
                    block.expr,
                    rel_path=rel_path,
                    line_no=block.start_line,
                    rule=rule,
                    match_re=match_re,
                    context_re=context_re,
                    findings=findings,
                    context_clause=prev_prose,
                )

    return findings
