"""Tier and `amc-spec` JSON fence contract checker for `amc_mdspec`."""

from __future__ import annotations

import ast
import csv
import json
import math
import re
from pathlib import Path
from typing import Any

from . import Finding
from .lex import LexedDoc
from .runs import find_run_record, is_valid_sha256, load_run_ledger, sha256_file

VALID_TIERS: frozenset[str] = frozenset({"note", "index", "theory", "spec", "manuscript", "archive"})
EXPECTED_SCHEMA = "amc.spec/v1"
_FENCE_LANG = "amc-spec"

_C_LIKE_SUFFIXES = frozenset(
    {".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".cu", ".cuh", ".v", ".sv", ".svh"}
)
_VHDL_SUFFIXES = frozenset({".vhd", ".vhdl"})
_SPICE_SUFFIXES = frozenset({".sp", ".cir", ".spice", ".spi", ".scs"})
_VERILOG_SUFFIXES = frozenset({".v", ".sv", ".svh"})
_TEST_PATH_SUFFIXES = frozenset(
    {".py", ".c", ".cc", ".cpp", ".cu", ".sv", ".v", ".vhd", ".vhdl", ".sp", ".cir", ".tcl", ".sh", ".rs", ".jl"}
)
_C_CONTROL_KEYWORDS = frozenset(
    {
        "if",
        "for",
        "while",
        "switch",
        "return",
        "sizeof",
        "catch",
        "alignof",
        "decltype",
        "static_assert",
    }
)
_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_DOTTED2_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)$")
_VALUE_NUM_RE = re.compile(
    r"^\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)(?:\s+\S+)?\s*$"
)
_COMPLEX_CODE_RE = re.compile(r"[\s()\[\]+\-*/%<>=!&|^~]")
_SIGNS_CUE_RE = re.compile(
    r"sign convention|positive\s+(?:downward|upward|inward|outward)|符号约定|方向约定|"
    r"inward\s+normal|outward\s+normal|right-hand\s+rule|voltage\s+drop|current\s+flows|"
    r"\bKCL\b|\bKVL\b",
    re.IGNORECASE,
)
_SPICE_FULL_LINE_RE = re.compile(r"^\s*\*[^\n]*", re.MULTILINE)
_SPICE_INLINE_RE = re.compile(r"(?:\$|;|//)[^\n]*")


def _is_under_docs(rel_path: str) -> bool:
    posix = rel_path.replace("\\", "/")
    return posix.startswith("docs/") or "/docs/" in f"/{posix}"


def _collect_class_members(cls: ast.ClassDef, prefix: str, symbols: set[str]) -> None:
    for node in cls.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            symbols.add(f"{prefix}.{node.name}")
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    symbols.add(f"{prefix}.{target.id}")
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            symbols.add(f"{prefix}.{node.target.id}")
        elif isinstance(node, ast.ClassDef):
            nested = f"{prefix}.{node.name}"
            symbols.add(nested)
            _collect_class_members(node, nested, symbols)


def _extract_python_symbols(py_path: Path) -> set[str] | None:
    """Parse a Python module via AST and return top-level plus `Class.member` names."""
    try:
        tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
    except (OSError, UnicodeDecodeError, SyntaxError):
        return None
    symbols: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            symbols.add(node.name)
            if isinstance(node, ast.ClassDef):
                _collect_class_members(node, node.name, symbols)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    symbols.add(target.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            symbols.add(node.target.id)
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                symbols.add(alias.asname or alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                symbols.add((alias.asname or alias.name).split(".")[0])
    return symbols


def _ast_numeric(node: ast.AST | None) -> float | None:
    if node is None:
        return None
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return float(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        inner = _ast_numeric(node.operand)
        if inner is None:
            return None
        return inner if isinstance(node.op, ast.UAdd) else -inner
    return None


def _collect_class_literals(cls: ast.ClassDef, prefix: str, literals: dict[str, float]) -> None:
    for node in cls.body:
        if isinstance(node, ast.Assign):
            value = _ast_numeric(node.value)
            if value is None:
                continue
            for target in node.targets:
                if isinstance(target, ast.Name):
                    literals[f"{prefix}.{target.id}"] = value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            value = _ast_numeric(node.value)
            if value is not None:
                literals[f"{prefix}.{node.target.id}"] = value
        elif isinstance(node, ast.ClassDef):
            nested = f"{prefix}.{node.name}"
            _collect_class_literals(node, nested, literals)


def _extract_python_literals(py_path: Path) -> dict[str, float]:
    """Return top-level and `Class.ATTR` numeric literal bindings from a Python module."""
    try:
        tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
    except (OSError, UnicodeDecodeError, SyntaxError):
        return {}
    literals: dict[str, float] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            value = _ast_numeric(node.value)
            if value is None:
                continue
            for target in node.targets:
                if isinstance(target, ast.Name):
                    literals[target.id] = value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            value = _ast_numeric(node.value)
            if value is not None:
                literals[node.target.id] = value
        elif isinstance(node, ast.ClassDef):
            _collect_class_literals(node, node.name, literals)
    return literals


def _word_boundary_present(text: str, ident: str) -> bool:
    if not ident:
        return False
    return re.search(rf"(?<![A-Za-z0-9_]){re.escape(ident)}(?![A-Za-z0-9_])", text) is not None


def _preserve_string_scan(
    text: str,
    *,
    line_comment: str | None,
    block_comment: bool,
    hash_comment: bool,
) -> str:
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == '"':
            out.append(ch)
            i += 1
            while i < n:
                cur = text[i]
                out.append(cur)
                if cur == "\\" and i + 1 < n:
                    out.append(text[i + 1])
                    i += 2
                    continue
                i += 1
                if cur == '"':
                    break
            continue
        if block_comment and text.startswith("/*", i):
            out.extend((" ", " "))
            i += 2
            while i < n and not text.startswith("*/", i):
                out.append("\n" if text[i] == "\n" else " ")
                i += 1
            if i < n:
                out.extend((" ", " "))
                i += 2
            continue
        if line_comment and text.startswith(line_comment, i):
            while i < n and text[i] != "\n":
                out.append(" ")
                i += 1
            continue
        if hash_comment and ch == "#":
            while i < n and text[i] != "\n":
                out.append(" ")
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _strip_python_comments(text: str) -> str:
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch in {'"', "'"}:
            quote = ch
            triple = text.startswith(quote * 3, i)
            delim = quote * 3 if triple else quote
            out.append(delim)
            i += len(delim)
            while i < n:
                if text.startswith(delim, i):
                    out.append(delim)
                    i += len(delim)
                    break
                if not triple and text[i] == "\\" and i + 1 < n:
                    out.append(text[i])
                    out.append(text[i + 1])
                    i += 2
                    continue
                out.append(text[i])
                i += 1
            continue
        if ch == "#":
            while i < n and text[i] != "\n":
                out.append(" ")
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _strip_comments(text: str, suffix: str) -> str:
    """Strip comments for a source suffix while preserving string literals where required."""
    suf = suffix.lower()
    if suf == ".py":
        return _strip_python_comments(text)
    if suf in _C_LIKE_SUFFIXES:
        return _preserve_string_scan(text, line_comment="//", block_comment=True, hash_comment=False)
    if suf in _VHDL_SUFFIXES:
        return _preserve_string_scan(text, line_comment="--", block_comment=False, hash_comment=False)
    if suf in _SPICE_SUFFIXES:
        stripped = _SPICE_FULL_LINE_RE.sub(lambda m: " " * len(m.group(0)), text)
        return _SPICE_INLINE_RE.sub(lambda m: " " * len(m.group(0)), stripped)
    if suf == ".tcl":
        return _preserve_string_scan(text, line_comment=None, block_comment=False, hash_comment=True)
    return _preserve_string_scan(text, line_comment="//", block_comment=True, hash_comment=True)


def _split_owner_member(sym: str) -> tuple[str, str] | None:
    if "." not in sym and "::" not in sym:
        return None
    parts = re.split(r"::|\.", sym)
    if len(parts) < 2:
        return None
    owner, member = parts[-2], parts[-1]
    if not owner or not member:
        return None
    return owner, member


def _trailing_ident(code: str) -> str:
    text = str(code).strip()
    if not text:
        return ""
    parts = re.split(r"::|\.", text)
    return parts[-1] if parts else text


def _verilog_declared(text: str, name: str) -> bool:
    if re.search(
        rf"\b(?:module|interface|package|class)\s+{re.escape(name)}\b",
        text,
    ):
        return True
    if re.search(
        rf"\b(?:localparam|parameter)\b(?:[^;=]*?)\b{re.escape(name)}\b",
        text,
    ):
        return True
    for match in re.finditer(r"\b(?:function|task)\b", text):
        rest = text[match.end() :]
        stops = [idx for idx in (rest.find("("), rest.find(";")) if idx >= 0]
        header = rest[: min(stops)] if stops else rest
        idents = re.findall(r"[A-Za-z_]\w*", header)
        if idents and idents[-1] == name:
            return True
    return False


def _vhdl_declared(text: str, name: str) -> bool:
    return (
        re.search(
            rf"\b(?:entity|architecture|package|function|procedure)\s+{re.escape(name)}\b",
            text,
            flags=re.IGNORECASE,
        )
        is not None
    )


def _spice_declared(text: str, name: str) -> bool:
    return (
        re.search(
            rf"^\s*\.(?:subckt|model|param)\s+{re.escape(name)}\b",
            text,
            flags=re.IGNORECASE | re.MULTILINE,
        )
        is not None
    )


def _tcl_declared(text: str, name: str) -> bool:
    pattern = rf"\bproc\s+(?:::)?(?:[A-Za-z_]\w*::)*{re.escape(name)}\b"
    if re.search(pattern, text):
        return True
    if name.startswith("::"):
        return re.search(rf"\bproc\s+{re.escape(name)}\b", text) is not None
    return False


def _c_declared(text: str, name: str) -> bool:
    if name in _C_CONTROL_KEYWORDS:
        return False
    if re.search(rf"#\s*define\s+{re.escape(name)}\b", text):
        return True
    if re.search(rf"\b(?:struct|class|enum|union|namespace)\s+{re.escape(name)}\b", text):
        return True
    for match in re.finditer(rf"\b{re.escape(name)}\s*\(", text):
        token = match.group(0)
        ident = re.match(r"[A-Za-z_]\w*", token)
        if ident and ident.group(0) not in _C_CONTROL_KEYWORDS:
            return True
    return False


def _owner_member_found(text: str, owner: str, member: str, declared: bool) -> bool:
    if not (_word_boundary_present(text, owner) and _word_boundary_present(text, member)):
        return False
    joined = (
        f"{owner}.{member}" in text
        or f"{owner}::{member}" in text
        or declared
    )
    return joined


def _non_python_callable_found(source_text: str, sym: str, suffix: str = "") -> bool:
    stripped = _strip_comments(source_text, suffix.lower())
    suf = suffix.lower()
    owner_member = _split_owner_member(sym)
    target = owner_member[1] if owner_member else sym

    declared = False
    if suf in _VERILOG_SUFFIXES:
        declared = _verilog_declared(stripped, target) or _verilog_declared(stripped, sym)
    elif suf in _VHDL_SUFFIXES:
        declared = _vhdl_declared(stripped, target) or _vhdl_declared(stripped, sym)
    elif suf in _SPICE_SUFFIXES:
        declared = _spice_declared(stripped, target) or _spice_declared(stripped, sym)
    elif suf == ".tcl":
        declared = _tcl_declared(stripped, target) or _tcl_declared(stripped, sym)
    elif suf in {".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".cu", ".cuh"}:
        declared = _c_declared(stripped, target) or _c_declared(stripped, sym)
    else:
        if _word_boundary_present(stripped, sym):
            return True
        if owner_member and _owner_member_found(stripped, owner_member[0], owner_member[1], True):
            return True
        return _word_boundary_present(stripped, target)

    if declared:
        return True
    if owner_member:
        member_declared = declared
        if suf in _VERILOG_SUFFIXES:
            member_declared = _verilog_declared(stripped, owner_member[1])
        elif suf in _VHDL_SUFFIXES:
            member_declared = _vhdl_declared(stripped, owner_member[1])
        elif suf in _SPICE_SUFFIXES:
            member_declared = _spice_declared(stripped, owner_member[1])
        elif suf == ".tcl":
            member_declared = _tcl_declared(stripped, owner_member[1])
        elif suf in {".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".cu", ".cuh"}:
            member_declared = _c_declared(stripped, owner_member[1])
        return _owner_member_found(stripped, owner_member[0], owner_member[1], member_declared)
    return False


def _document_mentions_name(lexed: LexedDoc, name: str) -> bool:
    if not name:
        return False
    boundary_re = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])")
    latex_re: re.Pattern[str] | None = None
    if "_" in name:
        base, sub = name.split("_", 1)
        if base and sub:
            latex_re = re.compile(
                rf"(?<![A-Za-z0-9_]){re.escape(base)}_\{{{re.escape(sub)}\}}(?![A-Za-z0-9_])"
            )
    for pl in lexed.prose_lines:
        if boundary_re.search(pl.raw) or (latex_re is not None and latex_re.search(pl.raw)):
            return True
    for block in lexed.display_blocks:
        if boundary_re.search(block.expr) or (latex_re is not None and latex_re.search(block.expr)):
            return True
    return False


def _document_has_sign_cues(lexed: LexedDoc) -> bool:
    for pl in lexed.prose_lines:
        if _SIGNS_CUE_RE.search(pl.raw):
            return True
    for block in lexed.display_blocks:
        if _SIGNS_CUE_RE.search(block.expr):
            return True
    return False


def _parse_numeric_value(raw: Any) -> float | None:
    if isinstance(raw, bool) or raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    if not isinstance(raw, str):
        return None
    match = _VALUE_NUM_RE.match(raw)
    if not match:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


def _numeric_disagrees(left: float, right: float) -> bool:
    return abs(left - right) > max(1e-9, 1e-6 * max(abs(left), abs(right)))


def _code_is_skippable(code_str: str) -> bool:
    if not code_str:
        return True
    if _COMPLEX_CODE_RE.search(code_str):
        return True
    if code_str.count(".") >= 2:
        return True
    if "::" in code_str:
        return True
    return False


def _appears_in_bound_texts(texts: list[str], code: str) -> bool:
    ident = _trailing_ident(code)
    for text in texts:
        if _word_boundary_present(text, code) or (ident and _word_boundary_present(text, ident)):
            return True
    return False


def _resolve_inside_root(resolved_root: Path, rel: str) -> Path | None:
    try:
        target = (resolved_root / rel).resolve()
    except (OSError, RuntimeError):
        return None
    if not target.is_relative_to(resolved_root):
        return None
    return target


def _artifact_path(entry: Any) -> str | None:
    if isinstance(entry, str) and entry.strip():
        return entry.strip()
    if isinstance(entry, dict):
        path = entry.get("path")
        if isinstance(path, str) and path.strip():
            return path.strip()
    return None


_MANUSCRIPT_ARTIFACT_KINDS = frozenset({"plot", "diagram", "photo", "table"})


def _validate_artifacts(
    obj: dict[str, Any],
    *,
    rel_path: str,
    line_no: int,
    resolved_root: Path,
    findings: list[Finding],
    tier: str | None = None,
) -> None:
    artifacts = obj.get("artifacts")
    if artifacts is None:
        return
    if not isinstance(artifacts, list):
        findings.append(
            Finding(
                file=rel_path,
                line=line_no,
                severity="error",
                rule_id="SPEC_FIELD_MISSING",
                message="Optional `artifacts[]` must be a list of paths or `{path}` objects.",
            )
        )
        return
    for idx, entry in enumerate(artifacts):
        path_str = _artifact_path(entry)
        if path_str is None:
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="SPEC_FIELD_MISSING",
                    message=f"`artifacts[{idx}]` must be a non-empty path string or `{{path}}` object.",
                )
            )
            continue
        target = _resolve_inside_root(resolved_root, path_str)
        if target is None or not target.exists():
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="CONTRACT_MISSING_ARTIFACT",
                    message=f"Artifact path `{path_str}` does not resolve to an existing path inside repository root.",
                )
            )
        if not isinstance(entry, dict):
            continue
        if "source" in entry and entry["source"] is not None:
            if not isinstance(entry["source"], str) or not entry["source"].strip():
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="SPEC_FIELD_MISSING",
                        message=f"`artifacts[{idx}].source` must be a non-empty path string.",
                    )
                )
            else:
                source_str = entry["source"].strip()
                source_target = _resolve_inside_root(resolved_root, source_str)
                if source_target is None or not source_target.exists():
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=line_no,
                            severity="error",
                            rule_id="CONTRACT_MISSING_ARTIFACT_SOURCE",
                            message=(
                                f"Artifact source path `{source_str}` for `{path_str}` does not "
                                "resolve to an existing path inside repository root."
                            ),
                        )
                    )
        for key in ("id", "kind", "claim"):
            if key not in entry or entry[key] is None:
                continue
            val = entry[key]
            if not isinstance(val, str) or not val.strip():
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="SPEC_FIELD_MISSING",
                        message=f"`artifacts[{idx}].{key}` must be a non-empty string.",
                    )
                )
            elif key == "kind" and tier == "manuscript" and val.strip() not in _MANUSCRIPT_ARTIFACT_KINDS:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="SPEC_FIELD_MISSING",
                        message=(
                            f"`artifacts[{idx}].kind` on `manuscript` tier must be one of "
                            f"{sorted(_MANUSCRIPT_ARTIFACT_KINDS)}; got {val!r}."
                        ),
                    )
                )


_JSON_PATH_TOKEN_RE = re.compile(r"([^\.\[\]]+)|\[(\d+)\]")


def _extract_json_path(data: Any, expr: str) -> tuple[bool, Any, str | None]:
    """Traverse a dotted/indexed JSON path such as `metrics.mae` or `rows[0].acc`."""
    cleaned = expr.strip()
    if cleaned.startswith("$."):
        cleaned = cleaned[2:]
    elif cleaned.startswith("$"):
        cleaned = cleaned[1:]
    if not cleaned:
        return False, None, "empty json_path"

    pos = 0
    tokens: list[str | int] = []
    while pos < len(cleaned):
        if cleaned[pos] == ".":
            pos += 1
            if pos >= len(cleaned):
                return False, None, f"trailing dot in json_path `{expr}`"
            continue
        match = _JSON_PATH_TOKEN_RE.match(cleaned, pos)
        if not match:
            return False, None, f"invalid json_path syntax near `{cleaned[pos:]}` in `{expr}`"
        if match.group(1) is not None:
            tokens.append(match.group(1))
        else:
            tokens.append(int(match.group(2)))
        pos = match.end()

    cur = data
    for tok in tokens:
        if isinstance(tok, str):
            if not isinstance(cur, dict) or tok not in cur:
                return False, None, f"key `{tok}` not found along `{expr}`"
            cur = cur[tok]
        else:
            if not isinstance(cur, list) or tok < 0 or tok >= len(cur):
                return False, None, f"index [{tok}] out of bounds along `{expr}`"
            cur = cur[tok]
    return True, cur, None


def _split_csv_where_clauses(expr: str) -> list[str]:
    """Split comma-separated `k=v` clauses while respecting single/double quoted values."""
    clauses: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    escaped = False
    for ch in expr:
        if escaped:
            buf.append(ch)
            escaped = False
            continue
        if ch == "\\" and quote == '"':
            escaped = True
            continue
        if quote is not None:
            if ch == quote:
                quote = None
            else:
                buf.append(ch)
            continue
        if ch in ('"', "'"):
            quote = ch
            continue
        if ch == ",":
            clauses.append("".join(buf))
            buf = []
            continue
        buf.append(ch)
    if quote is not None:
        raise ValueError(f"unclosed quote in csv_where `{expr}`")
    clauses.append("".join(buf))
    return clauses


def _extract_csv_cell(
    target: Path,
    *,
    column: str,
    csv_row: Any = None,
    csv_where: Any = None,
) -> tuple[bool, Any, str | None]:
    """Extract a cell value from a CSV/TSV file by column plus row index or filter."""
    delimiter = "\t" if target.suffix.lower() == ".tsv" else ","
    try:
        with target.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle, delimiter=delimiter)
            fieldnames = list(reader.fieldnames or [])
            rows = list(reader)
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        return False, None, f"could not read CSV `{target.name}`: {exc}"
    if column not in fieldnames:
        return False, None, f"CSV column `{column}` not found (available: {fieldnames})"
    if not rows:
        return False, None, f"CSV `{target.name}` contains no data rows"

    if csv_where is not None:
        filters: dict[str, str] = {}
        if isinstance(csv_where, dict) and csv_where:
            filters = {str(k).strip(): str(v).strip() for k, v in csv_where.items()}
        elif isinstance(csv_where, str) and "=" in csv_where:
            try:
                clauses = _split_csv_where_clauses(csv_where)
            except ValueError as exc:
                return False, None, str(exc)
            for part in clauses:
                if "=" not in part:
                    return False, None, f"invalid `csv_where` clause `{part}`"
                k, v = part.split("=", 1)
                filters[k.strip()] = v.strip()
        else:
            return False, None, "`csv_where` must be a `col=val` string or non-empty mapping"
        missing_filter_cols = [k for k in filters if k not in fieldnames]
        if missing_filter_cols:
            return False, None, f"`csv_where` columns missing from CSV: {missing_filter_cols}"
        matched = [
            row
            for row in rows
            if all(str(row.get(k, "")).strip() == v for k, v in filters.items())
        ]
        if len(matched) != 1:
            return False, None, f"`csv_where` matched {len(matched)} rows (expected exactly 1)"
        return True, matched[0].get(column), None

    row_idx = 0 if csv_row is None else csv_row
    if isinstance(row_idx, bool) or not isinstance(row_idx, int) or row_idx < 0:
        return False, None, f"`csv_row` must be a non-negative integer; got {row_idx!r}"
    if row_idx >= len(rows):
        return False, None, f"`csv_row` {row_idx} out of bounds for {len(rows)} CSV rows"
    return True, rows[row_idx].get(column), None


def _validate_results(
    obj: dict[str, Any],
    *,
    rel_path: str,
    line_no: int,
    resolved_root: Path,
    findings: list[Finding],
) -> None:
    results = obj.get("results")
    if results is None:
        return
    if not isinstance(results, list):
        findings.append(
            Finding(
                file=rel_path,
                line=line_no,
                severity="error",
                rule_id="SPEC_FIELD_MISSING",
                message="Optional `results[]` must be a list of `{id, metric, unit, path}` objects.",
            )
        )
        return

    run_ledger: dict[str, Any] | None = None
    run_ledger_loaded = False
    sha_cache: dict[Path, str] = {}

    def _get_sha(file_path: Path) -> tuple[str | None, str | None]:
        cached = sha_cache.get(file_path)
        if cached is None:
            try:
                cached = sha256_file(file_path)
            except OSError as exc:
                return None, str(exc)
            sha_cache[file_path] = cached
        return cached, None

    for idx, entry in enumerate(results):
        if (
            not isinstance(entry, dict)
            or not isinstance(entry.get("id"), str)
            or not str(entry.get("id")).strip()
            or not isinstance(entry.get("metric"), str)
            or not str(entry.get("metric")).strip()
            or not isinstance(entry.get("unit"), str)
            or not str(entry.get("unit")).strip()
            or not isinstance(entry.get("path"), str)
            or not str(entry.get("path")).strip()
        ):
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="SPEC_FIELD_MISSING",
                    message=f"`results[{idx}]` must define non-empty `id`, `metric`, `unit`, and `path`.",
                )
            )
            continue
        res_id = str(entry["id"]).strip()
        path_str = str(entry["path"]).strip()
        target = _resolve_inside_root(resolved_root, path_str)
        if target is None or not target.is_file():
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="CONTRACT_MISSING_RESULT",
                    message=f"Result path `{path_str}` does not resolve to a file inside repository root.",
                )
            )
            continue

        # Optional SHA-256 digest binding
        expected_sha = entry.get("sha256")
        if expected_sha is not None:
            if not is_valid_sha256(expected_sha):
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="SPEC_FIELD_MISSING",
                        message=f"`results[{idx}].sha256` (`{res_id}`) must be a 64-character hex digest.",
                    )
                )
            else:
                actual_sha, sha_err = _get_sha(target)
                if sha_err is not None or actual_sha is None:
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=line_no,
                            severity="error",
                            rule_id="CONTRACT_RESULT_DRIFT",
                            message=f"Result `{res_id}` (`{path_str}`) could not be hashed ({sha_err}).",
                        )
                    )
                elif actual_sha != str(expected_sha).strip().lower():
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=line_no,
                            severity="error",
                            rule_id="CONTRACT_RESULT_DRIFT",
                            message=(
                                f"Result `{res_id}` (`{path_str}`) SHA-256 digest drifted: "
                                f"declared `{str(expected_sha).strip().lower()[:12]}...`, "
                                f"actual `{actual_sha[:12]}...`."
                            ),
                        )
                    )

        # Optional run-ledger (`run_id`) binding against `.amc/runs.json`
        run_id = entry.get("run_id")
        if run_id is not None:
            if not isinstance(run_id, str) or not run_id.strip():
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="SPEC_FIELD_MISSING",
                        message=f"`results[{idx}].run_id` (`{res_id}`) must be a non-empty string.",
                    )
                )
            else:
                if not run_ledger_loaded:
                    run_ledger, run_ledger_findings = load_run_ledger(resolved_root)
                    findings.extend(run_ledger_findings)
                    run_ledger_loaded = True
                run_rec = find_run_record(run_ledger, run_id.strip())
                if run_rec is None:
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=line_no,
                            severity="error",
                            rule_id="CONTRACT_RESULT_DRIFT",
                            message=(
                                f"Result `{res_id}` references `run_id` `{run_id.strip()}`, "
                                "which is missing from `.amc/runs.json`."
                            ),
                        )
                    )
                else:
                    rec_target = _resolve_inside_root(resolved_root, str(run_rec["path"]))
                    actual_sha, sha_err = _get_sha(target)
                    rec_sha = str(run_rec["sha256"]).strip().lower()
                    if sha_err is not None or actual_sha is None:
                        findings.append(
                            Finding(
                                file=rel_path,
                                line=line_no,
                                severity="error",
                                rule_id="CONTRACT_RESULT_DRIFT",
                                message=f"Result `{res_id}` (`{path_str}`) could not be hashed ({sha_err}).",
                            )
                        )
                    elif rec_target != target:
                        findings.append(
                            Finding(
                                file=rel_path,
                                line=line_no,
                                severity="error",
                                rule_id="CONTRACT_RESULT_DRIFT",
                                message=(
                                    f"Result `{res_id}` path `{path_str}` disagrees with "
                                    f"run ledger `{run_id.strip()}` path `{run_rec['path']}`."
                                ),
                            )
                        )
                    elif actual_sha != rec_sha:
                        findings.append(
                            Finding(
                                file=rel_path,
                                line=line_no,
                                severity="error",
                                rule_id="CONTRACT_RESULT_DRIFT",
                                message=(
                                    f"Result `{res_id}` (`{path_str}`) file content drifted from "
                                    f"recorded run `{run_id.strip()}` SHA-256 `{rec_sha[:12]}...`."
                                ),
                            )
                        )
                    elif is_valid_sha256(expected_sha) and str(expected_sha).strip().lower() != rec_sha:
                        findings.append(
                            Finding(
                                file=rel_path,
                                line=line_no,
                                severity="error",
                                rule_id="CONTRACT_RESULT_DRIFT",
                                message=(
                                    f"Result `{res_id}` declared `sha256` disagrees with "
                                    f"run ledger `{run_id.strip()}` digest."
                                ),
                            )
                        )

        # Optional JSON/CSV numeric metric drift binding
        json_path = entry.get("json_path")
        csv_column = entry.get("csv_column")
        has_expected = ("expected_value" in entry and entry["expected_value"] is not None) or (
            "value" in entry and entry["value"] is not None
        )
        expected_raw = entry.get("expected_value") if "expected_value" in entry else entry.get("value")

        if json_path is not None and csv_column is not None:
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="SPEC_FIELD_MISSING",
                    message=f"`results[{idx}]` (`{res_id}`) cannot specify both `json_path` and `csv_column`.",
                )
            )
            continue

        if has_expected and json_path is None and csv_column is None:
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="SPEC_FIELD_MISSING",
                    message=(
                        f"`results[{idx}]` (`{res_id}`) declares `expected_value` without "
                        "`json_path` or `csv_column`."
                    ),
                )
            )
            continue

        if json_path is None and csv_column is None:
            continue

        tol_val: float | None = None
        if "tol" in entry and entry["tol"] is not None:
            raw_tol = entry["tol"]
            if isinstance(raw_tol, bool) or not isinstance(raw_tol, (int, float)) or not math.isfinite(float(raw_tol)) or float(raw_tol) < 0.0:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="SPEC_FIELD_MISSING",
                        message=f"`results[{idx}].tol` (`{res_id}`) must be a finite non-negative number.",
                    )
                )
                continue
            tol_val = float(raw_tol)

        expected_num: float | None = None
        if has_expected:
            expected_num = _parse_numeric_value(expected_raw)
            if expected_num is None or not math.isfinite(expected_num):
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="SPEC_FIELD_MISSING",
                        message=f"`results[{idx}].expected_value` (`{res_id}`) must be a finite number.",
                    )
                )
                continue

        selector_label = ""
        extracted_raw: Any = None
        if json_path is not None:
            if not isinstance(json_path, str) or not json_path.strip():
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="SPEC_FIELD_MISSING",
                        message=f"`results[{idx}].json_path` (`{res_id}`) must be a non-empty string.",
                    )
                )
                continue
            selector_label = f"json_path `{json_path.strip()}`"
            try:
                loaded_json = json.loads(target.read_text(encoding="utf-8-sig"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="CONTRACT_RESULT_DRIFT",
                        message=f"Result `{res_id}` (`{path_str}`) is not valid UTF-8 JSON ({exc}).",
                    )
                )
                continue
            found, extracted_raw, err_msg = _extract_json_path(loaded_json, json_path.strip())
            if not found:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="CONTRACT_RESULT_DRIFT",
                        message=f"Result `{res_id}` (`{path_str}`) failed extraction at {selector_label}: {err_msg}.",
                    )
                )
                continue
        else:
            if not isinstance(csv_column, str) or not csv_column.strip():
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="SPEC_FIELD_MISSING",
                        message=f"`results[{idx}].csv_column` (`{res_id}`) must be a non-empty string.",
                    )
                )
                continue
            selector_label = f"csv_column `{csv_column.strip()}`"
            found, extracted_raw, err_msg = _extract_csv_cell(
                target,
                column=csv_column.strip(),
                csv_row=entry.get("csv_row"),
                csv_where=entry.get("csv_where"),
            )
            if not found:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="CONTRACT_RESULT_DRIFT",
                        message=f"Result `{res_id}` (`{path_str}`) failed extraction at {selector_label}: {err_msg}.",
                    )
                )
                continue

        actual_num = _parse_numeric_value(extracted_raw)
        if actual_num is None or not math.isfinite(actual_num):
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="CONTRACT_RESULT_DRIFT",
                    message=(
                        f"Result `{res_id}` (`{path_str}`) at {selector_label} resolved to "
                        f"non-numeric value {extracted_raw!r}."
                    ),
                )
            )
            continue

        if expected_num is not None:
            drifted = (
                abs(actual_num - expected_num) > tol_val
                if tol_val is not None
                else _numeric_disagrees(actual_num, expected_num)
            )
            if drifted:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="CONTRACT_RESULT_DRIFT",
                        message=(
                            f"Result `{res_id}` (`{path_str}` at {selector_label}) numeric drift: "
                            f"expected {expected_num:g}, actual {actual_num:g}."
                        ),
                    )
                )


def _validate_manuscript_fields(
    obj: dict[str, Any],
    *,
    rel_path: str,
    line_no: int,
    repo_root: Path,
    findings: list[Finding],
) -> None:
    resolved_root = repo_root.resolve()
    _validate_results(obj, rel_path=rel_path, line_no=line_no, resolved_root=resolved_root, findings=findings)
    _validate_artifacts(
        obj,
        rel_path=rel_path,
        line_no=line_no,
        resolved_root=resolved_root,
        findings=findings,
        tier="manuscript",
    )


def _validate_spec_fields(
    obj: dict[str, Any],
    *,
    lexed: LexedDoc,
    rel_path: str,
    line_no: int,
    repo_root: Path,
    findings: list[Finding],
) -> None:
    authority = obj.get("authority")
    if authority != "executable":
        findings.append(
            Finding(
                file=rel_path,
                line=line_no,
                severity="error",
                rule_id="INVALID_AUTHORITY",
                message=f"`spec` tier requires `\"authority\": \"executable\"`; got {authority!r}.",
            )
        )

    resolved_root = repo_root.resolve()
    bound_py_symbols: set[str] = set()
    bound_py_by_stem: dict[str, set[str]] = {}
    bound_py_literals: dict[str, float] = {}
    bound_py_literals_by_stem: dict[str, dict[str, float]] = {}
    bound_stripped_texts: list[str] = []

    modules = obj.get("modules")
    if not isinstance(modules, list) or not modules:
        findings.append(
            Finding(
                file=rel_path,
                line=line_no,
                severity="error",
                rule_id="SPEC_FIELD_MISSING",
                message="`spec` contract requires a non-empty `modules[]` list of `{path, callables}` objects.",
            )
        )
    else:
        for idx, mod in enumerate(modules):
            if (
                not isinstance(mod, dict)
                or not mod.get("path")
                or not isinstance(mod.get("callables"), list)
                or not mod["callables"]
                or not all(isinstance(c, str) and c.strip() for c in mod["callables"])
            ):
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="SPEC_FIELD_MISSING",
                        message=f"`modules[{idx}]` must contain `path` (str) and non-empty `callables` (list[str]).",
                    )
                )
                continue
            mod_path = (resolved_root / str(mod["path"])).resolve()
            if not mod_path.is_relative_to(resolved_root) or not mod_path.is_file():
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="CONTRACT_MISSING_MODULE",
                        message=f"Contract module path `{mod['path']}` does not resolve to a file inside repository root.",
                    )
                )
                continue
            try:
                source_text = mod_path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                source_text = ""
            suffix = mod_path.suffix.lower()
            if suffix == ".py":
                defined = _extract_python_symbols(mod_path)
                literals = _extract_python_literals(mod_path)
                stem = mod_path.stem
                bound_stripped_texts.append(_strip_comments(source_text, ".py"))
                if defined is None:
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=line_no,
                            severity="warning",
                            rule_id="CONTRACT_UNPARSEABLE_MODULE",
                            message=f"Could not AST-parse Python module `{mod['path']}`; callable verification was skipped.",
                        )
                    )
                else:
                    bound_py_symbols.update(defined)
                    bound_py_by_stem[stem] = set(defined)
                    bound_py_literals.update(literals)
                    bound_py_literals_by_stem[stem] = dict(literals)
                    missing_syms = [c for c in mod["callables"] if c not in defined]
                    if missing_syms:
                        findings.append(
                            Finding(
                                file=rel_path,
                                line=line_no,
                                severity="error",
                                rule_id="CONTRACT_MISSING_CALLABLE",
                                message=f"Contract callables/symbols {missing_syms} not found in `{mod['path']}` (Python AST, including `Class.method`).",
                            )
                        )
            else:
                bound_stripped_texts.append(_strip_comments(source_text, suffix))
                missing_syms = [
                    c for c in mod["callables"] if not _non_python_callable_found(source_text, c, suffix)
                ]
                if missing_syms:
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=line_no,
                            severity="error",
                            rule_id="CONTRACT_MISSING_CALLABLE",
                            message=(
                                f"Contract callables/symbols {missing_syms} not found in `{mod['path']}` "
                                "(suffix-aware declaration scan for non-Python file)."
                            ),
                        )
                    )

    symbols = obj.get("symbols")
    if not isinstance(symbols, list) or not symbols:
        findings.append(
            Finding(
                file=rel_path,
                line=line_no,
                severity="error",
                rule_id="SPEC_FIELD_MISSING",
                message="`spec` contract requires a non-empty `symbols[]` list of `{name, value, unit, code}` entries.",
            )
        )
    else:
        for idx, sym in enumerate(symbols):
            if not isinstance(sym, dict) or not all(k in sym for k in ("name", "value", "unit", "code")):
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="SPEC_FIELD_MISSING",
                        message=f"`symbols[{idx}]` must define keys `name`, `value`, `unit`, and `code`.",
                    )
                )
                continue
            numeric_value = _parse_numeric_value(sym.get("value"))
            code_str = str(sym.get("code", "")).strip()
            if _code_is_skippable(code_str):
                continue
            dotted = _DOTTED2_RE.fullmatch(code_str)
            if dotted:
                owner, member = dotted.group(1), dotted.group(2)
                if owner in bound_py_by_stem:
                    if member not in bound_py_by_stem[owner]:
                        findings.append(
                            Finding(
                                file=rel_path,
                                line=line_no,
                                severity="error",
                                rule_id="CONTRACT_SYMBOL_DRIFT",
                                message=f"Symbol code `{code_str}` is missing from bound module stem `{owner}`.",
                            )
                        )
                    elif (
                        numeric_value is not None
                        and member in bound_py_literals_by_stem.get(owner, {})
                        and _numeric_disagrees(numeric_value, bound_py_literals_by_stem[owner][member])
                    ):
                        findings.append(
                            Finding(
                                file=rel_path,
                                line=line_no,
                                severity="error",
                                rule_id="CONTRACT_SYMBOL_DRIFT",
                                message=(
                                    f"Symbol `{sym.get('name')}` value {numeric_value} disagrees with "
                                    f"`{code_str}` literal {bound_py_literals_by_stem[owner][member]}."
                                ),
                            )
                        )
                elif owner in bound_py_symbols:
                    if code_str not in bound_py_symbols:
                        findings.append(
                            Finding(
                                file=rel_path,
                                line=line_no,
                                severity="error",
                                rule_id="CONTRACT_SYMBOL_DRIFT",
                                message=f"Symbol code `{code_str}` is missing from bound Python modules.",
                            )
                        )
                    elif (
                        numeric_value is not None
                        and code_str in bound_py_literals
                        and _numeric_disagrees(numeric_value, bound_py_literals[code_str])
                    ):
                        findings.append(
                            Finding(
                                file=rel_path,
                                line=line_no,
                                severity="error",
                                rule_id="CONTRACT_SYMBOL_DRIFT",
                                message=(
                                    f"Symbol `{sym.get('name')}` value {numeric_value} disagrees with "
                                    f"`{code_str}` literal {bound_py_literals[code_str]}."
                                ),
                            )
                        )
                continue
            if _IDENT_RE.fullmatch(code_str):
                if (
                    numeric_value is not None
                    and code_str in bound_py_literals
                    and _numeric_disagrees(numeric_value, bound_py_literals[code_str])
                ):
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=line_no,
                            severity="error",
                            rule_id="CONTRACT_SYMBOL_DRIFT",
                            message=(
                                f"Symbol `{sym.get('name')}` value {numeric_value} disagrees with "
                                f"`{code_str}` literal {bound_py_literals[code_str]}."
                            ),
                        )
                    )
                elif (
                    bound_stripped_texts
                    and code_str not in bound_py_symbols
                    and not any(_word_boundary_present(text, code_str) for text in bound_stripped_texts)
                ):
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=line_no,
                            severity="warning",
                            rule_id="CONTRACT_SYMBOL_DRIFT",
                            message=f"Symbol code `{code_str}` does not appear in any bound module.",
                        )
                    )

    signs = obj.get("signs")
    if not isinstance(signs, list):
        findings.append(
            Finding(
                file=rel_path,
                line=line_no,
                severity="error",
                rule_id="SPEC_FIELD_MISSING",
                message="`spec` contract requires a `signs[]` list documenting sign conventions.",
            )
        )
    else:
        for idx, entry in enumerate(signs):
            convention = entry.get("convention") if isinstance(entry, dict) else None
            name = entry.get("name") if isinstance(entry, dict) else None
            quantity = entry.get("quantity") if isinstance(entry, dict) else None
            has_label = (isinstance(name, str) and name.strip()) or (
                isinstance(quantity, str) and quantity.strip()
            )
            if not isinstance(entry, dict) or not isinstance(convention, str) or not convention.strip() or not has_label:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="SPEC_FIELD_MISSING",
                        message=(
                            f"`signs[{idx}]` must be an object with non-empty `convention` and "
                            "non-empty `name` or `quantity`."
                        ),
                    )
                )
        if signs == [] and _document_has_sign_cues(lexed):
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="warning",
                    rule_id="SPEC_SIGNS_EMPTY",
                    message="Document prose uses signed or directional convention cues, but `signs[]` is empty.",
                )
            )

    acceptance = obj.get("acceptance")
    if not isinstance(acceptance, list) or not acceptance:
        findings.append(
            Finding(
                file=rel_path,
                line=line_no,
                severity="error",
                rule_id="SPEC_FIELD_MISSING",
                message="`spec` contract requires a non-empty `acceptance[]` list of `{id, criterion}` gates.",
            )
        )
    else:
        for idx, gate in enumerate(acceptance):
            if not isinstance(gate, dict) or not gate.get("id") or not gate.get("criterion"):
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="SPEC_FIELD_MISSING",
                        message=f"`acceptance[{idx}]` must define non-empty `id` and `criterion`.",
                    )
                )
                continue
            if "test" not in gate:
                continue
            test_val = gate.get("test")
            if not isinstance(test_val, str) or not test_val.strip():
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="SPEC_FIELD_MISSING",
                        message=f"`acceptance[{idx}].test` must be a non-empty string when present.",
                    )
                )
                continue
            raw_tokens = test_val.strip().split()
            path_candidates: list[str] = []
            if len(raw_tokens) == 1:
                cand = raw_tokens[0].split("::", 1)[0]
                if (
                    "/" in cand
                    or "\\" in cand
                    or Path(cand).suffix.lower() in _TEST_PATH_SUFFIXES
                ):
                    path_candidates.append(cand)
            else:
                for tok in raw_tokens[1:]:
                    if tok.startswith("-"):
                        continue
                    cand = tok.split("::", 1)[0]
                    if Path(cand).suffix.lower() in _TEST_PATH_SUFFIXES:
                        path_candidates.append(cand)
            for path_part in path_candidates:
                target = _resolve_inside_root(resolved_root, path_part)
                if target is None or not target.is_file():
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=line_no,
                            severity="error",
                            rule_id="CONTRACT_MISSING_TEST",
                            message=f"Acceptance test path `{path_part}` does not resolve to a file inside repository root.",
                        )
                    )

    tensors = obj.get("tensors")
    if tensors is not None:
        if not isinstance(tensors, list):
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="SPEC_FIELD_MISSING",
                    message="Optional `tensors[]` must be a list of `{name, shape, dtype, code}` objects.",
                )
            )
        else:
            for idx, tensor in enumerate(tensors):
                if (
                    not isinstance(tensor, dict)
                    or not tensor.get("name")
                    or not tensor.get("shape")
                    or not tensor.get("dtype")
                    or not tensor.get("code")
                ):
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=line_no,
                            severity="error",
                            rule_id="SPEC_FIELD_MISSING",
                            message=f"`tensors[{idx}]` must define non-empty `name`, `shape`, `dtype`, and `code`.",
                        )
                    )
                    continue
                tensor_name = str(tensor["name"])
                if not _document_mentions_name(lexed, tensor_name):
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=line_no,
                            severity="warning",
                            rule_id="CONTRACT_TENSOR_UNMENTIONED",
                            message=f"Tensor `{tensor_name}` is declared in the contract but never mentioned in prose or display math.",
                        )
                    )

    signals = obj.get("signals")
    if signals is not None:
        if not isinstance(signals, list):
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="SPEC_FIELD_MISSING",
                    message="Optional `signals[]` must be a list of `{name, width, direction, code}` objects.",
                )
            )
        else:
            for idx, signal in enumerate(signals):
                width = signal.get("width") if isinstance(signal, dict) else None
                width_ok = (isinstance(width, str) and width.strip()) or (
                    isinstance(width, int) and not isinstance(width, bool) and width > 0
                )
                if (
                    not isinstance(signal, dict)
                    or not isinstance(signal.get("name"), str)
                    or not str(signal.get("name")).strip()
                    or not width_ok
                    or not isinstance(signal.get("direction"), str)
                    or not str(signal.get("direction")).strip()
                    or not isinstance(signal.get("code"), str)
                    or not str(signal.get("code")).strip()
                ):
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=line_no,
                            severity="error",
                            rule_id="SPEC_FIELD_MISSING",
                            message=f"`signals[{idx}]` must define non-empty `name`, `width`, `direction`, and `code`.",
                        )
                    )
                    continue
                code = str(signal["code"]).strip()
                if bound_stripped_texts and not _appears_in_bound_texts(bound_stripped_texts, code):
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=line_no,
                            severity="error",
                            rule_id="CONTRACT_MISSING_SIGNAL",
                            message=f"Signal code `{code}` does not appear in any bound module.",
                        )
                    )

    ports = obj.get("ports")
    if ports is not None:
        if not isinstance(ports, list):
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="SPEC_FIELD_MISSING",
                    message="Optional `ports[]` must be a list of `{name, unit, code}` objects.",
                )
            )
        else:
            for idx, port in enumerate(ports):
                if (
                    not isinstance(port, dict)
                    or not isinstance(port.get("name"), str)
                    or not str(port.get("name")).strip()
                    or not isinstance(port.get("unit"), str)
                    or not str(port.get("unit")).strip()
                    or not isinstance(port.get("code"), str)
                    or not str(port.get("code")).strip()
                ):
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=line_no,
                            severity="error",
                            rule_id="SPEC_FIELD_MISSING",
                            message=f"`ports[{idx}]` must define non-empty `name`, `unit`, and `code`.",
                        )
                    )
                    continue
                code = str(port["code"]).strip()
                if bound_stripped_texts and not _appears_in_bound_texts(bound_stripped_texts, code):
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=line_no,
                            severity="error",
                            rule_id="CONTRACT_MISSING_PORT",
                            message=f"Port code `{code}` does not appear in any bound module.",
                        )
                    )

    _validate_artifacts(
        obj,
        rel_path=rel_path,
        line_no=line_no,
        resolved_root=resolved_root,
        findings=findings,
        tier="manuscript",
    )
    _validate_results(obj, rel_path=rel_path, line_no=line_no, resolved_root=resolved_root, findings=findings)


def _validate_theory_fields(
    obj: dict[str, Any],
    *,
    rel_path: str,
    line_no: int,
    findings: list[Finding],
) -> None:
    authority = obj.get("authority")
    if authority == "executable":
        findings.append(
            Finding(
                file=rel_path,
                line=line_no,
                severity="error",
                rule_id="THEORY_EXECUTABLE_AUTHORITY",
                message="`theory` tier cannot declare `\"authority\": \"executable\"` (use `\"theory\"`).",
            )
        )
    elif authority != "theory":
        findings.append(
            Finding(
                file=rel_path,
                line=line_no,
                severity="error",
                rule_id="INVALID_AUTHORITY",
                message=f"`theory` tier requires `\"authority\": \"theory\"`; got {authority!r}.",
            )
        )
    conv = obj.get("conventions")
    has_units = isinstance(conv, dict) and bool(conv.get("units") or conv.get("units_or_domain"))
    required_rest = ("exact_identities", "approximations", "failure_regimes")
    if not isinstance(conv, dict) or not has_units or not all(conv.get(k) for k in required_rest):
        findings.append(
            Finding(
                file=rel_path,
                line=line_no,
                severity="error",
                rule_id="THEORY_CONVENTIONS_MISSING",
                message=(
                    "`theory` contract requires `conventions` with non-empty `units` or "
                    "`units_or_domain`, plus `exact_identities`, `approximations`, and `failure_regimes`."
                ),
            )
        )


def check_contract(
    lexed: LexedDoc,
    *,
    rel_path: str,
    repo_root: Path,
    tier_override: str | None = None,
    require_docs_tier: bool = False,
) -> tuple[str | None, str, list[Finding], dict[str, Any] | None]:
    """Validate document tier and `amc-spec` JSON contract fence."""
    findings: list[Finding] = []

    spec_fences = [f for f in lexed.fences if f.lang == _FENCE_LANG]
    html_comments = lexed.html_meta_comments

    if spec_fences and html_comments:
        findings.append(
            Finding(
                file=rel_path,
                line=html_comments[0][0],
                severity="error",
                rule_id="CONFLICTING_METADATA",
                message="Both `amc-spec` JSON fence and `<!-- amc-doc: ... -->` comment exist; use ONLY a column-0 `amc-spec` fence.",
            )
        )
    elif html_comments and not spec_fences:
        findings.append(
            Finding(
                file=rel_path,
                line=html_comments[0][0],
                severity="error",
                rule_id="UNSUPPORTED_COMMENT_METADATA",
                message="HTML comment metadata `<!-- amc-doc: ... -->` is not accepted; declare metadata in a column-0 `amc-spec` JSON fence.",
            )
        )

    if len(spec_fences) > 1:
        findings.append(
            Finding(
                file=rel_path,
                line=spec_fences[1].start_line,
                severity="error",
                rule_id="DUPLICATE_SPEC_FENCE",
                message=f"Found {len(spec_fences)} `amc-spec` fences; at most one is allowed per document.",
            )
        )

    if spec_fences:
        fence = spec_fences[0]
        if fence.indent != 0:
            findings.append(
                Finding(
                    file=rel_path,
                    line=fence.start_line,
                    severity="error",
                    rule_id="INDENTED_SPEC_FENCE",
                    message="`amc-spec` fence must start at column 0.",
                )
            )
        try:
            obj = json.loads(fence.content)
        except json.JSONDecodeError as exc:
            findings.append(
                Finding(
                    file=rel_path,
                    line=fence.start_line,
                    severity="error",
                    rule_id="INVALID_SPEC_JSON",
                    message=f"Invalid JSON inside `amc-spec` fence: {exc.msg} (line {exc.lineno}, col {exc.colno}).",
                )
            )
            return tier_override if tier_override and tier_override != "auto" else None, "fence", findings, None

        if not isinstance(obj, dict):
            findings.append(
                Finding(
                    file=rel_path,
                    line=fence.start_line,
                    severity="error",
                    rule_id="INVALID_SPEC_JSON",
                    message="`amc-spec` fence must decode to a JSON object.",
                )
            )
            return None, "fence", findings, None

        if obj.get("schema") != EXPECTED_SCHEMA:
            findings.append(
                Finding(
                    file=rel_path,
                    line=fence.start_line,
                    severity="error",
                    rule_id="INVALID_SPEC_SCHEMA",
                    message=f"`amc-spec` requires `\"schema\": \"{EXPECTED_SCHEMA}\"`; got {obj.get('schema')!r}.",
                )
            )

        tier = obj.get("tier")
        if tier not in VALID_TIERS:
            findings.append(
                Finding(
                    file=rel_path,
                    line=fence.start_line,
                    severity="error",
                    rule_id="INVALID_TIER",
                    message=f"Invalid `tier`: {tier!r}; must be one of {sorted(VALID_TIERS)}.",
                )
            )
            return None, "fence", findings, obj

        if tier == "note":
            if "authority" in obj and obj.get("authority") != "working_note":
                findings.append(
                    Finding(
                        file=rel_path,
                        line=fence.start_line,
                        severity="error",
                        rule_id="INVALID_AUTHORITY",
                        message=f"`note` tier authority, if present, must be `\"working_note\"`; got {obj.get('authority')!r}.",
                    )
                )
        elif tier == "index":
            if obj.get("authority") != "navigation":
                findings.append(
                    Finding(
                        file=rel_path,
                        line=fence.start_line,
                        severity="error",
                        rule_id="INVALID_AUTHORITY",
                        message=f"`index` tier requires `\"authority\": \"navigation\"`; got {obj.get('authority')!r}.",
                    )
                )
        elif tier == "manuscript":
            if obj.get("authority") != "manuscript":
                findings.append(
                    Finding(
                        file=rel_path,
                        line=fence.start_line,
                        severity="error",
                        rule_id="INVALID_AUTHORITY",
                        message=f"`manuscript` tier requires `\"authority\": \"manuscript\"`; got {obj.get('authority')!r}.",
                    )
                )
            _validate_manuscript_fields(
                obj,
                rel_path=rel_path,
                line_no=fence.start_line,
                repo_root=repo_root,
                findings=findings,
            )
        elif tier == "archive":
            authority = obj.get("authority")
            if authority == "executable":
                findings.append(
                    Finding(
                        file=rel_path,
                        line=fence.start_line,
                        severity="error",
                        rule_id="ARCHIVE_AUTHORITY",
                        message="`archive` tier MUST NOT declare `\"authority\": \"executable\"` (use `\"archive\"` or `\"retired\"`).",
                    )
                )
            elif authority not in {"archive", "retired"}:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=fence.start_line,
                        severity="error",
                        rule_id="INVALID_AUTHORITY",
                        message=f"`archive` tier requires `\"authority\": \"archive\"` or `\"retired\"`; got {authority!r}.",
                    )
                )
        elif tier == "theory":
            _validate_theory_fields(obj, rel_path=rel_path, line_no=fence.start_line, findings=findings)
        elif tier == "spec":
            _validate_spec_fields(
                obj,
                lexed=lexed,
                rel_path=rel_path,
                line_no=fence.start_line,
                repo_root=repo_root,
                findings=findings,
            )

        effective_tier = tier_override if (tier_override and tier_override != "auto") else tier
        source = "cli_override" if (tier_override and tier_override != "auto") else "fence"
        return effective_tier, source, findings, obj

    if tier_override and tier_override != "auto":
        return tier_override, "cli_override", findings, None

    if _is_under_docs(rel_path):
        findings.append(
            Finding(
                file=rel_path,
                line=1,
                severity="error" if require_docs_tier else "warning",
                rule_id="TIER_UNDECLARED",
                message="Document under `docs/` is missing an `amc-spec` JSON fence declaring `tier`.",
            )
        )
        return "note", "undeclared", findings, None

    return "note", "default_note", findings, None
