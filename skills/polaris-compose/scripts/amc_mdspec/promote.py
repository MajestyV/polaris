"""Fail-closed promotion bridge from `.amc/research/evidence.json` to `.amc/citations.json`.

Only `EXTRACTED` evidence rows with resolvable DOI or arXiv identifiers and
full-text (non-`#abstract`) locators may be promoted. `INFERRED`, `AMBIGUOUS`,
`UNKNOWN`, `provisional`, advisory-token, and abstract-only entries are
explicitly rejected.
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence
from urllib.error import HTTPError, URLError

from .citations import (
    DEFAULT_LEDGER_RELPATH,
    EXPECTED_LEDGER_SCHEMA,
    load_citation_ledger,
    match_ledger_record,
)
from .research_profile import (
    EVIDENCE_SCHEMA,
    extract_evidence_identifiers,
    has_fulltext_locator_depth,
    is_abstract_only_locator,
    is_advisory_locator,
    is_placeholder_locator,
)
from .scaffold import write_lf
from .verify_citations import (
    HttpGet,
    _upsert_record,
    _write_ledger,
    fetch_arxiv_id,
    fetch_crossref_doi,
    fetch_openalex_doi,
    format_citation_from_record,
)


def _escape_md_cell(text: str) -> str:
    return " ".join(str(text or "").replace("|", "\\|").splitlines()).strip()


def _record_from_remote(
    *,
    doi: str | None,
    arxiv: str | None,
    meta: dict[str, Any],
) -> dict[str, Any]:
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rec_id = f"doi:{doi}" if doi else f"arxiv:{arxiv}"
    url = str(meta.get("url") or "").strip()
    if not url:
        url = f"https://doi.org/{doi}" if doi else f"https://arxiv.org/abs/{arxiv}"
    return {
        "id": rec_id,
        "doi": doi,
        "arxiv": arxiv,
        "url": url,
        "title": meta.get("title") or "",
        "first_author": meta.get("first_author") or "",
        "authors": meta.get("authors") or [],
        "year": meta.get("year"),
        "venue": meta.get("venue") or "",
        "volume": meta.get("volume") or "",
        "pages": meta.get("pages") or "",
        "work_type": meta.get("work_type") or "",
        "retracted": bool(meta.get("retracted", False)),
        "published_doi": meta.get("published_doi"),
        "source": meta.get("source") or "remote",
        "verified_at": now_iso,
        "aliases": [],
        "claims": [],
    }


def _fetch_identifier_meta(
    *,
    doi: str | None,
    arxiv: str | None,
    timeout: float,
    http_get: HttpGet | None,
) -> dict[str, Any]:
    if doi:
        crossref_exc: Exception | None = None
        meta: dict[str, Any] | None = None
        try:
            meta = fetch_crossref_doi(doi, timeout=timeout, http_get=http_get)
        except (
            LookupError,
            HTTPError,
            URLError,
            TimeoutError,
            OSError,
            ValueError,
            json.JSONDecodeError,
        ) as exc:
            crossref_exc = exc
            meta = None

        try:
            openalex = fetch_openalex_doi(doi, timeout=timeout, http_get=http_get)
            if meta is None:
                meta = openalex
            else:
                if openalex.get("retracted"):
                    meta["retracted"] = True
                for field_name in ("title", "first_author", "work_type"):
                    if not meta.get(field_name) and openalex.get(field_name):
                        meta[field_name] = openalex[field_name]
                if meta.get("year") is None and openalex.get("year") is not None:
                    meta["year"] = openalex["year"]
                meta["openalex"] = {
                    "retracted": openalex.get("retracted"),
                    "title": openalex.get("title"),
                }
        except (
            LookupError,
            HTTPError,
            URLError,
            TimeoutError,
            OSError,
            ValueError,
            json.JSONDecodeError,
        ):
            if meta is None:
                if crossref_exc is not None:
                    raise crossref_exc
                raise
            if not meta.get("title"):
                raise
        assert meta is not None
        return meta

    assert arxiv is not None
    return fetch_arxiv_id(arxiv, timeout=timeout, http_get=http_get)


def render_claim_audit_markdown(
    promoted: Sequence[dict[str, Any]],
    *,
    lang: str = "en",
) -> str:
    """Render scaffolded Layer-4 Claim Audit rows and formatted references."""
    lines: list[str] = [
        "## Claim Audit",
        "",
        "| Ref | Claim in Draft | Locator | Entailment Status |",
        "| --- | --- | --- | --- |",
    ]
    ref_lines: list[str] = []
    ref_num = 0
    seen_ident_to_num: dict[str, int] = {}

    for item in promoted:
        claim = _escape_md_cell(str(item.get("claim") or ""))
        locator = _escape_md_cell(str(item.get("locator") or ""))
        ids_info = item.get("identifiers") or []
        row_ref_nums: list[int] = []
        for ident in ids_info:
            key = str(ident.get("id") or "")
            if key not in seen_ident_to_num:
                ref_num += 1
                seen_ident_to_num[key] = ref_num
                rec = ident.get("record")
                if isinstance(rec, dict):
                    formatted = format_citation_from_record(rec, ref_num=ref_num, lang=lang, output_format="md")
                    ref_lines.append(formatted["reference_line"])
            row_ref_nums.append(seen_ident_to_num[key])
        ref_cell = ", ".join(f"[{n}]" for n in row_ref_nums) if row_ref_nums else "[?]"
        status = "provisional (confirm draft entailment)"
        lines.append(f"| {ref_cell} | {claim} | `{locator}` | {status} |")

    if ref_lines:
        lines.extend(["", "## References (Scaffolded from Verified Ledger)", ""])
        for idx, ref_line in enumerate(ref_lines):
            suffix = "  " if idx < len(ref_lines) - 1 else ""
            lines.append(ref_line + suffix)

    return "\n".join(lines) + "\n"


def promote_evidence(
    repo_root: Path,
    *,
    evidence_path: Path | None = None,
    ledger_path: Path | None = None,
    entry_ids: Sequence[str] | None = None,
    online: bool = False,
    write_ledger: bool = False,
    claim_audit_out: Path | None = None,
    lang: str = "en",
    force: bool = False,
    timeout: float = 15.0,
    http_get: HttpGet | None = None,
) -> dict[str, Any]:
    """Audit `.amc/research/evidence.json` and promote eligible `EXTRACTED` rows."""
    root = Path(repo_root).resolve()
    ev_path = Path(evidence_path) if evidence_path is not None else root / ".amc" / "research" / "evidence.json"
    if not ev_path.is_absolute():
        ev_path = root / ev_path
    if not ev_path.is_file():
        raise FileNotFoundError(f"Evidence file does not exist: {ev_path.as_posix()}")

    raw_payload = json.loads(ev_path.read_text(encoding="utf-8"))
    if not isinstance(raw_payload, dict) or raw_payload.get("schema") != EVIDENCE_SCHEMA:
        raise ValueError(f"Evidence file schema must be `{EVIDENCE_SCHEMA}`.")
    entries = raw_payload.get("entries")
    if not isinstance(entries, list):
        raise ValueError("Evidence file `entries` must be a list.")

    target_ledger = Path(ledger_path) if ledger_path is not None else root / DEFAULT_LEDGER_RELPATH
    if not target_ledger.is_absolute():
        target_ledger = root / target_ledger
    target_ledger = target_ledger.resolve()
    if (online and write_ledger) and not target_ledger.is_relative_to(root):
        raise ValueError(
            f"Citation ledger write target `{target_ledger.as_posix()}` must stay inside repository root `{root.as_posix()}`."
        )

    out_path: Path | None = None
    if claim_audit_out is not None:
        raw_out = Path(claim_audit_out)
        out_path = raw_out.resolve() if raw_out.is_absolute() else (root / raw_out).resolve()
        if not out_path.is_relative_to(root):
            raise ValueError(
                f"`--claim-audit-out` target `{claim_audit_out}` must stay inside repository root `{root.as_posix()}`."
            )

    if ledger_path is not None:
        if target_ledger.is_file():
            ledger, ledger_findings = load_citation_ledger(root, target_ledger)
        else:
            ledger, ledger_findings = None, []
    else:
        ledger, ledger_findings = load_citation_ledger(root, None)
    if ledger is None:
        ledger = {"schema": EXPECTED_LEDGER_SCHEMA, "records": []}

    requested = [str(item).strip() for item in (entry_ids or []) if str(item).strip()]
    requested_set = set(requested)
    found_requested: set[str] = set()

    promoted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    pending_records: list[dict[str, Any]] = []
    network_failed = False

    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            continue
        eid = str(entry.get("id") or f"entries[{idx}]")
        if requested_set:
            if eid not in requested_set:
                continue
            found_requested.add(eid)

        prov = str(entry.get("provenance", "")).strip().upper()
        locator = str(entry.get("locator", "")).strip()
        support = str(entry.get("support", "")).strip().lower()
        claim = str(entry.get("claim", "")).strip()

        def _reject(reason: str, detail: str) -> None:
            rejected.append(
                {
                    "id": eid,
                    "provenance": prov,
                    "locator": locator,
                    "reason": reason,
                    "detail": detail,
                }
            )

        if prov != "EXTRACTED":
            _reject(
                f"non_extracted_provenance:{prov or 'MISSING'}",
                "Only EXTRACTED entries may be promoted; INFERRED, AMBIGUOUS, and UNKNOWN stay in .amc/research/.",
            )
            continue
        if is_placeholder_locator(locator):
            _reject("missing_locator", "EXTRACTED entry requires a non-empty full-text locator.")
            continue
        if is_advisory_locator(locator):
            _reject("advisory_locator", "Advisory synthesis/note-graph tokens cannot enter governed citations.")
            continue
        if is_abstract_only_locator(locator):
            _reject(
                "abstract_only_locator",
                "Abstract-only locators cannot be promoted as full-text support; upgrade to page/section/block depth first.",
            )
            continue
        if not has_fulltext_locator_depth(locator):
            _reject(
                "missing_fulltext_locator",
                "Locator lacks a full-text page, section, figure, table, equation, or block anchor.",
            )
            continue
        if support == "provisional":
            _reject(
                "provisional_support",
                "Provisional entries require full-text verification before governed promotion.",
            )
            continue

        dois, arxivs = extract_evidence_identifiers(entry)
        ident_pairs: list[tuple[str | None, str | None]] = [(d, None) for d in dois] + [(None, a) for a in arxivs]
        if not ident_pairs:
            _reject(
                "missing_resolvable_identifier",
                "Entry has no resolvable DOI or arXiv identifier for citation-ledger verification.",
            )
            continue

        resolved_idents: list[dict[str, Any]] = []
        entry_new_records: list[dict[str, Any]] = []
        entry_failed: tuple[str, str] | None = None
        for doi, arxiv in ident_pairs:
            ident_key = f"doi:{doi}" if doi else f"arxiv:{arxiv}"
            existing = match_ledger_record(doi=doi, arxiv=arxiv, url=None, ledger=ledger)
            if existing is not None:
                if existing.get("retracted") is True:
                    entry_failed = ("retracted_in_ledger", f"{ident_key} is marked retracted in .amc/citations.json.")
                    break
                resolved_idents.append(
                    {
                        "id": ident_key,
                        "doi": doi,
                        "arxiv": arxiv,
                        "status": "already_verified",
                        "record": existing,
                    }
                )
                continue

            if not online:
                resolved_idents.append(
                    {
                        "id": ident_key,
                        "doi": doi,
                        "arxiv": arxiv,
                        "status": "pending_online_verification",
                        "record": None,
                    }
                )
                continue

            try:
                meta = _fetch_identifier_meta(doi=doi, arxiv=arxiv, timeout=timeout, http_get=http_get)
            except (
                LookupError,
                HTTPError,
                URLError,
                TimeoutError,
                OSError,
                ValueError,
                json.JSONDecodeError,
                ET.ParseError,
            ) as exc:
                network_failed = True
                entry_failed = ("lookup_failed", f"{ident_key}: {exc}")
                break

            if meta.get("retracted"):
                entry_failed = ("retracted_remote", f"{ident_key} is flagged retracted upstream.")
                break

            record = _record_from_remote(doi=doi, arxiv=arxiv, meta=meta)
            entry_new_records.append(record)
            resolved_idents.append(
                {
                    "id": ident_key,
                    "doi": doi,
                    "arxiv": arxiv,
                    "status": "verified_online",
                    "record": record,
                }
            )

        if entry_failed is not None:
            _reject(entry_failed[0], entry_failed[1])
            continue

        if write_ledger and entry_new_records:
            pending_records.extend(entry_new_records)
        promoted.append(
            {
                "id": eid,
                "claim": claim,
                "provenance": prov,
                "locator": locator,
                "identifiers": resolved_idents,
            }
        )

    for missing_id in requested:
        if missing_id not in found_requested:
            rejected.append(
                {
                    "id": missing_id,
                    "provenance": "",
                    "locator": "",
                    "reason": "not_found",
                    "detail": f"Evidence id `{missing_id}` was not found in {ev_path.as_posix()}.",
                }
            )

    ledger_written = False
    if (
        online
        and write_ledger
        and pending_records
        and not network_failed
        and not ledger_findings
        and (not requested_set or len(rejected) == 0)
    ):
        for rec in pending_records:
            _upsert_record(ledger, rec)
        ledger["schema"] = EXPECTED_LEDGER_SCHEMA
        _write_ledger(target_ledger, ledger)
        ledger_written = True

    claim_audit_markdown = render_claim_audit_markdown(promoted, lang=lang)
    claim_audit_written: str | None = None
    if out_path is not None:
        write_lf(out_path, claim_audit_markdown, force=force)
        claim_audit_written = out_path.as_posix()

    # Strip full record payloads from JSON output summary while preserving clean metadata.
    public_promoted: list[dict[str, Any]] = []
    for item in promoted:
        public_idents = [
            {
                "id": ident["id"],
                "doi": ident["doi"],
                "arxiv": ident["arxiv"],
                "status": ident["status"],
            }
            for ident in item["identifiers"]
        ]
        public_promoted.append(
            {
                "id": item["id"],
                "claim": item["claim"],
                "provenance": item["provenance"],
                "locator": item["locator"],
                "identifiers": public_idents,
            }
        )

    counts = {
        "promoted": len(public_promoted),
        "rejected": len(rejected),
        "verified": sum(
            1
            for item in public_promoted
            for ident in item["identifiers"]
            if ident["status"] in {"already_verified", "verified_online"}
        ),
        "pending_online": sum(
            1
            for item in public_promoted
            for ident in item["identifiers"]
            if ident["status"] == "pending_online_verification"
        ),
    }

    if requested_set:
        ok = (len(rejected) == 0) and (not network_failed) and (not ledger_findings)
    else:
        ok = (not network_failed) and (not ledger_findings)

    return {
        "ok": ok,
        "online": online,
        "ledger_path": target_ledger.as_posix(),
        "ledger_written": ledger_written,
        "evidence_path": ev_path.as_posix(),
        "ledger_findings": [f.to_dict() for f in ledger_findings],
        "counts": counts,
        "promoted": public_promoted,
        "rejected": rejected,
        "claim_audit_markdown": claim_audit_markdown,
        "claim_audit_written": claim_audit_written,
    }
