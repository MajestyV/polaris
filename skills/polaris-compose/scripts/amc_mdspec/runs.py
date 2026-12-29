"""Lightweight pure-stdlib experiment run ledger (`.amc/runs.json`) for POLARIS.

Records reproducible artifact provenance (`id`, `command`, `seed`, `split`,
`corner`, repo-relative `path`, `sha256`, `recorded_at`) without adding any
external runtime dependencies.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import Finding
from .scaffold import write_lf

EXPECTED_RUN_LEDGER_SCHEMA = "polaris.runs/v1"
DEFAULT_RUN_LEDGER_RELPATH = ".amc/runs.json"
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$", re.IGNORECASE)


def sha256_file(path: Path) -> str:
    """Compute lowercase hexadecimal SHA-256 digest of a file using pure stdlib."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(65536)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def is_valid_sha256(value: Any) -> bool:
    return isinstance(value, str) and bool(_SHA256_RE.fullmatch(value.strip()))


def _invalid_run_ledger_finding(file_label: str, message: str) -> Finding:
    return Finding(
        file=file_label,
        line=1,
        severity="error",
        rule_id="INVALID_RUN_LEDGER",
        message=message,
    )


def load_run_ledger(
    repo_root: Path,
    runs_path: str | Path | None = None,
) -> tuple[dict[str, Any] | None, list[Finding]]:
    """Load `.amc/runs.json` when present.

    A missing default ledger is silent. An explicit missing path, invalid JSON,
    wrong schema, or malformed `runs[]` entry emits `INVALID_RUN_LEDGER`.
    """
    explicit = runs_path is not None
    root = Path(repo_root).resolve()
    path = Path(runs_path) if explicit else root / DEFAULT_RUN_LEDGER_RELPATH
    if not path.is_absolute():
        path = root / path
    try:
        file_label = path.resolve().relative_to(root).as_posix()
    except ValueError:
        file_label = path.as_posix()

    if not path.is_file():
        if explicit:
            return None, [
                _invalid_run_ledger_finding(
                    file_label,
                    f"Run ledger path does not exist: `{path.as_posix()}`.",
                )
            ]
        return None, []

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, [
            _invalid_run_ledger_finding(file_label, f"Run ledger is not valid UTF-8 JSON ({exc}).")
        ]

    if not isinstance(payload, dict):
        return None, [
            _invalid_run_ledger_finding(file_label, "Run ledger root must be a JSON object.")
        ]
    if payload.get("schema") != EXPECTED_RUN_LEDGER_SCHEMA:
        return None, [
            _invalid_run_ledger_finding(
                file_label,
                f"Run ledger schema must be `{EXPECTED_RUN_LEDGER_SCHEMA}`.",
            )
        ]
    runs = payload.get("runs")
    if not isinstance(runs, list):
        return None, [
            _invalid_run_ledger_finding(file_label, "Run ledger `runs` must be a list of objects.")
        ]
    seen_ids: set[str] = set()
    for idx, item in enumerate(runs):
        if not isinstance(item, dict):
            return None, [
                _invalid_run_ledger_finding(file_label, f"Run ledger `runs[{idx}]` must be an object.")
            ]
        for key in ("id", "command", "path", "sha256"):
            val = item.get(key)
            if not isinstance(val, str) or not val.strip():
                return None, [
                    _invalid_run_ledger_finding(
                        file_label,
                        f"Run ledger `runs[{idx}].{key}` must be a non-empty string.",
                    )
                ]
        rid = str(item["id"]).strip()
        if rid in seen_ids:
            return None, [
                _invalid_run_ledger_finding(
                    file_label,
                    f"Run ledger contains duplicate `id` `{rid}` at `runs[{idx}]`.",
                )
            ]
        seen_ids.add(rid)
        if not is_valid_sha256(item.get("sha256")):
            return None, [
                _invalid_run_ledger_finding(
                    file_label,
                    f"Run ledger `runs[{idx}].sha256` must be a 64-character hexadecimal SHA-256 digest.",
                )
            ]
    return payload, []


def find_run_record(ledger: dict[str, Any] | None, run_id: str) -> dict[str, Any] | None:
    if not ledger:
        return None
    target_id = run_id.strip()
    for item in ledger.get("runs", []):
        if isinstance(item, dict) and str(item.get("id", "")).strip() == target_id:
            return item
    return None


def record_run(
    repo_root: Path,
    *,
    run_id: str,
    result_path: str | Path,
    command: str,
    seed: int | str | None = None,
    split: str | None = None,
    corner: str | None = None,
    runs_path: str | Path | None = None,
) -> dict[str, Any]:
    """Hash a result artifact and upsert its provenance record into `.amc/runs.json`."""
    rid = str(run_id or "").strip()
    cmd = str(command or "").strip()
    if not rid:
        raise ValueError("`run_id` must be a non-empty string.")
    if not cmd:
        raise ValueError("`command` must be a non-empty string.")

    root = Path(repo_root).resolve()
    raw_target = Path(result_path)
    target = raw_target.resolve() if raw_target.is_absolute() else (root / raw_target).resolve()
    if not target.is_relative_to(root):
        raise ValueError(f"Result path `{result_path}` must resolve inside repository root `{root.as_posix()}`.")
    if not target.is_file():
        raise FileNotFoundError(f"Result file does not exist: `{target.as_posix()}`.")

    rel_target = target.relative_to(root).as_posix()
    digest = sha256_file(target)

    target_ledger = Path(runs_path) if runs_path is not None else root / DEFAULT_RUN_LEDGER_RELPATH
    target_ledger = target_ledger.resolve() if target_ledger.is_absolute() else (root / target_ledger).resolve()
    if not target_ledger.is_relative_to(root):
        raise ValueError(
            f"Run ledger path `{runs_path}` must resolve inside repository root `{root.as_posix()}`."
        )

    if target_ledger.is_file():
        ledger, findings = load_run_ledger(root, target_ledger)
        if ledger is None or findings:
            msg = "; ".join(f.message for f in findings) or "Existing run ledger is invalid."
            raise ValueError(msg)
    else:
        ledger = {"schema": EXPECTED_RUN_LEDGER_SCHEMA, "runs": []}

    record: dict[str, Any] = {
        "id": rid,
        "command": cmd,
        "seed": seed,
        "split": split.strip() if isinstance(split, str) and split.strip() else None,
        "corner": corner.strip() if isinstance(corner, str) and corner.strip() else None,
        "path": rel_target,
        "sha256": digest,
        "recorded_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }

    runs = list(ledger.get("runs", []))
    replaced = False
    for idx, existing in enumerate(runs):
        if isinstance(existing, dict) and str(existing.get("id", "")).strip() == rid:
            runs[idx] = record
            replaced = True
            break
    if not replaced:
        runs.append(record)

    payload = {
        "schema": EXPECTED_RUN_LEDGER_SCHEMA,
        "runs": runs,
    }
    write_lf(target_ledger, json.dumps(payload, indent=2, ensure_ascii=False) + "\n", force=True)
    return {
        "ok": True,
        "ledger_path": target_ledger.as_posix(),
        "record": record,
        "updated": replaced,
        "total_runs": len(runs),
    }
