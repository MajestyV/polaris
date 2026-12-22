"""Offline derivation logic-chain checker: units, DAG taint, and static AST walks.

This module is 100% static and stdlib-only. It never executes user expressions
with `eval`/`exec`/`compile`, never opens network sockets, and never launches
subprocesses. Honest statuses stay inside the locked vocabulary; a clean static
walk is `struct-pass`, never a claim of mathematical truth.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
from collections import deque
from fractions import Fraction
from pathlib import Path
from typing import Any

from . import Finding, Severity
from .lex import LexedDoc

EXPECTED_DERIVATION_LEDGER_SCHEMA = "amc.derivations/v1"
DEFAULT_DERIVATION_LEDGER_RELPATH = ".amc/derivations.json"
VALID_DERIVATION_STATUSES = frozenset(
    {"undeclared", "struct-pass", "falsify-pass", "kernel-pass", "open", "fail", "stale", "skipped"}
)
VALID_STEP_KINDS = frozenset(
    {
        "axiom",
        "definition",
        "identity",
        "citation",
        "approximation",
        "limit",
        "equilibrium",
        "domain_restriction",
        "lemma",
        "theorem",
        "numerical",
    }
)
VALID_EXACTNESS = frozenset({"exact", "approximate"})
SI_AXES: tuple[str, ...] = ("M", "L", "T", "I", "Theta", "N", "J")
MAX_AST_NODES = 256
MAX_EXPONENT_ABS = 20

_SI_AXIS_SET = frozenset(SI_AXES)
_TAG_RE = re.compile(r"\\tag\{([^}]+)\}")
_NUMERIC_TAG_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$")
_STOCH_CUE_RE = re.compile(
    r"Fokker-Planck|reverse-time SDE|reverse SDE|score-based SDE|\\mathrm\{d\}\s*w",
    re.IGNORECASE,
)
_STOCH_CONV_RE = re.compile(r"Ito|Itô|Stratonovich", re.IGNORECASE)
_MATH_CONSTANTS = frozenset({"pi", "e"})
_ALLOWED_AST = (
    ast.Expression,
    ast.BinOp,
    ast.UnaryOp,
    ast.Compare,
    ast.Call,
    ast.Name,
    ast.Constant,
    ast.Load,
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.Pow,
    ast.UAdd,
    ast.USub,
    ast.Eq,
)
_DIMLESS_FUNCS = frozenset(
    {
        "exp",
        "log",
        "ln",
        "sin",
        "cos",
        "tan",
        "sinh",
        "cosh",
        "tanh",
        "erf",
        "erfc",
        "sigmoid",
        "softplus",
    }
)
_SUPPORTED_FUNCS = _DIMLESS_FUNCS | frozenset(
    {
        "sqrt",
        "abs",
        "norm",
        "diff",
        "deriv",
        "diff2",
        "grad",
        "div",
        "integ",
        "dot",
        "matmul",
        "outer",
    }
)
_LIST_FIELDS = (
    "uses_assumptions",
    "introduces_assumptions",
    "discharges_assumptions",
    "introduces_approx",
    "discharges_approx",
)

DimMap = dict[str, Fraction]


def _F(n: int | Fraction) -> Fraction:
    return n if isinstance(n, Fraction) else Fraction(n)


def _si(**kwargs: int) -> DimMap:
    return {axis: Fraction(exp) for axis, exp in kwargs.items() if exp != 0}


def _mass() -> DimMap:
    return _si(M=1)


def _length() -> DimMap:
    return _si(L=1)


def _time() -> DimMap:
    return _si(T=1)


def _current() -> DimMap:
    return _si(I=1)


def _theta() -> DimMap:
    return _si(Theta=1)


def _amount() -> DimMap:
    return _si(N=1)


def _lumen_axis() -> DimMap:
    return _si(J=1)


def _energy() -> DimMap:
    return _si(M=1, L=2, T=-2)


def _build_unit_table() -> dict[str, DimMap]:
    table: dict[str, DimMap] = {
        "1": {},
        "dimensionless": {},
        "rad": {},
        "sr": {},
    }
    for name in ("kg", "g", "mg", "ug", "ng", "Da", "amu"):
        table[name] = _mass()
    for name in ("m", "km", "cm", "mm", "um", "nm", "pm", "fm", "Angstrom", "Å", "bohr"):
        table[name] = _length()
    for name in ("s", "ms", "us", "ns", "ps", "fs", "min", "h"):
        table[name] = _time()
    for name in ("A", "kA", "mA", "uA", "nA", "pA", "fA"):
        table[name] = _current()
    for name in ("K", "mK"):
        table[name] = _theta()
    for name in ("mol", "mmol", "umol"):
        table[name] = _amount()
    table["cd"] = _lumen_axis()
    for name in ("Hz", "kHz", "MHz", "GHz", "THz"):
        table[name] = _si(T=-1)
    for name in ("N", "mN", "uN", "nN", "pN"):
        table[name] = _si(M=1, L=1, T=-2)
    for name in (
        "J",
        "kJ",
        "MJ",
        "mJ",
        "uJ",
        "nJ",
        "pJ",
        "fJ",
        "eV",
        "meV",
        "keV",
        "MeV",
        "GeV",
        "TeV",
        "Ha",
        "hartree",
        "kcal",
        "cal",
        "erg",
    ):
        table[name] = _energy()
    for name in ("W", "GW", "MW", "kW", "mW", "uW", "nW", "pW"):
        table[name] = _si(M=1, L=2, T=-3)
    for name in ("Pa", "kPa", "MPa", "GPa", "bar", "atm"):
        table[name] = _si(M=1, L=-1, T=-2)
    for name in ("C", "mC", "uC", "nC", "pC", "fC"):
        table[name] = _si(I=1, T=1)
    for name in ("V", "kV", "mV", "uV", "nV"):
        table[name] = _si(M=1, L=2, T=-3, I=-1)
    for name in ("F", "mF", "uF", "nF", "pF", "fF"):
        table[name] = _si(M=-1, L=-2, T=4, I=2)
    for name in ("Ohm", "kOhm", "MOhm", "GOhm", "mOhm"):
        table[name] = _si(M=1, L=2, T=-3, I=-2)
    for name in ("S", "mS", "uS", "nS"):
        table[name] = _si(M=-1, L=-2, T=3, I=2)
    table["Wb"] = _si(M=1, L=2, T=-2, I=-1)
    for name in ("T", "mT", "uT", "nT"):
        table[name] = _si(M=1, T=-2, I=-1)
    for name in ("H", "mH", "uH", "nH", "pH"):
        table[name] = _si(M=1, L=2, T=-2, I=-2)
    return table


_UNIT_TABLE = _build_unit_table()


def _prune(dim_map: DimMap) -> DimMap:
    return {axis: exp for axis, exp in dim_map.items() if exp != 0}


def _dim_add(left: DimMap, right: DimMap) -> DimMap:
    out = dict(left)
    for axis, exp in right.items():
        out[axis] = out.get(axis, Fraction(0)) + exp
    return _prune(out)


def _dim_sub(left: DimMap, right: DimMap) -> DimMap:
    return _dim_add(left, {axis: -exp for axis, exp in right.items()})


def _dim_scale(dim_map: DimMap, power: Fraction) -> DimMap:
    return _prune({axis: exp * power for axis, exp in dim_map.items()})


def _lookup_unit_token(token: str, custom_bases: set[str] | None) -> DimMap:
    if custom_bases and token in custom_bases:
        return {token: Fraction(1)}
    if token == "E":
        if custom_bases and "E" in custom_bases:
            return {"E": Fraction(1)}
        return dict(_energy())
    mapped = _UNIT_TABLE.get(token)
    if mapped is None:
        raise ValueError(f"Unknown or ambiguous unit token {token!r}.")
    return dict(mapped)


class _UnitParser:
    def __init__(self, text: str, custom_bases: set[str] | None) -> None:
        self.text = text
        self.custom_bases = custom_bases
        self.tokens = self._tokenize(text)
        self.i = 0

    def _tokenize(self, text: str) -> list[tuple[str, str]]:
        tokens: list[tuple[str, str]] = []
        i = 0
        n = len(text)
        while i < n:
            ch = text[i]
            if ch.isspace():
                j = i + 1
                while j < n and text[j].isspace():
                    j += 1
                tokens.append(("WS", text[i:j]))
                i = j
                continue
            if text.startswith("**", i):
                tokens.append(("POW", "**"))
                i += 2
                continue
            if ch in "*·/^()":
                kind = {"*": "MUL", "·": "MUL", "/": "DIV", "^": "POW", "(": "LP", ")": "RP"}[ch]
                tokens.append((kind, ch))
                i += 1
                continue
            if ch in "+-" or ch.isdigit():
                j = i + 1 if ch in "+-" else i
                if j >= n or not text[j].isdigit():
                    raise ValueError(f"Invalid unit expression near {text[i:]!r}.")
                while j < n and text[j].isdigit():
                    j += 1
                tokens.append(("INT", text[i:j]))
                i = j
                continue
            if ch == "Å" or ch.isalpha() or ch == "_":
                j = i + 1
                while j < n and (text[j].isalnum() or text[j] == "_"):
                    j += 1
                tokens.append(("ID", text[i:j]))
                i = j
                continue
            raise ValueError(f"Invalid character {ch!r} in unit expression.")
        tokens.append(("EOF", ""))
        return tokens

    def _peek(self) -> tuple[str, str]:
        return self.tokens[self.i]

    def _skip_ws(self) -> bool:
        saw = False
        while self._peek()[0] == "WS":
            saw = True
            self.i += 1
        return saw

    def parse(self) -> DimMap:
        self._skip_ws()
        if self._peek()[0] == "EOF":
            raise ValueError("Unit expression is empty.")
        value = self._parse_div()
        self._skip_ws()
        if self._peek()[0] != "EOF":
            raise ValueError(f"Unexpected trailing unit input {self._peek()[1]!r}.")
        return _prune(value)

    def _parse_div(self) -> DimMap:
        left = self._parse_mul()
        while True:
            self._skip_ws()
            if self._peek()[0] != "DIV":
                break
            self.i += 1
            right = self._parse_mul()
            left = _dim_sub(left, right)
        return left

    def _starts_atom(self) -> bool:
        return self._peek()[0] in {"ID", "INT", "LP"}

    def _parse_mul(self) -> DimMap:
        left = self._parse_pow()
        while True:
            saw_ws = self._skip_ws()
            kind = self._peek()[0]
            if kind == "MUL":
                self.i += 1
                right = self._parse_pow()
                left = _dim_add(left, right)
                continue
            if saw_ws and self._starts_atom():
                right = self._parse_pow()
                left = _dim_add(left, right)
                continue
            if kind in {"ID", "LP"}:
                right = self._parse_pow()
                left = _dim_add(left, right)
                continue
            break
        return left

    def _parse_pow(self) -> DimMap:
        base = self._parse_atom()
        self._skip_ws()
        if self._peek()[0] != "POW":
            return base
        self.i += 1
        power = self._parse_exponent()
        if abs(power) > MAX_EXPONENT_ABS:
            raise ValueError(f"Unit exponent magnitude exceeds {MAX_EXPONENT_ABS}.")
        return _dim_scale(base, power)

    def _parse_exponent(self) -> Fraction:
        self._skip_ws()
        kind, raw = self._peek()
        if kind == "INT":
            self.i += 1
            return Fraction(int(raw))
        if kind == "LP":
            self.i += 1
            self._skip_ws()
            if self._peek()[0] != "INT":
                raise ValueError("Parenthesized unit exponent must be a rational a/b.")
            numer = int(self._peek()[1])
            self.i += 1
            self._skip_ws()
            if self._peek()[0] != "DIV":
                raise ValueError("Parenthesized unit exponent must be a rational a/b.")
            self.i += 1
            self._skip_ws()
            if self._peek()[0] != "INT":
                raise ValueError("Parenthesized unit exponent must be a rational a/b.")
            denom = int(self._peek()[1])
            self.i += 1
            if denom == 0:
                raise ValueError("Unit exponent denominator must be non-zero.")
            self._skip_ws()
            if self._peek()[0] != "RP":
                raise ValueError("Unclosed parenthesized unit exponent.")
            self.i += 1
            return Fraction(numer, denom)
        raise ValueError("Unit exponent must be a signed integer or parenthesized rational.")

    def _parse_atom(self) -> DimMap:
        self._skip_ws()
        kind, raw = self._peek()
        if kind == "LP":
            self.i += 1
            inner = self._parse_div()
            self._skip_ws()
            if self._peek()[0] != "RP":
                raise ValueError("Unclosed parenthesis in unit expression.")
            self.i += 1
            return inner
        if kind == "INT":
            if raw != "1":
                raise ValueError(f"Only dimensionless literal `1` is allowed in unit expressions, got {raw!r}.")
            self.i += 1
            return {}
        if kind == "ID":
            self.i += 1
            return _lookup_unit_token(raw, self.custom_bases)
        raise ValueError(f"Expected a unit token, got {raw!r}.")


def compile_unit_expr(unit_str: str, *, custom_bases: set[str] | None = None) -> dict[str, Fraction]:
    """Compile a human-readable unit expression into a dimension map."""
    if not isinstance(unit_str, str):
        raise ValueError("Unit expression must be a string.")
    return _UnitParser(unit_str.strip(), custom_bases).parse()


def dim_map_to_si_tuple(dim_map: dict[str, Fraction]) -> tuple[int | Fraction, ...] | None:
    """Return the SI 7-tuple, or None when custom non-SI axes are present."""
    if any(axis not in _SI_AXIS_SET for axis in dim_map):
        return None
    out: list[int | Fraction] = []
    for axis in SI_AXES:
        exp = dim_map.get(axis, Fraction(0))
        if not isinstance(exp, Fraction):
            exp = Fraction(exp)
        out.append(int(exp) if exp.denominator == 1 else exp)
    return tuple(out)


def compile_si_tuple(unit_str: str) -> tuple[int | Fraction, ...]:
    """Compile a unit string to an SI 7-tuple, raising on custom axes."""
    compiled = compile_unit_expr(unit_str)
    si_tuple = dim_map_to_si_tuple(compiled)
    if si_tuple is None:
        raise ValueError(f"Unit {unit_str!r} contains non-SI custom axes.")
    return si_tuple


def sha256_lf(text: str) -> str:
    """SHA-256 hex digest after normalizing newlines to LF."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def canonical_json(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def extract_tagged_display_blocks(lexed: LexedDoc) -> dict[str, str]:
    """Map `\\tag{...}` labels to normalized display-equation bodies."""
    tagged: dict[str, str] = {}
    for block in lexed.display_blocks:
        match = _TAG_RE.search(block.expr)
        if not match:
            continue
        tag = match.group(1)
        tagged[tag] = block.expr.replace("\r\n", "\n").replace("\r", "\n").strip()
    return tagged


def _posix_rel(path: Path, repo_root: Path) -> str | None:
    try:
        resolved = path.resolve()
        root = repo_root.resolve()
        return resolved.relative_to(root).as_posix()
    except (OSError, ValueError):
        return None


def _normalize_relpath(value: str) -> str:
    return value.replace("\\", "/").lstrip("./")


def compute_document_hashes(
    lexed: LexedDoc,
    contract_obj: dict[str, Any] | None,
    *,
    repo_root: Path | None = None,
) -> dict[str, Any]:
    """Compute document, equation, expression, and sidecar hashes."""
    derivation = contract_obj.get("derivation") if isinstance(contract_obj, dict) else None
    tagged = extract_tagged_display_blocks(lexed)
    eq_hashes: dict[str, str] = {}
    expr_hashes: dict[str, str] = {}
    sidecar_path: str | None = None
    sidecar_sha256: str | None = None

    if isinstance(derivation, dict):
        steps = derivation.get("steps")
        if isinstance(steps, list):
            for step in steps:
                if not isinstance(step, dict):
                    continue
                tag = step.get("tag")
                if isinstance(tag, str) and tag in tagged:
                    eq_hashes[tag] = sha256_lf(tagged[tag])
                step_id = step.get("id")
                if isinstance(step_id, str) and any(key in step for key in ("expr", "lhs", "rhs")):
                    expr_hashes[step_id] = sha256_lf(
                        canonical_json(
                            {"expr": step.get("expr"), "lhs": step.get("lhs"), "rhs": step.get("rhs")}
                        )
                    )
        raw_sidecar = derivation.get("sidecar")
        if isinstance(raw_sidecar, str) and raw_sidecar.strip():
            sidecar_path = _normalize_relpath(raw_sidecar.strip())
            if repo_root is not None:
                candidate = Path(raw_sidecar)
                if not candidate.is_absolute():
                    candidate = Path(repo_root) / candidate
                rel = _posix_rel(candidate, Path(repo_root))
                if rel is not None and candidate.is_file():
                    sidecar_path = rel
                    try:
                        sidecar_sha256 = sha256_lf(candidate.read_text(encoding="utf-8"))
                    except (OSError, UnicodeDecodeError):
                        sidecar_sha256 = None

    return {
        "file_sha256": sha256_lf(lexed.raw_text),
        "eq_hashes": eq_hashes,
        "expr_hashes": expr_hashes,
        "sidecar_path": sidecar_path,
        "sidecar_sha256": sidecar_sha256,
    }


def _invalid_ledger_finding(file_label: str, message: str) -> Finding:
    return Finding(
        file=file_label,
        line=1,
        severity="error",
        rule_id="INVALID_DERIVATION_LEDGER",
        message=message,
    )


def load_derivation_ledger(
    repo_root: Path,
    derivations_path: str | Path | None = None,
) -> tuple[dict[str, Any] | None, list[Finding]]:
    """Load `.amc/derivations.json` when present.

    A missing default path is silent. An explicit missing path, invalid JSON, or
    schema mismatch emits `INVALID_DERIVATION_LEDGER`.
    """
    explicit = derivations_path is not None
    root = Path(repo_root)
    path = Path(derivations_path) if explicit else root / DEFAULT_DERIVATION_LEDGER_RELPATH
    if not path.is_absolute():
        path = root / path
    try:
        file_label = path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        file_label = path.as_posix()

    if not path.is_file():
        if explicit:
            return None, [
                _invalid_ledger_finding(
                    file_label,
                    f"Derivation ledger path does not exist: `{path.as_posix()}`.",
                )
            ]
        return None, []

    try:
        raw = path.read_text(encoding="utf-8")
        payload = json.loads(raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, [
            _invalid_ledger_finding(
                file_label,
                f"Derivation ledger is not valid UTF-8 JSON ({exc}).",
            )
        ]

    if not isinstance(payload, dict):
        return None, [
            _invalid_ledger_finding(file_label, "Derivation ledger root must be a JSON object.")
        ]
    if payload.get("schema") != EXPECTED_DERIVATION_LEDGER_SCHEMA:
        return None, [
            _invalid_ledger_finding(
                file_label,
                f"Derivation ledger schema must be `{EXPECTED_DERIVATION_LEDGER_SCHEMA}`.",
            )
        ]
    records = payload.get("records")
    if not isinstance(records, list) or any(not isinstance(item, dict) for item in records):
        return None, [
            _invalid_ledger_finding(
                file_label,
                "Derivation ledger `records` must be a list of objects.",
            )
        ]
    return payload, []


def match_derivation_record(rel_path: str, ledger: dict[str, Any] | None) -> dict[str, Any] | None:
    """Return the ledger record whose `file` matches `rel_path`."""
    if not ledger:
        return None
    want = _normalize_relpath(rel_path)
    for record in ledger.get("records", []):
        if not isinstance(record, dict):
            continue
        file_value = record.get("file")
        if isinstance(file_value, str) and _normalize_relpath(file_value) == want:
            return record
    return None


def _finding(
    rel_path: str,
    line: int,
    rule_id: str,
    message: str,
    severity: Severity = "error",
) -> Finding:
    return Finding(file=rel_path, line=line, severity=severity, rule_id=rule_id, message=message)


def _spec_line(lexed: LexedDoc) -> int:
    for fence in lexed.fences:
        if fence.lang == "amc-spec":
            return fence.start_line
    return 1


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float, Fraction)) and not isinstance(value, bool)


def _frac_tuple(values: tuple[Any, ...] | list[Any]) -> tuple[Fraction, ...]:
    return tuple(Fraction(v) for v in values)


def _si_equal(left: tuple[int | Fraction, ...] | None, right: tuple[Fraction, ...]) -> bool:
    if left is None or len(left) != 7 or len(right) != 7:
        return False
    return all(Fraction(a) == b for a, b in zip(left, right))


def _as_str_list(value: Any) -> list[str] | None:
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        return None
    return list(value)


def _numeric_tag(tag: Any) -> float | None:
    if not isinstance(tag, str) or not _NUMERIC_TAG_RE.fullmatch(tag.strip()):
        return None
    try:
        return float(tag.strip())
    except ValueError:
        return None


def _topo_kahn(nodes: list[str], deps: dict[str, list[str]]) -> tuple[list[str], bool]:
    indegree = {node: 0 for node in nodes}
    children: dict[str, list[str]] = {node: [] for node in nodes}
    node_set = set(nodes)
    for node in nodes:
        for pred in deps.get(node, []):
            if pred not in node_set:
                continue
            indegree[node] += 1
            children[pred].append(node)
    queue = deque(sorted(node for node, deg in indegree.items() if deg == 0))
    order: list[str] = []
    while queue:
        node = queue.popleft()
        order.append(node)
        for child in children[node]:
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
    return order, len(order) == len(nodes)


def _count_ast_nodes(tree: ast.AST) -> int:
    return sum(1 for _ in ast.walk(tree))


def _const_number(node: ast.AST) -> Fraction | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return Fraction(str(node.value)) if isinstance(node.value, float) else Fraction(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        inner = _const_number(node.operand)
        if inner is None:
            return None
        return inner if isinstance(node.op, ast.UAdd) else -inner
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
        left = _const_number(node.left)
        right = _const_number(node.right)
        if left is None or right is None:
            return None
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if right == 0:
            return None
        return left / right
    return None


class _ExprError(Exception):
    def __init__(self, rule_id: str, message: str) -> None:
        super().__init__(message)
        self.rule_id = rule_id
        self.message = message


def _validate_ast_shape(tree: ast.AST) -> None:
    if _count_ast_nodes(tree) > MAX_AST_NODES:
        raise _ExprError("DERIVATION_EXPR_UNSAFE", f"Expression AST exceeds {MAX_AST_NODES} nodes.")
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED_AST):
            raise _ExprError(
                "DERIVATION_EXPR_UNSAFE",
                f"Disallowed AST node {type(node).__name__} in derivation expression.",
            )
        if isinstance(node, ast.Call):
            if node.keywords or not isinstance(node.func, ast.Name):
                raise _ExprError("DERIVATION_EXPR_UNSAFE", "Calls must be simple named functions without keywords.")
        if isinstance(node, ast.Compare):
            if len(node.ops) != 1 or not isinstance(node.ops[0], ast.Eq) or len(node.comparators) != 1:
                raise _ExprError("DERIVATION_EXPR_UNSAFE", "Comparisons must be a single equality.")
        if isinstance(node, ast.Constant) and (
            isinstance(node.value, bool) or not isinstance(node.value, (int, float))
        ):
            raise _ExprError("DERIVATION_EXPR_UNSAFE", "Only numeric constants are allowed.")
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
            power = _const_number(node.right)
            if power is None or abs(power) > MAX_EXPONENT_ABS:
                raise _ExprError(
                    "DERIVATION_EXPR_UNSAFE",
                    f"Exponent must be a constant with absolute value <= {MAX_EXPONENT_ABS}.",
                )


def _parse_expr(source: str) -> ast.AST:
    try:
        tree = ast.parse(source, mode="eval")
    except SyntaxError as exc:
        raise _ExprError("DERIVATION_EXPR_UNSAFE", f"Expression is not valid syntax ({exc.msg}).") from exc
    _validate_ast_shape(tree)
    return tree


def _walk_dims(
    node: ast.AST,
    symbols: dict[str, dict[str, Any]],
) -> tuple[DimMap, int]:
    if isinstance(node, ast.Expression):
        return _walk_dims(node.body, symbols)
    if isinstance(node, ast.Constant):
        return {}, 0
    if isinstance(node, ast.Name):
        if node.id in _MATH_CONSTANTS:
            return {}, 0
        info = symbols.get(node.id)
        if info is None:
            raise _ExprError("DERIVATION_UNKNOWN_SYMBOL", f"Unknown identifier `{node.id}`.")
        return dict(info["dims"]), int(info["rank"])
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        return _walk_dims(node.operand, symbols)
    if isinstance(node, ast.BinOp):
        left_d, left_r = _walk_dims(node.left, symbols)
        right_d, right_r = _walk_dims(node.right, symbols)
        if isinstance(node.op, (ast.Add, ast.Sub)):
            if left_d != right_d:
                raise _ExprError("DERIVATION_DIM_MISMATCH", "Addition/subtraction operands must share dimensions.")
            if left_r != right_r:
                raise _ExprError("DERIVATION_RANK_MISMATCH", "Addition/subtraction operands must share rank.")
            return left_d, left_r
        if isinstance(node.op, ast.Mult):
            if left_r != 0 and right_r != 0:
                raise _ExprError(
                    "DERIVATION_RANK_MISMATCH",
                    "Non-scalar multiplication requires `dot`, `matmul`, or `outer`.",
                )
            return _dim_add(left_d, right_d), max(left_r, right_r)
        if isinstance(node.op, ast.Div):
            if right_r != 0:
                raise _ExprError("DERIVATION_RANK_MISMATCH", "Division denominator must be rank 0.")
            return _dim_sub(left_d, right_d), left_r
        if isinstance(node.op, ast.Pow):
            if left_r != 0:
                raise _ExprError("DERIVATION_RANK_MISMATCH", "Power base must be rank 0.")
            power = _const_number(node.right)
            if power is None or abs(power) > MAX_EXPONENT_ABS:
                raise _ExprError("DERIVATION_EXPR_UNSAFE", "Exponent must be a bounded constant.")
            return _dim_scale(left_d, power), 0
        raise _ExprError("DERIVATION_EXPR_UNSAFE", f"Unsupported binary operator {type(node.op).__name__}.")
    if isinstance(node, ast.Compare):
        left_d, left_r = _walk_dims(node.left, symbols)
        right_d, right_r = _walk_dims(node.comparators[0], symbols)
        if left_d != right_d:
            raise _ExprError("DERIVATION_DIM_MISMATCH", "Equality sides must share dimensions.")
        if left_r != right_r:
            raise _ExprError("DERIVATION_RANK_MISMATCH", "Equality sides must share rank.")
        return left_d, left_r
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        name = node.func.id
        if name not in _SUPPORTED_FUNCS:
            raise _ExprError("DERIVATION_EXPR_UNSAFE", f"Unsupported function `{name}`.")
        args = node.args
        if name in _DIMLESS_FUNCS:
            if len(args) != 1:
                raise _ExprError("DERIVATION_EXPR_UNSAFE", f"`{name}` expects one argument.")
            dims, rank = _walk_dims(args[0], symbols)
            if dims:
                raise _ExprError("DERIVATION_DIM_MISMATCH", f"`{name}` requires a dimensionless argument.")
            if rank != 0:
                raise _ExprError("DERIVATION_RANK_MISMATCH", f"`{name}` requires a scalar argument.")
            return {}, 0
        if name == "sqrt":
            if len(args) != 1:
                raise _ExprError("DERIVATION_EXPR_UNSAFE", "`sqrt` expects one argument.")
            dims, rank = _walk_dims(args[0], symbols)
            if rank != 0:
                raise _ExprError("DERIVATION_RANK_MISMATCH", "`sqrt` requires a scalar argument.")
            return _dim_scale(dims, Fraction(1, 2)), 0
        if name == "abs":
            if len(args) != 1:
                raise _ExprError("DERIVATION_EXPR_UNSAFE", "`abs` expects one argument.")
            dims, rank = _walk_dims(args[0], symbols)
            if rank != 0:
                raise _ExprError("DERIVATION_RANK_MISMATCH", "`abs` requires a scalar argument.")
            return dims, 0
        if name == "norm":
            if len(args) != 1:
                raise _ExprError("DERIVATION_EXPR_UNSAFE", "`norm` expects one argument.")
            dims, _rank = _walk_dims(args[0], symbols)
            return dims, 0
        if name in {"diff", "deriv", "grad", "integ", "div", "diff2"}:
            if len(args) != 2:
                raise _ExprError("DERIVATION_EXPR_UNSAFE", f"`{name}` expects two arguments.")
            f_d, f_r = _walk_dims(args[0], symbols)
            x_d, x_r = _walk_dims(args[1], symbols)
            if name in {"diff", "deriv", "grad"}:
                return _dim_sub(f_d, x_d), f_r + x_r
            if name == "diff2":
                if x_r != 0:
                    raise _ExprError("DERIVATION_RANK_MISMATCH", "`diff2` requires a scalar variable.")
                return _dim_sub(f_d, _dim_scale(x_d, Fraction(2))), f_r
            if name == "integ":
                return _dim_add(f_d, x_d), f_r
            if x_r == 0:
                return _dim_sub(f_d, x_d), f_r
            if f_r < x_r:
                raise _ExprError("DERIVATION_RANK_MISMATCH", "`div` requires rank(F) >= rank(x).")
            return _dim_sub(f_d, x_d), f_r - x_r
        if name in {"dot", "matmul", "outer"}:
            if len(args) != 2:
                raise _ExprError("DERIVATION_EXPR_UNSAFE", f"`{name}` expects two arguments.")
            a_d, a_r = _walk_dims(args[0], symbols)
            b_d, b_r = _walk_dims(args[1], symbols)
            dims = _dim_add(a_d, b_d)
            if name == "dot":
                if a_r < 1 or b_r < 1:
                    raise _ExprError("DERIVATION_RANK_MISMATCH", "`dot` requires rank >= 1 on both arguments.")
                return dims, max(0, a_r + b_r - 2)
            if name == "matmul":
                if a_r < 2 or b_r < 1:
                    raise _ExprError("DERIVATION_RANK_MISMATCH", "`matmul` requires rank(a) >= 2 and rank(b) >= 1.")
                return dims, a_r + b_r - 2
            return dims, a_r + b_r
        raise _ExprError("DERIVATION_EXPR_UNSAFE", f"Unsupported function `{name}`.")
    raise _ExprError("DERIVATION_EXPR_UNSAFE", f"Unsupported expression node {type(node).__name__}.")


def _check_step_expr(
    step: dict[str, Any],
    symbols: dict[str, dict[str, Any]],
    rel_path: str,
    line: int,
    findings: list[Finding],
) -> None:
    lhs = step.get("lhs")
    rhs = step.get("rhs")
    expr = step.get("expr")
    try:
        if isinstance(lhs, str) and isinstance(rhs, str):
            left_tree = _parse_expr(lhs)
            right_tree = _parse_expr(rhs)
            left_d, left_r = _walk_dims(left_tree, symbols)
            right_d, right_r = _walk_dims(right_tree, symbols)
            if left_d != right_d:
                findings.append(
                    _finding(rel_path, line, "DERIVATION_DIM_MISMATCH", f"Step `{step.get('id')}` lhs/rhs dimensions differ.")
                )
            if left_r != right_r:
                findings.append(
                    _finding(rel_path, line, "DERIVATION_RANK_MISMATCH", f"Step `{step.get('id')}` lhs/rhs ranks differ.")
                )
        elif isinstance(lhs, str):
            _walk_dims(_parse_expr(lhs), symbols)
        elif isinstance(rhs, str):
            _walk_dims(_parse_expr(rhs), symbols)
        if isinstance(expr, str) and expr.strip():
            _walk_dims(_parse_expr(expr), symbols)
    except _ExprError as exc:
        findings.append(_finding(rel_path, line, exc.rule_id, f"Step `{step.get('id')}`: {exc.message}"))


def _collect_custom_bases(contract_obj: dict[str, Any] | None) -> set[str]:
    if not isinstance(contract_obj, dict):
        return set()
    conventions = contract_obj.get("conventions")
    if not isinstance(conventions, dict):
        return set()
    natural = conventions.get("natural_units")
    if not isinstance(natural, list):
        return set()
    return {item for item in natural if isinstance(item, str) and item}


def _convention_blob(contract_obj: dict[str, Any] | None) -> str:
    parts: list[str] = []
    if not isinstance(contract_obj, dict):
        return ""
    conventions = contract_obj.get("conventions")
    if isinstance(conventions, dict):
        parts.append(json.dumps(conventions, ensure_ascii=False))
    elif isinstance(conventions, str):
        parts.append(conventions)
    assumptions = contract_obj.get("assumptions")
    if isinstance(assumptions, list):
        for item in assumptions:
            if isinstance(item, dict):
                for key in ("text", "statement", "kind"):
                    value = item.get(key)
                    if isinstance(value, str):
                        parts.append(value)
    return "\n".join(parts)


def check_derivation(
    lexed: LexedDoc,
    *,
    rel_path: str,
    tier: str | None,
    contract_obj: dict[str, Any] | None,
    repo_root: Path,
    ledger: dict[str, Any] | None = None,
    require_derivation_chain: bool = False,
    require_verified_derivations: bool = False,
) -> tuple[list[Finding], dict[str, Any]]:
    """Run L0 DAG/taint checks and L1 static dimensional/rank walks."""
    line = _spec_line(lexed)
    findings: list[Finding] = []
    derivation = contract_obj.get("derivation") if isinstance(contract_obj, dict) else None

    empty_stats = {
        "status": "undeclared",
        "steps": 0,
        "claims": 0,
        "active_assumptions_by_step": {},
        "active_approx_by_step": {},
        "open_obligations": [],
        "hashes": compute_document_hashes(lexed, contract_obj, repo_root=repo_root),
    }

    if derivation is None:
        if tier == "theory" and require_derivation_chain:
            findings.append(
                _finding(
                    rel_path,
                    line,
                    "DERIVATION_CHAIN_MISSING",
                    "Theory document requires a `derivation` object with a non-empty `steps` list.",
                )
            )
            empty_stats["status"] = "fail"
            return findings, empty_stats
        return [], empty_stats

    if not isinstance(derivation, dict) or not isinstance(derivation.get("steps"), list) or not derivation.get("steps"):
        findings.append(
            _finding(
                rel_path,
                line,
                "DERIVATION_SCHEMA_INVALID",
                "`derivation` must be an object with a non-empty `steps` list.",
            )
        )
        empty_stats["status"] = "fail"
        return findings, empty_stats

    custom_bases = _collect_custom_bases(contract_obj)
    symbols: dict[str, dict[str, Any]] = {}
    raw_symbols = contract_obj.get("symbols", []) if isinstance(contract_obj, dict) else []
    if raw_symbols is None:
        raw_symbols = []
    if not isinstance(raw_symbols, list):
        findings.append(_finding(rel_path, line, "DERIVATION_SCHEMA_INVALID", "`symbols` must be a list."))
        raw_symbols = []
    for entry in raw_symbols:
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) or not entry.get("name"):
            findings.append(_finding(rel_path, line, "DERIVATION_SCHEMA_INVALID", "Each symbol needs a non-empty `name`."))
            continue
        name = entry["name"]
        compiled: DimMap | None = None
        unit = entry.get("unit")
        if unit is not None:
            if not isinstance(unit, str):
                findings.append(_finding(rel_path, line, "DERIVATION_UNIT_INVALID", f"Symbol `{name}` unit must be a string."))
            else:
                try:
                    compiled = compile_unit_expr(unit, custom_bases=custom_bases or None)
                except ValueError as exc:
                    findings.append(_finding(rel_path, line, "DERIVATION_UNIT_INVALID", f"Symbol `{name}` unit: {exc}"))
        dim_decl = entry.get("dim")
        dim_tuple: tuple[Fraction, ...] | None = None
        if dim_decl is not None:
            if (
                not isinstance(dim_decl, list)
                or len(dim_decl) != 7
                or any(not _is_number(item) for item in dim_decl)
            ):
                findings.append(
                    _finding(
                        rel_path,
                        line,
                        "DERIVATION_UNIT_INVALID",
                        f"Symbol `{name}` `dim` must be a list of 7 numbers.",
                    )
                )
            else:
                dim_tuple = _frac_tuple(dim_decl)
        if compiled is not None and dim_tuple is not None:
            si_tuple = dim_map_to_si_tuple(compiled)
            if not _si_equal(si_tuple, dim_tuple):
                findings.append(
                    _finding(
                        rel_path,
                        line,
                        "DERIVATION_UNIT_MISMATCH",
                        f"Symbol `{name}` compiled unit does not match declared `dim`.",
                    )
                )
        dims: DimMap = {}
        if compiled is not None:
            dims = compiled
        elif dim_tuple is not None:
            dims = {axis: exp for axis, exp in zip(SI_AXES, dim_tuple) if exp != 0}
        rank = entry.get("rank", 0)
        if not isinstance(rank, int) or isinstance(rank, bool) or rank < 0:
            findings.append(
                _finding(rel_path, line, "DERIVATION_SCHEMA_INVALID", f"Symbol `{name}` rank must be a non-negative int.")
            )
            rank = 0
        symbols[name] = {"dims": dims, "rank": rank, "raw": entry}

    declared_assumptions: set[str] = set()
    raw_assumptions = contract_obj.get("assumptions", []) if isinstance(contract_obj, dict) else []
    if raw_assumptions is None:
        raw_assumptions = []
    if not isinstance(raw_assumptions, list):
        findings.append(_finding(rel_path, line, "DERIVATION_SCHEMA_INVALID", "`assumptions` must be a list."))
        raw_assumptions = []
    for item in raw_assumptions:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item.get("id"):
            findings.append(_finding(rel_path, line, "DERIVATION_SCHEMA_INVALID", "Each assumption needs a non-empty `id`."))
            continue
        aid = item["id"]
        if aid in declared_assumptions:
            findings.append(_finding(rel_path, line, "DERIVATION_SCHEMA_INVALID", f"Duplicate assumption id `{aid}`."))
        declared_assumptions.add(aid)

    tagged_blocks = extract_tagged_display_blocks(lexed)
    steps_raw = derivation["steps"]
    steps: dict[str, dict[str, Any]] = {}
    order_ids: list[str] = []
    for step in steps_raw:
        if not isinstance(step, dict) or not isinstance(step.get("id"), str) or not step.get("id"):
            findings.append(_finding(rel_path, line, "DERIVATION_SCHEMA_INVALID", "Each derivation step needs a non-empty `id`."))
            continue
        sid = step["id"]
        if sid in steps:
            findings.append(_finding(rel_path, line, "DERIVATION_SCHEMA_INVALID", f"Duplicate step id `{sid}`."))
            continue
        kind = step.get("kind")
        if kind not in VALID_STEP_KINDS:
            findings.append(_finding(rel_path, line, "DERIVATION_SCHEMA_INVALID", f"Step `{sid}` has invalid `kind`."))
        from_ids = step.get("from", [])
        if not isinstance(from_ids, list) or any(not isinstance(item, str) for item in from_ids):
            findings.append(_finding(rel_path, line, "DERIVATION_SCHEMA_INVALID", f"Step `{sid}` `from` must be a list of strings."))
            from_ids = []
        exactness = step.get("exactness")
        if exactness is None:
            exactness = "approximate" if kind == "approximation" else "exact"
        if exactness not in VALID_EXACTNESS:
            findings.append(_finding(rel_path, line, "DERIVATION_SCHEMA_INVALID", f"Step `{sid}` has invalid `exactness`."))
        tag = step.get("tag")
        if tag is not None:
            if not isinstance(tag, str) or tag not in tagged_blocks:
                findings.append(
                    _finding(
                        rel_path,
                        line,
                        "DERIVATION_BROKEN_TAG_LINK",
                        f"Step `{sid}` tag `{tag}` is not present in display math.",
                    )
                )
        if kind == "approximation":
            approx_id = step.get("approx_id")
            small_parameter = step.get("small_parameter")
            if not isinstance(approx_id, str) or not approx_id or not isinstance(small_parameter, str) or not small_parameter:
                findings.append(
                    _finding(
                        rel_path,
                        line,
                        "DERIVATION_APPROX_INCOMPLETE",
                        f"Approximation step `{sid}` requires non-empty `approx_id` and `small_parameter`.",
                    )
                )
        for field in _LIST_FIELDS:
            if field in step and _as_str_list(step.get(field)) is None:
                findings.append(
                    _finding(rel_path, line, "DERIVATION_SCHEMA_INVALID", f"Step `{sid}` `{field}` must be a list of strings.")
                )
        stored = dict(step)
        stored["from"] = list(from_ids)
        stored["exactness"] = exactness
        steps[sid] = stored
        order_ids.append(sid)

    deps: dict[str, list[str]] = {}
    for sid, step in steps.items():
        preds = []
        for pred in step.get("from", []):
            if pred not in steps:
                findings.append(
                    _finding(rel_path, line, "DERIVATION_DANGLING_DEP", f"Step `{sid}` depends on unknown id `{pred}`.")
                )
            else:
                preds.append(pred)
                pred_tag = _numeric_tag(steps[pred].get("tag"))
                self_tag = _numeric_tag(step.get("tag"))
                if pred_tag is not None and self_tag is not None and self_tag < pred_tag:
                    findings.append(
                        _finding(
                            rel_path,
                            line,
                            "DERIVATION_BACKWARD_TAG_DEP",
                            f"Step `{sid}` tag {self_tag} depends backward on `{pred}` tag {pred_tag}.",
                        )
                    )
        deps[sid] = preds

    topo, acyclic = _topo_kahn(order_ids, deps)
    if not acyclic:
        findings.append(_finding(rel_path, line, "DERIVATION_CYCLE", "Derivation step graph contains a cycle."))
        remaining = [sid for sid in order_ids if sid not in set(topo)]
        topo = topo + remaining

    active_A: dict[str, set[str]] = {}
    active_P: dict[str, set[str]] = {}
    for sid in topo:
        step = steps[sid]
        upstream_A: set[str] = set()
        upstream_P: set[str] = set()
        for pred in deps.get(sid, []):
            upstream_A |= active_A.get(pred, set())
            upstream_P |= active_P.get(pred, set())
        uses_A = _as_str_list(step.get("uses_assumptions", [])) or []
        intro_A = _as_str_list(step.get("introduces_assumptions", [])) or []
        disc_A = _as_str_list(step.get("discharges_assumptions", [])) or []
        intro_P = _as_str_list(step.get("introduces_approx", [])) or []
        disc_P = _as_str_list(step.get("discharges_approx", [])) or []
        if step.get("kind") == "approximation" and isinstance(step.get("approx_id"), str) and step.get("approx_id"):
            if step["approx_id"] not in intro_P:
                intro_P = intro_P + [step["approx_id"]]
        if declared_assumptions:
            for aid in uses_A + intro_A:
                if aid not in declared_assumptions:
                    findings.append(
                        _finding(
                            rel_path,
                            line,
                            "DERIVATION_UNKNOWN_ASSUMPTION",
                            f"Step `{sid}` references unknown assumption `{aid}`.",
                        )
                    )
        for aid in disc_A:
            if aid not in upstream_A:
                findings.append(
                    _finding(
                        rel_path,
                        line,
                        "DERIVATION_INVALID_DISCHARGE",
                        f"Step `{sid}` discharges assumption `{aid}` that is not active upstream.",
                    )
                )
        for pid in disc_P:
            if pid not in upstream_P:
                findings.append(
                    _finding(
                        rel_path,
                        line,
                        "DERIVATION_INVALID_DISCHARGE",
                        f"Step `{sid}` discharges approximation `{pid}` that is not active upstream.",
                    )
                )
        active_A[sid] = (upstream_A | set(uses_A) | set(intro_A)) - set(disc_A)
        active_P[sid] = (upstream_P | set(intro_P)) - set(disc_P)
        if step.get("exactness") == "exact" and active_P[sid]:
            listed = ", ".join(sorted(active_P[sid]))
            findings.append(
                _finding(
                    rel_path,
                    line,
                    "DERIVATION_SILENT_APPROXIMATION",
                    f"Exact step `{sid}` still carries approximations: {listed}.",
                )
            )

    claims_raw = derivation.get("claims", [])
    if claims_raw is None:
        claims_raw = []
    if not isinstance(claims_raw, list):
        findings.append(_finding(rel_path, line, "DERIVATION_SCHEMA_INVALID", "`claims` must be a list."))
        claims_raw = []
    claim_ids: set[str] = set()
    open_obligations: list[str] = []
    for claim in claims_raw:
        if not isinstance(claim, dict) or not isinstance(claim.get("id"), str) or not claim.get("id"):
            findings.append(_finding(rel_path, line, "DERIVATION_SCHEMA_INVALID", "Each claim needs a non-empty `id`."))
            continue
        cid = claim["id"]
        if cid in claim_ids:
            findings.append(_finding(rel_path, line, "DERIVATION_SCHEMA_INVALID", f"Duplicate claim id `{cid}`."))
        claim_ids.add(cid)
        depends = claim.get("depends_on")
        if not isinstance(depends, list) or not depends or any(not isinstance(item, str) for item in depends):
            findings.append(
                _finding(rel_path, line, "DERIVATION_SCHEMA_INVALID", f"Claim `{cid}` needs a non-empty `depends_on` list.")
            )
            continue
        exactness = claim.get("exactness", "exact")
        if exactness not in VALID_EXACTNESS:
            findings.append(_finding(rel_path, line, "DERIVATION_SCHEMA_INVALID", f"Claim `{cid}` has invalid `exactness`."))
        p_claim: set[str] = set()
        a_claim: set[str] = set()
        dangling = False
        for dep in depends:
            if dep not in steps:
                findings.append(
                    _finding(rel_path, line, "DERIVATION_DANGLING_DEP", f"Claim `{cid}` depends on unknown id `{dep}`.")
                )
                dangling = True
            else:
                p_claim |= active_P.get(dep, set())
                a_claim |= active_A.get(dep, set())
        if dangling:
            continue
        if exactness == "exact" and p_claim:
            listed = ", ".join(sorted(p_claim))
            findings.append(
                _finding(
                    rel_path,
                    line,
                    "DERIVATION_SILENT_APPROXIMATION",
                    f"Exact claim `{cid}` still carries approximations: {listed}.",
                )
            )
        if "assumptions" in claim:
            declared = claim.get("assumptions")
            if not isinstance(declared, list) or any(not isinstance(item, str) for item in declared):
                findings.append(
                    _finding(rel_path, line, "DERIVATION_SCHEMA_INVALID", f"Claim `{cid}` `assumptions` must be a list of strings.")
                )
            else:
                missing = sorted(aid for aid in a_claim if aid not in set(declared))
                if missing:
                    findings.append(
                        _finding(
                            rel_path,
                            line,
                            "DERIVATION_ASSUMPTION_LAUNDERED",
                            f"Claim `{cid}` omits active assumptions: {', '.join(missing)}.",
                        )
                    )
        for pid in sorted(p_claim):
            open_obligations.append(f"{cid}:{pid}")

    prose_blob = "\n".join(pl.code_masked_space for pl in lexed.prose_lines)
    display_blob = "\n".join(block.expr for block in lexed.display_blocks)
    if _STOCH_CUE_RE.search(prose_blob) or _STOCH_CUE_RE.search(display_blob):
        if not _STOCH_CONV_RE.search(_convention_blob(contract_obj)):
            findings.append(
                _finding(
                    rel_path,
                    line,
                    "DERIVATION_MISSING_STOCHASTIC_CONVENTION",
                    "Stochastic cue found without Ito/Itô/Stratonovich convention in `conventions` or `assumptions`.",
                )
            )

    for sid in order_ids:
        step = steps[sid]
        if any(key in step and isinstance(step.get(key), str) for key in ("expr", "lhs", "rhs")):
            _check_step_expr(step, symbols, rel_path, line, findings)

    hashes = compute_document_hashes(lexed, contract_obj, repo_root=repo_root)
    l0_l1_failed = any(item.severity == "error" for item in findings)
    record = match_derivation_record(rel_path, ledger)
    stale = False
    if record is not None:
        rec_eq = record.get("eq_hashes", {})
        rec_expr = record.get("expr_hashes", {})
        if rec_eq != hashes["eq_hashes"] or rec_expr != hashes["expr_hashes"]:
            stale = True
        if hashes.get("sidecar_sha256") is not None and record.get("sidecar_sha256") != hashes.get("sidecar_sha256"):
            stale = True
        if stale:
            findings.append(
                _finding(
                    rel_path,
                    line,
                    "DERIVATION_WITNESS_STALE",
                    "Derivation ledger hashes no longer match the document.",
                    severity="error" if require_verified_derivations else "warning",
                )
            )

    if l0_l1_failed:
        status = "fail"
    elif record is not None:
        if stale:
            status = "stale"
        elif record.get("status") == "fail":
            findings.append(
                _finding(rel_path, line, "DERIVATION_WITNESS_FAILED", "Derivation ledger records a failed witness.")
            )
            status = "fail"
        else:
            raw_status = str(record.get("status") or "open")
            status = raw_status if raw_status in VALID_DERIVATION_STATUSES else "open"
            if require_verified_derivations and status not in {"falsify-pass", "kernel-pass"}:
                findings.append(
                    _finding(
                        rel_path,
                        line,
                        "DERIVATION_UNVERIFIED",
                        f"Derivation status `{status}` is not a verified falsify/kernel pass.",
                    )
                )
    else:
        status = "struct-pass"
        if require_verified_derivations:
            findings.append(
                _finding(
                    rel_path,
                    line,
                    "DERIVATION_UNVERIFIED",
                    "Derivation has no verified ledger witness.",
                )
            )

    stats = {
        "status": status,
        "steps": len(steps),
        "claims": len(claim_ids),
        "active_assumptions_by_step": {sid: sorted(active_A.get(sid, set())) for sid in order_ids},
        "active_approx_by_step": {sid: sorted(active_P.get(sid, set())) for sid in order_ids},
        "open_obligations": open_obligations,
        "hashes": hashes,
    }
    return findings, stats
