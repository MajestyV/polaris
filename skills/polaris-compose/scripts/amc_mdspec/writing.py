"""Optional advisory writing diagnostics for `amc_mdspec`."""

from __future__ import annotations

import re
from typing import Any

from . import Finding
from .lex import LexedDoc, ProseLine

_THROAT_CLEARING: tuple[str, ...] = (
    "it is important to note that",
    "it is worth mentioning that",
    "in the realm of",
    "in today's rapidly evolving",
    "it goes without saying",
    "at the end of the day",
    "serves as a testament to",
    "as a matter of fact",
)

_VAGUE_INTENSIFIERS: tuple[str, ...] = (
    "delve",
    "tapestry",
    "groundbreaking",
    "cutting-edge",
    "synergy",
)

_ACRONYM_ALLOWLIST: frozenset[str] = frozenset(
    {
        "CPU", "GPU", "TPU", "RAM", "VRAM", "API", "CLI", "JSON", "YAML", "UTF",
        "PDF", "URL", "DOI", "HTML", "CSS", "HTTP", "HTTPS", "SSH", "UTC", "ISO",
        "POSIX", "ASCII", "CJK", "WSL", "MIT", "AST", "SDE", "ODE", "PDE", "DFT",
        "MD", "MCMC", "HMC", "ELBO", "MLP", "CNN", "GNN", "RNN", "LSTM", "LLM",
        "VAE", "GAN", "PINN", "MLFF", "RMSD", "MAE", "RMSE", "MSE", "PSNR", "FID",
        "SOTA", "OOD", "IID", "CUDA", "JAX", "WKB", "KCL", "NVT", "NPT", "NVE",
        "PBC", "SCF", "BFGS", "SGD", "EMA", "CFG", "DDPM", "DDIM", "HPC", "FP16",
        "FP32", "FP64", "BF16", "INT8", "DNA", "RNA", "TODO", "NOTE", "WARN",
        "ERR", "EOF", "CRLF",
        "MOSFET", "CMOS", "FINFET", "GAAFET", "TCAD", "RTL", "STA", "DRC", "LVS",
        "PPA", "SPICE", "HDL", "FPGA", "ASIC", "SRAM", "DRAM", "RRAM", "MRAM",
        "NVM", "EDA", "PVT", "ESD", "SOC", "AGI", "RLHF", "VHDL", "IEEE", "IEDM",
        "ISSCC", "VLSI", "JSSC", "TED", "EDL", "APL", "JAP", "PRX", "PRL", "PRB",
        "PRA", "BJT", "IGBT", "HEMT", "LED", "OLED", "MEMS", "STEM", "NIST",
        "SIAM", "DLMF", "KVL", "FFT", "FEM", "FVM", "FDTD", "BEM", "SVD", "PCA",
        "SNN", "NPU", "DMA", "ECC", "PLL", "ADC", "DAC", "DSP", "ALU", "ISA",
        "RISC", "SIMD", "SIMT", "HBM", "DDR", "PDK", "GDS", "OPC", "EUV", "DUV",
        "ALD", "CVD", "PVD", "CMP", "FIB", "SEM", "TEM", "AFM", "STM", "XPS",
        "XRD", "EELS", "NMR", "ESR", "EPR", "SQUID", "BEC", "QED", "QCD", "QFT",
        "BSM", "CMB",
    }
)

_ACRONYM_RE = re.compile(r"\b([A-Z]{3,6})\b")
_INLINE_MATH_RE = re.compile(r"\$[^$\n]+\$")
_DISPLAY_INLINE_RE = re.compile(r"\$\$.*?\$\$")
_TABLE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_SEP_RE = re.compile(r"^\s*\|(?:\s*:?-{3,}:?\s*\|)+\s*$")
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_DOUBLE_QUOTE_RE = re.compile(r'"[^"\n]*"')
_CN_QUOTE_RE = re.compile(r"“[^”\n]*”")
_SINGLE_QUOTE_RE = re.compile(r"(?<![A-Za-z0-9])'[^'\n]*'(?![A-Za-z0-9])")
_MD_LINK_RE = re.compile(r"\[[^\]]*\]\([^)]+\)")
_MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]+\)")
_ABBREV_DOT_RE = re.compile(r"(?:\be\.g|\bi\.e|\bFig|\bFigs|\bEq|\bEqs|\bSec|\bTab|\bvs|\bcf|\bDr|\bProf)$", re.IGNORECASE)
_ET_AL_DOT_RE = re.compile(r"\bet\s+al$", re.IGNORECASE)
_ET_AL_CONT_RE = re.compile(r"^\s*(?:[,，(（]|(?:19|20)\d{2}\b)")
_CONSENSUS_EN_RE = re.compile(
    r"\b(?:it\s+is\s+widely\s+(?:believed|assumed|accepted)|"
    r"it\s+is\s+commonly\s+(?:believed|assumed)|"
    r"it\s+is\s+generally\s+(?:believed|assumed|accepted)|"
    r"it\s+is\s+well\s+known\s+that|"
    r"widely\s+believed\s+that|"
    r"commonly\s+assumed\s+that|"
    r"generally\s+assumed\s+that)\b",
    re.IGNORECASE,
)
_CONSENSUS_ZH_RE = re.compile(r"(?:普遍认为|众所周知|一般认为|学界公认)")
_CITE_CUE_RES: tuple[re.Pattern[str], ...] = (
    re.compile(r"#ref-\d+"),
    re.compile(r"\\cite[pt]?\{"),
    re.compile(r"\[\d+\]"),
    re.compile(r"\([^)]*(?:19|20)\d{2}[^)]*\)"),
    re.compile(r"（[^）]*(?:19|20)\d{2}[^）]*）"),
)
_ARTIFACT_FIG_ID_RE = re.compile(r"^(?:fig|figure)[-_ ]?([A-Za-z]?\d+)$", re.IGNORECASE)
_ALT_FIG_RE = re.compile(r"^(?:Figure|Fig\.?|图)\s*([A-Za-z]?\d+)\b", re.IGNORECASE)
_CAPTION_FIG_RE = re.compile(
    r"^\s*(?:\*\*|\*)?(?:Figure|Fig\.?|图)\s*([A-Za-z]?\d+)(?:\*\*|\*)?\s*(?:[:：.—–-]|\*\*|\*)",
    re.IGNORECASE,
)
_FIG_RANGE_EN_RE = re.compile(
    r"\b(?:Figures|Figs\.?)\s*(\d+)\s*(?:[-–—]|to)\s*(\d+)\b",
    re.IGNORECASE,
)
_FIG_RANGE_ZH_RE = re.compile(r"图\s*(\d+)\s*[-–—至到]\s*(\d+)")
_FIG_SINGLE_EN_RE = re.compile(r"\b(?:Figure|Fig\.?)\s*([A-Za-z]?\d+)(?:[A-Za-z])?\b", re.IGNORECASE)
_FIG_SINGLE_ZH_RE = re.compile(r"图\s*([A-Za-z]?\d+)(?:[A-Za-z])?")
_TODO_RE = re.compile(r"\b(TODO|FIXME)\b")
_DECIMAL_CELL_RE = re.compile(r"^[+-]?\d+\.(\d+)%?$")
_INTEGER_CELL_RE = re.compile(r"^[+-]?\d+%?$")
_SCI_NOTATION_RE = re.compile(r"[eE][+-]?\d+")
_RANGE_RATIO_RE = re.compile(r"\d\s*[-–/]\s*\d")
_APPENDIX_HEADING_RE = re.compile(r"(?:(?i:Appendix)|附录)\s*([A-Z]|\d+)\b")
_PLAIN_APPENDIX_HEADING_RE = re.compile(r"^(?:(?i:Appendix)|(?i:Appendices)|附录)\s*$")
_CHILD_APPENDIX_LABEL_RE = re.compile(r"^([A-Z]|\d+)(?:\.|:|\s+)")
_APPENDIX_REF_EN_RE = re.compile(r"\bAppendix\s+([A-Z]|\d+)\b")
_APPENDIX_REF_ZH_RE = re.compile(r"附录\s*([A-Z]|\d+)")
_PLACEHOLDER_CELLS = frozenset({"", "-", "--", "—", "N/A", "n/a"})
_REF_HEADINGS = frozenset({"References", "参考文献"})


def _strip_code_and_math(code_masked_space: str) -> str:
    text = _DISPLAY_INLINE_RE.sub(lambda m: " " * len(m.group(0)), code_masked_space)
    return _INLINE_MATH_RE.sub(lambda m: " " * len(m.group(0)), text)


def _mask_quoted_text(text: str) -> str:
    """Mask ASCII double-quoted and Chinese quoted spans with spaces."""
    masked = _DOUBLE_QUOTE_RE.sub(lambda m: " " * len(m.group(0)), text)
    return _CN_QUOTE_RE.sub(lambda m: " " * len(m.group(0)), masked)


def _mask_single_quoted_text(text: str) -> str:
    return _SINGLE_QUOTE_RE.sub(lambda m: " " * len(m.group(0)), text)


def _mask_html_comments_across_lines(prose_lines: list[ProseLine]) -> dict[int, str]:
    """Return per-line `math_scan_line` with single- and multi-line HTML comments masked."""
    masked_by_line: dict[int, str] = {}
    in_comment = False
    for pl in prose_lines:
        text = pl.math_scan_line
        out: list[str] = []
        i = 0
        n = len(text)
        while i < n:
            if in_comment:
                end = text.find("-->", i)
                if end == -1:
                    out.append(" " * (n - i))
                    break
                out.append(" " * (end + 3 - i))
                i = end + 3
                in_comment = False
            else:
                start = text.find("<!--", i)
                if start == -1:
                    out.append(text[i:])
                    break
                out.append(text[i:start])
                end = text.find("-->", start + 4)
                if end == -1:
                    out.append(" " * (n - start))
                    in_comment = True
                    break
                out.append(" " * (end + 3 - start))
                i = end + 3
        masked_by_line[pl.line_no] = "".join(out)
    return masked_by_line


def _mask_markdown_links(text: str) -> str:
    return _MD_LINK_RE.sub(lambda m: " " * len(m.group(0)), text)


def _mask_markdown_images(text: str) -> str:
    return _MD_IMAGE_RE.sub(lambda m: " " * len(m.group(0)), text)


def _sentence_spans(masked: str) -> list[tuple[int, int]]:
    """Split text into sentence `(start, end)` spans without breaking on parens or `et al.`."""
    spans: list[tuple[int, int]] = []
    n = len(masked)
    start = 0
    paren_depth = 0
    i = 0
    while i < n:
        ch = masked[i]
        if ch in "（(":
            paren_depth += 1
        elif ch in "）)":
            if paren_depth > 0:
                paren_depth -= 1
        elif paren_depth == 0 and ch in ".!?。！？":
            is_end = (i + 1 == n) or (ch in "。！？") or masked[i + 1].isspace()
            if ch == ".":
                prefix = masked[start:i]
                if _ABBREV_DOT_RE.search(prefix):
                    is_end = False
                elif _ET_AL_DOT_RE.search(prefix) and _ET_AL_CONT_RE.match(masked[i + 1 :]):
                    is_end = False
            if is_end:
                j = i + 1
                while j < n and masked[j] in ".!?。！？":
                    j += 1
                spans.append((start, j))
                while j < n and masked[j].isspace():
                    j += 1
                start = j
                i = j
                continue
        i += 1
    if start < n:
        spans.append((start, n))
    return spans


def _defined_acronyms(prose_chunks: list[str]) -> set[str]:
    defined: set[str] = set()
    joined = "\n".join(prose_chunks)
    for m in re.finditer(r"\(([A-Z]{3,6})\)", joined):
        defined.add(m.group(1))
    for m in re.finditer(r"（[^）]*?([A-Z]{3,6})）", joined):
        defined.add(m.group(1))
    return defined


def _is_table_row(line: str) -> bool:
    return bool(_TABLE_ROW_RE.match(line))


def _is_blank(pl: ProseLine) -> bool:
    return not pl.raw.strip()


def _scan_text(pl: ProseLine) -> str:
    return _strip_code_and_math(pl.math_scan_line)


def _ref_section_flags(prose_lines: list[ProseLine]) -> list[bool]:
    flags: list[bool] = []
    in_ref_section = False
    for pl in prose_lines:
        if (
            pl.is_heading
            and pl.heading_level == 2
            and pl.heading_text.strip() in _REF_HEADINGS
        ):
            in_ref_section = True
            flags.append(True)
            continue
        if in_ref_section and pl.is_heading and pl.heading_level <= 2:
            in_ref_section = False
        flags.append(in_ref_section)
    return flags


def _has_citation_cue(text: str) -> bool:
    return any(pattern.search(text) for pattern in _CITE_CUE_RES)


def _normalize_figure_id(raw: str) -> str:
    token = raw.strip()
    if len(token) > 1 and token[-1].isalpha() and token[-2].isdigit():
        token = token[:-1]
    return token.upper()


def _is_supp_figure_id(fid: str) -> bool:
    return fid.startswith("S") and fid[1:].isdigit()


def _split_table_cells(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith(r"\|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", stripped)]


def _unwrap_cell(cell: str) -> str:
    text = cell.strip()
    changed = True
    while changed and text:
        changed = False
        for wrapper in ("**", "*", "_"):
            if text.startswith(wrapper) and text.endswith(wrapper) and len(text) > 2 * len(wrapper):
                text = text[len(wrapper) : -len(wrapper)].strip()
                changed = True
                break
    return text


def _header_name(cells: list[str], col_idx: int) -> str:
    if 0 <= col_idx < len(cells):
        name = _unwrap_cell(cells[col_idx])
        if name:
            return name
    return f"col{col_idx + 1}"


def _check_empty_image_alt(
    lexed: LexedDoc,
    *,
    rel_path: str,
    ref_flags: list[bool],
) -> list[Finding]:
    findings: list[Finding] = []
    for pl, in_ref in zip(lexed.prose_lines, ref_flags):
        if in_ref:
            continue
        for link in pl.links:
            if link.is_image and not link.label.strip():
                findings.append(
                    Finding(
                        file=rel_path,
                        line=link.line_no,
                        severity="warning",
                        rule_id="WRITING_EMPTY_IMAGE_ALT",
                        message=(
                            f"Embedded image `{link.target}` has empty alt text; "
                            "summarize what the figure shows for scan-first readability."
                        ),
                    )
                )
    return findings


def _check_consensus_without_cite(
    lexed: LexedDoc,
    *,
    rel_path: str,
    tier: str | None,
    ref_flags: list[bool],
) -> list[Finding]:
    if tier == "index":
        return []
    findings: list[Finding] = []
    paragraph: list[tuple[int, str, str]] = []

    def flush() -> None:
        if not paragraph:
            return
        raw_parts: list[str] = []
        stripped_parts: list[str] = []
        spans: list[tuple[int, int, int]] = []
        cursor = 0
        for idx, (line_no, raw, stripped) in enumerate(paragraph):
            if idx:
                raw_parts.append(" ")
                stripped_parts.append(" ")
                cursor += 1
            start = cursor
            raw_parts.append(raw)
            stripped_parts.append(stripped)
            cursor += len(stripped)
            spans.append((start, cursor, line_no))
        joined_raw = "".join(raw_parts)
        joined_stripped = "".join(stripped_parts)
        masked = _mask_quoted_text(joined_stripped)

        def line_for_offset(offset: int) -> int:
            for start, end, line_no in spans:
                if start <= offset < end or (offset == end and end == spans[-1][1]):
                    return line_no
            return spans[-1][2]

        for sentence_start, sentence_end in _sentence_spans(masked):
            sentence = masked[sentence_start:sentence_end]
            if not sentence.strip():
                continue
            match = _CONSENSUS_EN_RE.search(sentence) or _CONSENSUS_ZH_RE.search(sentence)
            if not match:
                continue
            raw_sentence = joined_raw[sentence_start:sentence_end]
            if _has_citation_cue(raw_sentence):
                continue
            match_offset = sentence_start + match.start()
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_for_offset(match_offset),
                    severity="warning",
                    rule_id="WRITING_CONSENSUS_WITHOUT_CITE",
                    message=(
                        "Consensus assertion lacks a citation cue in the same sentence; "
                        "attach a source or rewrite as a scoped claim."
                    ),
                )
            )

    for pl, in_ref in zip(lexed.prose_lines, ref_flags):
        if (
            in_ref
            or pl.is_heading
            or _is_blank(pl)
            or _is_table_row(pl.raw)
        ):
            flush()
            paragraph = []
            continue
        paragraph.append((pl.line_no, pl.raw, _scan_text(pl)))
    flush()
    return findings


def _collect_declared_figures(
    lexed: LexedDoc,
    *,
    contract_obj: dict[str, Any] | None,
    ref_flags: list[bool],
) -> tuple[dict[str, int], set[int]]:
    declared: dict[str, int] = {}
    caption_lines: set[int] = set()

    spec_line = next((f.start_line for f in lexed.fences if f.lang == "amc-spec"), 1)
    if isinstance(contract_obj, dict) and isinstance(contract_obj.get("artifacts"), list):
        for item in contract_obj["artifacts"]:
            if not isinstance(item, dict):
                continue
            raw_id = item.get("id")
            if not isinstance(raw_id, str):
                continue
            match = _ARTIFACT_FIG_ID_RE.match(raw_id.strip())
            if match:
                fid = match.group(1).upper()
                declared.setdefault(fid, spec_line)

    for pl, in_ref in zip(lexed.prose_lines, ref_flags):
        for link in pl.links:
            if not link.is_image:
                continue
            label = link.label.strip()
            if not label:
                continue
            match = _ALT_FIG_RE.match(label)
            if match:
                fid = match.group(1).upper()
                declared.setdefault(fid, link.line_no)
        if in_ref or pl.is_heading or _is_table_row(pl.raw):
            continue
        match = _CAPTION_FIG_RE.match(pl.raw)
        if match:
            fid = match.group(1).upper()
            declared.setdefault(fid, pl.line_no)
            caption_lines.add(pl.line_no)
    return declared, caption_lines


def _expand_figure_range(start: int, end: int) -> list[str]:
    if start <= 0 or end < start or (end - start) > 20:
        return []
    return [str(k) for k in range(start, end + 1)]


def _check_figure_ref_mismatch(
    lexed: LexedDoc,
    *,
    rel_path: str,
    tier: str | None,
    contract_obj: dict[str, Any] | None,
    ref_flags: list[bool],
) -> list[Finding]:
    if tier == "index":
        return []
    declared, caption_lines = _collect_declared_figures(
        lexed, contract_obj=contract_obj, ref_flags=ref_flags
    )
    if not declared:
        return []

    findings: list[Finding] = []
    referenced: set[str] = set()
    has_supp_anchor = any(_is_supp_figure_id(fid) for fid in declared)

    def record_ref(fid_raw: str, line_no: int) -> None:
        fid = _normalize_figure_id(fid_raw)
        if not fid:
            return
        referenced.add(fid)
        if _is_supp_figure_id(fid) and not has_supp_anchor:
            return
        if fid not in declared:
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="warning",
                    rule_id="WRITING_FIGURE_REF_MISMATCH",
                    message=(
                        f"Prose references Figure {fid}, which does not match any "
                        f"explicitly declared figure anchor ({sorted(declared)})."
                    ),
                )
            )

    for pl, in_ref in zip(lexed.prose_lines, ref_flags):
        if in_ref or pl.is_heading or _is_table_row(pl.raw) or pl.line_no in caption_lines:
            continue
        scan = _mask_quoted_text(_mask_markdown_images(_scan_text(pl)))
        masked = scan
        for pattern in (_FIG_RANGE_EN_RE, _FIG_RANGE_ZH_RE):
            for match in pattern.finditer(scan):
                try:
                    start_n = int(match.group(1))
                    end_n = int(match.group(2))
                except ValueError:
                    continue
                for fid in _expand_figure_range(start_n, end_n):
                    record_ref(fid, pl.line_no)
                masked = (
                    masked[: match.start()]
                    + (" " * (match.end() - match.start()))
                    + masked[match.end() :]
                )
        for pattern in (_FIG_SINGLE_EN_RE, _FIG_SINGLE_ZH_RE):
            for match in pattern.finditer(masked):
                record_ref(match.group(1), pl.line_no)

    for fid, decl_line in declared.items():
        if fid not in referenced:
            findings.append(
                Finding(
                    file=rel_path,
                    line=decl_line,
                    severity="warning",
                    rule_id="WRITING_FIGURE_REF_MISMATCH",
                    message=f"Explicitly declared figure anchor `{fid}` is never referenced in body prose.",
                )
            )
    return findings


def _check_unresolved_todo(
    lexed: LexedDoc,
    *,
    rel_path: str,
    tier: str | None,
    ref_flags: list[bool],
    defined: set[str],
    comment_masked: dict[int, str],
) -> list[Finding]:
    if tier == "index":
        return []
    findings: list[Finding] = []
    for pl, in_ref in zip(lexed.prose_lines, ref_flags):
        if in_ref or pl.is_heading:
            continue
        scan = _strip_code_and_math(comment_masked.get(pl.line_no, pl.math_scan_line))
        scan = _mask_quoted_text(scan)
        scan = _mask_single_quoted_text(scan)
        for match in _TODO_RE.finditer(scan):
            token = match.group(1)
            if token in defined:
                continue
            findings.append(
                Finding(
                    file=rel_path,
                    line=pl.line_no,
                    severity="warning",
                    rule_id="WRITING_UNRESOLVED_TODO",
                    message=f"Unresolved `{token}` marker remains in prose; resolve or remove before delivery.",
                )
            )
    return findings


def _column_disqualified(cells: list[str]) -> bool:
    for cell in cells:
        if cell in _PLACEHOLDER_CELLS:
            continue
        if "±" in cell or r"\pm" in cell or "+/-" in cell:
            return True
        if _SCI_NOTATION_RE.search(cell):
            return True
        if _RANGE_RATIO_RE.search(cell):
            return True
        letter_scan = cell[:-1] if cell.endswith("%") else cell
        if re.search(r"[A-Za-z]", letter_scan):
            return True
        if _INTEGER_CELL_RE.fullmatch(cell):
            continue
        if _DECIMAL_CELL_RE.fullmatch(cell):
            continue
        return True
    return False


def _check_table_precision_drift(
    lexed: LexedDoc,
    *,
    rel_path: str,
    tier: str | None,
    ref_flags: list[bool],
) -> list[Finding]:
    if tier == "index":
        return []
    findings: list[Finding] = []
    lines = list(zip(lexed.prose_lines, ref_flags))
    idx = 0
    while idx < len(lines):
        pl, in_ref = lines[idx]
        if in_ref or not _is_table_row(pl.raw):
            idx += 1
            continue
        if idx + 1 >= len(lines):
            break
        sep_pl, sep_ref = lines[idx + 1]
        if sep_ref or not _TABLE_SEP_RE.match(sep_pl.raw):
            idx += 1
            continue
        header_cells = _split_table_cells(pl.raw)
        data_rows: list[tuple[int, list[str]]] = []
        cursor = idx + 2
        while cursor < len(lines):
            row_pl, row_ref = lines[cursor]
            if row_ref or not _is_table_row(row_pl.raw) or _TABLE_SEP_RE.match(row_pl.raw):
                break
            data_rows.append((row_pl.line_no, _split_table_cells(row_pl.raw)))
            cursor += 1
        if len(data_rows) >= 3:
            col_count = max((len(cells) for _, cells in data_rows), default=0)
            col_count = max(col_count, len(header_cells))
            for col_idx in range(col_count):
                values: list[tuple[int, str]] = []
                for line_no, cells in data_rows:
                    raw_cell = cells[col_idx] if col_idx < len(cells) else ""
                    values.append((line_no, _unwrap_cell(raw_cell)))
                unwrapped = [cell for _, cell in values]
                if _column_disqualified(unwrapped):
                    continue
                decimal_cells: list[tuple[int, str, bool]] = []
                for line_no, cell in values:
                    if cell in _PLACEHOLDER_CELLS or _INTEGER_CELL_RE.fullmatch(cell):
                        continue
                    match = _DECIMAL_CELL_RE.fullmatch(cell)
                    if match:
                        decimal_cells.append((line_no, match.group(1), cell.endswith("%")))
                if len(decimal_cells) < 3:
                    continue
                pct_flags = {flag for _, _, flag in decimal_cells}
                if len(pct_flags) > 1:
                    continue
                precisions = {len(frac) for _, frac, _ in decimal_cells}
                if len(precisions) <= 1:
                    continue
                first_prec = len(decimal_cells[0][1])
                first_drift_line = decimal_cells[0][0]
                for line_no, frac, _ in decimal_cells:
                    if len(frac) != first_prec:
                        first_drift_line = line_no
                        break
                findings.append(
                    Finding(
                        file=rel_path,
                        line=first_drift_line,
                        severity="warning",
                        rule_id="WRITING_TABLE_PRECISION_DRIFT",
                        message=(
                            f"Table column `{_header_name(header_cells, col_idx)}` mixes decimal "
                            f"precision ({sorted(precisions)} decimal places across "
                            f"{len(decimal_cells)} rows); align decimal places within the column."
                        ),
                    )
                )
        idx = cursor if cursor > idx else idx + 1
    return findings


def _collect_declared_appendices(lexed: LexedDoc) -> set[str]:
    declared: set[str] = set()
    appendix_parent_level: int | None = None
    for pl in lexed.prose_lines:
        if not pl.is_heading:
            continue
        heading = pl.heading_text.strip()
        match = _APPENDIX_HEADING_RE.search(heading)
        if match:
            declared.add(match.group(1).upper())
        if _PLAIN_APPENDIX_HEADING_RE.match(heading):
            appendix_parent_level = pl.heading_level
            continue
        if appendix_parent_level is not None:
            if pl.heading_level <= appendix_parent_level:
                appendix_parent_level = None
            elif pl.heading_level > appendix_parent_level:
                child = _CHILD_APPENDIX_LABEL_RE.match(heading)
                if child:
                    declared.add(child.group(1).upper())
    return declared


def _check_appendix_ref_unresolved(
    lexed: LexedDoc,
    *,
    rel_path: str,
    tier: str | None,
    ref_flags: list[bool],
    comment_masked: dict[int, str],
) -> list[Finding]:
    if tier == "index":
        return []
    declared = _collect_declared_appendices(lexed)
    findings: list[Finding] = []
    for pl, in_ref in zip(lexed.prose_lines, ref_flags):
        if in_ref or pl.is_heading or _is_table_row(pl.raw):
            continue
        scan = _mask_markdown_links(comment_masked.get(pl.line_no, pl.math_scan_line))
        scan = _strip_code_and_math(scan)
        scan = _mask_quoted_text(scan)
        labels: list[str] = []
        for match in _APPENDIX_REF_EN_RE.finditer(scan):
            labels.append(match.group(1).upper())
        for match in _APPENDIX_REF_ZH_RE.finditer(scan):
            labels.append(match.group(1).upper())
        for label in labels:
            if label not in declared:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=pl.line_no,
                        severity="warning",
                        rule_id="WRITING_APPENDIX_REF_UNRESOLVED",
                        message=(
                            f"Prose references Appendix `{label}`, which has no matching "
                            "appendix heading in this document."
                        ),
                    )
                )
    return findings


def check_writing(
    lexed: LexedDoc,
    *,
    rel_path: str,
    tier: str | None = None,
    contract_obj: dict[str, Any] | None = None,
) -> list[Finding]:
    """Emit advisory writing warnings. All findings use `severity="warning"`."""
    findings: list[Finding] = []
    stripped_lines: list[tuple[int, str]] = []

    for pl in lexed.prose_lines:
        if pl.is_heading:
            continue
        stripped_lines.append((pl.line_no, _strip_code_and_math(pl.math_scan_line)))

    acronym_counts: dict[str, int] = {}
    first_line: dict[str, int] = {}
    prose_chunks = [text for _, text in stripped_lines]
    defined = _defined_acronyms(prose_chunks)

    for line_no, text in stripped_lines:
        low = text.lower()
        for phrase in _THROAT_CLEARING:
            if phrase in low:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="warning",
                        rule_id="WRITING_THROAT_CLEARING",
                        message=f"Redundant filler opener `{phrase}` weakens the sentence.",
                    )
                )
        for word in _VAGUE_INTENSIFIERS:
            if re.search(rf"\b{re.escape(word)}\b", low):
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="warning",
                        rule_id="WRITING_VAGUE_INTENSIFIER",
                        message=f"Vague intensifier `{word}` should be replaced with a concrete claim.",
                    )
                )
        for m in _ACRONYM_RE.finditer(text):
            token = m.group(1)
            acronym_counts[token] = acronym_counts.get(token, 0) + 1
            first_line.setdefault(token, line_no)

    for token, count in acronym_counts.items():
        if count < 2:
            continue
        if token in _ACRONYM_ALLOWLIST or token in defined:
            continue
        findings.append(
            Finding(
                file=rel_path,
                line=first_line[token],
                severity="warning",
                rule_id="WRITING_UNDEFINED_ACRONYM",
                message=f"Acronym `{token}` appears {count} times without a parenthetical definition such as `({token})`.",
            )
        )

    ref_flags = _ref_section_flags(lexed.prose_lines)
    comment_masked = _mask_html_comments_across_lines(lexed.prose_lines)
    findings.extend(_check_empty_image_alt(lexed, rel_path=rel_path, ref_flags=ref_flags))
    findings.extend(
        _check_consensus_without_cite(
            lexed, rel_path=rel_path, tier=tier, ref_flags=ref_flags
        )
    )
    findings.extend(
        _check_figure_ref_mismatch(
            lexed,
            rel_path=rel_path,
            tier=tier,
            contract_obj=contract_obj,
            ref_flags=ref_flags,
        )
    )
    findings.extend(
        _check_unresolved_todo(
            lexed,
            rel_path=rel_path,
            tier=tier,
            ref_flags=ref_flags,
            defined=defined,
            comment_masked=comment_masked,
        )
    )
    findings.extend(
        _check_table_precision_drift(
            lexed, rel_path=rel_path, tier=tier, ref_flags=ref_flags
        )
    )
    findings.extend(
        _check_appendix_ref_unresolved(
            lexed,
            rel_path=rel_path,
            tier=tier,
            ref_flags=ref_flags,
            comment_masked=comment_masked,
        )
    )

    return findings
