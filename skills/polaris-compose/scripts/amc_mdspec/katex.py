"""KaTeX & CommonMark math rendering hygiene checker for `amc_mdspec`."""

from __future__ import annotations

import re
import unicodedata

from . import Finding
from .lex import LexedDoc, mask_escaped_dollars

# Official KaTeX-supported commands for academic Markdown.
# Non-native macros such as Tr/tr/erf/erfc/diag/Var/Cov are intentionally excluded.
KATEX_WHITELIST: frozenset[str] = frozenset(
    {
        # Fonts & text
        "mathrm", "mathbf", "boldsymbol", "bm", "mathcal", "mathbb", "mathit",
        "mathsf", "mathtt", "mathfrak", "mathscr", "text", "textbf", "textit",
        "textrm", "textsf", "texttt", "textnormal", "operatorname", "rm", "bf",
        "it", "sf", "tt", "AA",
        # Accents & decorations
        "hat", "tilde", "bar", "overline", "underline", "vec", "dot", "ddot",
        "dddot", "acute", "grave", "check", "breve", "underbrace", "overbrace",
        "widehat", "widetilde", "mathring", "boxed", "cancel", "overrightarrow",
        "overleftarrow",
        # Greek letters
        "alpha", "beta", "gamma", "delta", "epsilon", "varepsilon", "zeta", "eta",
        "theta", "vartheta", "iota", "kappa", "lambda", "mu", "nu", "xi",
        "omicron", "pi", "rho", "varrho", "sigma", "tau", "upsilon", "phi",
        "varphi", "chi", "psi", "omega",
        "Alpha", "Beta", "Gamma", "Delta", "Epsilon", "Zeta", "Eta", "Theta",
        "Iota", "Kappa", "Lambda", "Mu", "Nu", "Xi", "Omicron", "Pi", "Rho",
        "Sigma", "Tau", "Upsilon", "Phi", "Chi", "Psi", "Omega",
        # Operators & big ops
        "sum", "prod", "coprod", "int", "iint", "iiint", "oint", "bigwedge",
        "bigvee", "bigcup", "bigcap", "bigoplus", "bigotimes", "bigodot",
        "bigsqcup", "min", "max", "argmin", "argmax", "inf", "sup", "lim",
        "limsup", "liminf", "det", "log", "ln", "lg", "exp", "sin", "cos",
        "tan", "cot", "sec", "csc", "arcsin", "arccos", "arctan", "sinh",
        "cosh", "tanh", "coth", "arg", "dim", "ker", "hom", "Pr", "deg", "gcd",
        "limits", "nolimits", "bmod", "pmod",
        # Fractions & roots
        "frac", "dfrac", "tfrac", "cfrac", "sqrt", "binom", "dbinom", "tbinom",
        # Physics / calculus / symbols
        "nabla", "partial", "infty", "forall", "exists", "nexists", "emptyset",
        "varnothing", "hbar", "hslash", "ell", "Re", "Im", "dagger", "ddagger",
        "ast", "star", "circ", "bullet", "cdot", "cdots", "ldots", "dots",
        "vdots", "ddots", "times", "div", "otimes", "oplus", "odot", "pm", "mp",
        "setminus", "smallsetminus", "backslash", "blacksquare", "square", "Box",
        "triangle", "uparrow", "downarrow", "updownarrow", "Uparrow", "Downarrow",
        "Updownarrow", "nearrow", "searrow", "swarrow", "nwarrow", "prime",
        "perp", "parallel", "angle", "measuredangle", "sphericalangle", "degree",
        "neg", "lnot", "wedge", "vee", "cap", "cup", "sqcup", "sqcap", "uplus",
        "colon",
        # Dirac bra-ket
        "bra", "ket", "braket", "Bra", "Ket", "Braket",
        # Relations & arrows
        "le", "leq", "ge", "geq", "neq", "ne", "approx", "equiv", "sim", "simeq",
        "asymp", "cong", "triangleq", "coloneqq", "eqqcolon", "lesssim",
        "gtrsim", "preceq", "succeq", "prec", "succ", "top", "bot", "propto",
        "ll", "gg", "in", "notin", "ni", "subset", "subseteq", "subsetneq",
        "supset", "supseteq", "supsetneq", "vdash", "models", "nmid", "to",
        "gets", "rightarrow", "leftarrow", "leftrightarrow", "mapsto",
        "longmapsto", "hookrightarrow", "twoheadrightarrow", "rightleftharpoons",
        "leadsto", "Rightarrow", "Leftarrow", "Leftrightarrow", "Longrightarrow",
        "Longleftarrow", "Longleftrightarrow", "implies", "iff", "xrightarrow",
        "xleftarrow", "longrightarrow", "longleftarrow", "longleftrightarrow",
        "substack", "underset", "overset", "stackrel",
        # Delimiters & sizing
        "left", "right", "middle", "big", "Big", "bigg", "Bigg", "bigl", "bigr",
        "Bigl", "Bigr", "biggl", "biggr", "Biggl", "Biggr", "bigm", "Bigm",
        "biggm", "Biggm", "langle", "rangle", "lfloor", "rfloor", "lceil",
        "rceil", "vert", "Vert", "lvert", "rvert", "lVert", "rVert", "mid",
        # Styles, colors & spacing
        "displaystyle", "textstyle", "scriptstyle", "scriptscriptstyle",
        "color", "textcolor",
        "quad", "qquad", "enspace", "thinspace", "hspace", "kern", "phantom",
        "vphantom", "hphantom", "smash", "mathclap",
        # Environments & tags
        "begin", "end", "tag", "notag", "nonumber",
        "aligned", "cases", "pmatrix", "bmatrix", "vmatrix", "matrix", "gathered",
        "array",
    }
)

_OPERATOR_HINTS: dict[str, str] = {
    "Tr": "Tr",
    "tr": "tr",
    "erf": "erf",
    "erfc": "erfc",
    "diag": "diag",
    "Var": "Var",
    "Cov": "Cov",
}

_BOX_COLOR_HINTS: frozenset[str] = frozenset({"fcolorbox", "colorbox"})
_BLACK_COLORS: frozenset[str] = frozenset({"black", "#000", "#000000"})
_WHITE_COLORS: frozenset[str] = frozenset({"white", "#fff", "#ffffff"})
_COLORED_BOXED_RE = re.compile(r"(?<!\\)\\color\s*\{([^}]+)\}\s*\{?\s*\\boxed\s*\{")
_INNER_BLACK_RESET_RE = re.compile(
    r"^\s*\{?\s*(?:\\(?:display|text)style\s*)?"
    r"(?:\\color\s*\{\s*(?:black|#000|#000000)\s*\}|\\textcolor\s*\{\s*(?:black|#000|#000000)\s*\}\s*\{)",
    re.IGNORECASE,
)

ALLOWED_ENVS: frozenset[str] = frozenset(
    {"aligned", "cases", "pmatrix", "bmatrix", "vmatrix", "matrix", "gathered", "array"}
)

_EQ_REF_EN_RE = re.compile(
    r"\b(?:Eqs?\.|Equations?)\s*\(([0-9]+(?:\.[0-9]+)?)\)",
    re.IGNORECASE,
)
_EQ_REF_ZH_RE = re.compile(
    r"(?:公式|方程|式)\s*[（(]([0-9]+(?:\.[0-9]+)?)[)）]"
)
_EQ_REF_EXTERNAL_PREFIX_RE = re.compile(r"\s*(?:of|in|from)\s+", re.IGNORECASE)
_EQ_REF_EXTERNAL_CLAUSE_RE = re.compile(
    r"(?:\[[^\]]+\]\(#ref-|\bet\s+al\.)",
    re.IGNORECASE,
)

MAX_INLINE_MATH_LEN = 110
MAX_DISPLAY_LINE_LEN = 240


def _is_punct(ch: str) -> bool:
    return bool(ch) and unicodedata.category(ch).startswith(("P", "S"))


def _find_balanced_brace_end(expr: str, open_end: int) -> int | None:
    """Return index of matching `}` for an already-opened `{` ending at `open_end`."""
    depth = 1
    i = open_end
    while i < len(expr) and depth > 0:
        if expr[i] == "\\" and i + 1 < len(expr):
            i += 2
            continue
        if expr[i] == "{":
            depth += 1
        elif expr[i] == "}":
            depth -= 1
        i += 1
    return i - 1 if depth == 0 else None


def _iter_braced_command_spans(expr: str, command: str) -> list[tuple[int, int, str]]:
    """Extract `(cmd_start, close_brace_end, arg)` for every balanced `\\<command>{...}`."""
    results: list[tuple[int, int, str]] = []
    pattern = re.compile(rf"(?<!\\)\\{re.escape(command)}\s*\{{")
    for m in pattern.finditer(expr):
        close_idx = _find_balanced_brace_end(expr, m.end())
        if close_idx is not None:
            results.append((m.start(), close_idx + 1, expr[m.end() : close_idx]))
    return results


def _body_has_non_black_color(body: str) -> bool:
    """Return True if `body` contains any `\\color` or `\\textcolor` switch to a non-black color."""
    for color_cmd in ("color", "textcolor"):
        for _start, _end, col_arg in _iter_braced_command_spans(body, color_cmd):
            if col_arg.strip().lower() not in _BLACK_COLORS:
                return True
    return False


def _iter_braced_command_args(expr: str, command: str) -> list[str]:
    """Extract balanced `{...}` arguments immediately following `\\<command>`."""
    return [arg for _, _, arg in _iter_braced_command_spans(expr, command)]


def _check_math_expr(
    expr: str,
    *,
    rel_path: str,
    line_no: int,
    is_display: bool,
    findings: list[Finding],
    tags: list[str],
) -> None:
    snippet = expr.replace("\n", " ")[:90]

    # 1. Pure ASCII inside math
    non_ascii = [(c, hex(ord(c))) for c in expr if ord(c) > 127]
    if non_ascii:
        findings.append(
            Finding(
                file=rel_path,
                line=line_no,
                severity="error",
                rule_id="NON_ASCII_MATH",
                message=f"Non-ASCII characters {non_ascii[:5]} inside math `{snippet}` (move CJK/en-dash to prose; use \\text{{\\AA}} for Angstrom).",
            )
        )

    # 2. Brace balance (ignoring escaped \{ and \})
    stripped_escaped = re.sub(r"\\[{}]", "", expr)
    depth = 0
    for ch in stripped_escaped:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="UNMATCHED_BRACE",
                        message=f"Unmatched `}}` in math `{snippet}`.",
                    )
                )
                break
    if depth > 0:
        findings.append(
            Finding(
                file=rel_path,
                line=line_no,
                severity="error",
                rule_id="UNMATCHED_BRACE",
                message=f"Unclosed `{{` (depth={depth}) in math `{snippet}`.",
            )
        )

    # 3. \left / \right balance
    n_left = len(re.findall(r"\\left(?![A-Za-z])", expr))
    n_right = len(re.findall(r"\\right(?![A-Za-z])", expr))
    if n_left != n_right:
        findings.append(
            Finding(
                file=rel_path,
                line=line_no,
                severity="error",
                rule_id="LEFT_RIGHT_MISMATCH",
                message=f"\\left/\\right count mismatch ({n_left} vs {n_right}) in `{snippet}`.",
            )
        )

    # 4. \begin / \end LIFO stack balance and allowed KaTeX environments
    env_stack: list[str] = []
    env_mismatch = False
    for em in re.finditer(r"\\(begin|end)\{([^}]+)\}", expr):
        kind, env = em.group(1), em.group(2)
        if kind == "begin":
            env_stack.append(env)
            if env not in ALLOWED_ENVS:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="DISALLOWED_ENV",
                        message=f"Disallowed KaTeX environment `\\begin{{{env}}}` (allowed: {sorted(ALLOWED_ENVS)}).",
                    )
                )
        else:
            if not env_stack or env_stack[-1] != env:
                env_mismatch = True
            else:
                env_stack.pop()
    if env_mismatch or env_stack:
        begins = re.findall(r"\\begin\{([^}]+)\}", expr)
        ends = re.findall(r"\\end\{([^}]+)\}", expr)
        findings.append(
            Finding(
                file=rel_path,
                line=line_no,
                severity="error",
                rule_id="BEGIN_END_MISMATCH",
                message=f"\\begin/\\end mismatch or crossed nesting: begins={begins}, ends={ends}.",
            )
        )

    # 5. \tag only in display mode, outside every aligned env, ASCII N or N.N
    for t in re.findall(r"\\tag\{([^}]*)\}", expr):
        tags.append(t)
        if not is_display:
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="TAG_IN_INLINE",
                    message=f"`\\tag{{{t}}}` is forbidden in inline math.",
                )
            )
        if not re.fullmatch(r"[0-9]+(\.[0-9]+)?", t):
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="NON_STANDARD_TAG",
                    message=f"Non-standard equation tag `\\tag{{{t}}}` (use ASCII `N` or `N.N`).",
                )
            )
    if is_display and "\\begin{aligned}" in expr and "\\tag{" in expr:
        for aligned_block in re.finditer(r"\\begin\{aligned\}(.*?)\\end\{aligned\}", expr, re.DOTALL):
            if "\\tag{" in aligned_block.group(1):
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="TAG_INSIDE_ALIGNED",
                        message="Place `\\tag{...}` after `\\end{aligned}`, never inside `aligned`.",
                    )
                )
                break
    if is_display and "\\boxed" in expr and "\\tag{" in expr:
        for boxed_arg in _iter_braced_command_args(expr, "boxed"):
            if "\\tag{" in boxed_arg:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="error",
                        rule_id="TAG_INSIDE_BOXED",
                        message="Place `\\tag{...}` outside `{\\color{#e53935}\\boxed{\\color{black} ...}}`, never inside `\\boxed`.",
                    )
                )
                break

    colored_boxed_spans: list[tuple[int, int]] = []
    for cb in _COLORED_BOXED_RE.finditer(expr):
        outer_col = cb.group(1).strip().lower()
        close_idx = _find_balanced_brace_end(expr, cb.end())
        if close_idx is None:
            continue
        body_start, body_end = cb.end(), close_idx
        body = expr[body_start:body_end]
        if outer_col not in _BLACK_COLORS and outer_col not in _WHITE_COLORS:
            colored_boxed_spans.append((body_start, body_end))
            if not _INNER_BLACK_RESET_RE.match(body) or _body_has_non_black_color(body):
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="warning",
                        rule_id="RED_BOX_MISSING_BLACK_TEXT",
                        message=(
                            f"Colored `\\color{{{cb.group(1).strip()}}}\\boxed{{...}}` must keep all inner formula text black; "
                            "use `{\\color{#e53935}\\boxed{\\color{black} ...}}` without later non-black color overrides inside `\\boxed`."
                        ),
                    )
                )

    for color_cmd in ("color", "textcolor"):
        for cmd_start, _cmd_end, col_arg in _iter_braced_command_spans(expr, color_cmd):
            norm_col = col_arg.strip().lower()
            if norm_col in _WHITE_COLORS:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=line_no,
                        severity="warning",
                        rule_id="MATH_THEME_UNSAFE_COLOR",
                        message=(
                            f"Hardcoded `\\{color_cmd}{{{col_arg}}}` inside math vanishes on light/paper backgrounds; "
                            "use `{\\color{#e53935}\\boxed{\\color{black} ...}}` for red-bordered black-text core equations."
                        ),
                    )
                )
            elif norm_col in _BLACK_COLORS:
                in_colored_box = any(b_start <= cmd_start < b_end for b_start, b_end in colored_boxed_spans)
                if not in_colored_box:
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=line_no,
                            severity="warning",
                            rule_id="MATH_THEME_UNSAFE_COLOR",
                            message=(
                                f"Standalone `\\{color_cmd}{{{col_arg}}}` outside a colored `\\boxed{{...}}` is unnecessary "
                                "and harms Dark Mode readability; reserve `\\color{black}` for the inner text reset of "
                                "`{\\color{#e53935}\\boxed{\\color{black} ...}}`."
                            ),
                        )
                    )

    # 6. Dedicated `\mathrm{...}` non-letter macro check
    for arg in _iter_braced_command_args(expr, "mathrm"):
        if re.search(r"\\[A-Za-z]+", arg):
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="MATHRM_NONLETTER",
                    message=f"Command inside `\\mathrm{{{arg}}}` fails strict KaTeX math-mode parsing; use `\\text{{\\AA}}` or `\\text{{...}}`.",
                )
            )

    # 7. Whitelisted KaTeX commands
    for m in re.finditer(r"\\([A-Za-z]+)", expr):
        cmd = m.group(1)
        if cmd not in KATEX_WHITELIST:
            if cmd in _OPERATOR_HINTS:
                hint = _OPERATOR_HINTS[cmd]
                message = (
                    f"Unwhitelisted KaTeX command `\\{cmd}` in `{snippet}` "
                    f"(not a built-in KaTeX macro; use `\\operatorname{{{hint}}}`)."
                )
            elif cmd in _BOX_COLOR_HINTS:
                message = (
                    f"Unwhitelisted KaTeX command `\\{cmd}` in `{snippet}` "
                    "(blocked in GitHub MathJax and breaks KaTeX math mode; use `{\\color{#e53935}\\boxed{\\color{black} ...}}` for red-bordered black-text core equations)."
                )
            else:
                message = f"Unwhitelisted KaTeX command `\\{cmd}` in `{snippet}`."
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="UNWHITELISTED_KATEX_CMD",
                    message=message,
                )
            )

    # 8. HTML-like `<letter` inside math
    if re.search(r"<[A-Za-z]", expr):
        findings.append(
            Finding(
                file=rel_path,
                line=line_no,
                severity="error",
                rule_id="HTML_LIKE_IN_MATH",
                message=f"HTML-like `<letter` inside math `{snippet}` (add spaces, e.g., `I < J`).",
            )
        )

    # 9. Inline math strict hygiene (`*` is allowed in display, e.g. `\operatorname*`)
    if not is_display:
        if "*" in expr:
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="BARE_STAR_INLINE",
                    message=f"Bare `*` in inline math `${expr}$` (use `^{{\\ast}}`).",
                )
            )
        if "'" in expr:
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="BARE_PRIME",
                    message=f"Bare `'` in inline math `${expr}$` (use `^{{\\prime}}`).",
                )
            )
        if "|" in expr:
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="BARE_VERT",
                    message=f"Bare `|` in inline math `${expr}$` (use `\\vert`, `\\lvert ... \\rvert`, or `\\mid`).",
                )
            )
        if re.search(r"\\iint(?![A-Za-z])", expr):
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="IINT_INLINE",
                    message=f"`\\iint` in inline math `${expr}$` (promote to standalone display `$$`).",
                )
            )
        if len(expr) > MAX_INLINE_MATH_LEN:
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="OVERLONG_INLINE_MATH",
                    message=f"Overlong inline math ({len(expr)} > {MAX_INLINE_MATH_LEN} chars); promote to standalone `$$`.",
                )
            )
    else:
        if "'" in expr:
            findings.append(
                Finding(
                    file=rel_path,
                    line=line_no,
                    severity="error",
                    rule_id="BARE_PRIME",
                    message=f"Bare `'` in display math `{snippet}` (use `^{{\\prime}}`).",
                )
            )

    # 10. Double superscript check
    if re.search(r"\^\{[^{}]*\}\^", expr) or re.search(r"\^[A-Za-z0-9]\^", expr):
        findings.append(
            Finding(
                file=rel_path,
                line=line_no,
                severity="error",
                rule_id="DOUBLE_SUPERSCRIPT",
                message=f"Double superscript in `{snippet}`.",
            )
        )


def check_katex(lexed: LexedDoc, *, rel_path: str) -> tuple[list[Finding], list[str]]:
    """Run all KaTeX & CommonMark math checks against a pre-lexed document."""
    findings: list[Finding] = []
    tags: list[str] = []

    # 1. Standalone column-0 display math blocks
    for block in lexed.display_blocks:
        if not block.is_closed:
            findings.append(
                Finding(
                    file=rel_path,
                    line=block.start_line,
                    severity="error",
                    rule_id="UNCLOSED_DISPLAY_BLOCK",
                    message="Unclosed `$$` display math block at EOF.",
                )
            )
            continue
        if not block.has_blank_before:
            findings.append(
                Finding(
                    file=rel_path,
                    line=block.start_line,
                    severity="error",
                    rule_id="NO_BLANK_BEFORE_DISPLAY",
                    message="Standalone `$$` display block must be preceded by a blank line.",
                )
            )
        if not block.has_blank_after:
            findings.append(
                Finding(
                    file=rel_path,
                    line=block.end_line,
                    severity="error",
                    rule_id="NO_BLANK_AFTER_DISPLAY",
                    message="Standalone `$$` display block must be followed by a blank line.",
                )
            )
        if not block.expr.strip():
            findings.append(
                Finding(
                    file=rel_path,
                    line=block.start_line,
                    severity="error",
                    rule_id="EMPTY_DISPLAY_BLOCK",
                    message="Empty `$$` display math block.",
                )
            )
            continue

        _check_math_expr(
            block.expr,
            rel_path=rel_path,
            line_no=block.start_line,
            is_display=True,
            findings=findings,
            tags=tags,
        )
        for offset, dline in enumerate(block.lines, 1):
            if len(dline) > MAX_DISPLAY_LINE_LEN:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=block.start_line + offset,
                        severity="warning",
                        rule_id="WIDE_DISPLAY_LINE",
                        message=f"Display line is {len(dline)} chars (> {MAX_DISPLAY_LINE_LEN}); consider wrapping with `aligned`.",
                    )
                )

    # 2. Inline / indented / table-cell `$$` hits
    for hit in lexed.inline_display_hits:
        findings.append(
            Finding(
                file=rel_path,
                line=hit.line_no,
                severity="error",
                rule_id="INLINE_DISPLAY",
                message=f"`$$` must appear on its own line at column 0 (never indented, inline, or inside a table cell): `{hit.raw_line[:80]}`.",
            )
        )
        for expr in hit.exprs:
            if expr.strip():
                _check_math_expr(
                    expr,
                    rel_path=rel_path,
                    line_no=hit.line_no,
                    is_display=True,
                    findings=findings,
                    tags=tags,
                )

    # 3. Prose lines (headings, inline math, bold/italic boundaries)
    for pl in lexed.prose_lines:
        if pl.is_heading and "$" in pl.math_scan_line:
            findings.append(
                Finding(
                    file=rel_path,
                    line=pl.line_no,
                    severity="error",
                    rule_id="MATH_IN_HEADING",
                    message=f"Keep Markdown headings free of `$...$`: `{pl.raw[:80]}`.",
                )
            )

        if pl.odd_dollar:
            findings.append(
                Finding(
                    file=rel_path,
                    line=pl.line_no,
                    severity="error",
                    rule_id="ODD_DOLLAR",
                    message=f"Odd number of unescaped `$` delimiters on line: `{pl.raw[:80]}`.",
                )
            )
        else:
            for span in pl.inline_math_spans:
                if span.expr.startswith(" ") or span.expr.endswith(" "):
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=pl.line_no,
                            severity="error",
                            rule_id="SPACE_INSIDE_INLINE_MATH",
                            message=f"Leading/trailing space inside inline math `${span.expr}$`.",
                        )
                    )
                if span.before_char.isascii() and span.before_char.isalnum():
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=pl.line_no,
                            severity="error",
                            rule_id="ASCII_ALNUM_TOUCHING_DOLLAR",
                            message=f"ASCII alphanumeric immediately before `$` near `${span.expr[:40]}$`.",
                        )
                    )
                if span.after_char.isascii() and span.after_char.isalnum():
                    findings.append(
                        Finding(
                            file=rel_path,
                            line=pl.line_no,
                            severity="error",
                            rule_id="ASCII_ALNUM_TOUCHING_DOLLAR",
                            message=f"ASCII alphanumeric immediately after `$` near `${span.expr[:40]}$`.",
                        )
                    )
                _check_math_expr(
                    span.expr,
                    rel_path=rel_path,
                    line_no=pl.line_no,
                    is_display=False,
                    findings=findings,
                    tags=tags,
                )

        # Emphasis checks run on `code_masked_word` (with `\$` masked) so
        # `**\`code\`**` stays `**CODE**` instead of gluing into `****`.
        emph_line = mask_escaped_dollars(pl.code_masked_word)
        for m in re.finditer(r"\*\*([^*\n]+)\*\*", emph_line):
            seg = m.group(0)
            inner = m.group(1)
            if "$" in seg:
                findings.append(
                    Finding(
                        file=rel_path,
                        line=pl.line_no,
                        severity="error",
                        rule_id="BOLD_WRAPPING_MATH",
                        message=f"Do not wrap `$...$` inside bold `**...**`: `{seg[:80]}`.",
                    )
                )
            s, e = m.start(), m.end()
            before = emph_line[s - 1] if s > 0 else ""
            after = emph_line[e] if e < len(emph_line) else ""
            if _is_punct(inner[0]) and before and not before.isspace() and not _is_punct(before):
                findings.append(
                    Finding(
                        file=rel_path,
                        line=pl.line_no,
                        severity="error",
                        rule_id="BOLD_FLANK_COLLISION",
                        message=f"CommonMark bold open-flanking punctuation collision near `{emph_line[max(0, s - 4) : min(len(emph_line), e + 4)]}`.",
                    )
                )
            if _is_punct(inner[-1]) and after and not after.isspace() and not _is_punct(after):
                findings.append(
                    Finding(
                        file=rel_path,
                        line=pl.line_no,
                        severity="error",
                        rule_id="BOLD_FLANK_COLLISION",
                        message=f"CommonMark bold close-flanking punctuation collision near `{emph_line[max(0, s - 4) : min(len(emph_line), e + 4)]}`.",
                    )
                )

        # Replace bold spans with word token `"BOLD"` so adjacent bold spans never fuse
        no_bold = re.sub(r"\*\*[^*\n]+\*\*", "BOLD", emph_line)
        for m in re.finditer(r"(?<!\*)\*([^*\n]+)\*(?!\*)", no_bold):
            if "$" in m.group(0):
                findings.append(
                    Finding(
                        file=rel_path,
                        line=pl.line_no,
                        severity="error",
                        rule_id="ITALIC_WRAPPING_MATH",
                        message=f"Do not wrap `$...$` inside italic `*...*`: `{m.group(0)[:80]}`.",
                    )
                )

    # 4. Duplicate equation tags
    seen_tags: set[str] = set()
    dupes: list[str] = []
    for t in tags:
        if t in seen_tags and t not in dupes:
            dupes.append(t)
        seen_tags.add(t)
    if dupes:
        findings.append(
            Finding(
                file=rel_path,
                line=1,
                severity="error",
                rule_id="DUPLICATE_TAG",
                message=f"Duplicate equation tags: {dupes}.",
            )
        )

    # 5. Local equation cross-references, only when the document defines tags.
    if tags:
        tag_set = set(tags)
        for pl in lexed.prose_lines:
            text = pl.code_masked_space
            for pattern in (_EQ_REF_EN_RE, _EQ_REF_ZH_RE):
                for match in pattern.finditer(text):
                    after = text[match.end() : match.end() + 25]
                    if _EQ_REF_EXTERNAL_PREFIX_RE.match(after):
                        continue
                    clause = re.split(r"[.;。；]", text[match.end() :], maxsplit=1)[0]
                    if _EQ_REF_EXTERNAL_CLAUSE_RE.search(clause):
                        continue
                    number = match.group(1)
                    if number not in tag_set:
                        findings.append(
                            Finding(
                                file=rel_path,
                                line=pl.line_no,
                                severity="error",
                                rule_id="BROKEN_EQ_REF",
                                message=(
                                    f"Equation reference `{match.group(0)}` does not match "
                                    f"any local `\\tag{{...}}` on this page."
                                ),
                            )
                        )

    return findings, tags
