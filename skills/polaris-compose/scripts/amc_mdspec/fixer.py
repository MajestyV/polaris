"""Strictly mechanical Markdown auto-fixer for Academic Markdown Composer.

Repairs are local, reversible in meaning, and never rewrite fenced code
(except Mermaid unquoted parentheses), inline code, DOIs, arXiv IDs, or
general prose wording (limited in-text citation syntax normalization applies
only to `#ref-` citation jumps).
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .citations import strip_ref_hard_break
from .katex import (
    _BLACK_COLORS,
    _COLORED_BOXED_RE,
    _INNER_BLACK_RESET_RE,
    _WHITE_COLORS,
    _body_has_non_black_color,
    _find_balanced_brace_end,
)
from .lex import mask_escaped_dollars, mask_inline_code_spans

_FENCE_OPEN_RE = re.compile(r"^( {0,3})(`{3,}|~{3,})(.*)$")
_OPERATOR_RE = re.compile(r"\\(Tr|tr|erf|erfc|diag|Var|Cov)(?![A-Za-z])")
_MATHRM_AA_RE = re.compile(r"\\mathrm\s*\{\s*\\AA\s*\}")
_PAGE_RANGE_RE = re.compile(r"(,\s*)(\d+)\s*-\s*(\d+)(\s*\()")
_MERMAID_NODE_RE = re.compile(
    r'(?<!["\w])([A-Za-z][\w-]*)\[([^\]\n]*[()][^\]\n]*)\]'
)
_REF_HEADING_RE = re.compile(r"^##\s+(?:References|参考文献)\s*$")
_REF_ANCHOR_LINE_RE = re.compile(r'^<a id="ref-\d+"></a>\[\d+\]\s+\[.+')
_SUB_SUP_CITE_RE = re.compile(
    r"<(sup|sub)\b[^>]*>([^<>\n]*\(#ref-\d+\)[^<>\n]*)</\1>",
    re.IGNORECASE,
)
_LEGACY_ETAL_CITE_RE = re.compile(
    r"([（(\s;]|^)\[([^\[\]\n]+?)\s+et\s+al\.?\s*[,，]\s*((?:19|20)\d{2})\]\(#ref-(\d+)\)"
)


@dataclass(frozen=True)
class FixChange:
    rule_id: str
    count: int
    description: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _count_crlf(raw_text: str) -> int:
    return raw_text.count("\r\n") + raw_text.count("\r") - raw_text.count("\r\n")


def _replace_primes(expr: str) -> tuple[str, int]:
    """Replace bare prime runs with a single superscript group."""
    out: list[str] = []
    i = 0
    n = len(expr)
    count = 0
    while i < n:
        if expr[i] == "'":
            j = i
            while j < n and expr[j] == "'":
                j += 1
            run = j - i
            out.append("^{" + ("\\prime" * run) + "}")
            count += run
            i = j
            continue
        out.append(expr[i])
        i += 1
    return "".join(out), count


def _fix_colored_boxed(expr: str) -> tuple[str, int]:
    """Insert `\\color{black}` inside colored `\\boxed{...}` blocks lacking an inner black reset."""
    insertions: list[tuple[int, str]] = []
    for match in _COLORED_BOXED_RE.finditer(expr):
        outer_col = match.group(1).strip().lower()
        if outer_col in _BLACK_COLORS or outer_col in _WHITE_COLORS:
            continue
        close_idx = _find_balanced_brace_end(expr, match.end())
        if close_idx is None:
            continue
        body = expr[match.end() : close_idx]
        if _INNER_BLACK_RESET_RE.match(body) or _body_has_non_black_color(body):
            continue
        if body.startswith(("\n", " ", "\t")):
            insertions.append((match.end(), r"\color{black}"))
        else:
            insertions.append((match.end(), r"\color{black} "))
    if not insertions:
        return expr, 0
    updated = expr
    for pos, snippet in reversed(insertions):
        updated = updated[:pos] + snippet + updated[pos:]
    return updated, len(insertions)


def _fix_math_expr(expr: str) -> tuple[str, dict[str, int]]:
    counts = {
        "MATHRM_NONLETTER": 0,
        "UNWHITELISTED_KATEX_CMD": 0,
        "BARE_PRIME": 0,
        "RED_BOX_MISSING_BLACK_TEXT": 0,
    }
    updated, n_aa = _MATHRM_AA_RE.subn(lambda _: r"\text{\AA}", expr)
    counts["MATHRM_NONLETTER"] += n_aa

    def _op_sub(match: re.Match[str]) -> str:
        counts["UNWHITELISTED_KATEX_CMD"] += 1
        return rf"\operatorname{{{match.group(1)}}}"

    updated = _OPERATOR_RE.sub(_op_sub, updated)
    updated, n_prime = _replace_primes(updated)
    counts["BARE_PRIME"] += n_prime
    updated, n_redbox = _fix_colored_boxed(updated)
    counts["RED_BOX_MISSING_BLACK_TEXT"] += n_redbox
    return updated, counts


def _fix_math_in_text(text: str) -> tuple[str, dict[str, int]]:
    """Apply math-only repairs while leaving inline code spans and escaped `\\$` untouched."""
    totals = {
        "MATHRM_NONLETTER": 0,
        "UNWHITELISTED_KATEX_CMD": 0,
        "BARE_PRIME": 0,
        "RED_BOX_MISSING_BLACK_TEXT": 0,
    }
    _word, masked = mask_inline_code_spans(text)
    masked = mask_escaped_dollars(masked)

    # Display `$$...$$` first so inner `$` is not treated as inline math.
    pieces: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        if masked[i] == "$" and i + 1 < n and masked[i + 1] == "$":
            close = masked.find("$$", i + 2)
            if close == -1:
                pieces.append(text[i:])
                break
            inner = text[i + 2 : close]
            fixed, counts = _fix_math_expr(inner)
            for key, value in counts.items():
                totals[key] += value
            pieces.append("$$" + fixed + "$$")
            i = close + 2
            continue
        if masked[i] == "$":
            close = masked.find("$", i + 1)
            if close == -1:
                pieces.append(text[i:])
                break
            inner = text[i + 1 : close]
            fixed, counts = _fix_math_expr(inner)
            for key, value in counts.items():
                totals[key] += value
            pieces.append("$" + fixed + "$")
            i = close + 1
            continue
        pieces.append(text[i])
        i += 1
    return "".join(pieces), totals


def _fix_mermaid_line(line: str) -> tuple[str, int]:
    count = 0

    def _sub(match: re.Match[str]) -> str:
        nonlocal count
        node_id, label = match.group(1), match.group(2)
        if label.startswith('"') and label.endswith('"'):
            return match.group(0)
        if "(" not in label and ")" not in label:
            return match.group(0)
        count += 1
        escaped = label.replace('"', '\\"')
        return f'{node_id}["{escaped}"]'

    # Skip already-quoted labels by requiring the first inner char not to be `"`.
    def _safe_sub(match: re.Match[str]) -> str:
        label = match.group(2)
        if label.startswith('"'):
            return match.group(0)
        return _sub(match)

    return _MERMAID_NODE_RE.sub(_safe_sub, line), count


def _protect_urls_dois_arxiv(line: str) -> tuple[str, list[str]]:
    held: list[str] = []

    def _hold(match: re.Match[str]) -> str:
        held.append(match.group(0))
        return f"\x00HOLD{len(held) - 1}\x00"

    protected = re.sub(r"https?://\S+", _hold, line)
    protected = re.sub(r"doi:\s*\S+", _hold, protected, flags=re.IGNORECASE)
    protected = re.sub(r"arXiv:\s*\S+", _hold, protected, flags=re.IGNORECASE)
    return protected, held


def _restore_holds(line: str, held: list[str]) -> str:
    restored = line
    for idx, value in enumerate(held):
        restored = restored.replace(f"\x00HOLD{idx}\x00", value)
    return restored


def _fix_ref_page_ranges(line: str) -> tuple[str, int]:
    protected, held = _protect_urls_dois_arxiv(line)
    updated, count = _PAGE_RANGE_RE.subn(r"\1\2–\3\4", protected)
    return _restore_holds(updated, held), count


def _fix_intext_citations(line: str) -> tuple[str, int, int]:
    """Strip forbidden `<sup>`/`<sub>` wrappers and normalize `Author et al., Year`."""
    _word, masked = mask_inline_code_spans(line)
    if "#ref-" not in masked:
        return line, 0, 0

    sub_sup_count = 0
    etal_count = 0

    def _strip_sub_sup(match: re.Match[str]) -> str:
        nonlocal sub_sup_count
        if masked[match.start() : match.end()].strip() == "":
            return match.group(0)
        sub_sup_count += 1
        return match.group(2).strip()

    updated = _SUB_SUP_CITE_RE.sub(_strip_sub_sup, line)
    _word2, masked2 = mask_inline_code_spans(updated)

    def _fix_etal(match: re.Match[str]) -> str:
        nonlocal etal_count
        if masked2[match.start() : match.end()].strip() == "":
            return match.group(0)
        prefix, author, year, ref_num = match.group(1), match.group(2).strip(), match.group(3), match.group(4)
        # Choose fullwidth comma if inside Chinese parentheses `（...）`, else ASCII `, `.
        before = updated[: match.start() + len(prefix)]
        last_zh_open = before.rfind("（")
        last_zh_close = before.rfind("）")
        in_zh_paren = last_zh_open > last_zh_close
        comma = "，" if in_zh_paren else ", "
        etal_count += 1
        return f"{prefix}[{author}{comma}et al. {year}](#ref-{ref_num})"

    updated = _LEGACY_ETAL_CITE_RE.sub(_fix_etal, updated)
    return updated, sub_sup_count, etal_count


def fix_markdown_text(
    raw_text: str,
    *,
    style_refs: bool = False,
) -> tuple[str, list[FixChange]]:
    """Return mechanically repaired Markdown plus a change log."""
    changes: list[FixChange] = []
    text = raw_text
    crlf_count = _count_crlf(text)
    if "\r" in text:
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        changes.append(
            FixChange(
                rule_id="CRLF",
                count=max(crlf_count, 1),
                description="Normalized CRLF/CR line endings to Unix LF.",
            )
        )

    lines = text.split("\n")
    # Preserve a trailing empty split the same way as the original ending.
    had_trailing_nl = text.endswith("\n")
    if had_trailing_nl and lines and lines[-1] == "":
        lines = lines[:-1]

    math_counts = {
        "MATHRM_NONLETTER": 0,
        "UNWHITELISTED_KATEX_CMD": 0,
        "BARE_PRIME": 0,
        "RED_BOX_MISSING_BLACK_TEXT": 0,
    }
    mermaid_count = 0
    page_count = 0
    sub_sup_count = 0
    etal_count = 0
    ref_line_break_count = 0
    ref_blank_gap_count = 0

    in_fence = False
    fence_char = ""
    fence_len = 0
    fence_lang = ""
    in_display = False
    display_lines: list[str] = []
    in_refs = False
    ref_section_seq = 0
    out_lines: list[str] = []
    out_ref_section_ids: list[int] = []
    out_is_ref_anchor: list[bool] = []

    def _emit_line(value: str, *, section_id: int = 0, is_ref_anchor: bool = False) -> None:
        out_lines.append(value)
        out_ref_section_ids.append(section_id)
        out_is_ref_anchor.append(is_ref_anchor)

    def _flush_display() -> None:
        if not display_lines:
            return
        fixed_block, counts = _fix_math_expr("\n".join(display_lines))
        for key, value in counts.items():
            math_counts[key] += value
        for dline in fixed_block.split("\n"):
            _emit_line(dline)
        display_lines.clear()

    for line in lines:
        if in_fence:
            stripped_lead = line.lstrip(" ")
            lead_spaces = len(line) - len(stripped_lead)
            if (
                lead_spaces <= 3
                and stripped_lead.startswith(fence_char * fence_len)
                and stripped_lead.strip(fence_char).strip() == ""
            ):
                in_fence = False
                _emit_line(line)
                continue
            if fence_lang == "mermaid":
                fixed, n_m = _fix_mermaid_line(line)
                mermaid_count += n_m
                _emit_line(fixed)
            else:
                _emit_line(line)
            continue

        if not in_display:
            fence_match = _FENCE_OPEN_RE.match(line)
            if fence_match:
                indent_str, marker, info = fence_match.group(1), fence_match.group(2), fence_match.group(3).strip()
                if not (marker[0] == "`" and "`" in info):
                    in_fence = True
                    fence_char = marker[0]
                    fence_len = len(marker)
                    fence_lang = info.split()[0].lower() if info else ""
                    _emit_line(line)
                    continue

        if line.strip() == "$$":
            if in_display:
                _flush_display()
                in_display = False
            else:
                in_display = True
            _emit_line(line)
            continue

        if in_display:
            display_lines.append(line)
            continue

        if _REF_HEADING_RE.match(line.strip()):
            in_refs = True
            ref_section_seq += 1
            _emit_line(line)
            continue
        if in_refs and line.startswith("## "):
            in_refs = False

        working = line
        if "$" in working:
            working, counts = _fix_math_in_text(working)
            for key, value in counts.items():
                math_counts[key] += value

        if not in_refs and "#ref-" in working:
            working, n_sub_sup, n_etal = _fix_intext_citations(working)
            sub_sup_count += n_sub_sup
            etal_count += n_etal

        if style_refs and in_refs:
            working, n_pages = _fix_ref_page_ranges(working)
            page_count += n_pages

        is_ref_anchor = bool(in_refs and _REF_ANCHOR_LINE_RE.match(working.lstrip()))
        _emit_line(
            working,
            section_id=ref_section_seq if in_refs else 0,
            is_ref_anchor=is_ref_anchor,
        )

    _flush_display()

    # Enforce tight line-by-line reference formatting inside each `## References` / `## 参考文献` block.
    lines_to_delete: set[int] = set()
    for sec_id in range(1, ref_section_seq + 1):
        ref_idxs = [
            idx
            for idx, sid in enumerate(out_ref_section_ids)
            if sid == sec_id and out_is_ref_anchor[idx]
        ]
        for prev_idx, curr_idx in zip(ref_idxs, ref_idxs[1:]):
            adjacent_after_fix = curr_idx == prev_idx + 1
            if curr_idx > prev_idx + 1:
                intervening = range(prev_idx + 1, curr_idx)
                if all(not out_lines[k].strip() for k in intervening):
                    for k in intervening:
                        lines_to_delete.add(k)
                    ref_blank_gap_count += 1
                    adjacent_after_fix = True
            if adjacent_after_fix:
                _core, has_break = strip_ref_hard_break(out_lines[prev_idx])
                if not has_break:
                    out_lines[prev_idx] = out_lines[prev_idx].rstrip(" \t") + "  "
                    ref_line_break_count += 1

    if lines_to_delete:
        out_lines = [line for idx, line in enumerate(out_lines) if idx not in lines_to_delete]

    repaired = "\n".join(out_lines)
    if had_trailing_nl:
        repaired += "\n"

    if math_counts["MATHRM_NONLETTER"]:
        changes.append(
            FixChange(
                rule_id="MATHRM_NONLETTER",
                count=math_counts["MATHRM_NONLETTER"],
                description=r"Replaced `\mathrm{\AA}` with `\text{\AA}` inside math.",
            )
        )
    if math_counts["UNWHITELISTED_KATEX_CMD"]:
        changes.append(
            FixChange(
                rule_id="UNWHITELISTED_KATEX_CMD",
                count=math_counts["UNWHITELISTED_KATEX_CMD"],
                description=r"Rewrote short operator macros to `\operatorname{...}` inside math.",
            )
        )
    if math_counts["BARE_PRIME"]:
        changes.append(
            FixChange(
                rule_id="BARE_PRIME",
                count=math_counts["BARE_PRIME"],
                description=r"Replaced bare primes with `^{\prime}` groups inside math.",
            )
        )
    if math_counts["RED_BOX_MISSING_BLACK_TEXT"]:
        changes.append(
            FixChange(
                rule_id="RED_BOX_MISSING_BLACK_TEXT",
                count=math_counts["RED_BOX_MISSING_BLACK_TEXT"],
                description=r"Inserted `\color{black}` inside colored `\boxed{...}` blocks so border stays red and formula text stays black.",
            )
        )
    if mermaid_count:
        changes.append(
            FixChange(
                rule_id="MERMAID_UNQUOTED_PAREN",
                count=mermaid_count,
                description='Quoted Mermaid node labels that contain parentheses.',
            )
        )
    if page_count:
        changes.append(
            FixChange(
                rule_id="STYLE_REF_PAGE_RANGE",
                count=page_count,
                description="Converted numeric reference page-range hyphens to en dashes.",
            )
        )
    if sub_sup_count:
        changes.append(
            FixChange(
                rule_id="INTEXT_SUB_SUP_FORBIDDEN",
                count=sub_sup_count,
                description="Removed forbidden `<sup>`/`<sub>` wrappers around in-text citations.",
            )
        )
    if etal_count:
        changes.append(
            FixChange(
                rule_id="INTEXT_ETAL_STYLE",
                count=etal_count,
                description="Normalized legacy `Author et al., Year` jumps to `Author, et al. Year` / `Author，et al. Year`.",
            )
        )
    if ref_blank_gap_count:
        changes.append(
            FixChange(
                rule_id="REF_BLANK_LINE_GAP",
                count=ref_blank_gap_count,
                description="Removed blank-line gaps between consecutive reference entries for tight line-by-line layout.",
            )
        )
    if ref_line_break_count:
        changes.append(
            FixChange(
                rule_id="REF_LINE_BREAK_MISSING",
                count=ref_line_break_count,
                description="Added two trailing spaces (`  `) to non-final reference lines so each reference renders tightly on its own line.",
            )
        )
    return repaired, changes


def fix_file(
    path: Path,
    *,
    write: bool = False,
    style_refs: bool = False,
) -> dict[str, Any]:
    """Repair one Markdown file. `write=False` is a dry run and never touches disk."""
    target = Path(path)
    original = target.read_text(encoding="utf-8")
    repaired, changes = fix_markdown_text(original, style_refs=style_refs)
    changed = repaired != original
    wrote = False
    if write and changed:
        target.write_text(repaired, encoding="utf-8", newline="\n")
        wrote = True
    return {
        "path": target.as_posix(),
        "changed": changed,
        "wrote": wrote,
        "write": write,
        "style_refs": style_refs,
        "changes": [item.to_dict() for item in changes],
        "text": repaired,
    }
