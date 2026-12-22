"""Single-pass CommonMark/KaTeX Markdown lexer for `amc_mdspec`.

Tokenizes fenced code blocks, column-0 display math blocks, inline code spans
(preserved as word tokens rather than deleted to empty strings), inline math
spans, Markdown links, headings, and HTML metadata comments in one scan.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class FenceBlock:
    lang: str
    start_line: int
    end_line: int
    content: str
    lines: tuple[str, ...]
    indent: int
    marker_char: str
    is_closed: bool


@dataclass(frozen=True)
class DisplayMathBlock:
    start_line: int
    end_line: int
    expr: str
    lines: tuple[str, ...]
    has_blank_before: bool
    has_blank_after: bool
    is_closed: bool


@dataclass(frozen=True)
class InlineDisplayHit:
    line_no: int
    raw_line: str
    exprs: tuple[str, ...]


@dataclass(frozen=True)
class InlineMathSpan:
    expr: str
    start: int
    end: int
    before_char: str
    after_char: str


@dataclass(frozen=True)
class MarkdownLink:
    line_no: int
    label: str
    target: str
    is_image: bool


@dataclass(frozen=True)
class ProseLine:
    line_no: int
    raw: str
    code_masked_word: str
    code_masked_space: str
    math_scan_line: str
    is_heading: bool
    heading_level: int
    heading_text: str
    inline_math_spans: tuple[InlineMathSpan, ...]
    odd_dollar: bool
    links: tuple[MarkdownLink, ...]


@dataclass
class LexedDoc:
    raw_text: str
    has_crlf: bool
    lines: list[str]
    fences: list[FenceBlock] = field(default_factory=list)
    display_blocks: list[DisplayMathBlock] = field(default_factory=list)
    inline_display_hits: list[InlineDisplayHit] = field(default_factory=list)
    prose_lines: list[ProseLine] = field(default_factory=list)
    html_meta_comments: list[tuple[int, str]] = field(default_factory=list)


_FENCE_OPEN_RE = re.compile(r"^( {0,3})(`{3,}|~{3,})(.*)$")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_HTML_META_RE = re.compile(r"<!--\s*amc-doc\s*:(.*?)-->", re.IGNORECASE)
_LINK_RE = re.compile(r"(!?)\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")


def mask_inline_code_spans(line: str) -> tuple[str, str]:
    """Tokenize CommonMark inline code spans without deleting them to empty string.

    Returns `(code_masked_word, code_masked_space)`:
    - `code_masked_word` replaces each backtick span with `"CODE"` so surrounding
      emphasis markers like ``**`code`**`` become `**CODE**` instead of `****`.
    - `code_masked_space` replaces each backtick span with equal-length spaces so
      character offsets match `line` and backtick contents are invisible to `$`
      and link regexes while never forming false ASCII-alnum boundaries.
    """
    n = len(line)
    word_parts: list[str] = []
    space_parts: list[str] = []
    i = 0

    while i < n:
        if line[i] == "`":
            j = i
            while j < n and line[j] == "`":
                j += 1
            tick_len = j - i
            k = j
            found_close = -1
            while k < n:
                if line[k] == "`":
                    m = k
                    while m < n and line[m] == "`":
                        m += 1
                    if m - k == tick_len:
                        found_close = m
                        break
                    k = m
                else:
                    k += 1

            if found_close != -1:
                span_len = found_close - i
                word_parts.append("CODE")
                space_parts.append(" " * span_len)
                i = found_close
                continue
            word_parts.append(line[i:j])
            space_parts.append(line[i:j])
            i = j
            continue

        word_parts.append(line[i])
        space_parts.append(line[i])
        i += 1

    return "".join(word_parts), "".join(space_parts)


def mask_escaped_dollars(text: str) -> str:
    """Replace escaped `\\$` with two spaces to preserve character offsets."""
    return re.sub(r"\\\$", "  ", text)


def _extract_links(line_no: int, code_masked_space: str) -> tuple[MarkdownLink, ...]:
    links: list[MarkdownLink] = []
    for m in _LINK_RE.finditer(code_masked_space):
        is_image = m.group(1) == "!"
        label = m.group(2)
        target = m.group(3)
        links.append(MarkdownLink(line_no=line_no, label=label, target=target, is_image=is_image))
    return tuple(links)


def _extract_inline_math(math_scan_line: str) -> tuple[tuple[InlineMathSpan, ...], bool]:
    if "$$" in math_scan_line:
        scan = re.sub(r"\$\$.*?\$\$", lambda m: " " * len(m.group(0)), math_scan_line)
        scan = scan.replace("$$", "  ")
    else:
        scan = math_scan_line

    if scan.count("$") % 2 != 0:
        return (), True

    spans: list[InlineMathSpan] = []
    for m in re.finditer(r"\$([^$\n]+)\$", scan):
        expr = m.group(1)
        s, e = m.start(), m.end()
        before = scan[s - 1] if s > 0 else ""
        after = scan[e] if e < len(scan) else ""
        spans.append(
            InlineMathSpan(
                expr=expr,
                start=s,
                end=e,
                before_char=before,
                after_char=after,
            )
        )
    return tuple(spans), False


def lex_markdown(raw_text: str) -> LexedDoc:
    """Scan Markdown text in a single pass and return structured tokens."""
    has_crlf = "\r" in raw_text
    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    if lines and lines[-1] == "":
        lines = lines[:-1]

    doc = LexedDoc(raw_text=raw_text, has_crlf=has_crlf, lines=lines)

    in_fence = False
    fence_char = ""
    fence_len = 0
    fence_lang = ""
    fence_indent = 0
    fence_start = 0
    fence_buf: list[str] = []

    in_display = False
    display_indented = False
    display_start = 0
    display_buf: list[str] = []

    for idx, line in enumerate(lines, 1):
        if in_fence:
            stripped_lead = line.lstrip(" ")
            lead_spaces = len(line) - len(stripped_lead)
            if (
                lead_spaces <= 3
                and stripped_lead.startswith(fence_char * fence_len)
                and stripped_lead.strip(fence_char).strip() == ""
            ):
                doc.fences.append(
                    FenceBlock(
                        lang=fence_lang,
                        start_line=fence_start,
                        end_line=idx,
                        content="\n".join(fence_buf),
                        lines=tuple(fence_buf),
                        indent=fence_indent,
                        marker_char=fence_char,
                        is_closed=True,
                    )
                )
                in_fence = False
                fence_buf = []
                continue
            fence_buf.append(line)
            continue

        if not in_display:
            fm = _FENCE_OPEN_RE.match(line)
            if fm:
                indent_str, marker, info = fm.group(1), fm.group(2), fm.group(3).strip()
                if not (marker[0] == "`" and "`" in info):
                    in_fence = True
                    fence_char = marker[0]
                    fence_len = len(marker)
                    fence_lang = info.split()[0].lower() if info else ""
                    fence_indent = len(indent_str)
                    fence_start = idx
                    fence_buf = []
                    continue

        code_masked_word, code_masked_space = mask_inline_code_spans(line)

        if "$$" in code_masked_space:
            if line == "$$":
                if not in_display:
                    in_display = True
                    display_indented = False
                    display_start = idx
                    display_buf = []
                else:
                    if not display_indented:
                        has_blank_before = display_start == 1 or lines[display_start - 2].strip() == ""
                        has_blank_after = idx == len(lines) or lines[idx].strip() == ""
                        doc.display_blocks.append(
                            DisplayMathBlock(
                                start_line=display_start,
                                end_line=idx,
                                expr="\n".join(display_buf),
                                lines=tuple(display_buf),
                                has_blank_before=has_blank_before,
                                has_blank_after=has_blank_after,
                                is_closed=True,
                            )
                        )
                    else:
                        expr = "\n".join(display_buf)
                        if expr.strip():
                            doc.inline_display_hits.append(
                                InlineDisplayHit(
                                    line_no=display_start,
                                    raw_line=lines[display_start - 1],
                                    exprs=(expr,),
                                )
                            )
                    in_display = False
                    display_indented = False
                    display_buf = []
                continue

            if line.strip() == "$$":
                doc.inline_display_hits.append(
                    InlineDisplayHit(line_no=idx, raw_line=line, exprs=())
                )
                if not in_display:
                    in_display = True
                    display_indented = True
                    display_start = idx
                    display_buf = []
                else:
                    expr = "\n".join(display_buf)
                    if expr.strip():
                        doc.inline_display_hits.append(
                            InlineDisplayHit(
                                line_no=display_start,
                                raw_line=lines[display_start - 1],
                                exprs=(expr,),
                            )
                        )
                    in_display = False
                    display_indented = False
                    display_buf = []
                continue

            inner_exprs = tuple(m.group(1) for m in re.finditer(r"\$\$(.*?)\$\$", code_masked_space))
            doc.inline_display_hits.append(
                InlineDisplayHit(line_no=idx, raw_line=line, exprs=inner_exprs)
            )

        if in_display:
            display_buf.append(line)
            continue

        for hm in _HTML_META_RE.finditer(code_masked_space):
            doc.html_meta_comments.append((idx, hm.group(1).strip()))

        math_scan_line = mask_escaped_dollars(code_masked_space)
        inline_math_spans, odd_dollar = _extract_inline_math(math_scan_line)
        hm_heading = _HEADING_RE.match(line)
        is_heading = hm_heading is not None
        heading_level = len(hm_heading.group(1)) if hm_heading else 0
        heading_text = hm_heading.group(2).strip() if hm_heading else ""
        links = _extract_links(idx, code_masked_space)

        doc.prose_lines.append(
            ProseLine(
                line_no=idx,
                raw=line,
                code_masked_word=code_masked_word,
                code_masked_space=code_masked_space,
                math_scan_line=math_scan_line,
                is_heading=is_heading,
                heading_level=heading_level,
                heading_text=heading_text,
                inline_math_spans=inline_math_spans,
                odd_dollar=odd_dollar,
                links=links,
            )
        )

    if in_fence:
        doc.fences.append(
            FenceBlock(
                lang=fence_lang,
                start_line=fence_start,
                end_line=len(lines),
                content="\n".join(fence_buf),
                lines=tuple(fence_buf),
                indent=fence_indent,
                marker_char=fence_char,
                is_closed=False,
            )
        )

    if in_display:
        doc.display_blocks.append(
            DisplayMathBlock(
                start_line=display_start,
                end_line=len(lines),
                expr="\n".join(display_buf),
                lines=tuple(display_buf),
                has_blank_before=True,
                has_blank_after=True,
                is_closed=False,
            )
        )

    return doc
