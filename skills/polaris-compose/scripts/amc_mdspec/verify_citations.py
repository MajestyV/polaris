"""Opt-in online citation verifier, cite-format helper, and BibTeX export.

This is the only `amc_mdspec` module that may perform HTTP lookups. Callers
inject `http_get` / `http_request` for deterministic offline tests.
"""

from __future__ import annotations

import json
import os
import re
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from .citations import (
    EXPECTED_LEDGER_SCHEMA,
    extract_arxiv_from_ref,
    extract_doi_from_ref,
    extract_ref_author_prefix,
    extract_ref_title_guess,
    extract_ref_year,
    load_citation_ledger,
    match_ledger_record,
    names_match,
    normalize_arxiv_id,
    normalize_doi,
    strip_ref_hard_break,
    titles_match,
)
from .lex import LexedDoc, lex_markdown

HttpGet = Callable[..., Any]
HttpRequest = Callable[..., Any]

_REF_LINE_RE = re.compile(
    r'^<a id="ref-(\d+)"></a>\[(\d+)\]\s+\[(.+)\]\((https?://\S+)\)\s*$'
)
_ATOM_NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "arxiv": "http://arxiv.org/schemas/atom",
}
_USER_AGENT = "polaris-research/3.4 (citation-verifier; stdlib)"


@dataclass(frozen=True)
class ParsedRef:
    num: int
    line_no: int
    link_text: str
    url: str
    doi: str | None
    arxiv: str | None
    year: int | None
    first_author: str
    title_guess: str
    raw_line: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def parse_reference_entries(lexed: LexedDoc) -> list[ParsedRef]:
    """Extract structured `## References` / `## 参考文献` entries."""
    in_ref_section = False
    entries: list[ParsedRef] = []
    for pl in lexed.prose_lines:
        if (
            not in_ref_section
            and pl.is_heading
            and pl.heading_level == 2
            and pl.heading_text.strip() in {"参考文献", "References"}
        ):
            in_ref_section = True
            continue
        if in_ref_section and pl.is_heading and pl.heading_level <= 2:
            in_ref_section = False
        if not in_ref_section:
            continue
        raw, _has_hard_break = strip_ref_hard_break(pl.raw)
        match = _REF_LINE_RE.match(raw)
        if not match:
            continue
        link_text = match.group(3)
        url = match.group(4)
        entries.append(
            ParsedRef(
                num=int(match.group(2)),
                line_no=pl.line_no,
                link_text=link_text,
                url=url,
                doi=extract_doi_from_ref(link_text, url),
                arxiv=extract_arxiv_from_ref(link_text, url),
                year=extract_ref_year(link_text),
                first_author=extract_ref_author_prefix(link_text),
                title_guess=extract_ref_title_guess(link_text),
                raw_line=pl.raw,
            )
        )
    return entries


def _default_http_get(
    url: str,
    *,
    timeout: float = 15.0,
    headers: dict[str, str] | None = None,
) -> bytes:
    req_headers = {"User-Agent": _USER_AGENT, "Accept": "application/json, application/atom+xml, */*"}
    if headers:
        req_headers.update(headers)
    request = Request(url, headers=req_headers, method="GET")
    with urlopen(request, timeout=timeout) as response:
        return response.read()


def _default_http_request(
    url: str,
    *,
    method: str = "HEAD",
    timeout: float = 10.0,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str]]:
    req_headers = {"User-Agent": _USER_AGENT}
    if headers:
        req_headers.update(headers)
    request = Request(url, headers=req_headers, method=method)
    try:
        with urlopen(request, timeout=timeout) as response:
            status = int(getattr(response, "status", 200) or 200)
            hdrs = {str(k).lower(): str(v) for k, v in response.headers.items()}
            return status, hdrs
    except HTTPError as exc:
        hdrs = {str(k).lower(): str(v) for k, v in (exc.headers.items() if exc.headers else [])}
        return int(exc.code), hdrs


def _call_http_get(
    http_get: HttpGet | None,
    url: str,
    *,
    timeout: float,
    headers: dict[str, str] | None = None,
) -> bytes:
    getter = http_get or _default_http_get
    try:
        result = getter(url, timeout=timeout, headers=headers)
    except TypeError:
        result = getter(url)
    if isinstance(result, bytes):
        return result
    if isinstance(result, str):
        return result.encode("utf-8")
    if isinstance(result, tuple) and result:
        payload = result[1] if len(result) > 1 and isinstance(result[0], int) else result[0]
        if isinstance(payload, bytes):
            return payload
        if isinstance(payload, str):
            return payload.encode("utf-8")
        if isinstance(payload, dict):
            return json.dumps(payload).encode("utf-8")
    if isinstance(result, dict):
        return json.dumps(result).encode("utf-8")
    raise TypeError("http_get must return bytes, str, or a JSON-serializable mapping")


def _call_http_request(
    http_request: HttpRequest | None,
    url: str,
    *,
    method: str,
    timeout: float,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str]]:
    requester = http_request or _default_http_request
    try:
        result = requester(url, method=method, timeout=timeout, headers=headers)
    except TypeError:
        try:
            result = requester(url, method=method, timeout=timeout)
        except TypeError:
            result = requester(url)
    if isinstance(result, tuple) and result:
        status = int(result[0])
        hdrs = result[1] if len(result) > 1 and isinstance(result[1], dict) else {}
        return status, {str(k).lower(): str(v) for k, v in hdrs.items()}
    if isinstance(result, int):
        return result, {}
    raise TypeError("http_request must return an int status or `(status, headers)`")


def _json_get(
    url: str,
    *,
    timeout: float,
    headers: dict[str, str] | None,
    http_get: HttpGet | None,
) -> dict[str, Any]:
    raw = _call_http_get(http_get, url, timeout=timeout, headers=headers)
    payload = json.loads(raw.decode("utf-8"))
    if not isinstance(payload, dict):
        raise LookupError(f"Expected JSON object from {url}")
    return payload


def _crossref_year(message: dict[str, Any]) -> int | None:
    for key in ("published-print", "published-online", "issued", "created"):
        block = message.get(key)
        if not isinstance(block, dict):
            continue
        parts = block.get("date-parts")
        if isinstance(parts, list) and parts and isinstance(parts[0], list) and parts[0]:
            try:
                return int(parts[0][0])
            except (TypeError, ValueError):
                continue
    return None


def _format_crossref_author(author: dict[str, Any]) -> str:
    family = str(author.get("family") or author.get("name") or "").strip()
    given = str(author.get("given") or "").strip()
    if family and given:
        initials = " ".join(f"{part[0]}." for part in given.replace("-", " ").split() if part)
        return f"{family}, {initials}".strip()
    return family or given or str(author.get("name") or "").strip()


def _crossref_retracted(message: dict[str, Any]) -> bool:
    updates = message.get("update-to") or []
    if isinstance(updates, list):
        for item in updates:
            if isinstance(item, dict) and str(item.get("type") or "").lower() == "retraction":
                return True
    relation = message.get("relation") or {}
    blob = json.dumps(relation).lower() if relation else ""
    return "retract" in blob


def fetch_crossref_doi(
    doi: str,
    *,
    timeout: float = 15.0,
    mailto: str | None = None,
    http_get: HttpGet | None = None,
) -> dict[str, Any]:
    """Resolve a DOI through the Crossref works API."""
    normalized = normalize_doi(doi)
    url = f"https://api.crossref.org/works/{quote(normalized, safe='')}"
    headers = {"Accept": "application/json"}
    if mailto:
        headers["User-Agent"] = f"{_USER_AGENT} mailto:{mailto}"
        url = f"{url}?mailto={quote(mailto)}"
    payload = _json_get(url, timeout=timeout, headers=headers, http_get=http_get)
    message = payload.get("message")
    if not isinstance(message, dict):
        raise LookupError(f"Crossref returned no work for DOI {normalized}")

    titles = message.get("title") or []
    title = str(titles[0]).strip() if isinstance(titles, list) and titles else ""
    authors_raw = message.get("author") or []
    authors = [
        _format_crossref_author(item)
        for item in authors_raw
        if isinstance(item, dict)
    ]
    authors = [item for item in authors if item]
    first_author = ""
    if authors_raw and isinstance(authors_raw[0], dict):
        first_author = str(authors_raw[0].get("family") or authors_raw[0].get("name") or "").strip()
    if not first_author and authors:
        first_author = authors[0].split(",", 1)[0].strip()

    short_venue = message.get("short-container-title") or []
    long_venue = message.get("container-title") or []
    venue = ""
    if isinstance(short_venue, list) and short_venue:
        venue = str(short_venue[0])
    elif isinstance(long_venue, list) and long_venue:
        venue = str(long_venue[0])

    return {
        "doi": normalized,
        "title": title,
        "authors": authors,
        "first_author": first_author,
        "year": _crossref_year(message),
        "venue": venue,
        "volume": str(message.get("volume") or "") or None,
        "pages": str(message.get("page") or "") or None,
        "retracted": _crossref_retracted(message),
        "url": f"https://doi.org/{normalized}",
        "source": "crossref",
        "work_type": str(message.get("type") or "").strip().lower() or None,
    }


_KNOWN_RAW_WORK_TYPES = frozenset(
    {
        "proceedings-article",
        "journal-article",
        "posted-content",
        "book-chapter",
        "monograph",
        "reference-entry",
        "dissertation",
    }
)


def _openalex_work_type(payload: dict[str, Any], source: dict[str, Any]) -> str | None:
    """Map OpenAlex metadata to a Crossref-like work type without using work-level `type`."""
    raw_type = str(payload.get("raw_type") or "").strip().lower()
    if raw_type and (
        raw_type in _KNOWN_RAW_WORK_TYPES
        or "proceedings" in raw_type
        or "journal" in raw_type
    ):
        return raw_type
    source_type = str(source.get("type") or "").strip().lower()
    if source_type == "conference":
        return "proceedings-article"
    if source_type == "journal":
        return "journal-article"
    return None


def fetch_openalex_doi(
    doi: str,
    *,
    timeout: float = 15.0,
    api_key: str | None = None,
    http_get: HttpGet | None = None,
) -> dict[str, Any]:
    """Single-record OpenAlex lookup for a DOI. Never uses `/works?search=`."""
    normalized = normalize_doi(doi)
    key = api_key if api_key is not None else os.environ.get("OPENALEX_API_KEY")
    url = f"https://api.openalex.org/works/https://doi.org/{quote(normalized, safe='')}"
    if key:
        url = f"{url}?api_key={quote(key)}"
    payload = _json_get(url, timeout=timeout, headers={"Accept": "application/json"}, http_get=http_get)

    authorships = payload.get("authorships") or []
    authors: list[str] = []
    first_author = ""
    if isinstance(authorships, list):
        for idx, item in enumerate(authorships):
            if not isinstance(item, dict):
                continue
            author = item.get("author") if isinstance(item.get("author"), dict) else {}
            display = str(author.get("display_name") or "").strip()
            if display:
                authors.append(display)
                if idx == 0:
                    first_author = display.split()[-1] if display.split() else display

    venue = ""
    primary = payload.get("primary_location") if isinstance(payload.get("primary_location"), dict) else {}
    source = primary.get("source") if isinstance(primary.get("source"), dict) else {}
    venue = str(source.get("display_name") or "")

    year = payload.get("publication_year")
    try:
        year_int = int(year) if year is not None else None
    except (TypeError, ValueError):
        year_int = None

    return {
        "doi": normalized,
        "title": str(payload.get("title") or payload.get("display_name") or "").strip(),
        "authors": authors,
        "first_author": first_author,
        "year": year_int,
        "venue": venue,
        "retracted": bool(payload.get("is_retracted", False)),
        "url": f"https://doi.org/{normalized}",
        "source": "openalex",
        "work_type": _openalex_work_type(payload, source),
    }


def fetch_arxiv_id(
    arxiv_id: str,
    *,
    timeout: float = 15.0,
    http_get: HttpGet | None = None,
) -> dict[str, Any]:
    """Resolve an arXiv identifier through the Atom export API."""
    normalized = normalize_arxiv_id(arxiv_id)
    url = f"https://export.arxiv.org/api/query?id_list={quote(normalized, safe='/')}"
    raw = _call_http_get(
        http_get,
        url,
        timeout=timeout,
        headers={"Accept": "application/atom+xml"},
    )
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise LookupError(f"arXiv Atom feed is not valid XML ({exc})") from exc

    entry = root.find("atom:entry", _ATOM_NS)
    if entry is None:
        raise LookupError(f"arXiv feed contains no entry for {normalized}")

    title_el = entry.find("atom:title", _ATOM_NS)
    title = " ".join((title_el.text or "").split()) if title_el is not None else ""
    if not title:
        raise LookupError(f"arXiv entry for {normalized} has an empty title")

    authors: list[str] = []
    for author in entry.findall("atom:author", _ATOM_NS):
        name_el = author.find("atom:name", _ATOM_NS)
        if name_el is not None and (name_el.text or "").strip():
            authors.append(name_el.text.strip())
    first_author = authors[0].split()[-1] if authors and authors[0].split() else (authors[0] if authors else "")

    published_el = entry.find("atom:published", _ATOM_NS)
    year = None
    if published_el is not None and published_el.text:
        try:
            year = int(published_el.text[:4])
        except ValueError:
            year = None

    doi_el = entry.find("arxiv:doi", _ATOM_NS)
    published_doi = normalize_doi(doi_el.text) if doi_el is not None and doi_el.text else None

    return {
        "arxiv": normalized,
        "title": title,
        "authors": authors,
        "first_author": first_author,
        "year": year,
        "venue": "arXiv",
        "published_doi": published_doi,
        "url": f"https://arxiv.org/abs/{normalized}",
        "retracted": False,
        "source": "arxiv",
    }


def probe_canonical_url(
    url: str,
    *,
    timeout: float = 10.0,
    http_request: HttpRequest | None = None,
) -> dict[str, Any]:
    """Classify a canonical URL with HEAD, falling back to a ranged GET on 405."""
    try:
        status, _headers = _call_http_request(
            http_request, url, method="HEAD", timeout=timeout
        )
        if status == 405:
            status, _headers = _call_http_request(
                http_request,
                url,
                method="GET",
                timeout=timeout,
                headers={"Range": "bytes=0-0"},
            )
    except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
        return {"url": url, "status": None, "classification": "error", "error": str(exc)}

    if 200 <= status <= 399:
        classification = "ok"
    elif status in {404, 410}:
        classification = "dead"
    elif status in {401, 403, 429}:
        classification = "paywall_or_blocked"
    else:
        classification = "error"
    return {"url": url, "status": status, "classification": classification}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _record_id(*, doi: str | None, arxiv: str | None, url: str) -> str:
    if doi:
        return f"doi:{doi}"
    if arxiv:
        return f"arxiv:{arxiv}"
    return f"url:{url}"


def _ledger_record_from_meta(
    parsed: ParsedRef,
    meta: dict[str, Any],
) -> dict[str, Any]:
    doi = meta.get("doi") or parsed.doi
    arxiv = meta.get("arxiv") or parsed.arxiv
    url = str(meta.get("url") or parsed.url)
    record = {
        "id": _record_id(doi=doi if isinstance(doi, str) else None, arxiv=arxiv if isinstance(arxiv, str) else None, url=url),
        "doi": doi,
        "arxiv": arxiv,
        "url": url,
        "title": meta.get("title") or parsed.title_guess,
        "first_author": meta.get("first_author") or parsed.first_author,
        "authors": list(meta.get("authors") or []),
        "year": meta.get("year") if meta.get("year") is not None else parsed.year,
        "venue": meta.get("venue"),
        "volume": meta.get("volume"),
        "pages": meta.get("pages"),
        "retracted": bool(meta.get("retracted", False)),
        "published_doi": meta.get("published_doi"),
        "source": meta.get("source") or "manual",
        "verified_at": _utc_now_iso(),
        "aliases": [],
        "claims": [],
    }
    work_type = meta.get("work_type")
    if isinstance(work_type, str) and work_type.strip():
        record["work_type"] = work_type.strip().lower()
    return record


def _compare_parsed_to_meta(parsed: ParsedRef, meta: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    if meta.get("retracted") is True:
        issues.append("retracted")
    remote_year = meta.get("year")
    if parsed.year is not None and remote_year is not None:
        try:
            if int(remote_year) != parsed.year:
                issues.append("year_mismatch")
        except (TypeError, ValueError):
            issues.append("year_mismatch")
    remote_author = str(meta.get("first_author") or "")
    if parsed.first_author and remote_author and not names_match(parsed.first_author, remote_author):
        issues.append("author_mismatch")
    remote_title = str(meta.get("title") or "")
    if parsed.title_guess and remote_title and not titles_match(parsed.title_guess, remote_title):
        if not titles_match(parsed.link_text, remote_title):
            issues.append("title_mismatch")
    if parsed.arxiv and meta.get("published_doi"):
        issues.append("published_doi_available")
    return issues


def _upsert_record(ledger: dict[str, Any], record: dict[str, Any]) -> None:
    records = ledger.setdefault("records", [])
    rec_id = record.get("id")
    doi = normalize_doi(str(record["doi"])) if record.get("doi") else None
    arxiv = normalize_arxiv_id(str(record["arxiv"])) if record.get("arxiv") else None
    for idx, existing in enumerate(records):
        if not isinstance(existing, dict):
            continue
        same_id = rec_id and existing.get("id") == rec_id
        same_doi = doi and existing.get("doi") and normalize_doi(str(existing["doi"])) == doi
        same_arxiv = arxiv and existing.get("arxiv") and normalize_arxiv_id(str(existing["arxiv"])) == arxiv
        if same_id or same_doi or same_arxiv:
            merged = dict(existing)
            merged.update(record)
            records[idx] = merged
            return
    records.append(record)


def _write_ledger(path: Path, ledger: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(ledger, indent=2, ensure_ascii=False) + "\n"
    path.write_text(payload, encoding="utf-8", newline="\n")


def _empty_ledger() -> dict[str, Any]:
    return {"schema": EXPECTED_LEDGER_SCHEMA, "records": []}


def verify_document_citations(
    doc_path: Path,
    *,
    repo_root: Path,
    ledger_path: Path | None = None,
    online: bool = False,
    write_ledger: bool = True,
    timeout: float = 15.0,
    http_get: HttpGet | None = None,
    http_request: HttpRequest | None = None,
) -> dict[str, Any]:
    """Verify document references offline against the ledger, or online when opted in."""
    path = Path(doc_path)
    root = Path(repo_root)
    target_ledger = Path(ledger_path) if ledger_path is not None else root / ".amc" / "citations.json"
    raw_text = path.read_text(encoding="utf-8")
    lexed = lex_markdown(raw_text)
    parsed_refs = parse_reference_entries(lexed)

    ledger, ledger_findings = load_citation_ledger(
        root,
        citations_path=target_ledger if ledger_path is not None or target_ledger.is_file() else None,
    )
    if ledger is None:
        ledger = _empty_ledger()

    results: list[dict[str, Any]] = []
    counts = {
        "total": len(parsed_refs),
        "ok": 0,
        "mismatch": 0,
        "unverified": 0,
        "error": 0,
        "retracted": 0,
    }
    ledger_dirty = False
    network_failed = False

    for parsed in parsed_refs:
        item: dict[str, Any] = {
            "num": parsed.num,
            "line": parsed.line_no,
            "doi": parsed.doi,
            "arxiv": parsed.arxiv,
            "url": parsed.url,
            "status": "unverified",
            "issues": [],
            "remote": None,
        }
        record = match_ledger_record(
            doi=parsed.doi, arxiv=parsed.arxiv, url=parsed.url, ledger=ledger
        )

        if not online:
            if record is None:
                item["status"] = "unverified"
                counts["unverified"] += 1
            else:
                issues = _compare_parsed_to_meta(parsed, record)
                item["remote"] = {
                    "title": record.get("title"),
                    "first_author": record.get("first_author"),
                    "year": record.get("year"),
                    "retracted": record.get("retracted"),
                    "published_doi": record.get("published_doi"),
                    "source": record.get("source"),
                }
                item["issues"] = issues
                if "retracted" in issues:
                    item["status"] = "retracted"
                    counts["retracted"] += 1
                elif any(flag.endswith("mismatch") for flag in issues):
                    item["status"] = "mismatch"
                    counts["mismatch"] += 1
                else:
                    item["status"] = "ok"
                    counts["ok"] += 1
            results.append(item)
            continue

        meta: dict[str, Any] | None = None
        try:
            if parsed.doi:
                crossref_exc: Exception | None = None
                try:
                    meta = fetch_crossref_doi(parsed.doi, timeout=timeout, http_get=http_get)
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
                    openalex = fetch_openalex_doi(parsed.doi, timeout=timeout, http_get=http_get)
                    if meta is None:
                        meta = openalex
                    else:
                        if openalex.get("retracted"):
                            meta["retracted"] = True
                        if not meta.get("title") and openalex.get("title"):
                            meta["title"] = openalex["title"]
                        if not meta.get("first_author") and openalex.get("first_author"):
                            meta["first_author"] = openalex["first_author"]
                        if meta.get("year") is None and openalex.get("year") is not None:
                            meta["year"] = openalex["year"]
                        if not meta.get("work_type") and openalex.get("work_type"):
                            meta["work_type"] = openalex["work_type"]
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
            elif parsed.arxiv:
                meta = fetch_arxiv_id(parsed.arxiv, timeout=timeout, http_get=http_get)
            elif parsed.url.lower().startswith("https://"):
                probe = probe_canonical_url(
                    parsed.url, timeout=min(timeout, 10.0), http_request=http_request
                )
                item["probe"] = probe
                if probe.get("classification") == "ok":
                    meta = {
                        "title": parsed.title_guess,
                        "first_author": parsed.first_author,
                        "year": parsed.year,
                        "url": parsed.url,
                        "retracted": False,
                        "source": "url-probe",
                    }
                elif probe.get("classification") == "error":
                    raise URLError(str(probe.get("error") or "canonical URL probe failed"))
                else:
                    item["status"] = "error"
                    item["issues"] = [str(probe.get("classification"))]
                    counts["error"] += 1
                    results.append(item)
                    continue
            else:
                item["status"] = "error"
                item["issues"] = ["no_resolvable_identifier"]
                counts["error"] += 1
                results.append(item)
                continue
        except (LookupError, HTTPError, URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError, ET.ParseError) as exc:
            network_failed = True
            item["status"] = "error"
            item["issues"] = [f"network_or_lookup_error: {exc}"]
            counts["error"] += 1
            results.append(item)
            continue

        assert meta is not None
        issues = _compare_parsed_to_meta(parsed, meta)
        item["remote"] = {
            "title": meta.get("title"),
            "first_author": meta.get("first_author"),
            "year": meta.get("year"),
            "retracted": meta.get("retracted"),
            "published_doi": meta.get("published_doi"),
            "source": meta.get("source"),
        }
        item["issues"] = issues
        if "retracted" in issues:
            item["status"] = "retracted"
            counts["retracted"] += 1
        elif any(flag.endswith("mismatch") for flag in issues):
            item["status"] = "mismatch"
            counts["mismatch"] += 1
        else:
            item["status"] = "ok"
            counts["ok"] += 1

        if write_ledger:
            _upsert_record(ledger, _ledger_record_from_meta(parsed, meta))
            ledger_dirty = True
        results.append(item)

    if online and write_ledger and ledger_dirty:
        # Fail closed: never persist a partial ledger after a network failure.
        if not network_failed:
            ledger["schema"] = EXPECTED_LEDGER_SCHEMA
            _write_ledger(target_ledger, ledger)

    ok = counts["error"] == 0 and counts["mismatch"] == 0 and counts["retracted"] == 0
    return {
        "ok": ok and not ledger_findings,
        "file": path.as_posix(),
        "online": online,
        "ledger_path": target_ledger.as_posix(),
        "ledger_findings": [finding.to_dict() for finding in ledger_findings],
        "results": results,
        "counts": counts,
    }


_MD_PROC_RE = re.compile(r"\bin\s+\*?Proc(?:\.(?=\s|\*|$)|\b)|\bProceedings\b", re.IGNORECASE)
_MD_PROC_VENUE_RE = re.compile(r"\bin\s+\*([^*]+)\*", re.IGNORECASE)
_JOURNAL_EXCLUSION_RE = re.compile(
    r"\b(?:Trans\.|J\.|Rev\.|Lett\.|Nat\.|Appl\.\s*Phys\.)(?=\s|$)"
    r"|\b(?:Transactions|Journal|JSSC|TCAD|JMLR|TMLR|PNAS|Science\s+Advances|Nature\s+[A-Z])\b"
    r"|^(?:Nature|Science)$",
    re.IGNORECASE,
)
_CONFERENCE_TOKEN_ICASE_RE = re.compile(
    r"\b(?:IEDM|ISSCC|ICCAD|ISCA|HPCA|ASPLOS|NeurIPS|NIPS|ICML|ICLR|CVPR|ICCV|ECCV|EMNLP|NAACL|AAAI|IJCAI|SIGGRAPH|SIGCOMM|SOSP|OSDI|ICRA|IROS)\b",
    re.IGNORECASE,
)
_CONFERENCE_TOKEN_EXACT_RE = re.compile(r"\b(?:VLSI|DAC|DATE|MICRO|ACL|RSS)\b")
_CONFERENCE_WORD_RE = re.compile(r"\b(?:Conference|Symposium|Workshop|Congress)\b", re.IGNORECASE)
_VENUE_PROC_PREFIX_RE = re.compile(r"^(?:Proc\.(?=\s|$)|Proc\b|Proceedings\b)", re.IGNORECASE)


def _is_conference_venue(venue: str, link_text: str = "") -> bool:
    if _MD_PROC_RE.search(link_text) or _MD_PROC_RE.search(venue):
        return True
    if _JOURNAL_EXCLUSION_RE.search(venue):
        return False
    return bool(
        _CONFERENCE_TOKEN_ICASE_RE.search(venue)
        or _CONFERENCE_TOKEN_EXACT_RE.search(venue)
        or _CONFERENCE_WORD_RE.search(venue)
    )


def _second_author_surname(authors: list[str]) -> str:
    if len(authors) < 2:
        return ""
    raw = authors[1]
    if "," in raw:
        return raw.split(",", 1)[0].strip()
    parts = raw.split()
    return parts[-1] if parts else raw


def format_citation_from_record(
    record: dict[str, Any],
    *,
    ref_num: int = 1,
    lang: str = "zh",
    output_format: str = "md",
    superscript: bool = False,
) -> dict[str, str]:
    """Build a Springer Nature reference line and inline parenthetical citation.

    Markdown (`output_format="md"`):
      - In-text: `（[FirstAuthor，et al. Year](#ref-N)）` (zh) / `([FirstAuthor, et al. Year](#ref-N))` (en)
      - End ref: `<a id="ref-N"></a>[N] [Springer Nature citation](url)`
    Plain text (`output_format="text"`):
      - In-text: `（FirstAuthor，et al. Year）` (zh) / `(FirstAuthor, et al. Year)` (en)
      - End ref: `[N] Springer Nature citation`
    Superscript/subscript wrapping is strictly disallowed.
    """
    if superscript:
        raise ValueError("Superscript/subscript citations are forbidden by policy; keep citations inline.")
    if output_format not in {"md", "text"}:
        raise ValueError(f"Unsupported output_format {output_format!r}; expected 'md' or 'text'.")

    authors = [str(item) for item in (record.get("authors") or []) if str(item).strip()]
    first_author = str(record.get("first_author") or (authors[0].split(",", 1)[0] if authors else "Unknown"))
    year = record.get("year") or "n.d."
    title = str(record.get("title") or "Untitled")
    venue = str(record.get("venue") or "").strip()
    volume = str(record.get("volume") or "").strip()
    pages = str(record.get("pages") or "").strip()
    doi = str(record.get("doi") or "").strip() or None
    arxiv = str(record.get("arxiv") or "").strip() or None
    url = str(record.get("url") or "").strip()
    if not url and doi:
        url = f"https://doi.org/{doi}"
    if not url and arxiv:
        url = f"https://arxiv.org/abs/{arxiv}"

    if authors:
        if len(authors) > 5:
            author_text = f"{authors[0]} et al."
        elif len(authors) > 1:
            author_text = ", ".join(authors[:-1]) + f" & {authors[-1]}"
        else:
            author_text = authors[0]
    else:
        author_text = first_author

    work_type = str(record.get("work_type") or "").strip().lower()
    is_proceedings = bool(venue) and not (arxiv and not doi) and (
        work_type == "proceedings-article" or (not work_type and _is_conference_venue(venue, ""))
    )
    if is_proceedings:
        proc_venue = venue if _VENUE_PROC_PREFIX_RE.search(venue) else f"Proc. {venue}"
        if output_format == "md":
            venue_head = " ".join(
                bit for bit in (f"in *{proc_venue}*", f"**{volume}**" if volume else "") if bit
            )
        else:
            venue_head = " ".join(bit for bit in (f"in {proc_venue}", volume) if bit)
    elif output_format == "md":
        venue_head = " ".join(
            bit for bit in (f"*{venue}*" if venue else "", f"**{volume}**" if volume else "") if bit
        )
    else:
        venue_head = " ".join(bit for bit in (venue, volume) if bit)
    venue_parts = [bit for bit in (venue_head, pages) if bit]
    venue_text = ", ".join(venue_parts)

    ident = ""
    if doi:
        ident = f"doi:{doi}"
    elif arxiv:
        ident = f"arXiv:{arxiv}"

    author_sep = " " if author_text.endswith(".") else ". "
    title_clean = title.rstrip(".")
    link_core = f"{author_text}{author_sep}{title_clean}"
    if venue_text:
        link_core += f". {venue_text}"
    link_core += f" ({year})"
    if ident:
        link_core += f", {ident}"

    plain_core = link_core
    if not ident and url:
        plain_core += f", {url}"
    plain_reference = f"[{ref_num}] {plain_core}"
    if output_format == "md":
        reference_line = f'<a id="ref-{ref_num}"></a>[{ref_num}] [{link_core}]({url})'
    else:
        reference_line = plain_reference

    comma = "，" if lang == "zh" else ", "
    n_authors = len(authors) if authors else 1
    if n_authors <= 1:
        label = f"{first_author}{comma}{year}"
    elif n_authors == 2:
        second = _second_author_surname(authors) or "Author"
        label = f"{first_author} & {second}{comma}{year}"
    else:
        label = f"{first_author}{comma}et al. {year}"

    body = f"[{label}](#ref-{ref_num})" if output_format == "md" else label
    intext = f"({body})" if lang == "en" else f"（{body}）"

    return {
        "reference_line": reference_line,
        "plain_reference": plain_reference,
        "intext": intext,
        "label": label,
        "url": url,
        "format": output_format,
    }


def _bibtex_escape(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace("{", "\\{")
        .replace("}", "\\}")
        .replace("&", "\\&")
    )


def _citekey(first_author: str, year: int | None, num: int) -> str:
    token = re.sub(r"[^A-Za-z0-9]+", "", first_author) or "anon"
    year_token = str(year) if year is not None else "nd"
    return f"{token.lower()}{year_token}_ref{num}"


def export_bibtex(doc_path: Path, *, ledger: dict[str, Any] | None = None) -> str:
    """Convert parsed reference entries into deterministic UTF-8 BibTeX."""
    path = Path(doc_path)
    lexed = lex_markdown(path.read_text(encoding="utf-8"))
    parsed_refs = parse_reference_entries(lexed)
    blocks: list[str] = []
    seen_dois: dict[str, int] = {}
    seen_arxivs: dict[str, int] = {}
    for parsed in parsed_refs:
        record = match_ledger_record(
            doi=parsed.doi, arxiv=parsed.arxiv, url=parsed.url, ledger=ledger
        ) or {}
        first_author = str(record.get("first_author") or parsed.first_author or "anon")
        year = record.get("year") if record.get("year") is not None else parsed.year
        try:
            year_int = int(year) if year is not None else None
        except (TypeError, ValueError):
            year_int = parsed.year
        title = str(record.get("title") or parsed.title_guess or parsed.link_text)
        authors = record.get("authors") if isinstance(record.get("authors"), list) else None
        if authors:
            author_field = " and ".join(str(item) for item in authors)
        else:
            author_field = first_author
        venue = str(record.get("venue") or "").strip()
        doi = str(record.get("doi") or parsed.doi or "")
        arxiv = str(record.get("arxiv") or parsed.arxiv or "")
        url = str(record.get("url") or parsed.url)
        work_type = str(record.get("work_type") or "").strip().lower()
        md_proc = bool(_MD_PROC_RE.search(parsed.link_text))
        if not venue and md_proc:
            m_proc = _MD_PROC_VENUE_RE.search(parsed.link_text)
            if m_proc:
                venue = m_proc.group(1).strip()
        comments: list[str] = []
        norm_doi = normalize_doi(doi) if doi else None
        norm_arxiv = normalize_arxiv_id(arxiv) if arxiv else None
        if norm_doi and norm_doi in seen_dois:
            comments.append(
                f"% WARNING: duplicate DOI {norm_doi} (first seen at ref-{seen_dois[norm_doi]}); "
                "resolve DUPLICATE_REF_IDENTIFIER in source"
            )
        elif norm_arxiv and norm_arxiv in seen_arxivs:
            comments.append(
                f"% WARNING: duplicate arXiv {norm_arxiv} (first seen at ref-{seen_arxivs[norm_arxiv]}); "
                "resolve DUPLICATE_REF_IDENTIFIER in source"
            )
        if norm_doi and norm_doi not in seen_dois:
            seen_dois[norm_doi] = parsed.num
        if norm_arxiv and norm_arxiv not in seen_arxivs:
            seen_arxivs[norm_arxiv] = parsed.num
        if parsed.arxiv and record.get("published_doi"):
            comments.append(
                f"% NOTE: ledger reports published_doi {record['published_doi']} for "
                f"arXiv:{parsed.arxiv}; exported as cited"
            )
        if parsed.arxiv and not parsed.doi:
            entry_type = "misc"
        elif work_type == "proceedings-article":
            entry_type = "inproceedings"
        elif work_type == "journal-article":
            if md_proc:
                entry_type = "inproceedings"
                comments.append(
                    "% WARNING: ledger work_type=journal-article conflicts with Markdown "
                    "proceedings cue; kept @inproceedings"
                )
            else:
                entry_type = "article"
        elif md_proc or _is_conference_venue(venue, parsed.link_text):
            entry_type = "inproceedings"
        elif doi and not arxiv:
            entry_type = "article"
        else:
            entry_type = "misc"
        key = _citekey(first_author, year_int, parsed.num)
        fields = [
            f"  author = {{{_bibtex_escape(author_field)}}}",
            f"  title = {{{_bibtex_escape(title)}}}",
        ]
        if year_int is not None:
            fields.append(f"  year = {{{year_int}}}")
        if venue:
            venue_key = "booktitle" if entry_type == "inproceedings" else "journal"
            fields.append(f"  {venue_key} = {{{_bibtex_escape(venue)}}}")
        if record.get("volume"):
            fields.append(f"  volume = {{{_bibtex_escape(str(record['volume']))}}}")
        if record.get("pages"):
            fields.append(f"  pages = {{{_bibtex_escape(str(record['pages']))}}}")
        if doi:
            fields.append(f"  doi = {{{_bibtex_escape(doi)}}}")
        if arxiv:
            fields.append(f"  eprint = {{{_bibtex_escape(arxiv)}}}")
            fields.append("  archivePrefix = {arXiv}")
        if url:
            fields.append(f"  url = {{{_bibtex_escape(url)}}}")
        block = f"@{entry_type}{{{key},\n" + ",\n".join(fields) + "\n}\n"
        if comments:
            block = "\n".join(comments) + "\n" + block
        blocks.append(block)
    return "\n".join(blocks)
