"""Tier-aware clickable citation, ledger, and claim-audit checker for `amc_mdspec`.

Layer 1 validates in-text jump grammar and local reference-line consistency.
Layer 2 matches governed references against an optional offline ledger.
Layer 4 optionally requires a claim-audit table. This module stays fully
offline: it never opens HTTP connections.
"""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Sequence
from urllib.parse import unquote

from . import Finding
from .lex import LexedDoc
from .research_profile import (
    EVIDENCE_SCHEMA,
    extract_evidence_identifiers,
    is_abstract_only_locator,
    is_advisory_locator,
    is_placeholder_locator,
)

EXPECTED_LEDGER_SCHEMA = "amc.citations/v1"
DEFAULT_LEDGER_RELPATH = ".amc/citations.json"

_INTEXT_REF_RE = re.compile(r"\[([^\]]+)\]\(#ref-(\d+)\)")
_YEAR_RE = re.compile(r"(19|20)\d{2}")
_PAREN_YEAR_RE = re.compile(r"\((19|20)\d{2}\)")
_REF_LINE_RE = re.compile(
    r'^<a id="ref-(\d+)"></a>\[(\d+)\]\s+\[(.+)\]\((https?://\S+)\)\s*$'
)
_REF_TRAILING_BR_RE = re.compile(r"\s*<br\s*/?>\s*$", re.IGNORECASE)


def strip_ref_hard_break(raw_line: str) -> tuple[str, bool]:
    """Return `(core_line, has_hard_break)` for a Markdown reference line.

    Recognizes universal two trailing spaces (`  `), CommonMark trailing
    backslash (`\\`, odd run with no following space), and trailing `<br>` /
    `<br/>` tags as tight Markdown hard line breaks.
    """
    if not raw_line:
        return "", False
    m_br = _REF_TRAILING_BR_RE.search(raw_line)
    if m_br:
        return raw_line[: m_br.start()].strip(), True
    if raw_line.endswith("  "):
        return raw_line.strip(), True
    if raw_line.endswith("\\"):
        trailing_bs = len(raw_line) - len(raw_line.rstrip("\\"))
        if trailing_bs % 2 == 1:
            return raw_line[:-1].strip(), True
    return raw_line.strip(), False
_ARXIV_URL_RE = re.compile(r"arxiv\.org/(?:abs|pdf)/([^?#\s]+)", re.IGNORECASE)
_ARXIV_TEXT_RE = re.compile(r"arXiv:\s*([^\s,\)\]]+)", re.IGNORECASE)
_DOI_TEXT_RE = re.compile(r"doi:\s*([^\s,\]]+)", re.IGNORECASE)
_DOI_SHAPE_RE = re.compile(r"^10\.\d{4,9}/\S+$")
_ARXIV_SHAPE_RE = re.compile(r"^(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[a-z]{2})?/\d{7})$")
_PLACEHOLDER_RE = re.compile(
    r"(?:TODO|XXXX|10\.0000/|0000\.00000|example\.com|example\.org|placeholder)",
    re.IGNORECASE,
)
_TABLE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{3,}")
_AUDIT_HEADING_RE = re.compile(
    r"(?:Citation\s+Audit|Claim\s+Audit|引用核查|论点核查)",
    re.IGNORECASE,
)
_CLAIM_REF_EXPLICIT_RE = re.compile(r"(?:\[(\d+)\]|#ref-(\d+))")
_CLAIM_REF_BARE_LIST_RE = re.compile(r"^\s*\d+(?:\s*[,;]\s*\d+)*\s*$")
_TABLE_CELL_SPLIT_RE = re.compile(r"(?<!\\)\|")

_VENUE_YEAR_RE = re.compile(
    r"\b(?:Phys\.\s*Rev\.(?:\s*Lett\.|\s*[A-EX])?|Rev\.\s*Mod\.\s*Phys\.|PRX|PRL|PRB|PRA|"
    r"J\.\s*Chem\.\s*Phys\.|JCP|JCTC|J\.\s*Comput\.\s*Phys\.|"
    r"Appl\.\s*Phys\.\s*Lett\.|APL|J\.\s*Appl\.\s*Phys\.|JAP|"
    r"Nat\.\s*(?:Mater\.|Electron\.|Comput\.\s*Sci\.|Mach\.\s*Intell\.|Commun\.|Phys\.|Nanotechnol\.)|"
    r"Adv\.\s*Mater\.|Sci\.\s*Adv\.|"
    r"IEEE(?:\s+Trans\.|\s+EDL|\s+JSSC|\s+TED|\s+TCAD)?|"
    r"IEDM|ISSCC|VLSI|DAC|ICCAD|DATE|ISCA|MICRO|HPCA|JSSC|TED|TCAD|EDL|"
    r"NeurIPS|ICML|ICLR|JMLR|ACL|EMNLP|CVPR|AAAI|SIAM)(?![A-Za-z0-9_])"
    r"[^.\n]{0,40}\b(?:19|20)\d{2}\b(?!\.\d)"
)

_PAPER_CUE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?<!\*)\*[^*\n]{2,40}\*(?!\*)\s+\*\*\d+\*\*"),
    re.compile(r"(?<!\*)\*[^*\n]{2,40}\*(?!\*)[^.\n]{0,30}\b(?:19|20)\d{2}\b(?!\.\d)"),
    re.compile(r"\bet\s+al\.", re.IGNORECASE),
    _VENUE_YEAR_RE,
    re.compile(r"arXiv:\s*(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7})", re.IGNORECASE),
    re.compile(r"\b(?:Nature|Science|PNAS)\b\s*(?:\*\*\d+\*\*|,?\s*\(?(?:19|20)\d{2}\)?\b)"),
)

_SKIP_REF_PREFIXES = ("---", ">", "<!--", "<details", "</details", "<summary", "</summary")
_GOVERNED_LEDGER_TIERS = frozenset({"theory", "spec", "manuscript"})
_CLAIM_AUDIT_TIERS = frozenset({"manuscript", "theory"})
_NON_EXTRACTED_PROVENANCE = frozenset({"INFERRED", "AMBIGUOUS", "UNKNOWN"})
_RAW_LINK_TARGET_RE = re.compile(r"\]\(([^)\s]+)\)")
_RAW_ANCHOR_REF_RE = re.compile(r'^<a id="ref-(\d+)"></a>\[(\d+)\]')
_CLAIM_REF_COL_RE = re.compile(r"(?:\bRef\b|编号|文献)", re.IGNORECASE)
_CLAIM_LOCATOR_COL_RE = re.compile(
    r"(?:\b(?:Locator|Passage|Pages?|Page\s*(?:No\.?|Num(?:ber)?|Ref|Range)|"
    r"Section|Sec\.|Block|Source\s+Location|Evidence\s+Locator)\b|定位|页码|段落)",
    re.IGNORECASE,
)
_CLAIM_TEXT_COL_RE = re.compile(r"\b(?:claim|scope|statement|summary)\b|论点|主张", re.IGNORECASE)
_CLAIM_STATUS_COL_RE = re.compile(
    r"(?:\b(?:Status|Verdict|Entailment|Result)\b|状态|结论|核查)",
    re.IGNORECASE,
)
_CLAIM_FAIL_STATUS_RE = re.compile(
    r"\b(?:not\s+(?:independently\s+)?(?:supported|verified|confirmed|entailed|checked)|"
    r"partially\s+unsupported|needs\s+verification|unconfirmed|"
    r"unsupported|misattributed|contradicted|refuted|fabricated|"
    r"unverified|fail|failed|false|invalid)\b|不支持|错引|误引|矛盾|未核验|未经核实",
    re.IGNORECASE,
)
_CLAIM_PROVISIONAL_STATUS_RE = re.compile(r"^(?:provisional|暂定)\b", re.IGNORECASE)
_CLAIM_PASS_STATUS_RE = re.compile(
    r"^(?:supported|partial(?:ly)?\s+supported|partial|entailed|verified|支持|部分支持)\b",
    re.IGNORECASE,
)
_ADVISORY_IDENT_TOKEN_RE = re.compile(
    r"\b(?:doi|arxiv):\s*(?:synthesis:|note-graph:|graphify:|evidence:|ev-\d+\b)",
    re.IGNORECASE,
)


def load_research_evidence(repo_root: Path) -> tuple[list[dict[str, Any]], list[Finding]]:
    """Load `.amc/research/evidence.json` fail-closed when present; missing file is silent."""
    root = Path(repo_root).resolve()
    path = root / ".amc" / "research" / "evidence.json"
    if not path.is_file():
        return [], []
    file_label = ".amc/research/evidence.json"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return [], [
            Finding(
                file=file_label,
                line=1,
                severity="error",
                rule_id="EVIDENCE_FIREWALL_VIOLATION",
                message=(
                    f"Cannot verify epistemic firewall: `{file_label}` exists but is unreadable "
                    f"or invalid UTF-8 JSON ({exc})."
                ),
            )
        ]
    if not isinstance(payload, dict) or payload.get("schema") != EVIDENCE_SCHEMA:
        return [], [
            Finding(
                file=file_label,
                line=1,
                severity="error",
                rule_id="EVIDENCE_FIREWALL_VIOLATION",
                message=(
                    f"Cannot verify epistemic firewall: `{file_label}` schema must be `{EVIDENCE_SCHEMA}`."
                ),
            )
        ]
    entries = payload.get("entries")
    if not isinstance(entries, list):
        return [], [
            Finding(
                file=file_label,
                line=1,
                severity="error",
                rule_id="EVIDENCE_FIREWALL_VIOLATION",
                message=f"Cannot verify epistemic firewall: `{file_label}` `entries` must be a list.",
            )
        ]
    return [item for item in entries if isinstance(item, dict)], []


def _index_evidence_provenance(
    evidence_entries: Sequence[dict[str, Any]] | None,
) -> tuple[set[str], set[str], dict[str, tuple[str, str]], dict[str, tuple[str, str]]]:
    """Return `(extracted_dois, extracted_arxivs, non_extracted_dois, non_extracted_arxivs)`."""
    extracted_dois: set[str] = set()
    extracted_arxivs: set[str] = set()
    non_extracted_dois: dict[str, tuple[str, str]] = {}
    non_extracted_arxivs: dict[str, tuple[str, str]] = {}
    if not evidence_entries:
        return extracted_dois, extracted_arxivs, non_extracted_dois, non_extracted_arxivs

    for idx, entry in enumerate(evidence_entries):
        if not isinstance(entry, dict):
            continue
        prov = str(entry.get("provenance", "")).strip().upper()
        eid = str(entry.get("id") or f"entries[{idx}]")
        dois, arxivs = extract_evidence_identifiers(entry)
        if prov == "EXTRACTED":
            extracted_dois.update(dois)
            extracted_arxivs.update(arxivs)
        elif prov in _NON_EXTRACTED_PROVENANCE:
            for doi in dois:
                non_extracted_dois.setdefault(doi, (prov, eid))
            for arxiv in arxivs:
                non_extracted_arxivs.setdefault(arxiv, (prov, eid))

    return extracted_dois, extracted_arxivs, non_extracted_dois, non_extracted_arxivs


def _has_paper_mentions(body_lines: list[tuple[int, str]]) -> int | None:
    """Return first line number where prose cites an external paper, or None."""
    for line_no, text in body_lines:
        for pat in _PAPER_CUE_PATTERNS:
            if pat.search(text):
                return line_no
    return None


def normalize_arxiv_id(raw: str) -> str:
    value = unquote(raw).strip().rstrip("/")
    if value.lower().endswith(".pdf"):
        value = value[:-4]
    value = re.sub(r"v\d+$", "", value, flags=re.IGNORECASE)
    return value.lower()


def normalize_doi(raw: str) -> str:
    value = unquote(raw).strip()
    value = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", value, flags=re.IGNORECASE)
    value = re.sub(r"^doi:\s*", "", value, flags=re.IGNORECASE)
    value = value.split("?", 1)[0].split("#", 1)[0].strip()
    while value and value[-1] in ".,;/":
        value = value[:-1]
    while value.endswith(")") and value.count(")") > value.count("("):
        value = value[:-1]
    while value and value[-1] in ".,;/":
        value = value[:-1]
    return value.lower()


def normalize_url(raw: str) -> str:
    value = unquote(raw).strip().rstrip("/")
    return value.lower()


def _normalize_name(value: str) -> str:
    text = unicodedata.normalize("NFKD", value)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.casefold()
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


def _normalize_title(value: str) -> str:
    text = re.sub(r"[*_`]", "", value)
    return _normalize_name(text)


def names_match(left: str, right: str, aliases: list[str] | None = None) -> bool:
    """Return True when author/org tokens match after casefold and punctuation strip."""
    needle = _normalize_name(left)
    if not needle:
        return False
    candidates = [right, *(aliases or [])]
    for cand in candidates:
        hay = _normalize_name(str(cand or ""))
        if not hay:
            continue
        if needle == hay:
            return True
        if hay.startswith(needle + " ") or needle.startswith(hay + " "):
            return True
        n_tok, h_tok = needle.split(), hay.split()
        if n_tok and h_tok:
            if len(n_tok) == 1 and n_tok[0] in {h_tok[0], h_tok[-1]}:
                return True
            if len(h_tok) == 1 and h_tok[0] in {n_tok[0], n_tok[-1]}:
                return True
    return False


def titles_match(left: str, right: str) -> bool:
    a = _normalize_title(left)
    b = _normalize_title(right)
    if not a or not b:
        return True
    if a in b or b in a:
        return True
    if SequenceMatcher(None, a, b).ratio() >= 0.65:
        return True
    ta, tb = set(a.split()), set(b.split())
    if ta and tb:
        overlap = len(ta & tb) / max(len(ta), len(tb))
        if overlap >= 0.65:
            return True
    return False


def extract_intext_year(label: str) -> int | None:
    match = _YEAR_RE.search(label)
    if not match:
        return None
    return int(match.group(0))


def extract_intext_author(label: str) -> str:
    match = _YEAR_RE.search(label)
    head = label[: match.start()] if match else label
    head = head.strip().rstrip(",;:，；：").strip()
    head = re.sub(r"(?:[,，]\s*|\s+)et\s+al\.?$", "", head, flags=re.IGNORECASE)
    head = head.strip().rstrip(",;:，；：").strip()
    head = re.sub(r"等$", "", head).strip()
    head = re.split(r"\s+(?:&|and)\s+", head, maxsplit=1, flags=re.IGNORECASE)[0].strip()
    return head


def _plausible_author_form(label: str) -> bool:
    match = _YEAR_RE.search(label)
    author = (label[: match.start()] if match else label).strip().rstrip(",;:，；：").strip()
    if not author:
        return False
    if re.fullmatch(r"\d+", author):
        return False
    if not re.search(r"[A-Za-z\u00C0-\u024F\u4e00-\u9fff]", author):
        return False
    return True


def extract_ref_year(link_text: str) -> int | None:
    match = _PAREN_YEAR_RE.search(link_text)
    if not match:
        return None
    return int(match.group(0)[1:-1])


def extract_ref_author_prefix(link_text: str) -> str:
    head = link_text.split(",", 1)[0].strip()
    head = re.split(r"(?<!\b[A-Z])\.\s+", head, maxsplit=1)[0].strip()
    head = re.sub(r"\s+et\s+al\.?$", "", head, flags=re.IGNORECASE)
    head = re.sub(r"等$", "", head).strip()
    head = re.split(r"\s+(?:&|and)\s+", head, maxsplit=1, flags=re.IGNORECASE)[0].strip()
    return head.rstrip(".,;:，；：")


_SN_AUTHOR_BLOCK_RE = re.compile(
    r"^(?:[^,.*]+,\s*(?:[A-Z]\.(?:\s*-?[A-Z]\.)*\s*)(?:,\s*|&\s*|\band\s+)?)+"
)


def extract_ref_title_guess(link_text: str) -> str:
    text = _DOI_TEXT_RE.sub("", link_text)
    text = _ARXIV_TEXT_RE.sub("", text)
    # Trim trailing italicized venue + volume/pages/year when present.
    venue_cut = re.search(r"\*[^*\n]+\*\s*(?:\*\*\d+\*\*|\((?:19|20)\d{2}\)|,|$)", text)
    if venue_cut and venue_cut.start() > 0:
        text = text[: venue_cut.start()]
    text = _PAREN_YEAR_RE.sub("", text).strip(" ,;.")
    if not text:
        return ""
    et_al = re.search(r"\bet\s+al\.?\s*[,.:]?\s+", text, flags=re.IGNORECASE)
    if et_al:
        candidate = text[et_al.end() :].strip(" ,;.")
        if candidate:
            return candidate
    sn_match = _SN_AUTHOR_BLOCK_RE.match(text)
    if sn_match:
        candidate = text[sn_match.end() :].strip(" ,;.")
        if candidate:
            return candidate
    if ", " in text:
        parts = [part.strip(" ,;.") for part in text.split(",") if part.strip(" ,;.")]
        if len(parts) >= 2:
            return parts[1]
    dot_parts = [part.strip(" ,;.") for part in re.split(r"(?<!\b[A-Z])\.\s+", text) if part.strip(" ,;.")]
    if len(dot_parts) >= 2:
        return dot_parts[1]
    return text


def extract_doi_from_ref(link_text: str, url: str) -> str | None:
    text_match = _DOI_TEXT_RE.search(link_text)
    if text_match:
        return normalize_doi(text_match.group(1))
    if "doi.org/" in url.lower():
        raw = url.split("doi.org/", 1)[1]
        return normalize_doi(raw)
    return None


def extract_arxiv_from_ref(link_text: str, url: str) -> str | None:
    text_match = _ARXIV_TEXT_RE.search(link_text)
    if text_match:
        return normalize_arxiv_id(text_match.group(1).rstrip(".,;/"))
    url_match = _ARXIV_URL_RE.search(url)
    if url_match:
        return normalize_arxiv_id(url_match.group(1))
    return None


def _contains_placeholder(*values: str | None) -> bool:
    for value in values:
        if value and _PLACEHOLDER_RE.search(value):
            return True
    return False


def _doi_shape_ok(doi: str) -> bool:
    if not doi or doi[-1] in ".,;:)]}":
        return False
    return bool(_DOI_SHAPE_RE.fullmatch(doi))


def _arxiv_shape_ok(arxiv_id: str) -> bool:
    return bool(_ARXIV_SHAPE_RE.fullmatch(arxiv_id))


def _invalid_ledger_finding(file_label: str, message: str) -> Finding:
    return Finding(
        file=file_label,
        line=1,
        severity="error",
        rule_id="INVALID_CITATION_LEDGER",
        message=message,
    )


def load_citation_ledger(
    repo_root: Path,
    citations_path: str | Path | None = None,
) -> tuple[dict[str, Any] | None, list[Finding]]:
    """Load `.amc/citations.json` when present.

    A missing default path is silent. An explicit missing path, invalid JSON, or
    schema mismatch emits `INVALID_CITATION_LEDGER`.
    """
    explicit = citations_path is not None
    root = Path(repo_root)
    path = Path(citations_path) if explicit else root / DEFAULT_LEDGER_RELPATH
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
                    f"Citation ledger path does not exist: `{path.as_posix()}`.",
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
                f"Citation ledger is not valid UTF-8 JSON ({exc}).",
            )
        ]

    if not isinstance(payload, dict):
        return None, [
            _invalid_ledger_finding(file_label, "Citation ledger root must be a JSON object.")
        ]
    if payload.get("schema") != EXPECTED_LEDGER_SCHEMA:
        return None, [
            _invalid_ledger_finding(
                file_label,
                f"Citation ledger schema must be `{EXPECTED_LEDGER_SCHEMA}`.",
            )
        ]
    records = payload.get("records")
    if not isinstance(records, list) or any(not isinstance(item, dict) for item in records):
        return None, [
            _invalid_ledger_finding(
                file_label,
                "Citation ledger `records` must be a list of objects.",
            )
        ]
    return payload, []


def _ledger_indexes(
    ledger: dict[str, Any] | None,
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    by_doi: dict[str, dict[str, Any]] = {}
    by_arxiv: dict[str, dict[str, Any]] = {}
    by_url: dict[str, dict[str, Any]] = {}
    if not ledger:
        return by_doi, by_arxiv, by_url
    for record in ledger.get("records", []):
        if not isinstance(record, dict):
            continue
        doi = record.get("doi")
        if isinstance(doi, str) and doi.strip():
            by_doi[normalize_doi(doi)] = record
        arxiv = record.get("arxiv")
        if isinstance(arxiv, str) and arxiv.strip():
            by_arxiv[normalize_arxiv_id(arxiv)] = record
        url = record.get("url")
        if isinstance(url, str) and url.strip():
            by_url[normalize_url(url)] = record
        rec_id = record.get("id")
        if isinstance(rec_id, str) and rec_id.startswith("doi:"):
            by_doi.setdefault(normalize_doi(rec_id[4:]), record)
        if isinstance(rec_id, str) and rec_id.startswith("arxiv:"):
            by_arxiv.setdefault(normalize_arxiv_id(rec_id[6:]), record)
    return by_doi, by_arxiv, by_url


def match_ledger_record(
    *,
    doi: str | None,
    arxiv: str | None,
    url: str | None,
    ledger: dict[str, Any] | None,
) -> dict[str, Any] | None:
    by_doi, by_arxiv, by_url = _ledger_indexes(ledger)
    if doi and doi in by_doi:
        return by_doi[doi]
    if arxiv and arxiv in by_arxiv:
        return by_arxiv[arxiv]
    if url and normalize_url(url) in by_url:
        return by_url[normalize_url(url)]
    return None


def _parse_verified_at(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _is_table_row(text: str) -> bool:
    return bool(_TABLE_ROW_RE.match(text))


def _split_table_cells(text: str) -> list[str]:
    stripped = text.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith("\\|"):
        stripped = stripped[:-1]
    return [cell.replace("\\|", "|").strip() for cell in _TABLE_CELL_SPLIT_RE.split(stripped)]


def _extract_claim_row_refs(ref_cell: str) -> list[int]:
    explicit = [
        int(m.group(1) or m.group(2))
        for m in _CLAIM_REF_EXPLICIT_RE.finditer(ref_cell)
    ]
    if explicit:
        return explicit
    cleaned = ref_cell.strip().strip("`*_ ")
    if _CLAIM_REF_BARE_LIST_RE.fullmatch(cleaned):
        return [int(tok) for tok in re.findall(r"\d+", cleaned)]
    return []


def _cell_is_locator_header(cell: str) -> bool:
    if not _CLAIM_LOCATOR_COL_RE.search(cell):
        return False
    # Avoid misclassifying a "Cited claim in this page" column as a Locator column.
    if _CLAIM_TEXT_COL_RE.search(cell) and not re.search(r"\b(?:Locator|Passage)\b|定位|页码|段落", cell, re.IGNORECASE):
        return False
    return True


def _header_is_claim_audit(cells: list[str]) -> bool:
    joined = " ".join(cells)
    has_ref = bool(_CLAIM_REF_COL_RE.search(joined))
    has_marker = any(_cell_is_locator_header(c) or bool(_CLAIM_STATUS_COL_RE.search(c)) for c in cells)
    return has_ref and has_marker


def _detect_claim_audit_columns(cells: list[str]) -> tuple[int, int | None, int | None]:
    """Return `(ref_col, locator_col, status_col)` for a Claim Audit header row."""
    ref_col = 0
    for idx, cell in enumerate(cells):
        if _CLAIM_REF_COL_RE.search(cell):
            ref_col = idx
            break
    locator_col: int | None = None
    status_col: int | None = None
    for idx, cell in enumerate(cells):
        if idx == ref_col:
            continue
        if locator_col is None and _cell_is_locator_header(cell):
            locator_col = idx
            continue
        if status_col is None and _CLAIM_STATUS_COL_RE.search(cell):
            status_col = idx
            continue
    return ref_col, locator_col, status_col


def _collect_claim_audit_tables(
    prose_lines: list[tuple[int, str, str, bool, str]],
) -> tuple[bool, set[int], set[int], list[dict[str, Any]]]:
    """Return `(table_found, covered_ref_nums, claim_audit_line_nos, tables)`."""
    covered: set[int] = set()
    audit_lines: set[int] = set()
    tables: list[dict[str, Any]] = []
    table_found = False
    in_audit_section = False
    pending_header = False
    in_table = False
    header_is_audit = False
    current_table: dict[str, Any] | None = None

    for line_no, raw, _masked, is_heading, heading_text in prose_lines:
        if is_heading:
            in_audit_section = bool(_AUDIT_HEADING_RE.search(heading_text))
            pending_header = False
            in_table = False
            header_is_audit = False
            current_table = None
            continue

        if _is_table_row(raw):
            cells = _split_table_cells(raw)
            if not in_table:
                pending_header = True
                in_table = True
                header_is_audit = _header_is_claim_audit(cells) or (
                    in_audit_section and bool(cells) and bool(_CLAIM_REF_COL_RE.search(cells[0]))
                )
                if header_is_audit:
                    table_found = True
                    audit_lines.add(line_no)
                    ref_col, locator_col, status_col = _detect_claim_audit_columns(cells)
                    current_table = {
                        "header_line": line_no,
                        "headers": cells,
                        "ref_col": ref_col,
                        "locator_col": locator_col,
                        "status_col": status_col,
                        "rows": [],
                    }
                    tables.append(current_table)
                else:
                    current_table = None
                continue
            if pending_header and _TABLE_SEP_RE.match(raw):
                pending_header = False
                if header_is_audit:
                    audit_lines.add(line_no)
                continue
            pending_header = False
            if header_is_audit and current_table is not None:
                audit_lines.add(line_no)
                ref_col = int(current_table["ref_col"])
                ref_cell = cells[ref_col] if ref_col < len(cells) else ""
                row_refs = _extract_claim_row_refs(ref_cell)
                covered.update(row_refs)
                current_table["rows"].append(
                    {
                        "line_no": line_no,
                        "refs": row_refs,
                        "cells": cells,
                    }
                )
            continue

        in_table = False
        pending_header = False
        header_is_audit = False
        current_table = None

    return table_found, covered, audit_lines, tables


def _paren_groups(text: str) -> list[tuple[int, int, str, str]]:
    """Return `(open_idx, close_idx, open_ch, close_ch)` for top-level paren groups."""
    groups: list[tuple[int, int, str, str]] = []
    pairs = (("(", ")"), ("（", "）"))
    i = 0
    n = len(text)
    while i < n:
        matched = False
        for open_ch, close_ch in pairs:
            if text[i] == open_ch:
                depth = 1
                j = i + 1
                while j < n and depth:
                    if text[j] == open_ch:
                        depth += 1
                    elif text[j] == close_ch:
                        depth -= 1
                    j += 1
                if depth == 0:
                    groups.append((i, j - 1, open_ch, close_ch))
                    i = j
                    matched = True
                    break
        if not matched:
            i += 1
    return groups


def _group_for_span(
    groups: list[tuple[int, int, str, str]],
    start: int,
    end: int,
) -> tuple[int, int, str, str] | None:
    for group in groups:
        open_idx, close_idx, _o, _c = group
        if open_idx < start and end <= close_idx:
            return group
    return None


def _separator_ok(between: str) -> bool:
    return bool(re.fullmatch(r"\s*;\s*", between))


def _separator_has_forbidden(between: str) -> bool:
    return any(token in between for token in (",", "、", "，", "；"))


_SUB_SUP_TOKEN_RE = re.compile(r"<(/?)(sup|sub)\b[^>]*>", re.IGNORECASE)
_ETAL_MENTION_RE = re.compile(r"\bet\s+al\.?", re.IGNORECASE)
_ETAL_CANONICAL_RE = re.compile(r"^.+?(?:,\s*|，\s*)et al\.\s+(?:19|20)\d{2}\s*$")


def _span_inside_sub_sup(text: str, start: int, end: int) -> str | None:
    """Return 'sup' or 'sub' if `[start, end)` lies inside a `<sup>`/`<sub>` tag.

    Uses a token stack so chemistry/unit tags (`H<sub>2</sub>O ... CO<sub>2</sub>`)
    around a citation never false-positive, while unclosed `<sup>` tags before a
    citation are still caught.
    """
    stack: list[str] = []
    for m in _SUB_SUP_TOKEN_RE.finditer(text):
        if m.start() >= start:
            break
        closing = bool(m.group(1))
        tag = m.group(2).lower()
        if not closing:
            stack.append(tag)
        else:
            for idx in range(len(stack) - 1, -1, -1):
                if stack[idx] == tag:
                    del stack[idx]
                    break
    if stack:
        return stack[-1]
    # Also check if a `<sup>`/`<sub>` opens inside `[start, end)` (e.g., `(<sup>[...]</sup>)`).
    inner = text[start:end]
    m_inner = _SUB_SUP_TOKEN_RE.search(inner)
    if m_inner and not m_inner.group(1):
        return m_inner.group(2).lower()
    return None


def check_citations(
    lexed: LexedDoc,
    *,
    rel_path: str,
    tier: str | None,
    contract_obj: dict[str, Any] | None = None,
    ledger: dict[str, Any] | None = None,
    evidence_entries: Sequence[dict[str, Any]] | None = None,
    evidence_findings: Sequence[Finding] | None = None,
    require_verified_citations: bool = False,
    require_claim_audit: bool = False,
    cache_ttl_days: int = 180,
) -> tuple[list[Finding], dict[str, Any]]:
    """Audit clickable `#ref-x` anchors and centralized reference entries."""
    del contract_obj  # reserved for future spec-anchor metadata exemptions
    findings: list[Finding] = []

    ref_heading_line: int | None = None
    body_lines: list[tuple[int, str]] = []
    body_meta: list[tuple[int, str, str, bool, str]] = []
    ref_lines: list[tuple[int, str]] = []

    in_ref_section = False
    for pl in lexed.prose_lines:
        if (
            not in_ref_section
            and pl.is_heading
            and pl.heading_level == 2
            and pl.heading_text.strip() in {"参考文献", "References"}
        ):
            in_ref_section = True
            ref_heading_line = pl.line_no
            continue
        if in_ref_section and pl.is_heading and pl.heading_level <= 2:
            in_ref_section = False
        if in_ref_section:
            ref_lines.append((pl.line_no, pl.raw))
        else:
            body_lines.append((pl.line_no, pl.code_masked_space))
            body_meta.append(
                (pl.line_no, pl.raw, pl.code_masked_space, pl.is_heading, pl.heading_text)
            )

    table_found, covered_refs, audit_line_nos, claim_audit_tables = _collect_claim_audit_tables(body_meta)

    intext_refs: list[tuple[int, str, int, int, int]] = []
    line_text_by_no = {line_no: text for line_no, text in body_lines}
    for line_no, text in body_lines:
        if line_no in audit_line_nos:
            continue
        for match in _INTEXT_REF_RE.finditer(text):
            intext_refs.append(
                (line_no, match.group(1), int(match.group(2)), match.start(), match.end())
            )

    has_any_ref_markup = ref_heading_line is not None or bool(intext_refs)
    empty_stats: dict[str, Any] = {
        "intext_clicks": 0,
        "unique_cited": 0,
        "defined_refs": 0,
        "verified_refs": 0,
        "total_refs": 0,
        "citation_metadata_status": "none",
    }

    # `note` / `index`: skip unless citation markup is actually used
    if tier in {"note", "index"} and not has_any_ref_markup:
        return findings, empty_stats

    if ref_heading_line is None:
        if tier == "theory":
            findings.append(
                Finding(
                    file=rel_path,
                    line=1,
                    severity="error",
                    rule_id="CITATION_DEBT",
                    message="Theory document is missing `## References` (or `## 参考文献`) with verified clickable entries.",
                )
            )
        elif tier in {"spec", "manuscript"}:
            cue_line = _has_paper_mentions(body_lines)
            if cue_line is not None or intext_refs:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=cue_line or 1,
                        severity="error",
                        rule_id="CITATION_DEBT",
                        message="Document mentions external literature without a `## References` section of clickable anchors.",
                    )
                )
        elif tier == "archive":
            cue_line = _has_paper_mentions(body_lines)
            if cue_line is not None or intext_refs:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=cue_line or 1,
                        severity="warning",
                        rule_id="CITATION_DEBT_ARCHIVE",
                        message="Archived document mentions literature without `## References` anchors (warning only for archive tier).",
                    )
                )
        elif has_any_ref_markup:
            findings.append(
                Finding(
                    file=rel_path,
                    line=1,
                    severity="error",
                    rule_id="CITATION_DEBT",
                    message="Document contains `#ref-x` anchors but is missing `## References` (or `## 参考文献`).",
                )
            )

    if not intext_refs and (ref_heading_line is not None or tier == "theory"):
        findings.append(
            Finding(
                file=rel_path,
                line=ref_heading_line or 1,
                severity="error",
                rule_id="CITATION_DEBT",
                message="No clickable in-text citations `[FirstAuthor, et al. Year](#ref-x)` found in document body.",
            )
        )

    # Layer 1: parenthetical enclosure, no <sup>/<sub>, separators, year, author form, et al. style
    refs_by_line: dict[int, list[tuple[str, int, int, int]]] = {}
    for line_no, label, num, start, end in intext_refs:
        refs_by_line.setdefault(line_no, []).append((label, num, start, end))

    for line_no, items in refs_by_line.items():
        text = line_text_by_no.get(line_no, "")
        groups = _paren_groups(text)
        grouped: dict[tuple[int, int], list[tuple[str, int, int, int]]] = {}
        flagged_sub_sup_spans: set[tuple[int, int]] = set()
        for label, num, start, end in items:
            group = _group_for_span(groups, start, end)
            tag_span = (group[0], group[1] + 1) if group is not None else (start, end)
            sub_sup = _span_inside_sub_sup(text, tag_span[0], tag_span[1]) or _span_inside_sub_sup(
                text, start, end
            )
            if sub_sup and tag_span not in flagged_sub_sup_spans:
                flagged_sub_sup_spans.add(tag_span)
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="INTEXT_SUB_SUP_FORBIDDEN",
                        message=(
                            f"In-text citation `[{label}](#ref-{num})` must not use `<{sub_sup}>` "
                            "superscript/subscript formatting; keep parenthetical citations inline."
                        ),
                    )
                )
            if group is None:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="INTEXT_PAREN_REQUIRED",
                        message=(
                            f"In-text citation `[{label}](#ref-{num})` must sit inside "
                            "`(...)` or `（...）` inline (no `<sup>` or `<sub>`)."
                        ),
                    )
                )
            else:
                grouped.setdefault((group[0], group[1]), []).append((label, num, start, end))

        for (_open_idx, _close_idx), members in grouped.items():
            members_sorted = sorted(members, key=lambda item: item[2])
            for prev, curr in zip(members_sorted, members_sorted[1:]):
                between = text[prev[3] : curr[2]]
                if not _separator_ok(between) or _separator_has_forbidden(between):
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=line_no,
                            severity="error",
                            rule_id="INTEXT_SEPARATOR",
                            message=(
                                "Multiple `#ref-` links in the same parenthesis group must be "
                                "separated by ASCII `; ` (repair hint: use `; `)."
                            ),
                        )
                    )

    for line_no, label, num, _start, _end in intext_refs:
        if not _YEAR_RE.search(label):
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="INTEXT_MISSING_YEAR",
                    message=f"In-text citation `[{label}](#ref-{num})` is missing a 4-digit publication year.",
                )
            )
        elif not _plausible_author_form(label):
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="INTEXT_AUTHOR_FORM",
                    message=(
                        f"In-text citation `[{label}](#ref-{num})` needs a plausible author "
                        "form (`FirstAuthor, et al. Year`, `A & B, Year`, or `Author, Year`)."
                    ),
                )
            )
        elif _ETAL_MENTION_RE.search(label) and not _ETAL_CANONICAL_RE.fullmatch(label.strip()):
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="warning",
                    rule_id="INTEXT_ETAL_STYLE",
                    message=(
                        f"In-text citation `[{label}](#ref-{num})` should place the comma before "
                        "`et al.` with a space before the year: `([FirstAuthor, et al. Year](#ref-x))` "
                        "or `（[FirstAuthor，et al. Year](#ref-x)）`."
                    ),
                )
            )

    ref_defs: list[int] = []
    parsed_refs: dict[int, dict[str, Any]] = {}
    parsed_ref_entries: list[tuple[int, dict[str, Any]]] = []
    ref_layout_entries: list[tuple[int, int, bool]] = []
    ref_lines_by_no = {line_no: raw_line for line_no, raw_line in ref_lines}
    governed_tier = tier in _GOVERNED_LEDGER_TIERS
    if governed_tier and evidence_findings:
        findings.extend(evidence_findings)
    for line_no, raw_line in ref_lines:
        s, has_hard_break = strip_ref_hard_break(raw_line)
        if not s or any(s.startswith(prefix) for prefix in _SKIP_REF_PREFIXES):
            continue
        link_targets = _RAW_LINK_TARGET_RE.findall(s)
        advisory_target = next((t for t in link_targets if is_advisory_locator(t)), None)
        advisory_ident_match = _ADVISORY_IDENT_TOKEN_RE.search(s)
        if governed_tier and (advisory_target is not None or advisory_ident_match is not None):
            token_hint = advisory_target or (advisory_ident_match.group(0) if advisory_ident_match else s[:90])
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="EVIDENCE_FIREWALL_VIOLATION",
                    message=(
                        f"Governed `## References` entry uses advisory `.amc/research/` token "
                        f"`{token_hint}`; promote only verified bibliographic identifiers via `.amc/citations.json`."
                    ),
                )
            )
            anchor_match = _RAW_ANCHOR_REF_RE.match(s)
            if anchor_match and not _REF_LINE_RE.match(s):
                ref_defs.append(int(anchor_match.group(2)))
                continue
        match = _REF_LINE_RE.match(s)
        if not match:
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="REF_FORMAT_INVALID",
                    message=(
                        'Reference line must match `<a id="ref-x"></a>[x] [Authors, Title, '
                        f'*Journal* **Vol**, pages (Year), doi:...](url)`: `{s[:90]}`.'
                    ),
                )
            )
            continue

        anchor_id = int(match.group(1))
        bracket_num = int(match.group(2))
        link_text = match.group(3)
        url = match.group(4)

        if anchor_id != bracket_num:
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="ANCHOR_BRACKET_MISMATCH",
                    message=f"Anchor `ref-{anchor_id}` does not match bracket number `[{bracket_num}]`.",
                )
            )
        ref_defs.append(bracket_num)

        if url.lower().startswith("http://"):
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="REF_HTTP_INSECURE",
                    message=f"Reference `[{bracket_num}]` URL must use `https://`, not `http://`.",
                )
            )

        if not _PAREN_YEAR_RE.search(link_text):
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="REF_MISSING_YEAR",
                    message=f"Reference `[{bracket_num}]` is missing Springer Nature `(Year)` in link text.",
                )
            )

        lower_text = link_text.lower()
        lower_url = url.lower()
        arxiv_url_match = _ARXIV_URL_RE.search(url)
        doi_value = extract_doi_from_ref(link_text, url)
        arxiv_value = extract_arxiv_from_ref(link_text, url)

        if _contains_placeholder(link_text, url, doi_value, arxiv_value):
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="REF_PLACEHOLDER_ID",
                    message=(
                        f"Reference `[{bracket_num}]` contains a placeholder identifier "
                        "(`TODO`, `XXXX`, `10.0000/`, `0000.00000`, `example.com`, "
                        "`example.org`, or `placeholder`)."
                    ),
                )
            )

        doi_present = bool(_DOI_TEXT_RE.search(link_text) or "doi.org/" in lower_url)
        if doi_present:
            raw_doi = doi_value or ""
            if not _doi_shape_ok(raw_doi):
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="DOI_SHAPE_INVALID",
                        message=f"Reference `[{bracket_num}]` DOI `{raw_doi}` does not match `10.NNNN/suffix`.",
                    )
                )

        arxiv_present = bool(_ARXIV_TEXT_RE.search(link_text) or arxiv_url_match)
        if arxiv_present:
            raw_arxiv = arxiv_value or ""
            if not _arxiv_shape_ok(raw_arxiv):
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="ARXIV_SHAPE_INVALID",
                        message=f"Reference `[{bracket_num}]` arXiv ID `{raw_arxiv}` has an invalid shape.",
                    )
                )

        if "doi.org/" in lower_url:
            raw_doi_url = url.split("doi.org/", 1)[1].split("?", 1)[0].split("#", 1)[0].strip().rstrip("/")
            doi_in_url = unquote(raw_doi_url).lower()
            doi_text_match = _DOI_TEXT_RE.search(link_text)
            if not doi_text_match:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="REF_MISSING_IDENTIFIER",
                        message=f"Reference `[{bracket_num}]` links to `doi.org/` but omits `doi:` in link text.",
                    )
                )
            else:
                doi_in_text = doi_text_match.group(1).strip().rstrip(".,;").rstrip("/").lower()
                if doi_in_url != doi_in_text:
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=line_no,
                            severity="error",
                            rule_id="DOI_MISMATCH",
                            message=f"Reference `[{bracket_num}]` DOI in URL (`{doi_in_url}`) does not match link text (`{doi_in_text}`).",
                        )
                    )
        elif arxiv_url_match:
            url_id = normalize_arxiv_id(arxiv_url_match.group(1))
            arxiv_text_match = _ARXIV_TEXT_RE.search(link_text)
            if not arxiv_text_match:
                if "doi:" not in lower_text:
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=line_no,
                            severity="error",
                            rule_id="REF_MISSING_IDENTIFIER",
                            message=f"Reference `[{bracket_num}]` links to arXiv but omits `arXiv:` in link text.",
                        )
                    )
            else:
                text_id = normalize_arxiv_id(arxiv_text_match.group(1).rstrip(".,;/"))
                if url_id != text_id:
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=line_no,
                            severity="error",
                            rule_id="ARXIV_MISMATCH",
                            message=f"Reference `[{bracket_num}]` arXiv ID in URL (`{url_id}`) does not match link text (`{text_id}`).",
                        )
                    )
        else:
            if not lower_url.startswith("https://") and "doi:" not in lower_text and "arxiv:" not in lower_text:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="REF_MISSING_IDENTIFIER",
                        message=f"Reference `[{bracket_num}]` needs `doi:`, `arXiv:`, or a verified `https://` canonical URL.",
                    )
                )

        parsed_entry = {
            "line_no": line_no,
            "link_text": link_text,
            "url": url,
            "doi": doi_value,
            "arxiv": arxiv_value,
            "year": extract_ref_year(link_text),
            "first_author": extract_ref_author_prefix(link_text),
            "title_guess": extract_ref_title_guess(link_text),
        }
        parsed_refs[bracket_num] = parsed_entry
        parsed_ref_entries.append((bracket_num, parsed_entry))
        ref_layout_entries.append((line_no, bracket_num, has_hard_break))

    for (prev_line, prev_num, prev_has_break), (curr_line, curr_num, _curr_has_break) in zip(
        ref_layout_entries, ref_layout_entries[1:]
    ):
        if curr_line == prev_line + 1:
            if not prev_has_break:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=prev_line,
                        severity="error",
                        rule_id="REF_LINE_BREAK_MISSING",
                        message=(
                            f"Reference `[{prev_num}]` is followed immediately by `[{curr_num}]` "
                            "without a Markdown hard line break; end non-final reference lines "
                            "with two trailing spaces (`  `) or a trailing backslash (`\\`) so "
                            "entries render tightly on separate lines."
                        ),
                    )
                )
        elif curr_line > prev_line + 1:
            intervening = [ref_lines_by_no.get(ln, "") for ln in range(prev_line + 1, curr_line)]
            if intervening and all(not ln_text.strip() for ln_text in intervening):
                findings.append(
                    Finding(
                        file=rel_path,
                        line=prev_line + 1,
                        severity="error",
                        rule_id="REF_BLANK_LINE_GAP",
                        message=(
                            f"Blank line(s) between reference `[{prev_num}]` and `[{curr_num}]` "
                            "create loose paragraph spacing; place consecutive references on "
                            "adjacent lines ending with two trailing spaces (`  `) or `\\`."
                        ),
                    )
                )

    seen_doi: dict[str, int] = {}
    seen_arxiv: dict[str, int] = {}
    for bracket_num, entry in parsed_ref_entries:
        line_no = int(entry["line_no"])
        doi_norm = normalize_doi(str(entry["doi"])) if entry.get("doi") else None
        arxiv_norm = normalize_arxiv_id(str(entry["arxiv"])) if entry.get("arxiv") else None
        if doi_norm and doi_norm in seen_doi:
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="DUPLICATE_REF_IDENTIFIER",
                    message=(
                        f"Reference `[{bracket_num}]` duplicates DOI `{doi_norm}` "
                        f"already listed in reference `[{seen_doi[doi_norm]}]`."
                    ),
                )
            )
        elif arxiv_norm and arxiv_norm in seen_arxiv:
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="DUPLICATE_REF_IDENTIFIER",
                    message=(
                        f"Reference `[{bracket_num}]` duplicates arXiv ID `{arxiv_norm}` "
                        f"already listed in reference `[{seen_arxiv[arxiv_norm]}]`."
                    ),
                )
            )
        if doi_norm and doi_norm not in seen_doi:
            seen_doi[doi_norm] = bracket_num
        if arxiv_norm and arxiv_norm not in seen_arxiv:
            seen_arxiv[arxiv_norm] = bracket_num

    if ref_defs:
        expected_seq = list(range(1, len(ref_defs) + 1))
        if ref_defs != expected_seq:
            findings.append(
                Finding(
                    file=rel_path,
                    line=ref_heading_line or 1,
                    severity="error",
                    rule_id="REF_NOT_CONTIGUOUS",
                    message=f"Reference numbering must be contiguous `1..N` with zero duplicates; got {ref_defs}.",
                )
            )

    def_set = set(ref_defs)
    cited_set = {num for _, _, num, _, _ in intext_refs}

    missing_targets = sorted(cited_set - def_set)
    if missing_targets:
        findings.append(
            Finding(
                file=rel_path,
                line=ref_heading_line or 1,
                severity="error",
                rule_id="BROKEN_REF_JUMP",
                message=f"In-text citations missing from reference list: {missing_targets}.",
            )
        )

    uncited_orphans = sorted(def_set - cited_set)
    if uncited_orphans:
        findings.append(
            Finding(
                file=rel_path,
                line=ref_heading_line or 1,
                severity="error",
                rule_id="UNCITED_ORPHAN_REF",
                message=f"Reference entries never cited in document body: {uncited_orphans}.",
            )
        )

    for line_no, label, num, _start, _end in intext_refs:
        target = parsed_refs.get(num)
        if target is None:
            continue
        in_year = extract_intext_year(label)
        ref_year = target.get("year")
        if in_year is not None and ref_year is not None and in_year != ref_year:
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="INTEXT_YEAR_MISMATCH",
                    message=(
                        f"In-text citation `[{label}](#ref-{num})` year {in_year} "
                        f"does not match reference ({ref_year})."
                    ),
                )
            )
        in_author = extract_intext_author(label)
        ref_author = str(target.get("first_author") or "")
        if in_author and ref_author and not names_match(in_author, ref_author):
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="INTEXT_AUTHOR_MISMATCH",
                    message=(
                        f"In-text citation `[{label}](#ref-{num})` author `{in_author}` "
                        f"does not match reference author `{ref_author}`."
                    ),
                )
            )

    # Layer 2: offline ledger verification
    total_refs = len(ref_defs)
    verified_refs = 0
    run_ledger = bool(ref_defs) and (
        ledger is not None
        or tier in _GOVERNED_LEDGER_TIERS
        or require_verified_citations
    )

    doc_doi_to_num: dict[str, int] = {}
    for num, parsed in parsed_ref_entries:
        doi_value = parsed.get("doi")
        if doi_value:
            doc_doi_to_num.setdefault(normalize_doi(str(doi_value)), num)

    extracted_ev_dois, extracted_ev_arxivs, non_extracted_ev_dois, non_extracted_ev_arxivs = (
        _index_evidence_provenance(evidence_entries)
    )

    if run_ledger:
        now = datetime.now(timezone.utc)
        ttl = timedelta(days=max(int(cache_ttl_days), 0))
        unverified_severity = "error" if require_verified_citations else "warning"
        for num in ref_defs:
            parsed = parsed_refs.get(num)
            if parsed is None:
                continue
            record = match_ledger_record(
                doi=parsed.get("doi"),
                arxiv=parsed.get("arxiv"),
                url=parsed.get("url"),
                ledger=ledger,
            )
            line_no = int(parsed["line_no"])
            if record is None:
                ref_doi = parsed.get("doi")
                ref_arxiv = parsed.get("arxiv")
                firewall_hit: tuple[str, str, str] | None = None
                if governed_tier:
                    if (
                        ref_doi
                        and ref_doi in non_extracted_ev_dois
                        and ref_doi not in extracted_ev_dois
                    ):
                        prov, eid = non_extracted_ev_dois[ref_doi]
                        firewall_hit = (f"doi:{ref_doi}", prov, eid)
                    elif (
                        ref_arxiv
                        and ref_arxiv in non_extracted_ev_arxivs
                        and ref_arxiv not in extracted_ev_arxivs
                    ):
                        prov, eid = non_extracted_ev_arxivs[ref_arxiv]
                        firewall_hit = (f"arXiv:{ref_arxiv}", prov, eid)
                if firewall_hit is not None:
                    ident_label, prov, eid = firewall_hit
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=line_no,
                            severity="error",
                            rule_id="EVIDENCE_FIREWALL_VIOLATION",
                            message=(
                                f"Unverified governed reference `[{num}]` (`{ident_label}`) matches only "
                                f"`{prov}` advisory evidence entry `{eid}` in `.amc/research/evidence.json`; "
                                "verify a primary full-text source into `.amc/citations.json` before citing."
                            ),
                        )
                    )
                if tier in _GOVERNED_LEDGER_TIERS or require_verified_citations:
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=line_no,
                            severity=unverified_severity,
                            rule_id="CITATION_UNVERIFIED",
                            message=f"Reference `[{num}]` has no matching record in the citation ledger.",
                        )
                    )
                continue

            verified_refs += 1
            if record.get("retracted") is True:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="CITATION_RETRACTED",
                        message=f"Reference `[{num}]` matches a ledger record marked retracted.",
                    )
                )

            rec_year = record.get("year")
            ref_year = parsed.get("year")
            if rec_year is not None and ref_year is not None:
                try:
                    rec_year_int = int(rec_year)
                except (TypeError, ValueError):
                    rec_year_int = None
                if rec_year_int is not None and rec_year_int != ref_year:
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=line_no,
                            severity="error",
                            rule_id="CITATION_METADATA_MISMATCH",
                            message=(
                                f"Reference `[{num}]` year ({ref_year}) does not match "
                                f"ledger year {rec_year_int}."
                            ),
                        )
                    )

            rec_author = str(record.get("first_author") or "")
            aliases_raw = record.get("aliases") or []
            aliases = [str(item) for item in aliases_raw] if isinstance(aliases_raw, list) else []
            ref_author = str(parsed.get("first_author") or "")
            if rec_author and ref_author and not names_match(ref_author, rec_author, aliases):
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="CITATION_METADATA_MISMATCH",
                        message=(
                            f"Reference `[{num}]` author `{ref_author}` does not match "
                            f"ledger first author `{rec_author}`."
                        ),
                    )
                )

            rec_title = str(record.get("title") or "")
            ref_title = str(parsed.get("title_guess") or parsed.get("link_text") or "")
            if rec_title and ref_title and not titles_match(rec_title, ref_title):
                # Also accept a match against the full link text.
                if not titles_match(rec_title, str(parsed.get("link_text") or "")):
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=line_no,
                            severity="error",
                            rule_id="CITATION_METADATA_MISMATCH",
                            message=f"Reference `[{num}]` title does not match the ledger title.",
                        )
                    )

            verified_at = _parse_verified_at(record.get("verified_at"))
            if verified_at is not None and now - verified_at > ttl:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="warning",
                        rule_id="REF_CACHE_STALE",
                        message=(
                            f"Reference `[{num}]` ledger record is older than "
                            f"{cache_ttl_days} days."
                        ),
                    )
                )

            published_doi = record.get("published_doi")
            if published_doi and parsed.get("arxiv"):
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="warning",
                        rule_id="CITATION_PUBLISHED_DOI_AVAILABLE",
                        message=(
                            f"Reference `[{num}]` cites arXiv while ledger reports "
                            f"published DOI `{published_doi}`."
                        ),
                    )
                )
                pub_norm = normalize_doi(str(published_doi))
                if pub_norm in doc_doi_to_num and doc_doi_to_num[pub_norm] != num:
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=line_no,
                            severity="warning",
                            rule_id="DUPLICATE_WORK",
                            message=(
                                f"Reference `[{num}]` (arXiv:{parsed['arxiv']}) and reference "
                                f"`[{doc_doi_to_num[pub_norm]}]` (doi:{pub_norm}) refer to the same "
                                "work per ledger `published_doi`; keep one entry unless explicitly "
                                "contrasting versions."
                            ),
                        )
                    )

    if total_refs == 0:
        metadata_status = "none"
    elif ledger is not None and verified_refs == total_refs and total_refs > 0:
        metadata_status = f"ledger-verified ({verified_refs}/{total_refs})"
    elif ledger is not None and verified_refs > 0:
        metadata_status = f"partial-ledger ({verified_refs}/{total_refs})"
    else:
        metadata_status = "unchecked (offline)"

    # Layer 4 firewall: advisory tokens in Claim Audit locators are always blocked on governed tiers
    advisory_audit_lines: set[int] = set()
    if governed_tier and claim_audit_tables:
        for table in claim_audit_tables:
            loc_col = table["locator_col"]
            ref_col = int(table["ref_col"])
            for row in table["rows"]:
                row_line = int(row["line_no"])
                cells = row["cells"]
                if loc_col is not None and loc_col < len(cells):
                    loc_val = cells[loc_col]
                    if is_advisory_locator(loc_val):
                        advisory_audit_lines.add(row_line)
                        findings.append(
                            Finding(
                                file=rel_path,
                                line=row_line,
                                severity="error",
                                rule_id="EVIDENCE_FIREWALL_VIOLATION",
                                message=(
                                    f"Claim-audit locator `{loc_val}` uses an advisory `.amc/research/` token; "
                                    "provide a verified full-text passage locator."
                                ),
                            )
                        )
                else:
                    for cidx, cell in enumerate(cells):
                        if cidx == ref_col:
                            continue
                        if is_advisory_locator(cell):
                            advisory_audit_lines.add(row_line)
                            findings.append(
                                Finding(
                                    file=rel_path,
                                    line=row_line,
                                    severity="error",
                                    rule_id="EVIDENCE_FIREWALL_VIOLATION",
                                    message=(
                                        f"Claim-audit row uses an advisory `.amc/research/` token `{cell}`; "
                                        "provide a verified full-text passage locator."
                                    ),
                                )
                            )
                            break

    # Layer 4: opt-in claim-audit table enforcement (D1 + D3)
    if (
        require_claim_audit
        and tier in _CLAIM_AUDIT_TIERS
        and ref_defs
    ):
        missing_rows = sorted(num for num in cited_set if num not in covered_refs)
        if (not table_found) or missing_rows:
            findings.append(
                Finding(
                    file=rel_path,
                    line=ref_heading_line or 1,
                    severity="error",
                    rule_id="CLAIM_AUDIT_MISSING",
                    message=(
                        "Claim-audit table is missing or does not cover every cited "
                        f"`#ref-N` entry: {missing_rows or 'no audit table'}."
                    ),
                )
            )
        for table in claim_audit_tables:
            header_line = int(table["header_line"])
            loc_col = table["locator_col"]
            status_col = table["status_col"]
            missing_cols: list[str] = []
            if loc_col is None:
                missing_cols.append("Locator")
            if status_col is None:
                missing_cols.append("Status/Verdict")
            if missing_cols:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=header_line,
                        severity="error",
                        rule_id="CLAIM_AUDIT_FAILED",
                        message=(
                            "Claim-audit table must include both a Locator column and a Status/Verdict "
                            f"column (missing: {', '.join(missing_cols)})."
                        ),
                    )
                )
            for row in table["rows"]:
                row_line = int(row["line_no"])
                cells = row["cells"]
                row_refs = row["refs"]
                ref_label = ", ".join(f"[{r}]" for r in row_refs) if row_refs else "row"
                if loc_col is not None:
                    loc_val = cells[loc_col] if loc_col < len(cells) else ""
                    if is_placeholder_locator(loc_val):
                        findings.append(
                            Finding(
                                file=rel_path,
                                line=row_line,
                                severity="error",
                                rule_id="CLAIM_AUDIT_FAILED",
                                message=f"Claim-audit {ref_label} has an empty or placeholder Locator (`{loc_val}`).",
                            )
                        )
                    elif row_line not in advisory_audit_lines and is_abstract_only_locator(loc_val):
                        findings.append(
                            Finding(
                                file=rel_path,
                                line=row_line,
                                severity="warning",
                                rule_id="LOCATOR_DEPTH_INSUFFICIENT",
                                message=(
                                    f"Claim-audit {ref_label} uses abstract-only locator `{loc_val}`; "
                                    "upgrade to a full-text page/section/figure/block locator."
                                ),
                            )
                        )
                if status_col is not None:
                    raw_status = cells[status_col] if status_col < len(cells) else ""
                    clean_status = raw_status.strip().strip("`*_\"' ")
                    if is_placeholder_locator(clean_status):
                        findings.append(
                            Finding(
                                file=rel_path,
                                line=row_line,
                                severity="error",
                                rule_id="CLAIM_AUDIT_FAILED",
                                message=f"Claim-audit {ref_label} has an empty or placeholder Status (`{raw_status}`).",
                            )
                        )
                    elif _CLAIM_FAIL_STATUS_RE.search(clean_status):
                        findings.append(
                            Finding(
                                file=rel_path,
                                line=row_line,
                                severity="error",
                                rule_id="CLAIM_AUDIT_FAILED",
                                message=f"Claim-audit {ref_label} failed entailment check with status `{clean_status}`.",
                            )
                        )
                    elif _CLAIM_PROVISIONAL_STATUS_RE.match(clean_status):
                        findings.append(
                            Finding(
                                file=rel_path,
                                line=row_line,
                                severity="warning",
                                rule_id="CLAIM_AUDIT_PROVISIONAL",
                                message=(
                                    f"Claim-audit {ref_label} is still marked `{clean_status}`; "
                                    "confirm full-text entailment before final release."
                                ),
                            )
                        )
                    elif not _CLAIM_PASS_STATUS_RE.match(clean_status):
                        findings.append(
                            Finding(
                                file=rel_path,
                                line=row_line,
                                severity="error",
                                rule_id="CLAIM_AUDIT_FAILED",
                                message=(
                                    f"Claim-audit {ref_label} uses unrecognized status `{clean_status}`; "
                                    "expected `supported`, `partial`, `provisional`, `misattributed`, or `unsupported`."
                                ),
                            )
                        )

    stats: dict[str, Any] = {
        "intext_clicks": len(intext_refs),
        "unique_cited": len(cited_set),
        "defined_refs": len(ref_defs),
        "verified_refs": verified_refs,
        "total_refs": total_refs,
        "citation_metadata_status": metadata_status,
    }
    return findings, stats
