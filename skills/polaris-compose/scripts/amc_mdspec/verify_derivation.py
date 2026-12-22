"""Isolated derivation verifier: timed subprocess numeric/FD falsifier and sidecars.

This module is never imported by package `__init__` or the lint path. Numeric
evaluation and opt-in sidecars run in a tree-killing timed subprocess. User
sidecar code is never loaded into the parent interpreter.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import math
import os
import random
import shutil
import signal
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_WORKER_MAX_ABS_EXP = 1000
_MATH_FUNCS = {
    "exp": math.exp,
    "log": math.log,
    "ln": math.log,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "sinh": math.sinh,
    "cosh": math.cosh,
    "tanh": math.tanh,
    "sqrt": math.sqrt,
    "abs": abs,
    "erf": math.erf,
    "erfc": math.erfc,
}
_CALC_FUNCS = frozenset({"diff", "deriv", "grad", "diff2"})
_ALLOWED_WORKER_AST = (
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
_OBLIGATION_CUES = (
    "equivariance",
    "conservation",
    "positive_definite",
    "tensor",
    "sympy",
    "z3",
    "lean",
)
_OK_STATUSES = frozenset({"struct-pass", "falsify-pass", "kernel-pass", "undeclared"})


def _sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def _softplus(x: float) -> float:
    if x > 20:
        return x
    if x < -20:
        return math.exp(x)
    return math.log1p(math.exp(x))


_MATH_FUNCS["sigmoid"] = _sigmoid
_MATH_FUNCS["softplus"] = _softplus


class _WorkerError(Exception):
    pass


def run_isolated_subprocess(
    cmd: list[str],
    *,
    stdin_text: str | None = None,
    cwd: Path | None = None,
    timeout: float = 15.0,
) -> dict[str, Any]:
    """Run `cmd` in a new session/process group and kill the tree on timeout."""
    popen_kwargs: dict[str, Any] = {
        "stdin": subprocess.PIPE,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "cwd": str(cwd) if cwd is not None else None,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
    }
    if os.name == "nt":
        popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        popen_kwargs["start_new_session"] = True

    proc = subprocess.Popen(cmd, **popen_kwargs)
    try:
        stdout, stderr = proc.communicate(input=stdin_text, timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_process_tree(proc)
        _drain_and_close(proc)
        return {
            "ok": False,
            "timed_out": True,
            "returncode": -1,
            "stdout": "",
            "stderr": f"Timed out after {timeout}s (process tree terminated).",
        }
    return {
        "ok": proc.returncode == 0,
        "timed_out": False,
        "returncode": proc.returncode,
        "stdout": stdout or "",
        "stderr": stderr or "",
    }


def _kill_process_tree(proc: subprocess.Popen[str]) -> None:
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass
        try:
            proc.kill()
        except OSError:
            pass
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except (ProcessLookupError, OSError):
        pass
    try:
        proc.wait(timeout=0.25)
        return
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, OSError):
        pass


def _drain_and_close(proc: subprocess.Popen[str]) -> None:
    try:
        proc.wait(timeout=1.0)
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
        except OSError:
            pass
        try:
            proc.wait(timeout=1.0)
        except subprocess.TimeoutExpired:
            pass
    for stream in (proc.stdin, proc.stdout, proc.stderr):
        if stream is None:
            continue
        try:
            stream.close()
        except OSError:
            pass


def discover_project_python(
    repo_root: Path,
    explicit: str | Path | None = None,
) -> tuple[str | None, str]:
    """Locate an explicit interpreter or a project `.venv` / `venv` / conda Python."""
    if explicit is not None:
        raw = str(explicit)
        path = Path(raw)
        if path.is_file():
            return str(path.resolve()), "explicit"
        which = shutil.which(raw)
        if which:
            return which, "explicit"
        return None, "explicit"

    root = Path(repo_root)
    candidates = (
        (root / ".venv" / "bin" / "python", ".venv"),
        (root / ".venv" / "Scripts" / "python.exe", ".venv"),
        (root / "venv" / "bin" / "python", "venv"),
        (root / "venv" / "Scripts" / "python.exe", "venv"),
    )
    for path, source in candidates:
        if path.is_file():
            return str(path.resolve()), source

    conda = os.environ.get("CONDA_PREFIX")
    if conda:
        conda_root = Path(conda)
        for path in (conda_root / "bin" / "python", conda_root / "Scripts" / "python.exe"):
            if path.is_file():
                return str(path.resolve()), "conda"
    return None, "none"


def _probe_current_backends() -> dict[str, bool]:
    names = ("sympy", "numpy", "scipy", "torch", "jax", "z3")
    found: dict[str, bool] = {}
    for name in names:
        found[name] = importlib.util.find_spec(name) is not None
    return found


def probe_optional_backends(
    repo_root: Path | None = None,
    python_exe: str | Path | None = None,
) -> dict[str, Any]:
    """Report optional CAS/numeric backends without installing anything."""
    report: dict[str, Any] = {
        "current": _probe_current_backends(),
        "project": None,
        "lean": shutil.which("lean") is not None,
        "lake": shutil.which("lake") is not None,
        "python": None,
        "python_source": "current",
    }
    exe: str | None = None
    source = "current"
    if python_exe is not None:
        exe = str(python_exe)
        source = "explicit"
    elif repo_root is not None:
        exe, source = discover_project_python(Path(repo_root))
    report["python"] = exe
    report["python_source"] = source if exe else "current"
    if exe:
        probe_src = (
            "import importlib.util, json, sys\n"
            "names = ['sympy','numpy','scipy','torch','jax','z3']\n"
            "print(json.dumps({n: importlib.util.find_spec(n) is not None for n in names}))\n"
        )
        result = run_isolated_subprocess([exe, "-I", "-c", probe_src], timeout=3.0)
        if result.get("ok"):
            try:
                parsed = json.loads(result.get("stdout") or "{}")
            except json.JSONDecodeError:
                parsed = None
            if isinstance(parsed, dict):
                report["project"] = {str(k): bool(v) for k, v in parsed.items()}
        else:
            report["project"] = {"error": result.get("stderr") or "probe failed"}
    return report


def _validate_worker_ast(tree: ast.AST) -> None:
    nodes = list(ast.walk(tree))
    if len(nodes) > 256:
        raise _WorkerError("expression AST exceeds 256 nodes")
    for node in nodes:
        if not isinstance(node, _ALLOWED_WORKER_AST):
            raise _WorkerError(f"disallowed AST node {type(node).__name__}")
        if isinstance(node, ast.Call):
            if node.keywords or not isinstance(node.func, ast.Name):
                raise _WorkerError("calls must be simple named functions")
        if isinstance(node, ast.Compare):
            if len(node.ops) != 1 or not isinstance(node.ops[0], ast.Eq) or len(node.comparators) != 1:
                raise _WorkerError("only a single equality comparison is allowed")
        if isinstance(node, ast.Constant) and (
            isinstance(node.value, bool) or not isinstance(node.value, (int, float))
        ):
            raise _WorkerError("only numeric constants are allowed")


def _eval_worker(node: ast.AST, env: dict[str, float], h: float) -> float:
    if isinstance(node, ast.Expression):
        return _eval_worker(node.body, env, h)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise _WorkerError("non-numeric constant")
        return float(node.value)
    if isinstance(node, ast.Name):
        if node.id == "pi":
            return math.pi
        if node.id == "e":
            return math.e
        if node.id not in env:
            raise _WorkerError(f"unknown identifier {node.id}")
        return float(env[node.id])
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.UAdd):
        return _eval_worker(node.operand, env, h)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -_eval_worker(node.operand, env, h)
    if isinstance(node, ast.BinOp):
        left = _eval_worker(node.left, env, h)
        if isinstance(node.op, ast.Pow):
            exp = _eval_worker(node.right, env, h)
            if abs(exp) > _WORKER_MAX_ABS_EXP:
                raise _WorkerError("exponent exceeds safe bound")
            return float(left**exp)
        right = _eval_worker(node.right, env, h)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        raise _WorkerError("unsupported binary operator")
    if isinstance(node, ast.Compare):
        left = _eval_worker(node.left, env, h)
        right = _eval_worker(node.comparators[0], env, h)
        return 0.0 if left == right else abs(left - right)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        name = node.func.id
        if name in _CALC_FUNCS:
            if len(node.args) != 2 or not isinstance(node.args[1], ast.Name):
                raise _WorkerError(f"{name} expects (expr, variable)")
            body = node.args[0]
            var = node.args[1].id
            x = env.get(var)
            if x is None:
                raise _WorkerError(f"unknown differentiation variable {var}")
            env_plus = dict(env)
            env_minus = dict(env)
            env_plus[var] = x + h
            env_minus[var] = x - h
            if name == "diff2":
                fp = _eval_worker(body, env_plus, h)
                f0 = _eval_worker(body, env, h)
                fm = _eval_worker(body, env_minus, h)
                return (fp - 2.0 * f0 + fm) / (h * h)
            fp = _eval_worker(body, env_plus, h)
            fm = _eval_worker(body, env_minus, h)
            return (fp - fm) / (2.0 * h)
        if name not in _MATH_FUNCS:
            raise _WorkerError(f"unsupported function {name}")
        if len(node.args) != 1:
            raise _WorkerError(f"{name} expects one argument")
        arg = _eval_worker(node.args[0], env, h)
        return float(_MATH_FUNCS[name](arg))
    raise _WorkerError(f"unsupported node {type(node).__name__}")


def _parse_worker_expr(source: str) -> ast.AST:
    try:
        tree = ast.parse(source, mode="eval")
    except SyntaxError as exc:
        raise _WorkerError(f"invalid syntax: {exc.msg}") from exc
    _validate_worker_ast(tree)
    return tree


def _sample_value(rng: random.Random, spec: dict[str, Any]) -> float:
    bounds = spec.get("bounds")
    if isinstance(bounds, (list, tuple)) and len(bounds) == 2:
        lo = float(bounds[0])
        hi = float(bounds[1])
        if hi < lo:
            lo, hi = hi, lo
        return lo + rng.random() * (hi - lo)
    domain = str(spec.get("domain") or "real")
    if domain == "pos":
        return 0.25 + rng.random() * (2.5 - 0.25)
    if domain == "nonneg":
        return 0.05 + rng.random() * (2.5 - 0.05)
    if domain == "unit_interval":
        return 0.05 + rng.random() * (0.95 - 0.05)
    if domain == "nonzero":
        if rng.random() < 0.5:
            return -2.5 + rng.random() * (-0.25 - -2.5)
        return 0.25 + rng.random() * (2.5 - 0.25)
    return -2.5 + rng.random() * (2.5 - -2.5)


def _step_pair(step: dict[str, Any]) -> tuple[str, str] | None:
    lhs = step.get("lhs")
    rhs = step.get("rhs")
    if isinstance(lhs, str) and isinstance(rhs, str) and lhs.strip() and rhs.strip():
        return lhs, rhs
    expr = step.get("expr")
    if isinstance(expr, str) and "==" in expr:
        left, right = expr.split("==", 1)
        if left.strip() and right.strip() and "==" not in right:
            return left.strip(), right.strip()
    return None


def _stdlib_worker(payload: dict[str, Any]) -> dict[str, Any]:
    seed = int(payload.get("seed", 42))
    samples = int(payload.get("samples", 64))
    h = float(payload.get("h", 1e-6))
    tol = float(payload.get("tol", 1e-5))
    symbols_raw = payload.get("symbols") or []
    steps_raw = payload.get("steps") or []
    symbol_specs: dict[str, dict[str, Any]] = {}
    if isinstance(symbols_raw, list):
        for item in symbols_raw:
            if isinstance(item, dict) and isinstance(item.get("name"), str):
                symbol_specs[item["name"]] = item

    rng = random.Random(seed)
    checks: list[dict[str, Any]] = []
    max_residual = 0.0
    scalar_names = [
        name
        for name, spec in symbol_specs.items()
        if int(spec.get("rank", 0) or 0) == 0
    ]

    if not isinstance(steps_raw, list):
        return {"status": "fail", "error": "steps must be a list", "checks": []}

    for step in steps_raw:
        if not isinstance(step, dict):
            continue
        pair = _step_pair(step)
        if pair is None:
            continue
        step_id = str(step.get("id") or "")
        used_names = set()
        try:
            for tree in (_parse_worker_expr(pair[0]), _parse_worker_expr(pair[1])):
                for node in ast.walk(tree):
                    if isinstance(node, ast.Name):
                        used_names.add(node.id)
        except _WorkerError:
            used_names = set()
        ranked_used = [
            name
            for name in used_names
            if int(symbol_specs.get(name, {}).get("rank", 0) or 0) > 0
        ]
        if ranked_used:
            checks.append(
                {
                    "step_id": step_id,
                    "status": "open",
                    "obligation": "tensor",
                    "reason": "non-scalar symbols are not evaluated by the stdlib worker",
                }
            )
            continue
        try:
            left_tree = _parse_worker_expr(pair[0])
            right_tree = _parse_worker_expr(pair[1])
        except _WorkerError as exc:
            return {
                "status": "fail",
                "error": str(exc),
                "step_id": step_id,
                "checks": checks,
                "backend": "stdlib-fuzz",
            }

        step_max = 0.0
        target_samples = max(samples, 1)
        valid_samples = 0
        for _ in range(target_samples * 2):
            if valid_samples >= target_samples:
                break
            env = {name: _sample_value(rng, symbol_specs.get(name, {})) for name in scalar_names}
            try:
                lv = _eval_worker(left_tree, env, h)
                rv = _eval_worker(right_tree, env, h)
            except _WorkerError as exc:
                return {
                    "status": "fail",
                    "error": str(exc),
                    "step_id": step_id,
                    "checks": checks
                    + [
                        {
                            "step_id": step_id,
                            "status": "fail",
                            "error": str(exc),
                            "backend": "stdlib-fuzz",
                        }
                    ],
                    "backend": "stdlib-fuzz",
                    "seed": seed,
                    "samples": samples,
                    "h": h,
                    "tol": tol,
                }
            except (ArithmeticError, ValueError, OverflowError):
                continue
            if not (math.isfinite(lv) and math.isfinite(rv)):
                continue
            valid_samples += 1
            residual = abs(lv - rv)
            threshold = tol * max(1.0, abs(lv), abs(rv))
            if residual > step_max:
                step_max = residual
            if residual > max_residual:
                max_residual = residual
            if residual > threshold:
                return {
                    "status": "fail",
                    "residual": residual,
                    "counterexample": {"point": env, "lhs": lv, "rhs": rv, "residual": residual},
                    "step_id": step_id,
                    "checks": checks
                    + [
                        {
                            "step_id": step_id,
                            "status": "fail",
                            "residual": residual,
                            "lhs": lv,
                            "rhs": rv,
                            "backend": "stdlib-fuzz",
                        }
                    ],
                    "backend": "stdlib-fuzz",
                    "seed": seed,
                    "samples": samples,
                    "h": h,
                    "tol": tol,
                }
        if valid_samples == 0 or valid_samples < max(1, target_samples // 2):
            checks.append(
                {
                    "step_id": step_id,
                    "status": "open",
                    "obligation": "domain_evaluation",
                    "valid_samples": valid_samples,
                    "reason": "insufficient finite evaluation points in declared symbol domains",
                    "backend": "stdlib-fuzz",
                }
            )
            continue
        checks.append(
            {
                "step_id": step_id,
                "status": "falsify-pass",
                "valid_samples": valid_samples,
                "max_residual": step_max,
                "seed": seed,
                "samples": samples,
                "h": h,
                "tol": tol,
                "backend": "stdlib-fuzz",
            }
        )

    status = "falsify-pass" if any(item.get("status") == "falsify-pass" for item in checks) else "struct-pass"
    if any(item.get("status") == "open" for item in checks) and status != "fail":
        status = "open"
    return {
        "status": status,
        "max_residual": max_residual,
        "seed": seed,
        "samples": samples,
        "h": h,
        "tol": tol,
        "backend": "stdlib-fuzz",
        "checks": checks,
    }


def _stdlib_worker_main() -> int:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            raise ValueError("worker stdin must be a JSON object")
        result = _stdlib_worker(payload)
    except Exception as exc:  # noqa: BLE001 — worker must always emit JSON
        result = {"status": "fail", "error": str(exc), "checks": [], "backend": "stdlib-fuzz"}
    sys.stdout.write(json.dumps(result, ensure_ascii=False) + "\n")
    return 0 if result.get("status") != "fail" else 1


def _rel_posix(path: Path, repo_root: Path) -> str:
    try:
        return path.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _inside_root(path: Path, repo_root: Path) -> bool:
    try:
        path.resolve().relative_to(repo_root.resolve())
        return True
    except ValueError:
        return False


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, Path):
        return value.as_posix()
    return value


def _obligation_name(text: str) -> bool:
    lowered = text.lower()
    if lowered.startswith("limit:"):
        return True
    if lowered == "pd" or lowered.startswith("pd:") or ":pd" in lowered:
        return True
    return any(cue in lowered for cue in _OBLIGATION_CUES)


def _collect_declared_obligations(derivation: dict[str, Any], symbols: list[Any]) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    raw = derivation.get("obligations")
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, str) and item.strip():
                found.append({"step_id": "", "obligation": item.strip()})
            elif isinstance(item, dict):
                name = item.get("obligation") or item.get("id") or item.get("name")
                if isinstance(name, str) and name.strip():
                    found.append(
                        {
                            "step_id": str(item.get("step_id") or item.get("step") or ""),
                            "obligation": name.strip(),
                        }
                    )
    claims = derivation.get("claims")
    if isinstance(claims, list):
        for claim in claims:
            if not isinstance(claim, dict):
                continue
            cid = str(claim.get("id") or "")
            for key in ("obligation", "kind", "id"):
                value = claim.get(key)
                if isinstance(value, str) and _obligation_name(value):
                    found.append({"step_id": cid, "obligation": value})
            extra = claim.get("obligations")
            if isinstance(extra, list):
                for item in extra:
                    if isinstance(item, str) and item.strip():
                        found.append({"step_id": cid, "obligation": item.strip()})
    steps = derivation.get("steps")
    ranked_names = {
        str(item.get("name"))
        for item in (symbols if isinstance(symbols, list) else [])
        if isinstance(item, dict)
        and isinstance(item.get("name"), str)
        and int(item.get("rank", 0) or 0) > 0
    }
    if isinstance(steps, list):
        for step in steps:
            if not isinstance(step, dict) or not isinstance(step.get("id"), str):
                continue
            sid = step["id"]
            step_obs = step.get("obligations")
            if isinstance(step_obs, list):
                for item in step_obs:
                    if isinstance(item, str) and item.strip() and _obligation_name(item.strip()):
                        found.append({"step_id": sid, "obligation": item.strip()})
            if ranked_names:
                expr_texts = [
                    str(step.get(k))
                    for k in ("expr", "lhs", "rhs")
                    if isinstance(step.get(k), str) and str(step.get(k)).strip()
                ]
                uses_ranked = False
                for raw_expr in expr_texts:
                    try:
                        tree = ast.parse(raw_expr, mode="eval")
                    except SyntaxError:
                        continue
                    if any(
                        isinstance(node, ast.Name) and node.id in ranked_names
                        for node in ast.walk(tree)
                    ):
                        uses_ranked = True
                        break
                if uses_ranked:
                    found.append({"step_id": sid, "obligation": "tensor"})
    # unique
    uniq: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for item in found:
        key = (item["step_id"], item["obligation"])
        if key not in seen:
            seen.add(key)
            uniq.append(item)
    return uniq


def _load_existing_ledger(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"schema": "amc.derivations/v1", "records": []}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {"schema": "amc.derivations/v1", "records": []}
    if not isinstance(payload, dict):
        return {"schema": "amc.derivations/v1", "records": []}
    records = payload.get("records")
    if not isinstance(records, list):
        records = []
    payload["schema"] = "amc.derivations/v1"
    payload["records"] = [item for item in records if isinstance(item, dict)]
    return payload


def _write_ledger(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    path.write_text(text.replace("\r\n", "\n").replace("\r", "\n"), encoding="utf-8", newline="\n")


def verify_document_derivation(
    doc_path: Path,
    *,
    repo_root: Path,
    ledger_path: Path | None = None,
    python_exe: str | Path | None = None,
    sidecar_path: str | Path | None = None,
    exec_sidecar: bool = False,
    write_ledger: bool = True,
    seed: int = 42,
    samples: int = 64,
    h: float = 1e-6,
    tol: float = 1e-5,
    timeout: float = 15.0,
) -> dict[str, Any]:
    """Lex, statically check, numerically falsify, and optionally run a sidecar."""
    from .contract import check_contract
    from .derivation import (
        DEFAULT_DERIVATION_LEDGER_RELPATH,
        check_derivation,
        compute_document_hashes,
        sha256_lf,
    )
    from .lex import lex_markdown

    root = Path(repo_root).resolve()
    path = Path(doc_path).resolve()
    rel_file = _rel_posix(path, root)
    ledger_file = Path(ledger_path) if ledger_path is not None else root / DEFAULT_DERIVATION_LEDGER_RELPATH
    if not ledger_file.is_absolute():
        ledger_file = root / ledger_file

    raw_text = path.read_text(encoding="utf-8")
    lexed = lex_markdown(raw_text)
    _tier, _tier_source, contract_findings, contract_obj = check_contract(
        lexed, rel_path=rel_file, repo_root=root
    )
    deriv_findings, stats = check_derivation(
        lexed,
        rel_path=rel_file,
        tier=_tier,
        contract_obj=contract_obj,
        repo_root=root,
        ledger=None,
    )
    l0_l1 = [item.to_dict() for item in list(contract_findings) + list(deriv_findings)]
    derivation = contract_obj.get("derivation") if isinstance(contract_obj, dict) else None
    hashes = compute_document_hashes(lexed, contract_obj, repo_root=root)

    summary: dict[str, Any] = {
        "ok": True,
        "status": "undeclared",
        "file": rel_file,
        "ledger_path": _rel_posix(ledger_file, root),
        "seed": seed,
        "samples": samples,
        "h": h,
        "tol": tol,
        "checks": [],
        "open_obligations": [],
        "l0_l1_findings": l0_l1,
        "sidecar": None,
    }

    if derivation is None:
        summary["ok"] = True
        summary["status"] = "undeclared"
        return summary

    l0_l1_failed = any(
        (isinstance(item, dict) and item.get("severity") == "error")
        or getattr(item, "severity", None) == "error"
        for item in list(contract_findings) + list(deriv_findings)
    )
    if stats.get("status") == "fail":
        l0_l1_failed = True

    checks: list[dict[str, Any]] = []
    open_obligations: list[dict[str, str]] = []
    sidecar_info: dict[str, Any] | None = None
    status = "struct-pass"

    symbols = contract_obj.get("symbols", []) if isinstance(contract_obj, dict) else []
    if not isinstance(symbols, list):
        symbols = []
    steps = derivation.get("steps") if isinstance(derivation, dict) else []
    if not isinstance(steps, list):
        steps = []

    declared = _collect_declared_obligations(derivation if isinstance(derivation, dict) else {}, symbols)

    if l0_l1_failed:
        status = "fail"
    else:
        worker_payload = {
            "steps": steps,
            "symbols": symbols,
            "seed": seed,
            "samples": samples,
            "h": h,
            "tol": tol,
        }
        worker_cmd = [
            sys.executable,
            "-I",
            str(Path(__file__).resolve()),
            "--stdlib-worker",
        ]
        worker = run_isolated_subprocess(
            worker_cmd,
            stdin_text=json.dumps(worker_payload, ensure_ascii=False),
            cwd=root,
            timeout=timeout,
        )
        if worker.get("timed_out"):
            status = "fail"
            checks.append(
                {
                    "backend": "stdlib-fuzz",
                    "status": "fail",
                    "error": worker.get("stderr"),
                    "timed_out": True,
                }
            )
        else:
            try:
                worker_result = json.loads(worker.get("stdout") or "")
            except json.JSONDecodeError:
                worker_result = None
            if not isinstance(worker_result, dict):
                status = "fail"
                checks.append(
                    {
                        "backend": "stdlib-fuzz",
                        "status": "fail",
                        "error": "stdlib worker returned invalid JSON",
                        "stderr": worker.get("stderr"),
                    }
                )
            else:
                worker_checks = worker_result.get("checks")
                if isinstance(worker_checks, list):
                    checks.extend(item for item in worker_checks if isinstance(item, dict))
                if worker_result.get("status") == "fail" or worker.get("returncode") not in (0, None):
                    if worker_result.get("status") == "fail":
                        status = "fail"
                        if not any(item.get("status") == "fail" for item in checks):
                            checks.append(
                                {
                                    "backend": "stdlib-fuzz",
                                    "status": "fail",
                                    "error": worker_result.get("error"),
                                    "counterexample": worker_result.get("counterexample"),
                                    "residual": worker_result.get("residual"),
                                    "step_id": worker_result.get("step_id"),
                                }
                            )
                        elif worker_result.get("counterexample") is not None:
                            for item in reversed(checks):
                                if item.get("status") == "fail":
                                    item.setdefault("counterexample", worker_result.get("counterexample"))
                                    break
                    elif worker.get("returncode") not in (0,):
                        # Worker returns 1 on fail; already handled. Other codes fail closed.
                        if worker_result.get("status") not in {"falsify-pass", "struct-pass", "open"}:
                            status = "fail"

        sidecar_decl = sidecar_path if sidecar_path is not None else (
            derivation.get("sidecar") if isinstance(derivation, dict) else None
        )
        discharged: set[tuple[str, str]] = set()
        if isinstance(sidecar_decl, (str, Path)) and str(sidecar_decl).strip():
            side = Path(str(sidecar_decl))
            if not side.is_absolute():
                side = root / side
            sidecar_info = {
                "path": _rel_posix(side, root) if _inside_root(side, root) else str(sidecar_decl),
                "status": "fail",
            }
            if not _inside_root(side, root) or not side.is_file():
                status = "fail"
                sidecar_info["status"] = "fail"
                sidecar_info["error"] = "Sidecar must resolve to a file inside repo_root."
            else:
                hashes["sidecar_path"] = _rel_posix(side, root)
                try:
                    hashes["sidecar_sha256"] = sha256_lf(side.read_text(encoding="utf-8"))
                except (OSError, UnicodeDecodeError):
                    hashes["sidecar_sha256"] = None
                if not exec_sidecar:
                    sidecar_info["status"] = "skipped"
                    sidecar_info["message"] = "Pass --exec-sidecar to execute project sidecar."
                else:
                    py, _src = discover_project_python(root, python_exe)
                    interpreter = py or sys.executable
                    side_run = run_isolated_subprocess(
                        [interpreter, str(side.resolve())],
                        cwd=root,
                        timeout=timeout,
                    )
                    if side_run.get("timed_out"):
                        status = "fail"
                        sidecar_info["status"] = "fail"
                        sidecar_info["error"] = side_run.get("stderr")
                        sidecar_info["timed_out"] = True
                    else:
                        try:
                            side_payload = json.loads(side_run.get("stdout") or "")
                        except json.JSONDecodeError:
                            side_payload = None
                        if not isinstance(side_payload, dict) or not isinstance(side_payload.get("checks"), list):
                            status = "fail"
                            sidecar_info["status"] = "fail"
                            sidecar_info["error"] = "Sidecar stdout must be JSON with a `checks` list."
                        else:
                            sidecar_info["status"] = "executed"
                            sidecar_info["returncode"] = side_run.get("returncode")
                            if side_run.get("returncode") not in (0,):
                                status = "fail"
                                sidecar_info["status"] = "fail"
                            for item in side_payload["checks"]:
                                if not isinstance(item, dict):
                                    continue
                                checks.append(item)
                                step_id = str(item.get("step_id") or item.get("step") or "")
                                obligation = str(item.get("obligation") or item.get("id") or "")
                                item_status = str(item.get("status") or "")
                                if item_status == "fail":
                                    status = "fail"
                                if item_status in {"falsify-pass", "kernel-pass", "struct-pass"} and obligation:
                                    discharged.add((step_id, obligation))
                                    discharged.add(("", obligation))

        skipped_only = bool(sidecar_info and sidecar_info.get("status") == "skipped")
        remaining: list[dict[str, str]] = []
        for item in declared:
            key = (item["step_id"], item["obligation"])
            alt = ("", item["obligation"])
            if key in discharged or alt in discharged:
                continue
            remaining.append(item)
        for check in checks:
            if check.get("status") == "open":
                cand = {
                    "step_id": str(check.get("step_id") or ""),
                    "obligation": str(check.get("obligation") or "open"),
                }
                if (cand["step_id"], cand["obligation"]) in discharged or ("", cand["obligation"]) in discharged:
                    continue
                remaining.append(cand)
        # unique remaining
        uniq_rem: list[dict[str, str]] = []
        seen_rem: set[tuple[str, str]] = set()
        for item in remaining:
            key = (item["step_id"], item["obligation"])
            if key not in seen_rem:
                seen_rem.add(key)
                uniq_rem.append(item)
        open_obligations = uniq_rem

        if status != "fail":
            if any(item.get("status") == "fail" for item in checks):
                status = "fail"
            elif open_obligations:
                status = "skipped" if skipped_only else "open"
            else:
                all_kernel = bool(checks) and all(
                    item.get("status") == "kernel-pass" for item in checks if item.get("status") not in {None, "skipped"}
                )
                faithfulness = False
                if isinstance(derivation, dict):
                    table = derivation.get("faithfulness") or derivation.get("faithfulness_table")
                    faithfulness = isinstance(table, (list, dict)) and bool(table)
                if all_kernel and faithfulness and not open_obligations:
                    status = "kernel-pass"
                elif any(item.get("status") == "kernel-pass" for item in checks):
                    status = "falsify-pass"
                elif any(item.get("status") == "falsify-pass" for item in checks):
                    status = "falsify-pass"
                else:
                    status = "struct-pass"

    summary["status"] = status
    summary["ok"] = status in _OK_STATUSES
    summary["checks"] = _jsonable(checks)
    summary["open_obligations"] = _jsonable(open_obligations)
    summary["sidecar"] = sidecar_info
    summary["hashes"] = hashes

    if write_ledger and status != "undeclared":
        payload = _load_existing_ledger(ledger_file)
        record = {
            "file": rel_file,
            "file_sha256": hashes.get("file_sha256"),
            "eq_hashes": hashes.get("eq_hashes"),
            "expr_hashes": hashes.get("expr_hashes"),
            "sidecar_path": hashes.get("sidecar_path"),
            "sidecar_sha256": hashes.get("sidecar_sha256"),
            "status": status,
            "seed": seed,
            "samples": samples,
            "h": h,
            "tol": tol,
            "checks": summary["checks"],
            "open_obligations": summary["open_obligations"],
            "verified_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        records = [item for item in payload.get("records", []) if item.get("file") != rel_file]
        records.append(record)
        payload["records"] = records
        payload["schema"] = "amc.derivations/v1"
        _write_ledger(ledger_file, payload)
        summary["ledger_path"] = _rel_posix(ledger_file, root)

    return summary


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--stdlib-worker" in args:
        return _stdlib_worker_main()
    sys.stderr.write("verify_derivation.py is a library module; pass --stdlib-worker for the isolated worker.\n")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
