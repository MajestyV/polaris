"""Pure-stdlib Epistemic Provenance Graph IR, validator, and live loopback server.

Parses any POLARIS STEM workspace (`.amc/research/`, `.amc/citations.json`,
`.amc/derivations.json`, and `docs/**/*.md`) into a deterministic, extensible
`polaris.graph/v1` Intermediate Representation (IR), enforces fail-closed
Epistemic Firewall invariants (`--check`), exports self-contained offline HTML
(`--out`), and optionally serves a loopback-only live-reloading preview
(`--serve`).
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
import urllib.parse
from dataclasses import dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from . import DEFAULT_EXCLUDES
from .citations import (
    extract_arxiv_from_ref,
    extract_doi_from_ref,
    normalize_arxiv_id,
    normalize_doi,
    normalize_url,
)
from .derivation import canonical_json, extract_tagged_display_blocks
from .graph_ui import LIVE_CSP, render_graph_html
from .lex import lex_markdown
from .research_profile import VALID_PROVENANCE

GRAPH_SCHEMA = "polaris.graph/v1"
VALID_LANES = frozenset({"sandbox", "firewall", "governed"})
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost"})

_DOI_IN_TEXT_RE = re.compile(r"10\.\d{4,9}/[^\s#;,)>\]]+", re.IGNORECASE)
_ARXIV_IN_TEXT_RE = re.compile(r"arxiv:\s*([0-9]{4}\.[0-9]{4,5}(?:v\d+)?|[a-z-]+(?:\.[a-z]{2})?/[0-9]{7})", re.IGNORECASE)
_REF_ANCHOR_RE = re.compile(
    r'<a\s+id=["\']ref-(\d+)["\']\s*>\s*</a>\s*\[(\d+)\]\s*\[([^\]]+)\]\(([^)\s]+)\)',
    re.IGNORECASE,
)
_RED_BOX_RE = re.compile(r"\\boxed\s*\{")


@dataclass(frozen=True)
class WorkspaceSnapshot:
    """Atomic byte snapshot and SHA-256 manifest of consumed workspace inputs."""

    repo_root: Path
    files: dict[str, bytes]
    input_hashes: dict[str, str]
    workspace_hash: str
    stat_sig: dict[str, tuple[int, int]]


def _is_excluded(rel_posix: str) -> bool:
    parts = rel_posix.split("/")
    for ex in DEFAULT_EXCLUDES:
        if ex in parts or rel_posix.startswith(ex.rstrip("/") + "/"):
            return True
    return False


def _discover_workspace_paths(repo_root: Path) -> list[tuple[str, Path]]:
    """Return deterministically sorted `(rel_posix, abs_path)` for graph inputs."""
    candidates: list[str] = [
        ".amc/config.json",
        ".amc/citations.json",
        ".amc/derivations.json",
        ".amc/research/evidence.json",
        ".amc/research/questions.json",
        ".amc/research/domain-brief.md",
        ".amc/research/story.md",
    ]
    found: dict[str, Path] = {}
    for rel in candidates:
        p = repo_root / rel
        if p.is_file():
            found[rel] = p

    docs_dir = repo_root / "docs"
    if docs_dir.is_dir():
        for md in sorted(docs_dir.rglob("*.md")):
            if not md.is_file():
                continue
            rel = md.relative_to(repo_root).as_posix()
            if not _is_excluded(rel):
                found[rel] = md

    return [(k, found[k]) for k in sorted(found.keys())]


def _collect_stat_signature(repo_root: Path) -> dict[str, tuple[int, int]]:
    sig: dict[str, tuple[int, int]] = {}
    for rel, path in _discover_workspace_paths(repo_root):
        try:
            st = path.stat()
            sig[rel] = (int(st.st_mtime_ns), int(st.st_size))
        except OSError:
            continue
    return sig


def _read_file_stable(path: Path, retries: int = 3) -> tuple[bytes, tuple[int, int]]:
    """Stat before and after reading bytes to detect concurrent mid-write mutations."""
    for _ in range(retries):
        st1 = path.stat()
        sig1 = (int(st1.st_mtime_ns), int(st1.st_size))
        raw = path.read_bytes()
        st2 = path.stat()
        sig2 = (int(st2.st_mtime_ns), int(st2.st_size))
        if sig1 == sig2 and len(raw) == sig2[1]:
            return raw, sig2
        time.sleep(0.01)
    raise OSError(f"Concurrent modification detected while reading {path.name}")


def snapshot_workspace(repo_root: Path) -> WorkspaceSnapshot:
    """Read each consumed workspace file once as stable bytes and hash those bytes."""
    root = repo_root.resolve()
    files: dict[str, bytes] = {}
    input_hashes: dict[str, str] = {}
    stat_sig: dict[str, tuple[int, int]] = {}

    for rel, path in _discover_workspace_paths(root):
        raw, sig = _read_file_stable(path)
        files[rel] = raw
        input_hashes[rel] = hashlib.sha256(raw).hexdigest()
        stat_sig[rel] = sig

    workspace_hash = hashlib.sha256(canonical_json(input_hashes).encode("utf-8")).hexdigest()
    return WorkspaceSnapshot(
        repo_root=root,
        files=files,
        input_hashes=input_hashes,
        workspace_hash=workspace_hash,
        stat_sig=stat_sig,
    )


def _safe_http_url(raw: str | None) -> str | None:
    if not isinstance(raw, str):
        return None
    s = raw.strip()
    parsed = urllib.parse.urlsplit(s)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return None
    return s


def _shorten(text: str, limit: int = 34) -> str:
    clean = " ".join(text.split())
    if len(clean) <= limit:
        return clean
    return clean[: max(4, limit - 1)].rstrip() + "…"


def _parse_markdown_tables(
    lines: list[str],
    fenced_lines: set[int] | None = None,
) -> list[tuple[str, list[str], list[list[str]]]]:
    """Extract heading-scoped GFM pipe tables from Markdown lines outside code fences."""
    skip = fenced_lines or set()
    tables: list[tuple[str, list[str], list[list[str]]]] = []
    heading = "Document"
    i = 0
    n = len(lines)
    while i < n:
        if (i + 1) in skip:
            i += 1
            continue
        stripped = lines[i].strip()
        if stripped.startswith("#"):
            heading = stripped.lstrip("#").strip()
            i += 1
            continue
        if (
            "|" in stripped
            and i + 1 < n
            and (i + 2) not in skip
            and "|" in lines[i + 1]
            and re.match(r"^\|?[\s:-]+(?:\|[\s:-]+)+\|?$", lines[i + 1].strip())
        ):
            cols = [c.strip() for c in stripped.strip("|").split("|")]
            i += 2
            rows: list[list[str]] = []
            while i < n and (i + 1) not in skip and "|" in lines[i] and lines[i].strip():
                row_cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if len(row_cells) < len(cols):
                    row_cells.extend([""] * (len(cols) - len(row_cells)))
                rows.append(row_cells[: len(cols)])
                i += 1
            if cols and rows:
                tables.append((heading, cols, rows))
            continue
        i += 1
    return tables


def _make_node(
    *,
    node_id: str,
    kind: str,
    lane: str,
    community: str,
    epistemic: str,
    citation_eligible: bool,
    label: str,
    subtitle: str = "",
    shape: str = "circle",
    status: str = "recorded",
    retracted: bool = False,
    featured: bool = False,
    meta_badges: list[dict[str, str]] | None = None,
    sections: list[dict[str, Any]] | None = None,
    search_tokens: list[str] | None = None,
) -> dict[str, Any]:
    badges = list(meta_badges or [])
    search_parts = [node_id, kind, lane, community, epistemic, label, subtitle]
    if search_tokens:
        search_parts.extend(search_tokens)
    return {
        "id": node_id,
        "kind": kind,
        "lane": lane,
        "community": community,
        "epistemic": epistemic,
        "citation_eligible": bool(citation_eligible),
        "retracted": bool(retracted),
        "status": status,
        "label": label,
        "subtitle": subtitle,
        "shape": shape,
        "featured": bool(featured),
        "x": 0.0,
        "y": 0.0,
        "search_text": " ".join(p for p in search_parts if p),
        "inspector": {
            "required": {
                "lane": lane,
                "epistemic": epistemic,
                "citation_eligible": bool(citation_eligible),
                "status": status,
                "retracted": bool(retracted),
            },
            "meta_badges": badges,
            "sections": list(sections or []),
        },
    }


def _assign_three_lane_layout(nodes: list[dict[str, Any]]) -> None:
    """Assign deterministic, non-overlapping coordinates strictly inside three lanes."""
    sandbox_left: list[dict[str, Any]] = []
    sandbox_right: list[dict[str, Any]] = []
    fw_citations: list[dict[str, Any]] = []
    fw_gates: list[dict[str, Any]] = []
    gov_support: list[dict[str, Any]] = []
    gov_docs: list[dict[str, Any]] = []

    for n in nodes:
        lane = n["lane"]
        kind = n["kind"]
        if lane == "sandbox":
            if n["epistemic"] == "EXTRACTED" and kind == "evidence":
                sandbox_left.append(n)
            else:
                sandbox_right.append(n)
        elif lane == "firewall":
            if kind == "citation":
                fw_citations.append(n)
            else:
                fw_gates.append(n)
        else:
            if kind in ("core_equation", "spec_binding"):
                gov_support.append(n)
            else:
                gov_docs.append(n)

    def _place_column(items: list[dict[str, Any]], x: float, y_start: float, y_step: float) -> None:
        for idx, item in enumerate(items):
            item["x"] = round(x, 1)
            item["y"] = round(y_start + idx * y_step, 1)

    _place_column(sandbox_left, 148.0, 108.0, 78.0)
    _place_column(sandbox_right, 376.0, 118.0, 82.0)

    # Center firewall: citations stacked on inner-left sub-column, gate hubs on inner-right
    cit_step = 62.0 if len(fw_citations) <= 10 else max(46.0, 620.0 / max(1, len(fw_citations)))
    _place_column(fw_citations, 608.0, 102.0, cit_step)

    gate_span = max(145.0, (len(fw_citations) * cit_step) / max(1, len(fw_gates) + 1)) if fw_citations else 145.0
    _place_column(fw_gates, 774.0, 140.0, min(180.0, gate_span))

    _place_column(gov_support, 968.0, 165.0, 148.0)
    _place_column(gov_docs, 1146.0, 142.0, 152.0)


def build_graph_ir(
    repo_root: str | Path,
    *,
    title: str | None = None,
    snapshot: WorkspaceSnapshot | None = None,
) -> dict[str, Any]:
    """Build a deterministic `polaris.graph/v1` IR from a POLARIS workspace."""
    snap = snapshot if snapshot is not None else snapshot_workspace(Path(repo_root))
    root = snap.repo_root

    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    edge_seen: set[tuple[str, str, str, str]] = set()
    warnings: list[str] = []
    violations: list[str] = []

    def add_edge(
        src: str,
        dst: str,
        kind: str,
        *,
        status: str = "active",
        crosses_firewall: bool = False,
        label: str = "",
        blocked_reason: str | None = None,
    ) -> None:
        key = (src, dst, kind, status)
        if key in edge_seen or src == dst:
            return
        edge_seen.add(key)
        edges.append(
            {
                "id": f"edge:{len(edges) + 1}:{src}->{dst}:{kind}",
                "src": src,
                "dst": dst,
                "kind": kind,
                "status": status,
                "crosses_firewall": bool(crosses_firewall),
                "label": label,
                "blocked_reason": blocked_reason,
            }
        )

    def _load_json(rel: str) -> dict[str, Any] | None:
        raw = snap.files.get(rel)
        if raw is None:
            return None
        try:
            obj = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            violations.append(f"MALFORMED_JSON:{rel}:{exc}")
            return None
        if not isinstance(obj, dict):
            violations.append(f"INVALID_JSON_OBJECT:{rel}")
            return None
        return obj

    # 1. Load verified citations ledger (.amc/citations.json)
    citations_obj = _load_json(".amc/citations.json")
    citation_by_doi: dict[str, dict[str, Any]] = {}
    citation_by_arxiv: dict[str, dict[str, Any]] = {}
    citation_by_url: dict[str, dict[str, Any]] = {}
    citation_nodes: list[dict[str, Any]] = []

    if citations_obj is not None:
        records = citations_obj.get("records")
        if not isinstance(records, list):
            violations.append("INVALID_CITATIONS_RECORDS:.amc/citations.json")
            records = []
        retracted_count = 0
        summary_links: list[dict[str, str]] = []
        for idx, rec in enumerate(records):
            if not isinstance(rec, dict):
                continue
            rec_id = str(rec.get("id") or f"rec-{idx + 1}")
            cid = f"cit:{rec_id}"
            doi_raw = rec.get("doi")
            doi_norm = normalize_doi(str(doi_raw)) if doi_raw else ""
            arxiv_raw = rec.get("arxiv")
            arxiv_norm = normalize_arxiv_id(str(arxiv_raw)) if arxiv_raw else ""
            url_raw = str(rec.get("url") or "")
            url_norm = normalize_url(url_raw) if url_raw else ""
            safe_url = _safe_http_url(url_raw)
            retracted = bool(rec.get("retracted", False))
            if retracted:
                retracted_count += 1

            first_author = str(rec.get("first_author") or "Unknown")
            year = str(rec.get("year") or "n.d.")
            venue = str(rec.get("venue") or "")
            title_txt = str(rec.get("title") or rec_id)
            authors = rec.get("authors") if isinstance(rec.get("authors"), list) else []
            verified_at = str(rec.get("verified_at") or "unrecorded")
            source_api = str(rec.get("source") or "ledger")

            kv_items = [
                {"k": "Title", "v": title_txt},
                {"k": "Authors", "v": ", ".join(str(a) for a in authors) or first_author},
                {"k": "Venue / Year", "v": f"{venue} ({year})".strip()},
                {"k": "DOI / arXiv", "v": doi_norm or arxiv_norm or "none"},
                {"k": "Source", "v": source_api},
                {"k": "Verified At", "v": verified_at},
                {"k": "Retracted", "v": str(retracted)},
            ]
            if url_raw and not safe_url:
                kv_items.append({"k": "Blocked URL", "v": f"Unsafe scheme rejected ({url_raw})"})

            sections: list[dict[str, Any]] = [{"type": "kv", "title": "Verified Metadata", "items": kv_items}]
            if safe_url:
                sections.append(
                    {
                        "type": "links",
                        "title": "Primary Identifier",
                        "items": [{"label": doi_norm or arxiv_norm or safe_url, "url": safe_url}],
                    }
                )
                summary_links.append({"label": f"{first_author} ({year}) — {doi_norm or arxiv_norm or rec_id}", "url": safe_url})

            node = _make_node(
                node_id=cid,
                kind="citation",
                lane="firewall",
                community="CITATION",
                epistemic="RETRACTED_CITATION" if retracted else "VERIFIED_CITATION",
                citation_eligible=not retracted,
                retracted=retracted,
                status="retracted" if retracted else "verified",
                label=f"{first_author} ({year})",
                subtitle=doi_norm[:22] if doi_norm else (arxiv_norm[:22] if arxiv_norm else venue[:18]),
                shape="circle",
                meta_badges=[
                    {"label": "RETRACTED" if retracted else "VERIFIED DOI", "tone": "danger" if retracted else "pass"},
                    {"label": source_api, "tone": "governed"},
                ],
                sections=sections,
                search_tokens=[title_txt, first_author, year, venue, doi_norm, arxiv_norm, " ".join(str(a) for a in authors)],
            )
            nodes.append(node)
            citation_nodes.append(node)
            if doi_norm and (doi_norm not in citation_by_doi or retracted):
                citation_by_doi[doi_norm] = node
            if arxiv_norm and (arxiv_norm not in citation_by_arxiv or retracted):
                citation_by_arxiv[arxiv_norm] = node
            if url_norm and (url_norm not in citation_by_url or retracted):
                citation_by_url[url_norm] = node

        healthy = len(citation_nodes) - retracted_count
        gate_cit = _make_node(
            node_id="gate:citations",
            kind="gate",
            lane="firewall",
            community="OTDV",
            epistemic="FIREWALL_GATE",
            citation_eligible=True,
            status="pass" if retracted_count == 0 else "warn",
            label=f"citations.json ({healthy}/{len(citation_nodes)})",
            subtitle="Citation Gate",
            shape="hex",
            meta_badges=[
                {"label": "FIREWALL CHECKPOINT", "tone": "pass" if retracted_count == 0 else "warn"},
                {"label": f"{healthy} verified", "tone": "extracted"},
            ],
            sections=[
                {
                    "type": "kv",
                    "title": "Ledger Summary",
                    "items": [
                        {"k": "Ledger Path", "v": ".amc/citations.json"},
                        {"k": "Total Records", "v": str(len(citation_nodes))},
                        {"k": "Healthy Verified", "v": str(healthy)},
                        {"k": "Retracted", "v": str(retracted_count)},
                    ],
                },
                *([{"type": "links", "title": "Verified References", "items": summary_links}] if summary_links else []),
            ],
            search_tokens=["citations.json", "doi", "ledger", "firewall"],
        )
        nodes.append(gate_cit)
        for cn in citation_nodes:
            add_edge(
                cn["id"],
                "gate:citations",
                "verifies",
                status="retracted" if cn["retracted"] else "active",
                label="retracted" if cn["retracted"] else "verified",
            )

    # 2. Load derivations ledger (.amc/derivations.json)
    derivations_obj = _load_json(".amc/derivations.json")
    derivation_by_file: dict[str, dict[str, Any]] = {}
    if derivations_obj is not None:
        d_recs = derivations_obj.get("records")
        if not isinstance(d_recs, list):
            violations.append("INVALID_DERIVATION_RECORDS:.amc/derivations.json")
            d_recs = []
        all_pass = bool(d_recs) and all(str(r.get("status")) == "falsify-pass" for r in d_recs if isinstance(r, dict))
        check_items: list[dict[str, str]] = []
        kv_deriv: list[dict[str, str]] = []
        for r in d_recs:
            if not isinstance(r, dict):
                continue
            rel_f = str(r.get("file") or "")
            if rel_f:
                derivation_by_file[rel_f] = r
            kv_deriv.extend(
                [
                    {"k": "Target File", "v": rel_f or "unknown"},
                    {"k": "Status", "v": str(r.get("status") or "unknown")},
                    {"k": "Sidecar", "v": str(r.get("sidecar_path") or "none")},
                    {"k": "Verified At", "v": str(r.get("verified_at") or "unrecorded")},
                    {"k": "File SHA-256", "v": str(r.get("file_sha256") or "")[:16]},
                ]
            )
            checks = r.get("checks") if isinstance(r.get("checks"), list) else []
            for chk in checks:
                if not isinstance(chk, dict):
                    continue
                lbl = str(chk.get("obligation") or f"{chk.get('step_id', 'step')} ({chk.get('backend', 'check')})")
                st = str(chk.get("status") or "unknown")
                detail = str(chk.get("detail") or (f"max_residual={chk['max_residual']}" if "max_residual" in chk else ""))
                check_items.append(
                    {
                        "label": lbl,
                        "status": "pass" if st == "falsify-pass" else ("fail" if "fail" in st else "warn"),
                        "detail": detail,
                    }
                )
        gate_otdv = _make_node(
            node_id="gate:otdv",
            kind="gate",
            lane="firewall",
            community="OTDV",
            epistemic="DERIVATION_PASS" if all_pass else "DERIVATION_FAIL",
            citation_eligible=True,
            status="falsify-pass" if all_pass else "open",
            label=f"OTDV L0–L2 ({len(check_items)} checks)",
            subtitle="falsify-pass" if all_pass else "review required",
            shape="hex",
            meta_badges=[
                {"label": "OTDV FALSIFY-PASS" if all_pass else "OTDV NOT PASS", "tone": "pass" if all_pass else "danger"},
                {"label": f"{len(check_items)} checks", "tone": "governed"},
            ],
            sections=[
                {"type": "kv", "title": "Derivation Ledger", "items": kv_deriv or [{"k": "Records", "v": "0"}]},
                *([{"type": "status_list", "title": "Falsification & Negative-Control Checks", "items": check_items}] if check_items else []),
            ],
            search_tokens=["otdv", "derivation", "falsify-pass", "negative_control", *[c["label"] for c in check_items]],
        )
        nodes.append(gate_otdv)

    # 3. Parse governed docs/**/*.md (amc-spec, references, equations, claim audit)
    doc_nodes_by_rel: dict[str, dict[str, Any]] = {}
    claim_tables_all: list[tuple[str, str, list[str], list[list[str]]]] = []
    cross_doc_links: list[tuple[str, str]] = []
    first_manuscript_id: str | None = None

    for rel, raw_bytes in snap.files.items():
        if not rel.startswith("docs/") or not rel.endswith(".md"):
            continue
        try:
            text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            violations.append(f"NON_UTF8_DOC:{rel}:{exc}")
            continue

        lexed = lex_markdown(text)
        heading_title = rel
        for pl in lexed.prose_lines:
            if pl.is_heading and pl.heading_level == 1:
                heading_title = pl.heading_text.strip()
                break

        spec_obj: dict[str, Any] | None = None
        for fence in lexed.fences:
            if fence.lang.strip().lower() == "amc-spec":
                try:
                    parsed_spec = json.loads(fence.content)
                    if isinstance(parsed_spec, dict):
                        spec_obj = parsed_spec
                    else:
                        violations.append(f"INVALID_SPEC_FENCE:{rel}")
                except json.JSONDecodeError as exc:
                    violations.append(f"MALFORMED_SPEC_FENCE:{rel}:{exc}")
                break

        tier = str(spec_obj.get("tier") or "doc") if spec_obj else "doc"
        authority = str(spec_obj.get("authority") or tier) if spec_obj else "doc"
        doc_id = f"doc:{rel}"
        if tier == "manuscript" and first_manuscript_id is None:
            first_manuscript_id = doc_id

        doc_sections: list[dict[str, Any]] = [
            {
                "type": "kv",
                "title": "Governed Document",
                "items": [
                    {"k": "Path", "v": rel},
                    {"k": "Heading", "v": heading_title},
                    {"k": "Tier", "v": tier},
                    {"k": "Authority", "v": authority},
                ],
            }
        ]

        # Equations preview + featured red-bordered core equation node
        tagged_eqs = extract_tagged_display_blocks(lexed)
        if tagged_eqs:
            eq_preview = "\n\n".join(f"Eq. ({t}):\n{expr.strip()}" for t, expr in tagged_eqs.items())
            doc_sections.append({"type": "code", "title": "Tagged Equations", "value": eq_preview})

        # Spec symbols / acceptance criteria
        bound_modules: list[dict[str, Any]] = []
        if spec_obj:
            symbols = spec_obj.get("symbols") if isinstance(spec_obj.get("symbols"), list) else []
            if symbols:
                sym_rows = [
                    [
                        str(s.get("name", "")),
                        str(s.get("value", "")),
                        str(s.get("unit", "")),
                        str(s.get("code", "")),
                    ]
                    for s in symbols
                    if isinstance(s, dict)
                ]
                if sym_rows:
                    doc_sections.append(
                        {
                            "type": "table",
                            "title": "Bound Symbols & Constants",
                            "columns": ["Symbol", "Value", "Unit", "Code Identifier"],
                            "rows": sym_rows,
                        }
                    )
            modules = spec_obj.get("modules") if isinstance(spec_obj.get("modules"), list) else []
            for mod in modules:
                if isinstance(mod, dict) and mod.get("path"):
                    bound_modules.append(mod)

        # Tables: extract Claim Audit / Calibration tables outside fenced blocks
        fenced_lines: set[int] = set()
        for fence in lexed.fences:
            fenced_lines.update(range(fence.start_line, fence.end_line + 1))
        for tbl_heading, cols, rows in _parse_markdown_tables(lexed.lines, fenced_lines):
            hl = tbl_heading.lower()
            if "claim" in hl or "audit" in hl or "calibration" in hl:
                claim_tables_all.append((rel, tbl_heading, cols, rows))

        deriv_rec = derivation_by_file.get(rel)
        deriv_status = str(deriv_rec.get("status")) if deriv_rec else "n/a"

        doc_node = _make_node(
            node_id=doc_id,
            kind="doc",
            lane="governed",
            community="SPEC" if tier == "spec" else "GOVERNED",
            epistemic=tier.upper(),
            citation_eligible=True,
            status=deriv_status if deriv_rec else "governed",
            label=rel,
            subtitle=f"tier: {tier}",
            shape="rounded",
            featured=(tier == "manuscript" and not tagged_eqs),
            meta_badges=[
                {"label": f"TIER: {tier.upper()}", "tone": "governed"},
                *([{"label": f"OTDV: {deriv_status}", "tone": "pass" if deriv_status == "falsify-pass" else "warn"}] if deriv_rec else []),
            ],
            sections=doc_sections,
            search_tokens=[rel, heading_title, tier, authority],
        )
        nodes.append(doc_node)
        doc_nodes_by_rel[rel] = doc_node

        # Featured Core Equation node for red-bordered \boxed governing equation
        for tag, expr in tagged_eqs.items():
            if _RED_BOX_RE.search(expr):
                eq_id = f"eq:{rel}:{tag}"
                eq_checks = []
                if deriv_rec and isinstance(deriv_rec.get("checks"), list):
                    for chk in deriv_rec["checks"]:
                        if isinstance(chk, dict):
                            eq_checks.append(
                                {
                                    "label": str(chk.get("obligation") or chk.get("step_id") or "check"),
                                    "status": "pass" if chk.get("status") == "falsify-pass" else "warn",
                                    "detail": str(chk.get("detail") or f"max_residual={chk.get('max_residual', '')}"),
                                }
                            )
                eq_node = _make_node(
                    node_id=eq_id,
                    kind="core_equation",
                    lane="governed",
                    community="GOVERNED",
                    epistemic="DERIVATION_PASS" if deriv_status == "falsify-pass" else "CORE_EQUATION",
                    citation_eligible=True,
                    status=deriv_status,
                    label=f"Core Eq. ({tag})",
                    subtitle=rel,
                    shape="rounded",
                    featured=True,
                    meta_badges=[
                        {"label": "CORE EQUATION", "tone": "danger"},
                        {"label": f"OTDV: {deriv_status}", "tone": "pass" if deriv_status == "falsify-pass" else "warn"},
                    ],
                    sections=[
                        {"type": "code", "title": f"Governing Equation ({tag})", "value": expr.strip()},
                        *([{"type": "status_list", "title": "OTDV Verification Trace", "items": eq_checks}] if eq_checks else []),
                    ],
                    search_tokens=[f"eq ({tag})", f"equation {tag}", rel, expr],
                )
                nodes.append(eq_node)
                add_edge(eq_id, doc_id, "supports", label=f"Eq. ({tag})")
                if deriv_rec:
                    add_edge("gate:otdv", eq_id, "verifies", label=deriv_status)

        if deriv_rec:
            add_edge("gate:otdv", doc_id, "verifies", label=deriv_status)

        # Bound code module nodes (read-only metadata from amc-spec; never executed)
        for mod in bound_modules:
            mod_path = str(mod["path"])
            callables = [str(c) for c in mod.get("callables", [])] if isinstance(mod.get("callables"), list) else []
            code_id = f"code:{mod_path}"
            try:
                resolved_mod = (root / mod_path).resolve()
                within_root = resolved_mod.is_relative_to(root.resolve())
            except (OSError, ValueError):
                within_root = False
                resolved_mod = root
            exists_on_disk = within_root and resolved_mod.is_file()
            code_node = _make_node(
                node_id=code_id,
                kind="spec_binding",
                lane="governed",
                community="SPEC",
                epistemic="SPEC_BINDING",
                citation_eligible=False,
                status="bound" if exists_on_disk else "missing",
                label=Path(mod_path).name,
                subtitle=mod_path,
                shape="rounded",
                meta_badges=[
                    {"label": "AMCSPEC BOUND" if exists_on_disk else "MODULE MISSING", "tone": "pass" if exists_on_disk else "danger"},
                    {"label": f"{len(callables)} callables", "tone": "governed"},
                ],
                sections=[
                    {
                        "type": "kv",
                        "title": "Code Contract Binding",
                        "items": [
                            {"k": "Module Path", "v": mod_path},
                            {"k": "Bound Spec", "v": rel},
                            {"k": "File Present", "v": str(exists_on_disk)},
                        ],
                    },
                    {
                        "type": "code",
                        "title": "Bound Callables (Static Declaration)",
                        "value": "\n".join(callables) if callables else "(none listed)",
                    },
                ],
                search_tokens=[mod_path, Path(mod_path).name, *callables],
            )
            nodes.append(code_node)
            add_edge(doc_id, code_id, "binds", label="amc-spec")

        # Match ## References entries to verified citation nodes
        for match in _REF_ANCHOR_RE.finditer(text):
            ref_label = match.group(3)
            ref_url = match.group(4)
            doi = extract_doi_from_ref(ref_label, ref_url)
            arxiv = extract_arxiv_from_ref(ref_label, ref_url)
            matched_cit = None
            if doi and doi in citation_by_doi:
                matched_cit = citation_by_doi[doi]
            elif arxiv and arxiv in citation_by_arxiv:
                matched_cit = citation_by_arxiv[arxiv]
            elif normalize_url(ref_url) in citation_by_url:
                matched_cit = citation_by_url[normalize_url(ref_url)]
            if matched_cit is not None:
                add_edge(
                    matched_cit["id"],
                    doc_id,
                    "cites",
                    status="retracted" if matched_cit["retracted"] else "active",
                    label=f"[{match.group(2)}]",
                )

        # Cross-links between governed docs
        doc_dir = Path(rel).parent
        for pl in lexed.prose_lines:
            for link in pl.links:
                tgt = link.target.split("#", 1)[0]
                if not tgt or tgt.startswith(("http://", "https://", "mailto:")):
                    continue
                resolved = (doc_dir / tgt).as_posix()
                # Normalize simple ./ segments
                norm_parts: list[str] = []
                for part in resolved.split("/"):
                    if part in ("", "."):
                        continue
                    if part == ".." and norm_parts:
                        norm_parts.pop()
                    else:
                        norm_parts.append(part)
                norm_rel = "/".join(norm_parts)
                if norm_rel != rel and norm_rel.startswith("docs/") and norm_rel.endswith(".md"):
                    cross_doc_links.append((norm_rel, rel))

    for src_rel, dst_rel in cross_doc_links:
        if src_rel in doc_nodes_by_rel and dst_rel in doc_nodes_by_rel:
            add_edge(doc_nodes_by_rel[src_rel]["id"], doc_nodes_by_rel[dst_rel]["id"], "supports", label="cross-doc")

    # Claim Audit / Calibration firewall gate
    if claim_tables_all:
        claim_sections: list[dict[str, Any]] = []
        audited_docs: set[str] = set()
        for rel_doc, tbl_heading, cols, rows in claim_tables_all:
            audited_docs.add(rel_doc)
            claim_sections.append(
                {
                    "type": "table",
                    "title": f"{tbl_heading} ({rel_doc})",
                    "columns": cols,
                    "rows": rows,
                }
            )
        gate_claims = _make_node(
            node_id="gate:claims",
            kind="gate",
            lane="firewall",
            community="OTDV",
            epistemic="FIREWALL_GATE",
            citation_eligible=True,
            status="audited",
            label="5×3 Claim Audit",
            subtitle=f"{len(claim_tables_all)} table(s)",
            shape="hex",
            meta_badges=[{"label": "CLAIM CALIBRATION", "tone": "pass"}],
            sections=claim_sections,
            search_tokens=["claim", "audit", "5x3", "calibration", "mechanism", "generality", "application"],
        )
        nodes.append(gate_claims)
        for rel_doc in sorted(audited_docs):
            add_edge("gate:claims", f"doc:{rel_doc}", "audits", label="5×3 audit")

    # 4. Load Divergent Sandbox (.amc/research/evidence.json & questions.json)
    evidence_obj = _load_json(".amc/research/evidence.json")
    evidence_ids: set[str] = set()
    evidence_entries: list[dict[str, Any]] = []
    if evidence_obj is not None:
        raw_entries = evidence_obj.get("entries")
        if not isinstance(raw_entries, list):
            violations.append("INVALID_EVIDENCE_ENTRIES:.amc/research/evidence.json")
            raw_entries = []
        for idx, entry in enumerate(raw_entries):
            if not isinstance(entry, dict):
                continue
            eid = str(entry.get("id") or f"ev-{idx + 1}")
            evidence_ids.add(eid)
            evidence_entries.append(entry)

    firewall_target_for_blocked = (
        "gate:citations"
        if any(n["id"] == "gate:citations" for n in nodes)
        else (first_manuscript_id or (next(iter(doc_nodes_by_rel.values()))["id"] if doc_nodes_by_rel else None))
    )

    for idx, entry in enumerate(evidence_entries):
        eid = str(entry.get("id") or f"ev-{idx + 1}")
        nid = f"ev:{eid}"
        prov = str(entry.get("provenance") or "UNKNOWN").upper()
        if prov not in VALID_PROVENANCE:
            warnings.append(f"UNKNOWN_PROVENANCE:{eid}:{prov}")
            prov = "UNKNOWN"

        cit_elig = bool(entry.get("citation_eligible", False))
        if cit_elig:
            violations.append(f"SANDBOX_CITATION_ELIGIBLE:{nid}:.amc/research/evidence.json entry must have citation_eligible=false")

        claim = str(entry.get("claim") or "")
        locator = str(entry.get("locator") or "")
        source = str(entry.get("source") or "")
        support = str(entry.get("support") or "advisory")

        shape = "circle"
        tone = "extracted"
        if prov == "INFERRED":
            tone = "inferred"
        elif prov == "AMBIGUOUS":
            shape = "diamond"
            tone = "ambiguous"
        elif prov == "UNKNOWN":
            shape = "dashed_circle"
            tone = "unknown"

        node_label = _shorten(source or claim or eid, 22)
        ev_node = _make_node(
            node_id=nid,
            kind="evidence",
            lane="sandbox",
            community=prov,
            epistemic=prov,
            citation_eligible=cit_elig,
            status=support,
            label=node_label,
            subtitle=f"{eid} · {prov}",
            shape=shape,
            meta_badges=[
                {"label": prov, "tone": tone},
                {"label": f"citation_eligible: {str(cit_elig).lower()}", "tone": "danger" if cit_elig else "warn"},
            ],
            sections=[
                {"type": "text", "title": "Advisory Claim", "value": claim or "(empty claim)"},
                {
                    "type": "kv",
                    "title": "Provenance Record",
                    "items": [
                        {"k": "Entry ID", "v": eid},
                        {"k": "Source", "v": source or "none"},
                        {"k": "Locator", "v": locator or "(none)"},
                        {"k": "Support", "v": support},
                    ],
                },
            ],
            search_tokens=[eid, prov, claim, source, locator, support],
        )
        nodes.append(ev_node)

        # Intra-sandbox synthesis parent links (e.g. locator: "synthesis:ev-2+ev-4+ev-5")
        for parent_eid in sorted(evidence_ids):
            if parent_eid != eid and re.search(rf"(?<![A-Za-z0-9_-]){re.escape(parent_eid)}(?![A-Za-z0-9_-])", locator):
                add_edge(f"ev:{parent_eid}", nid, "synthesizes", label="synthesis")

        # Match locator DOIs / arXiv IDs to verified citation checkpoints
        matched_cits: list[dict[str, Any]] = []
        for m in _DOI_IN_TEXT_RE.finditer(locator):
            d_norm = normalize_doi(m.group(0))
            if d_norm in citation_by_doi:
                matched_cits.append(citation_by_doi[d_norm])
        for m in _ARXIV_IN_TEXT_RE.finditer(locator):
            a_norm = normalize_arxiv_id(m.group(1))
            if a_norm in citation_by_arxiv:
                matched_cits.append(citation_by_arxiv[a_norm])

        if prov == "EXTRACTED" and matched_cits:
            for mc in matched_cits:
                add_edge(
                    nid,
                    mc["id"],
                    "corroborates",
                    status="retracted" if mc["retracted"] else "active",
                    label="DOI match",
                )
        elif firewall_target_for_blocked is not None:
            reason = (
                f"Blocked by Crimson Epistemic Firewall: {eid} has provenance={prov} and "
                f"citation_eligible=false; cannot promote directly into governed ## References."
            )
            add_edge(
                nid,
                firewall_target_for_blocked,
                "blocked_promotion",
                status="blocked",
                crosses_firewall=True,
                label="BLOCKED",
                blocked_reason=reason,
            )

    # Questions & killed candidates (.amc/research/questions.json)
    questions_obj = _load_json(".amc/research/questions.json")
    if questions_obj is not None:
        cards = questions_obj.get("cards") if isinstance(questions_obj.get("cards"), list) else []
        for idx, card in enumerate(cards):
            if not isinstance(card, dict):
                continue
            qid = str(card.get("id") or f"Q{idx + 1}")
            q_nid = f"q:{qid}"
            q_title = str(card.get("working_title") or qid)
            q_status = str(card.get("status") or "candidate")
            hyps = card.get("competing_hypotheses") if isinstance(card.get("competing_hypotheses"), list) else []
            sections = [
                {"type": "text", "title": "Research Question", "value": str(card.get("research_question") or "")},
                {
                    "type": "kv",
                    "title": "Good Question Card",
                    "items": [
                        {"k": "Working Title", "v": q_title},
                        {"k": "Status", "v": q_status},
                        {"k": "Assumption Challenged", "v": str(card.get("core_assumption_challenged") or "")},
                        {"k": "Discriminating Test", "v": str(card.get("discriminating_test") or "")},
                        {"k": "Falsifier", "v": str(card.get("falsifier") or "")},
                        {"k": "2-Week Pilot", "v": str(card.get("two_week_pilot") or "")},
                        {"k": "Strongest Rejection Risk", "v": str(card.get("strongest_rejection_risk") or "")},
                    ],
                },
            ]
            if hyps:
                sections.append(
                    {
                        "type": "status_list",
                        "title": "Competing Hypotheses",
                        "items": [{"label": f"Hypothesis {i + 1}", "status": "warn", "detail": str(h)} for i, h in enumerate(hyps)],
                    }
                )
            q_node = _make_node(
                node_id=q_nid,
                kind="question",
                lane="sandbox",
                community="INFERRED",
                epistemic="INFERRED",
                citation_eligible=False,
                status=q_status,
                label=f"{qid}: {_shorten(q_title, 22)}",
                subtitle=f"Good Question ({q_status})",
                shape="circle",
                meta_badges=[
                    {"label": f"QUESTION · {q_status.upper()}", "tone": "inferred"},
                    {"label": "citation_eligible: false", "tone": "warn"},
                ],
                sections=sections,
                search_tokens=[qid, q_title, str(card.get("research_question") or ""), " ".join(str(h) for h in hyps)],
            )
            nodes.append(q_node)
            seeds = card.get("provenance_seeds") if isinstance(card.get("provenance_seeds"), list) else []
            for seed in seeds:
                sid = str(seed)
                if sid in evidence_ids:
                    add_edge(f"ev:{sid}", q_nid, "seeds", label="seed")
            if any(n["id"] == "gate:otdv" for n in nodes):
                add_edge(q_nid, "gate:otdv", "tests", label="falsifier")

        killed = questions_obj.get("killed_candidates") if isinstance(questions_obj.get("killed_candidates"), list) else []
        for idx, kc in enumerate(killed):
            if not isinstance(kc, dict):
                continue
            kid = str(kc.get("id") or f"Q-killed-{idx + 1}")
            reason = str(kc.get("reason") or "Killed by falsifiability gate")
            k_node = _make_node(
                node_id=f"killed:{kid}",
                kind="killed_candidate",
                lane="sandbox",
                community="KILLED",
                epistemic="UNKNOWN",
                citation_eligible=False,
                status="killed",
                label=f"{kid} [KILLED]",
                subtitle="Kill-rule rejected",
                shape="dashed_circle",
                meta_badges=[
                    {"label": "KILLED CANDIDATE", "tone": "unknown"},
                    {"label": "citation_eligible: false", "tone": "warn"},
                ],
                sections=[{"type": "text", "title": "Kill Reason", "value": reason}],
                search_tokens=[kid, "killed", reason],
            )
            nodes.append(k_node)

    # Graceful fallback for sandbox-only brief/story workspaces
    if not evidence_entries and not (questions_obj and questions_obj.get("cards")):
        for rel in (".amc/research/domain-brief.md", ".amc/research/story.md"):
            if rel in snap.files:
                nodes.append(
                    _make_node(
                        node_id=f"sandbox:{rel}",
                        kind="sandbox_note",
                        lane="sandbox",
                        community="INFERRED",
                        epistemic="INFERRED",
                        citation_eligible=False,
                        status="advisory",
                        label=Path(rel).name,
                        subtitle=rel,
                        shape="circle",
                        meta_badges=[{"label": "SANDBOX NOTE", "tone": "inferred"}],
                        sections=[{"type": "kv", "title": "Advisory Note", "items": [{"k": "Path", "v": rel}]}],
                        search_tokens=[rel],
                    )
                )

    _assign_three_lane_layout(nodes)

    comm_counts: dict[str, int] = {}
    for n in nodes:
        comm_counts[n["community"]] = comm_counts.get(n["community"], 0) + 1
    blocked_edges = [e for e in edges if e["status"] == "blocked"]

    topic = ""
    if evidence_obj and isinstance(evidence_obj.get("topic"), str):
        topic = evidence_obj["topic"].strip()
    elif questions_obj and isinstance(questions_obj.get("topic"), str):
        topic = questions_obj["topic"].strip()

    resolved_title = title or (f"POLARIS Constellation — {topic}" if topic else f"POLARIS Constellation — {root.name}")

    ir: dict[str, Any] = {
        "schema": GRAPH_SCHEMA,
        "meta": {
            "title": resolved_title,
            "workspace_name": root.name,
            "workspace_hash": snap.workspace_hash,
            "input_hashes": snap.input_hashes,
            "counts": {
                "nodes": len(nodes),
                "edges": len(edges),
                "blocked_edges": len(blocked_edges),
                "communities": comm_counts,
            },
            "warnings": warnings,
            "violations": violations,
        },
        "lanes": [
            {
                "id": "sandbox",
                "label": "DIVERGENT SANDBOX",
                "sublabel": ".amc/research/ · citation_eligible: false",
                "x_min": 56,
                "x_max": 476,
            },
            {
                "id": "firewall",
                "label": "CRIMSON EPISTEMIC FIREWALL",
                "sublabel": "Verified Ledgers & Fail-Closed Gates",
                "x_min": 528,
                "x_max": 850,
            },
            {
                "id": "governed",
                "label": "GOVERNED DELIVERABLES",
                "sublabel": "docs/ + Bound Code Contracts",
                "x_min": 894,
                "x_max": 1244,
            },
        ],
        "nodes": nodes,
        "edges": edges,
        "firewall": {
            "x": 502,
            "checkpoints": [n["id"] for n in nodes if n["kind"] == "gate"],
            "blocked_edge_count": len(blocked_edges),
            "invariants_ok": len(violations) == 0,
            "violations": list(violations),
        },
    }

    ok, checked_violations = validate_graph_ir(ir)
    ir["firewall"]["invariants_ok"] = ok
    ir["firewall"]["violations"] = checked_violations
    ir["meta"]["violations"] = checked_violations
    return ir


def validate_graph_ir(ir: dict[str, Any]) -> tuple[bool, list[str]]:
    """Fail-closed validation of `polaris.graph/v1` schema and Epistemic Firewall invariants."""
    violations: list[str] = list((ir.get("meta") or {}).get("violations") or [])
    if ir.get("schema") != GRAPH_SCHEMA:
        violations.append(f"SCHEMA_MISMATCH:{ir.get('schema')}")

    nodes = ir.get("nodes")
    edges = ir.get("edges")
    if not isinstance(nodes, list) or not isinstance(edges, list):
        violations.append("MISSING_NODES_OR_EDGES")
        return False, sorted(set(violations))

    node_by_id: dict[str, dict[str, Any]] = {}
    for n in nodes:
        if not isinstance(n, dict):
            violations.append("INVALID_NODE_OBJECT")
            continue
        nid = str(n.get("id") or "")
        if not nid:
            violations.append("NODE_MISSING_ID")
            continue
        if nid in node_by_id:
            violations.append(f"DUPLICATE_NODE_ID:{nid}")
            continue
        node_by_id[nid] = n
        lane = n.get("lane")
        if lane not in VALID_LANES:
            violations.append(f"INVALID_LANE:{nid}:{lane}")
        if "citation_eligible" not in n or not isinstance(n["citation_eligible"], bool):
            violations.append(f"MISSING_CITATION_ELIGIBLE:{nid}")
        if not n.get("epistemic"):
            violations.append(f"MISSING_EPISTEMIC:{nid}")
        insp_req = ((n.get("inspector") or {}).get("required")) if isinstance(n.get("inspector"), dict) else None
        if not isinstance(insp_req, dict) or "citation_eligible" not in insp_req or "lane" not in insp_req:
            violations.append(f"MISSING_INSPECTOR_REQUIRED:{nid}")

        if lane == "sandbox" and n.get("citation_eligible") is True:
            violations.append(f"SANDBOX_CITATION_ELIGIBLE:{nid}")
        if n.get("retracted") is True and n.get("citation_eligible") is True:
            violations.append(f"RETRACTED_CITATION_ELIGIBLE:{nid}")

    for e in edges:
        if not isinstance(e, dict):
            violations.append("INVALID_EDGE_OBJECT")
            continue
        eid = str(e.get("id") or "unknown")
        src = node_by_id.get(str(e.get("src") or ""))
        dst = node_by_id.get(str(e.get("dst") or ""))
        if src is None or dst is None:
            violations.append(f"DANGLING_EDGE:{eid}")
            continue
        e_status = str(e.get("status") or "active")
        e_kind = str(e.get("kind") or "")

        if e_kind == "blocked_promotion":
            if e_status != "blocked" or not e.get("crosses_firewall") or not e.get("blocked_reason"):
                violations.append(f"INVALID_BLOCKED_EDGE:{eid}")

        if src["lane"] == "sandbox" and dst["lane"] == "governed" and e_status != "blocked":
            violations.append(f"UNBLOCKED_FIREWALL_BYPASS:{eid}")

        if src["lane"] == "sandbox" and dst["lane"] == "firewall" and e_status != "blocked":
            allowed_extracted_link = (
                src.get("kind") == "evidence"
                and src.get("epistemic") == "EXTRACTED"
                and dst.get("kind") == "citation"
                and e_kind == "corroborates"
            )
            allowed_question_falsifier = (
                src.get("kind") == "question"
                and dst.get("id") == "gate:otdv"
                and e_kind == "tests"
            )
            if not (allowed_extracted_link or allowed_question_falsifier):
                violations.append(f"UNBLOCKED_FIREWALL_BYPASS:{eid}")

        if src.get("retracted") is True and e_status == "active":
            violations.append(f"ACTIVE_RETRACTED_EDGE:{eid}")

    dedup = sorted(set(violations))
    return len(dedup) == 0, dedup


def _extract_parse_errors(ir: dict[str, Any]) -> list[str]:
    return [
        v
        for v in ((ir.get("meta") or {}).get("violations") or [])
        if v.startswith(("MALFORMED_JSON:", "NON_UTF8_DOC:", "INVALID_JSON_OBJECT:"))
    ]


class LiveGraphState:
    """Thread-safe workspace watcher keeping the last known-good IR on transient write errors."""

    def __init__(self, repo_root: Path, *, title: str | None = None, debounce_ms: int = 150) -> None:
        self.repo_root = repo_root.resolve()
        self.title = title
        self.debounce_ms = max(0, int(debounce_ms))
        self._lock = threading.Lock()
        initial_ir = build_graph_ir(self.repo_root, title=self.title)
        initial_errs = _extract_parse_errors(initial_ir)
        self._last_good_ir: dict[str, Any] = initial_ir
        self._last_hash: str = str(initial_ir["meta"]["workspace_hash"])
        self._last_sig: dict[str, tuple[int, int]] = _collect_stat_signature(self.repo_root)
        self._stale_error: str | None = "; ".join(initial_errs) if initial_errs else None

    def get_payload(self) -> tuple[dict[str, Any], str, bool]:
        """Return `(ir_payload, etag, is_stale)` using stable byte snapshots + last-good fallback."""
        # Sleep debounce outside the lock if file stats are actively moving
        with self._lock:
            prev_sig = self._last_sig
            debounce_ms = self.debounce_ms
        cur_sig = _collect_stat_signature(self.repo_root)
        if cur_sig != prev_sig and debounce_ms > 0:
            time.sleep(debounce_ms / 1000.0)
            settled_sig = _collect_stat_signature(self.repo_root)
            if settled_sig != cur_sig:
                with self._lock:
                    payload = dict(self._last_good_ir)
                    payload["live"] = {"stale": True, "error": "workspace write in progress"}
                    return payload, "", True

        try:
            snap = snapshot_workspace(self.repo_root)
            with self._lock:
                needs_rebuild = (snap.workspace_hash != self._last_hash) or (self._stale_error is not None)
            if needs_rebuild:
                candidate = build_graph_ir(self.repo_root, title=self.title, snapshot=snap)
                parse_errors = _extract_parse_errors(candidate)
                with self._lock:
                    if parse_errors:
                        self._stale_error = "; ".join(parse_errors)
                        payload = dict(self._last_good_ir)
                        payload["live"] = {"stale": True, "error": self._stale_error}
                        return payload, "", True
                    self._last_good_ir = candidate
                    self._last_hash = snap.workspace_hash
                    self._last_sig = snap.stat_sig
                    self._stale_error = None
        except (OSError, PermissionError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            with self._lock:
                self._stale_error = str(exc)
                payload = dict(self._last_good_ir)
                payload["live"] = {"stale": True, "error": self._stale_error}
                return payload, "", True

        with self._lock:
            if self._stale_error:
                payload = dict(self._last_good_ir)
                payload["live"] = {"stale": True, "error": self._stale_error}
                return payload, "", True
            payload = dict(self._last_good_ir)
            payload["live"] = {"stale": False, "error": None}
            return payload, self._last_hash, False


def _validate_loopback_host(host: str) -> str:
    h = host.strip().lower()
    if h not in LOOPBACK_HOSTS:
        raise ValueError(
            f"Refusing to bind non-loopback host {host!r}; `polaris graph --serve` "
            "is restricted strictly to 127.0.0.1 or localhost."
        )
    # Always bind IPv4 loopback 127.0.0.1 so `localhost` never yields unbracketed `::1` URLs
    return "127.0.0.1"


def create_live_server(
    repo_root: str | Path,
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
    title: str | None = None,
    poll_ms: int = 500,
    debounce_ms: int = 150,
) -> ThreadingHTTPServer:
    """Create a loopback-only, in-memory HTTP server serving `/` and `/api/graph.json`."""
    bind_host = _validate_loopback_host(host)
    live_state = LiveGraphState(Path(repo_root), title=title, debounce_ms=debounce_ms)

    class _GraphHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _host_allowed(self) -> bool:
            raw_host = (self.headers.get("Host") or "").strip().lower()
            actual_port = self.server.server_port
            allowed = {
                "127.0.0.1",
                "localhost",
                f"127.0.0.1:{actual_port}",
                f"localhost:{actual_port}",
            }
            return raw_host in allowed

        def _send_bytes(
            self,
            status: int,
            body: bytes,
            content_type: str,
            *,
            extra_headers: dict[str, str] | None = None,
        ) -> None:
            self.send_response(status)
            if status != HTTPStatus.NOT_MODIFIED:
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-cache")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            if body and status != HTTPStatus.NOT_MODIFIED:
                self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            if not self._host_allowed():
                self._send_bytes(HTTPStatus.FORBIDDEN, b"Forbidden Host header\n", "text/plain; charset=utf-8")
                return

            parsed = urllib.parse.urlsplit(self.path)
            route = parsed.path

            if route == "/":
                payload, _, _ = live_state.get_payload()
                html_doc = render_graph_html(payload, live_mode=True, poll_ms=poll_ms).encode("utf-8")
                self._send_bytes(
                    HTTPStatus.OK,
                    html_doc,
                    "text/html; charset=utf-8",
                    extra_headers={"Content-Security-Policy": LIVE_CSP},
                )
                return

            if route == "/api/graph.json":
                payload, etag, is_stale = live_state.get_payload()
                raw_inm = (self.headers.get("If-None-Match") or "").strip()
                inm = raw_inm[2:].strip() if raw_inm.startswith(("W/", "w/")) else raw_inm
                inm = inm.strip('"')
                if not is_stale and etag and inm == etag:
                    self._send_bytes(
                        HTTPStatus.NOT_MODIFIED,
                        b"",
                        "application/json; charset=utf-8",
                        extra_headers={"ETag": f'"{etag}"'},
                    )
                    return
                body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                extra = {"ETag": f'"{etag}"'} if etag and not is_stale else {}
                self._send_bytes(HTTPStatus.OK, body, "application/json; charset=utf-8", extra_headers=extra)
                return

            self._send_bytes(HTTPStatus.NOT_FOUND, b"Not Found\n", "text/plain; charset=utf-8")

    class _LoopbackServer(ThreadingHTTPServer):
        daemon_threads = True
        allow_reuse_address = True

    return _LoopbackServer((bind_host, int(port)), _GraphHandler)
