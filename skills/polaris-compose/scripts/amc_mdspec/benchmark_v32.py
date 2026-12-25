#!/usr/bin/env python3
"""Zero-dependency v3.2 pre-registered LightRAG falsifier harness for POLARIS.

Validates a shared-parser corpus manifest, scores baseline and candidate RAG
runs, enforces LightRAG security preconditions, and applies a deterministic
Go/No-Go gate. Synthetic smoke tests can never be confused with a passing
>=200-paper gate.
"""

from __future__ import annotations

import json
import math
import posixpath
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .research_profile import _check_lightrag_env_security
from .scaffold import write_lf

CORPUS_MANIFEST_SCHEMA = "polaris.rag_corpus/v1"
RUN_RESULT_SCHEMA = "polaris.rag_run/v1"
EVAL_REPORT_SCHEMA = "polaris.rag_eval/v1"
MIN_CORPUS_PAPERS = 200
DEFAULT_THRESHOLDS: dict[str, float] = {
    "min_recall_gain": 0.05,
    "min_contradiction_precision_gain": 0.05,
    "max_metric_regression": 0.02,
    "max_cost_ratio": 2.0,
    "max_p95_latency_ms": 15000.0,
    "max_provenance_leak_rate": 0.0,
}

_LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_LEAK_PROVENANCE = frozenset({"INFERRED", "AMBIGUOUS", "UNKNOWN"})
_PARSED_MD_SUFFIXES = (".md", ".markdown", ".txt")


def _as_str(value: Any) -> str:
    return str(value).strip() if value is not None else ""


def _as_list(value: Any) -> list[Any]:
    return list(value) if isinstance(value, list) else []


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_int(value: Any, default: int = 0) -> int:
    if isinstance(value, bool):
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _load_json(path: Path) -> tuple[Any | None, str | None]:
    target = Path(path)
    try:
        text = target.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return None, f"Failed to read {target.as_posix()}: {exc}"
    try:
        return json.loads(text), None
    except json.JSONDecodeError as exc:
        return None, f"Invalid JSON in {target.as_posix()}: {exc}"


def _is_pdf_path(value: str) -> bool:
    return value.lower().endswith(".pdf")


def _is_parsed_markdown_path(value: str) -> bool:
    lowered = value.lower()
    return lowered.endswith(_PARSED_MD_SUFFIXES)


def _doc_ids(values: Any) -> list[str]:
    ids: list[str] = []
    for item in _as_list(values):
        token = _as_str(item)
        if token:
            ids.append(token)
    return ids


def _unique_preserve(values: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for item in values:
        if item in seen:
            continue
        seen.add(item)
        ordered.append(item)
    return ordered


def nearest_rank_percentile(values: list[float], percentile: float) -> float:
    """Return the exact nearest-rank percentile of `values` (0.0 if empty)."""
    if not values:
        return 0.0
    ordered = sorted(float(v) for v in values)
    n = len(ordered)
    if percentile <= 0:
        return ordered[0]
    rank = int(math.ceil((percentile / 100.0) * n))
    rank = min(max(rank, 1), n)
    return ordered[rank - 1]


def validate_corpus_manifest(
    manifest_path: Path,
    *,
    min_papers: int = MIN_CORPUS_PAPERS,
    allow_smoke_test: bool = False,
) -> dict[str, Any]:
    """Validate a `polaris.rag_corpus/v1` manifest and shared-parser control."""
    errors: list[str] = []
    payload, load_error = _load_json(Path(manifest_path))
    empty = {
        "ok": False,
        "paper_count": 0,
        "query_count": 0,
        "seeded_contradiction_queries": 0,
        "shared_parser": "",
        "smoke_test": False,
        "eligible_for_gate": False,
        "errors": [load_error or "Manifest could not be loaded."],
        "manifest": None,
    }
    if load_error or not isinstance(payload, dict):
        if load_error is None:
            empty["errors"] = ["Corpus manifest must be a JSON object."]
        return empty

    schema = _as_str(payload.get("schema"))
    if schema != CORPUS_MANIFEST_SCHEMA:
        errors.append(
            f"Manifest schema must be `{CORPUS_MANIFEST_SCHEMA}`; got {schema!r}."
        )

    shared_parser = _as_str(payload.get("shared_parser"))
    if not shared_parser:
        errors.append("Manifest `shared_parser` must be a non-empty string (for example `mineru` or `paper-processing`).")

    documents = payload.get("documents")
    if not isinstance(documents, list):
        errors.append("Manifest `documents` must be a list.")
        documents = []

    queries = payload.get("queries")
    if not isinstance(queries, list):
        errors.append("Manifest `queries` must be a list.")
        queries = []

    seen_docs: set[str] = set()
    seen_sha256: set[str] = set()
    seen_md_paths: set[str] = set()
    paper_count = 0
    for idx, raw in enumerate(documents):
        if not isinstance(raw, dict):
            errors.append(f"documents[{idx}] must be an object.")
            continue
        doc_id = _as_str(raw.get("doc_id"))
        if not doc_id:
            errors.append(f"documents[{idx}] is missing a non-empty `doc_id`.")
            continue
        if doc_id in seen_docs:
            errors.append(f"Duplicate document `doc_id`: {doc_id}.")
            continue
        seen_docs.add(doc_id)

        parsed_md_path = _as_str(raw.get("parsed_md_path"))
        sha256 = _as_str(raw.get("sha256"))
        is_duplicate_content = False
        if parsed_md_path:
            norm_path = posixpath.normpath(parsed_md_path.replace("\\", "/")).lstrip("/").lower()
            if norm_path in ("", ".") or norm_path == ".." or norm_path.startswith("../"):
                errors.append(f"Document `{doc_id}` has invalid normalized `parsed_md_path`: {parsed_md_path}.")
                is_duplicate_content = True
            elif norm_path in seen_md_paths:
                errors.append(f"Duplicate document `parsed_md_path`: {parsed_md_path} (doc_id `{doc_id}`).")
                is_duplicate_content = True
            else:
                seen_md_paths.add(norm_path)
        if sha256:
            norm_sha = sha256.lower()
            if norm_sha in seen_sha256:
                errors.append(f"Duplicate document `sha256`: {sha256} (doc_id `{doc_id}`).")
                is_duplicate_content = True
            else:
                seen_sha256.add(norm_sha)
        if not is_duplicate_content:
            paper_count += 1
        if not parsed_md_path and not sha256:
            errors.append(
                f"Document `{doc_id}` must declare `parsed_md_path` or `sha256` for the shared parsed Markdown."
            )
        if parsed_md_path and _is_pdf_path(parsed_md_path):
            errors.append(
                f"Document `{doc_id}` uses raw PDF path `{parsed_md_path}` as `parsed_md_path`; "
                "shared parsed Markdown is required."
            )
        elif parsed_md_path and not _is_parsed_markdown_path(parsed_md_path) and not sha256:
            errors.append(
                f"Document `{doc_id}` `parsed_md_path` must point at shared parsed Markdown, not `{parsed_md_path}`."
            )

        doc_parser = _as_str(raw.get("shared_parser") or raw.get("parser"))
        if doc_parser and shared_parser and doc_parser != shared_parser:
            errors.append(
                f"Document `{doc_id}` parser `{doc_parser}` does not match manifest shared_parser `{shared_parser}`."
            )

    seen_queries: set[str] = set()
    query_count = 0
    seeded_contradiction_queries = 0
    known_docs = set(seen_docs)
    for idx, raw in enumerate(queries):
        if not isinstance(raw, dict):
            errors.append(f"queries[{idx}] must be an object.")
            continue
        query_id = _as_str(raw.get("query_id"))
        if not query_id:
            errors.append(f"queries[{idx}] is missing a non-empty `query_id`.")
            continue
        if query_id in seen_queries:
            errors.append(f"Duplicate query `query_id`: {query_id}.")
            continue
        seen_queries.add(query_id)
        query_count += 1

        relevant = raw.get("relevant_doc_ids")
        if not isinstance(relevant, list):
            errors.append(f"Query `{query_id}` must declare `relevant_doc_ids` as a list.")
            relevant_ids: list[str] = []
        else:
            relevant_ids = _doc_ids(relevant)
            for doc_id in relevant_ids:
                if known_docs and doc_id not in known_docs:
                    errors.append(
                        f"Query `{query_id}` relevant_doc_ids contains unknown doc_id `{doc_id}`."
                    )

        seeded = bool(raw.get("seeded_contradiction"))
        expected = raw.get("expected_contradiction_doc_ids", [])
        if expected is None:
            expected = []
        if not isinstance(expected, list):
            errors.append(
                f"Query `{query_id}` `expected_contradiction_doc_ids` must be a list when present."
            )
            expected_ids: list[str] = []
        else:
            expected_ids = _doc_ids(expected)
            for doc_id in expected_ids:
                if known_docs and doc_id not in known_docs:
                    errors.append(
                        f"Query `{query_id}` expected_contradiction_doc_ids contains unknown doc_id `{doc_id}`."
                    )
        if seeded:
            seeded_contradiction_queries += 1
            if not expected_ids:
                errors.append(
                    f"Query `{query_id}` is seeded_contradiction=true but `expected_contradiction_doc_ids` is empty."
                )

    effective_gate_floor = max(int(min_papers), MIN_CORPUS_PAPERS)
    if seeded_contradiction_queries < 1:
        if not allow_smoke_test:
            errors.append(
                "Corpus manifest must include at least 1 query with `seeded_contradiction: true` "
                "so contradiction precision is measured."
            )

    smoke_test = bool(allow_smoke_test)
    eligible_for_gate = False
    if paper_count < effective_gate_floor:
        if allow_smoke_test:
            smoke_test = True
            eligible_for_gate = False
        else:
            errors.append(
                f"Corpus has {paper_count} paper(s); pre-registered gate requires >= {effective_gate_floor}."
            )
    elif not smoke_test and not errors:
        eligible_for_gate = True

    ok = not errors
    if smoke_test and ok:
        eligible_for_gate = False

    return {
        "ok": ok,
        "paper_count": paper_count,
        "query_count": query_count,
        "seeded_contradiction_queries": seeded_contradiction_queries,
        "shared_parser": shared_parser,
        "effective_min_papers": effective_gate_floor,
        "smoke_test": smoke_test,
        "eligible_for_gate": bool(ok and eligible_for_gate and not smoke_test and paper_count >= MIN_CORPUS_PAPERS and seeded_contradiction_queries >= 1),
        "errors": errors,
        "manifest": payload,
    }


def _index_run_queries(run_payload: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = {}
    raw_queries = run_payload.get("queries")
    if isinstance(raw_queries, dict):
        for key, value in raw_queries.items():
            if isinstance(value, dict):
                query_id = _as_str(value.get("query_id") or key)
                if query_id:
                    indexed[query_id] = value
        return indexed
    for item in _as_list(raw_queries):
        if not isinstance(item, dict):
            continue
        query_id = _as_str(item.get("query_id"))
        if query_id:
            indexed[query_id] = item
    return indexed


def _retrieved_ids(record: Mapping[str, Any]) -> list[str]:
    for key in ("retrieved_doc_ids", "retrieved", "hits"):
        if key in record:
            values = record.get(key)
            if isinstance(values, list):
                ids: list[str] = []
                for item in values:
                    if isinstance(item, dict):
                        token = _as_str(item.get("doc_id") or item.get("id"))
                    else:
                        token = _as_str(item)
                    if token:
                        ids.append(token)
                return ids
    return []


def _predicted_contradiction_ids(record: Mapping[str, Any]) -> list[str]:
    for key in (
        "predicted_contradiction_doc_ids",
        "flagged_contradictions",
        "contradiction_doc_ids",
    ):
        if key in record:
            values = record.get(key)
            ids: list[str] = []
            for item in _as_list(values):
                if isinstance(item, dict):
                    token = _as_str(item.get("doc_id") or item.get("id"))
                else:
                    token = _as_str(item)
                if token:
                    ids.append(token)
            return _unique_preserve(ids)
    return []


def _query_token_total(record: Mapping[str, Any]) -> int:
    if record.get("total_tokens") is not None:
        return max(0, _as_int(record.get("total_tokens")))
    prompt = _as_int(record.get("prompt_tokens"))
    completion = _as_int(record.get("completion_tokens"))
    return max(0, prompt + completion)


def _cited_items(record: Mapping[str, Any]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for key in ("cited_entries", "answers", "citations", "references"):
        raw = record.get(key)
        if isinstance(raw, list):
            for entry in raw:
                if isinstance(entry, dict):
                    item = dict(entry)
                    if key == "references" and "written_to_references" not in item:
                        item["written_to_references"] = True
                    items.append(item)
                elif isinstance(entry, str) and entry.strip():
                    items.append({"text": entry, "cited": True})
    return items


def _entry_is_cited(entry: Mapping[str, Any]) -> bool:
    if entry.get("cited") is True:
        return True
    if entry.get("written_to_references") is True:
        return True
    if _as_str(entry.get("destination")).lower() in {"references", "reference"}:
        return True
    return False


def _entry_is_extracted(entry: Mapping[str, Any]) -> bool:
    return _as_str(entry.get("provenance")).upper() == "EXTRACTED"


def _provenance_leaks(entries: list[dict[str, Any]]) -> tuple[int, int]:
    if not entries:
        return 0, 0
    leaks = 0
    cited_total = 0
    for entry in entries:
        locator = _as_str(entry.get("locator"))
        provenance = _as_str(entry.get("provenance")).upper()
        cited = _entry_is_cited(entry)
        extracted = _entry_is_extracted(entry)
        if cited:
            cited_total += 1
            if provenance != "EXTRACTED" or not locator:
                leaks += 1
        elif extracted and not locator:
            leaks += 1
    return leaks, cited_total


def compute_run_metrics(
    manifest: dict[str, Any],
    run_payload: dict[str, Any],
    *,
    k: int = 10,
) -> dict[str, Any]:
    """Score one RAG run against a validated corpus manifest."""
    errors: list[str] = []
    if not isinstance(manifest, dict):
        return {"ok": False, "errors": ["Manifest must be an object."]}
    if not isinstance(run_payload, dict):
        return {"ok": False, "errors": ["Run payload must be an object."]}

    schema = _as_str(run_payload.get("schema"))
    if schema != RUN_RESULT_SCHEMA:
        errors.append(f"Run schema must be `{RUN_RESULT_SCHEMA}`; got {schema!r}.")

    system = _as_str(run_payload.get("system"))
    if not system:
        errors.append("Run payload must declare a non-empty `system` name.")

    manifest_parser = _as_str(manifest.get("shared_parser"))
    run_parser = _as_str(run_payload.get("shared_parser"))
    parser_mismatch = bool(manifest_parser and run_parser and run_parser != manifest_parser)
    if not run_parser:
        errors.append("Run payload must declare `shared_parser` matching the corpus manifest.")
    elif parser_mismatch:
        errors.append(
            f"Run shared_parser `{run_parser}` does not match manifest shared_parser `{manifest_parser}`."
        )

    queries = [q for q in _as_list(manifest.get("queries")) if isinstance(q, dict)]
    indexed = _index_run_queries(run_payload)
    cutoff = max(1, int(k))

    recall_scores: list[float] = []
    latencies: list[float] = []
    missing_latency_count = 0
    missing_provenance_queries = 0
    query_tokens = 0
    tp = 0
    fp = 0
    fn = 0
    leak_count = 0
    cited_count = 0

    for query in queries:
        query_id = _as_str(query.get("query_id"))
        record = indexed.get(query_id, {})
        relevant = set(_doc_ids(query.get("relevant_doc_ids")))
        retrieved = _retrieved_ids(record)[:cutoff]
        if relevant:
            hit = len(set(retrieved) & relevant)
            recall_scores.append(hit / float(len(relevant)))

        if record:
            raw_lat = record.get("latency_ms")
            if raw_lat is None or isinstance(raw_lat, bool):
                missing_latency_count += 1
            else:
                try:
                    lat_val = float(raw_lat)
                except (TypeError, ValueError):
                    missing_latency_count += 1
                else:
                    if math.isfinite(lat_val) and lat_val >= 0.0:
                        latencies.append(lat_val)
                    else:
                        missing_latency_count += 1
            query_tokens += _query_token_total(record)
        else:
            missing_latency_count += 1

        expected = set(_doc_ids(query.get("expected_contradiction_doc_ids")))
        if not bool(query.get("seeded_contradiction")):
            expected = set()
        predicted = set(_predicted_contradiction_ids(record))
        tp += len(predicted & expected)
        fp += len(predicted - expected)
        fn += len(expected - predicted)

        cited_items = _cited_items(record)
        leaks, total_cited = _provenance_leaks(cited_items)
        if total_cited == 0:
            missing_provenance_queries += 1
        leak_count += leaks
        cited_count += total_cited

    recall_at_k = (sum(recall_scores) / float(len(recall_scores))) if recall_scores else 0.0
    precision = (tp / float(tp + fp)) if (tp + fp) > 0 else 0.0
    recall = (tp / float(tp + fn)) if (tp + fn) > 0 else 0.0
    f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    index_tokens = max(0, _as_int(run_payload.get("index_tokens")))
    total_tokens = query_tokens + index_tokens
    leak_rate = (leak_count / float(cited_count)) if cited_count else 1.0
    missing_query_results = sum(
        1 for query in queries if _as_str(query.get("query_id")) not in indexed
    )

    metrics = {
        "ok": not errors,
        "errors": errors,
        "parser_mismatch": parser_mismatch,
        "system": system,
        "shared_parser": run_parser,
        "k": cutoff,
        "recall_at_10": recall_at_k,
        "seeded_contradiction_precision": precision,
        "seeded_contradiction_recall": recall,
        "seeded_contradiction_f1": f1,
        "contradiction_tp": tp,
        "contradiction_fp": fp,
        "contradiction_fn": fn,
        "p50_latency_ms": nearest_rank_percentile(latencies, 50.0) if latencies else None,
        "p95_latency_ms": nearest_rank_percentile(latencies, 95.0) if latencies else None,
        "missing_latency_count": missing_latency_count,
        "query_tokens": query_tokens,
        "index_tokens": index_tokens,
        "total_tokens": total_tokens,
        "provenance_leak_count": leak_count,
        "provenance_cited_count": cited_count,
        "missing_provenance_queries": missing_provenance_queries,
        "provenance_leak_rate": leak_rate,
        "query_count": len(queries),
        "missing_query_results": missing_query_results,
    }
    if run_payload.get("total_cost_usd") is not None:
        metrics["total_cost_usd"] = _as_float(run_payload.get("total_cost_usd"))
    return metrics


def _merged_thresholds(thresholds: Mapping[str, float] | None) -> dict[str, float]:
    merged = dict(DEFAULT_THRESHOLDS)
    if thresholds:
        for key, value in thresholds.items():
            if key in merged:
                merged[key] = float(value)
    return merged


def _security_posture_errors(run_payload: Mapping[str, Any]) -> list[str]:
    posture = run_payload.get("security_posture")
    if not isinstance(posture, dict):
        return [
            "Candidate run is missing `security_posture` with local `host` and `auth_enabled: true`."
        ]
    errors: list[str] = []
    host = _as_str(posture.get("host"))
    if host not in _LOCAL_HOSTS:
        errors.append(
            f"Candidate LightRAG host must be one of {sorted(_LOCAL_HOSTS)}; got {host!r}."
        )
    if posture.get("auth_enabled") is not True:
        errors.append("Candidate LightRAG `security_posture.auth_enabled` must be true.")
    return errors


def _finite_nonneg_float(raw: Any) -> float | None:
    if raw is None or isinstance(raw, bool):
        return None
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return None
    return val if (math.isfinite(val) and val >= 0.0) else None


def _cost_ratio(
    baseline_run: Mapping[str, Any],
    candidate_run: Mapping[str, Any],
    baseline_metrics: Mapping[str, Any],
    candidate_metrics: Mapping[str, Any],
) -> tuple[float | None, str, bool]:
    base_usd = _finite_nonneg_float(baseline_run.get("total_cost_usd"))
    cand_usd = _finite_nonneg_float(candidate_run.get("total_cost_usd"))
    if baseline_run.get("total_cost_usd") is not None or candidate_run.get("total_cost_usd") is not None:
        if base_usd is not None and cand_usd is not None and base_usd > 0.0:
            return cand_usd / base_usd, "total_cost_usd", True
        return None, "invalid_total_cost_usd", False
    base_tokens = _as_int(baseline_metrics.get("total_tokens"))
    cand_tokens = _as_int(candidate_metrics.get("total_tokens"))
    if base_tokens > 0 and cand_tokens > 0:
        return cand_tokens / float(base_tokens), "total_tokens", True
    return None, "missing_cost_or_tokens", False


def evaluate_lightrag_falsifier(
    manifest_path: Path,
    baseline_run_path: Path,
    candidate_run_path: Path,
    *,
    repo_root: Path | None = None,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
    lightrag_binary_available: bool = False,
    min_papers: int = MIN_CORPUS_PAPERS,
    allow_smoke_test: bool = False,
    thresholds: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """Apply the pre-registered LightRAG falsifier gate to baseline vs candidate runs."""
    gates = _merged_thresholds(thresholds)
    report: dict[str, Any] = {
        "schema": EVAL_REPORT_SCHEMA,
        "ok": False,
        "decision": "BLOCKED_INVALID_MANIFEST",
        "failed_gates": [],
        "errors": [],
        "thresholds": gates,
        "min_papers": int(min_papers),
        "allow_smoke_test": bool(allow_smoke_test),
    }

    validation = validate_corpus_manifest(
        Path(manifest_path),
        min_papers=min_papers,
        allow_smoke_test=allow_smoke_test,
    )
    report["manifest_validation"] = {
        key: validation[key]
        for key in (
            "ok",
            "paper_count",
            "query_count",
            "seeded_contradiction_queries",
            "shared_parser",
            "smoke_test",
            "eligible_for_gate",
            "errors",
        )
    }
    if not validation.get("ok"):
        errors = list(validation.get("errors") or [])
        report["errors"] = errors
        too_small = any("pre-registered gate requires" in item for item in errors)
        schema_or_structure = any(
            "pre-registered gate requires" not in item for item in errors
        )
        if too_small and not schema_or_structure:
            report["decision"] = "BLOCKED_CORPUS_TOO_SMALL"
        else:
            report["decision"] = "BLOCKED_INVALID_MANIFEST"
        return report

    manifest = validation.get("manifest")
    if not isinstance(manifest, dict):
        report["errors"] = ["Validated manifest payload is missing."]
        report["decision"] = "BLOCKED_INVALID_MANIFEST"
        return report

    baseline_payload, baseline_error = _load_json(Path(baseline_run_path))
    candidate_payload, candidate_error = _load_json(Path(candidate_run_path))
    load_errors = [err for err in (baseline_error, candidate_error) if err]
    if load_errors or not isinstance(baseline_payload, dict) or not isinstance(candidate_payload, dict):
        if not isinstance(baseline_payload, dict) and not baseline_error:
            load_errors.append("Baseline run payload must be a JSON object.")
        if not isinstance(candidate_payload, dict) and not candidate_error:
            load_errors.append("Candidate run payload must be a JSON object.")
        report["errors"] = load_errors
        report["decision"] = "BLOCKED_INVALID_MANIFEST"
        return report

    security_errors: list[str] = []
    check_root = Path(repo_root) if repo_root is not None else Path.cwd()
    check_cwd = Path(cwd) if cwd is not None else Path.cwd()
    env_warnings = _check_lightrag_env_security(
        check_root,
        cwd=check_cwd,
        env=env,
        lightrag_binary_available=lightrag_binary_available,
    )
    security_errors.extend(env_warnings)
    security_errors.extend(_security_posture_errors(candidate_payload))
    report["security"] = {
        "env_warnings": env_warnings,
        "candidate_posture": candidate_payload.get("security_posture"),
        "errors": security_errors,
    }
    if security_errors:
        report["errors"] = security_errors
        report["decision"] = "BLOCKED_SECURITY_NONCOMPLIANT"
        report["failed_gates"] = ["security"]
        return report

    manifest_parser = _as_str(manifest.get("shared_parser"))
    baseline_parser = _as_str(baseline_payload.get("shared_parser"))
    candidate_parser = _as_str(candidate_payload.get("shared_parser"))
    parser_errors: list[str] = []
    if not baseline_parser or baseline_parser != manifest_parser:
        parser_errors.append(
            f"Baseline shared_parser `{baseline_parser}` does not match manifest `{manifest_parser}`."
        )
    if not candidate_parser or candidate_parser != manifest_parser:
        parser_errors.append(
            f"Candidate shared_parser `{candidate_parser}` does not match manifest `{manifest_parser}`."
        )
    report["shared_parser"] = {
        "manifest": manifest_parser,
        "baseline": baseline_parser,
        "candidate": candidate_parser,
    }
    if parser_errors:
        report["errors"] = parser_errors
        report["decision"] = "BLOCKED_PARSER_CONFOUNDED"
        report["failed_gates"] = ["shared_parser"]
        return report

    baseline_metrics = compute_run_metrics(manifest, baseline_payload)
    candidate_metrics = compute_run_metrics(manifest, candidate_payload)
    report["baseline"] = baseline_metrics
    report["candidate"] = candidate_metrics
    metric_errors = list(baseline_metrics.get("errors") or []) + list(
        candidate_metrics.get("errors") or []
    )
    if metric_errors:
        report["errors"] = metric_errors
        if baseline_metrics.get("parser_mismatch") or candidate_metrics.get("parser_mismatch"):
            report["decision"] = "BLOCKED_PARSER_CONFOUNDED"
            report["failed_gates"] = ["shared_parser"]
        else:
            report["decision"] = "BLOCKED_INVALID_MANIFEST"
        return report

    incomplete_errors: list[str] = []
    if int(baseline_metrics.get("missing_query_results") or 0) > 0:
        incomplete_errors.append(
            f"Baseline run is missing {baseline_metrics['missing_query_results']} query result(s)."
        )
    if int(candidate_metrics.get("missing_query_results") or 0) > 0:
        incomplete_errors.append(
            f"Candidate run is missing {candidate_metrics['missing_query_results']} query result(s)."
        )
    if incomplete_errors:
        report["errors"] = incomplete_errors
        report["decision"] = "BLOCKED_INCOMPLETE_RUN"
        report["failed_gates"] = ["completeness"]
        return report

    delta_recall = float(candidate_metrics["recall_at_10"]) - float(baseline_metrics["recall_at_10"])
    delta_precision = float(candidate_metrics["seeded_contradiction_precision"]) - float(
        baseline_metrics["seeded_contradiction_precision"]
    )
    cost_ratio, cost_basis, cost_measured = _cost_ratio(
        baseline_payload, candidate_payload, baseline_metrics, candidate_metrics
    )
    report["deltas"] = {
        "delta_recall_at_10": delta_recall,
        "delta_contradiction_precision": delta_precision,
        "cost_ratio": cost_ratio,
        "cost_basis": cost_basis,
        "cost_measured": cost_measured,
    }

    provenance_ok = (
        int(baseline_metrics.get("provenance_cited_count") or 0) > 0
        and int(baseline_metrics.get("missing_provenance_queries") or 0) == 0
        and float(baseline_metrics["provenance_leak_rate"]) <= float(gates["max_provenance_leak_rate"])
        and int(candidate_metrics.get("provenance_cited_count") or 0) > 0
        and int(candidate_metrics.get("missing_provenance_queries") or 0) == 0
        and float(candidate_metrics["provenance_leak_rate"]) <= float(gates["max_provenance_leak_rate"])
    )
    quality_ok = (
        int(validation.get("seeded_contradiction_queries") or 0) >= 1
        and (
            (
                delta_recall >= float(gates["min_recall_gain"])
                and delta_precision >= -float(gates["max_metric_regression"])
            )
            or (
                delta_precision >= float(gates["min_contradiction_precision_gain"])
                and delta_recall >= -float(gates["max_metric_regression"])
            )
        )
    )
    cost_ok = bool(cost_measured and cost_ratio is not None and cost_ratio <= float(gates["max_cost_ratio"]))
    base_p95 = baseline_metrics.get("p95_latency_ms")
    cand_p95 = candidate_metrics.get("p95_latency_ms")
    latency_ok = (
        base_p95 is not None
        and int(baseline_metrics.get("missing_latency_count") or 0) == 0
        and cand_p95 is not None
        and int(candidate_metrics.get("missing_latency_count") or 0) == 0
        and float(cand_p95) <= float(gates["max_p95_latency_ms"])
    )
    checks = {
        "provenance_ok": provenance_ok,
        "quality_ok": quality_ok,
        "cost_ok": cost_ok,
        "latency_ok": latency_ok,
    }
    report["checks"] = checks
    failed_gates: list[str] = []
    if not provenance_ok:
        failed_gates.append("provenance")
    if not quality_ok:
        failed_gates.append("quality")
    if not cost_ok:
        failed_gates.append("cost")
    if not latency_ok:
        failed_gates.append("latency")
    report["failed_gates"] = failed_gates
    would_pass = bool(provenance_ok and quality_ok and cost_ok and latency_ok)
    report["would_pass_thresholds"] = would_pass

    smoke_test = bool(validation.get("smoke_test"))
    paper_count = int(validation.get("paper_count") or 0)
    eligible = bool(validation.get("eligible_for_gate")) and not smoke_test and paper_count >= MIN_CORPUS_PAPERS
    report["smoke_test"] = smoke_test
    report["eligible_for_gate"] = eligible
    if smoke_test or paper_count < MIN_CORPUS_PAPERS:
        report["decision"] = "SMOKE_TEST_ONLY_NOT_ELIGIBLE_FOR_GATE"
        report["ok"] = True
        return report
    if would_pass and eligible:
        report["decision"] = "APPROVE_LIGHTRAG_ADAPTER"
        report["ok"] = True
        return report
    report["decision"] = "REJECT_KEEP_SIMPLE_STACK"
    report["ok"] = True
    return report


def render_eval_markdown(report: dict[str, Any]) -> str:
    """Render a lint-clean CommonMark evaluation report."""
    decision = _as_str(report.get("decision")) or "UNKNOWN"
    validation = report.get("manifest_validation") if isinstance(report.get("manifest_validation"), dict) else {}
    baseline = report.get("baseline") if isinstance(report.get("baseline"), dict) else {}
    candidate = report.get("candidate") if isinstance(report.get("candidate"), dict) else {}
    deltas = report.get("deltas") if isinstance(report.get("deltas"), dict) else {}
    checks = report.get("checks") if isinstance(report.get("checks"), dict) else {}
    failed = report.get("failed_gates") if isinstance(report.get("failed_gates"), list) else []
    errors = report.get("errors") if isinstance(report.get("errors"), list) else []

    def _fmt(value: Any) -> str:
        if isinstance(value, float):
            return f"{value:.6f}".rstrip("0").rstrip(".")
        if value is None:
            return ""
        return str(value)

    lines = [
        "# POLARIS v3.2 LightRAG Falsifier Report",
        "",
        "This navigation report records one pre-registered baseline-versus-candidate evaluation.",
        "",
        f"- Decision: `{decision}`",
        f"- Eligible for gate: `{bool(report.get('eligible_for_gate'))}`",
        f"- Smoke test: `{bool(report.get('smoke_test'))}`",
        f"- Would pass thresholds: `{bool(report.get('would_pass_thresholds'))}`",
        f"- Paper count: `{validation.get('paper_count', 0)}`",
        f"- Query count: `{validation.get('query_count', 0)}`",
        f"- Shared parser: `{validation.get('shared_parser', '')}`",
        "",
        "## Metrics",
        "",
        "| Metric | Baseline | Candidate |",
        "| --- | --- | --- |",
        f"| recall@10 | {_fmt(baseline.get('recall_at_10'))} | {_fmt(candidate.get('recall_at_10'))} |",
        f"| seeded_contradiction_precision | {_fmt(baseline.get('seeded_contradiction_precision'))} | {_fmt(candidate.get('seeded_contradiction_precision'))} |",
        f"| seeded_contradiction_recall | {_fmt(baseline.get('seeded_contradiction_recall'))} | {_fmt(candidate.get('seeded_contradiction_recall'))} |",
        f"| total_tokens | {_fmt(baseline.get('total_tokens'))} | {_fmt(candidate.get('total_tokens'))} |",
        f"| p95_latency_ms | {_fmt(baseline.get('p95_latency_ms'))} | {_fmt(candidate.get('p95_latency_ms'))} |",
        f"| provenance_leak_rate | {_fmt(baseline.get('provenance_leak_rate'))} | {_fmt(candidate.get('provenance_leak_rate'))} |",
        "",
        "## Deltas and gates",
        "",
        f"- delta_recall_at_10: `{_fmt(deltas.get('delta_recall_at_10'))}`",
        f"- delta_contradiction_precision: `{_fmt(deltas.get('delta_contradiction_precision'))}`",
        f"- cost_ratio: `{_fmt(deltas.get('cost_ratio'))}`",
        f"- provenance_ok: `{bool(checks.get('provenance_ok'))}`",
        f"- quality_ok: `{bool(checks.get('quality_ok'))}`",
        f"- cost_ok: `{bool(checks.get('cost_ok'))}`",
        f"- latency_ok: `{bool(checks.get('latency_ok'))}`",
        f"- failed_gates: `{', '.join(str(item) for item in failed) if failed else 'none'}`",
        "",
    ]
    if errors:
        lines.extend(["## Errors", ""])
        for item in errors:
            lines.append(f"- {item}")
        lines.append("")
    lines.extend(
        [
            "<details>",
            "<summary>Machine-Readable Contract (amc-spec)</summary>",
            "",
            "```amc-spec",
            "{",
            '  "schema": "amc.spec/v1",',
            '  "tier": "index",',
            '  "authority": "navigation"',
            "}",
            "```",
            "",
            "</details>",
            "",
        ]
    )
    return "\n".join(lines)


def scaffold_benchmark_template(output_dir: Path, *, force: bool = False) -> list[Path]:
    """Write starter corpus/baseline/candidate JSON templates for a falsifier run."""
    target_dir = Path(output_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema": CORPUS_MANIFEST_SCHEMA,
        "shared_parser": "mineru",
        "documents": [
            {
                "doc_id": "paper-001",
                "parsed_md_path": "parsed/paper-001.md",
                "sha256": "replace-with-parsed-markdown-sha256",
                "shared_parser": "mineru",
            }
        ],
        "queries": [
            {
                "query_id": "q-001",
                "text": "Which parsed papers support the seeded claim?",
                "relevant_doc_ids": ["paper-001"],
                "seeded_contradiction": False,
                "expected_contradiction_doc_ids": [],
            },
            {
                "query_id": "q-002",
                "text": "Does paper-001 contradict the seeded claim?",
                "relevant_doc_ids": ["paper-001"],
                "seeded_contradiction": True,
                "expected_contradiction_doc_ids": ["paper-001"],
            },
        ],
        "notes": (
            "Replace this starter file with a pre-registered corpus of at least "
            f"{MIN_CORPUS_PAPERS} papers parsed by one shared parser."
        ),
    }
    baseline = {
        "schema": RUN_RESULT_SCHEMA,
        "system": "paper-qa+graphify",
        "shared_parser": "mineru",
        "index_tokens": 0,
        "queries": [
            {
                "query_id": "q-001",
                "retrieved_doc_ids": ["paper-001"],
                "predicted_contradiction_doc_ids": [],
                "latency_ms": 100.0,
                "prompt_tokens": 80,
                "completion_tokens": 40,
                "cited_entries": [
                    {
                        "doc_id": "paper-001",
                        "locator": "paper-001:p1:b1",
                        "provenance": "EXTRACTED",
                        "cited": True,
                    }
                ],
            },
            {
                "query_id": "q-002",
                "retrieved_doc_ids": ["paper-001"],
                "predicted_contradiction_doc_ids": ["paper-001"],
                "latency_ms": 110.0,
                "prompt_tokens": 90,
                "completion_tokens": 50,
                "cited_entries": [
                    {
                        "doc_id": "paper-001",
                        "locator": "paper-001:p2:b1",
                        "provenance": "EXTRACTED",
                        "cited": True,
                    }
                ],
            },
        ],
    }
    candidate = {
        "schema": RUN_RESULT_SCHEMA,
        "system": "LightRAG",
        "shared_parser": "mineru",
        "index_tokens": 0,
        "security_posture": {
            "host": "127.0.0.1",
            "auth_enabled": True,
        },
        "queries": [
            {
                "query_id": "q-001",
                "retrieved_doc_ids": ["paper-001"],
                "predicted_contradiction_doc_ids": [],
                "latency_ms": 120.0,
                "prompt_tokens": 100,
                "completion_tokens": 40,
                "cited_entries": [
                    {
                        "doc_id": "paper-001",
                        "locator": "paper-001:p1:b1",
                        "provenance": "EXTRACTED",
                        "cited": True,
                    }
                ],
            },
            {
                "query_id": "q-002",
                "retrieved_doc_ids": ["paper-001"],
                "predicted_contradiction_doc_ids": ["paper-001"],
                "latency_ms": 130.0,
                "prompt_tokens": 110,
                "completion_tokens": 50,
                "cited_entries": [
                    {
                        "doc_id": "paper-001",
                        "locator": "paper-001:p2:b1",
                        "provenance": "EXTRACTED",
                        "cited": True,
                    }
                ],
            },
        ],
    }
    written: list[Path] = []
    files = (
        ("corpus_manifest.example.json", manifest),
        ("baseline_run.example.json", baseline),
        ("candidate_run.example.json", candidate),
    )
    for name, payload in files:
        path = target_dir / name
        write_lf(path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n", force=force)
        written.append(path)
    return written
