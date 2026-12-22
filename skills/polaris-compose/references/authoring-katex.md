# KaTeX, CommonMark, and Mermaid Authoring

This manual is the rule-ID repair guide for rendering. Lint a page with
`amc.py lint` after every formula, heading, or diagram edit. Theory pages
still follow [derivation-spine.md](./derivation-spine.md). Spec pages still
follow [code-tracking-spec.md](./code-tracking-spec.md). Citation jumps live
in [authoring-citations.md](./authoring-citations.md). Domain equation habits
live in [domain-fluency.md](./domain-fluency.md).

Keep every rejected example inside a fenced code block. Live prose on this
page uses only repaired forms.

## Display Block Geometry

A display equation is a column-0 standalone fence. The opening line is
exactly `$$`. The closing line is exactly `$$`. Leave a blank line before the
opening fence and a blank line after the closing fence.

```text
$$
F = -\nabla U
$$
```

`INLINE_DISPLAY` fires when `$$` is indented, inline, or inside a table cell
or a list item. Move the equation out of the table or list and onto its own
column-0 block.

`NO_BLANK_BEFORE_DISPLAY` fires when the opening `$$` has no blank line
above it. `NO_BLANK_AFTER_DISPLAY` fires when the closing `$$` has no blank
line below it.

`EMPTY_DISPLAY_BLOCK` fires when the block contains only whitespace.
`UNCLOSED_DISPLAY_BLOCK` fires when a column-0 `$$` never closes.

`WIDE_DISPLAY_LINE` warns when a display line exceeds 240 characters. Break
the line with an `aligned` environment.

```text
$$
\begin{aligned}
x_{t+1}
&= x_t + \Delta t\, f_{\theta}(x_t, t)
\end{aligned}
$$
```

Equation tags use `\tag{N}` or `\tag{N.N}` with ASCII digits. `TAG_IN_INLINE`
fires when a tag appears in inline math. `NON_STANDARD_TAG` fires for any
other tag text. `TAG_INSIDE_ALIGNED` fires when `\tag{...}` sits inside
`aligned`. Place the tag after `\end{aligned}`. `DUPLICATE_TAG` fires when
the same tag value appears twice on the page.

```text
$$
\begin{aligned}
\hat{y} &= f_{\theta}(x_t)
\end{aligned}
\tag{1}
$$
```

`BROKEN_EQ_REF` checks prose equation cross-references such as `Eq. (1)`,
`Eq. (2.1)`, or `式 (1)` against defined `\tag{...}` labels. The check runs
only when the document defines at least one `\tag{...}`. External citations
are guarded when the same clause attributes the equation to another work,
including an `of` / `in` / `from` continuation or an `et al.` attribution.
Keep any clickable citation example inside a fenced block on this index page.

## Highlighting Core Equations with a Red Border

In long first-principles derivations or complex specs, box only the **key
governing equations and final core results** with a red border so readers and
developers can scan the mathematical spine without getting lost in intermediate
algebra. Leave routine substitutions, negative controls, and auxiliary steps
unboxed.

Use the pure math-mode, cross-renderer red-border with black-text pattern:

```text
$$
{\color{#e53935}\boxed{\color{black}
\begin{aligned}
F &= -\nabla U
\end{aligned}
}} \tag{1}
$$
```

Why this exact syntax is mandatory:

- `{\color{#e53935}\boxed{\color{black} ...}}` sets the `\boxed` border to
  crimson red (`#e53935`) while immediately resetting the inner equation text
  to crisp black (`\color{black}`) across Antigravity KaTeX, VS Code, Obsidian,
  Typora, and GitHub MathJax v3. When exporting to standalone LaTeX
  (`xcolor` + `amsmath`), replace the CSS hex argument with
  `{\color[HTML]{E53935}\boxed{\color{black} ...}} \tag{N}` (or a `\definecolor`
  alias), since LaTeX treats `#` as a macro-parameter token.
- Place `\color{black}` **outside** multi-line environments such as `aligned`,
  `cases`, or `array` (immediately inside `\boxed{...}`, never inside the first
  cell where `&` / `\\` end the cell group and later cells revert to red), and
  keep the outer `{...}` braces so `\tag{N}` stays in default text color rather
  than inheriting red.
- Always reset all inner formula text to black (`\color{black}`) inside a
  red-bordered box without later non-black color switches; omitting
  `\color{black}` or overriding it later inside `\boxed{...}` triggers
  `RED_BOX_MISSING_BLACK_TEXT` (plain all-red boxes are auto-repairable via
  `amc.py fix --write`, while explicit inner color overrides are left for manual
  review). Hardcoded black text is tailored for standard light/white backgrounds
  and paper/PDF exports; viewers using an inverted dark canvas should preview in
  light mode because KaTeX/MathJax reject CSS variables inside `\color{...}`.
- Always place `\tag{N}` **outside** `{\color{#e53935}\boxed{\color{black} ...}}`.
  Putting `\tag{...}` inside `\boxed{...}` triggers `TAG_INSIDE_BOXED` and
  breaks KaTeX parsing; keeping `\tag{N}` outside also leaves the equation
  number in default text color rather than red.
- Never use `\fcolorbox` or `\colorbox` (`UNWHITELISTED_KATEX_CMD`): GitHub
  MathJax blocks them, and KaTeX switches `\fcolorbox` to text mode (breaking
  display math blocks).
- Never use `\color{white}` anywhere in math, or standalone `\color{black}`
  outside a colored `\boxed{...}` (`MATH_THEME_UNSAFE_COLOR`). Reserve
  `\color{black}` strictly for the inner text reset of a red-bordered box.
- Never use `\textcolor{red}{\boxed{...}}` expecting a red border: in KaTeX,
  `\textcolor` leaves the `\boxed` border uncolored while `{\color{#e53935}\boxed{\color{black} ...}}`
  colors only the border red and keeps the math black.

## Official KaTeX Whitelist and Domain Macros

Math on this skill is ASCII. `NON_ASCII_MATH` fires on CJK characters,
en-dashes, or a raw Angstrom sign inside `$...$` or a display block. Move
prose punctuation out of math. Write the Angstrom unit as `\text{\AA}`.
`MATHRM_NONLETTER` fires when `\mathrm{...}` contains a command. Use
`\text{...}` for units and words.

`UNWHITELISTED_KATEX_CMD` fires on a command outside the official whitelist.
`UNMATCHED_BRACE` fires on an unclosed or extra brace. `LEFT_RIGHT_MISMATCH`
fires when `\left` and `\right` counts differ. `BEGIN_END_MISMATCH` fires on
crossed or unclosed environments. `DISALLOWED_ENV` fires on an environment
outside the allowed set.

Allowed environments: `aligned`, `cases`, `array`, `pmatrix`, `bmatrix`,
`vmatrix`, `matrix`, and `gathered`.

Use `array` for a compact piecewise, device, or circuit table, or for a block
matrix:

$$
\begin{array}{cc}
I_{D} & V_{GS} \\
g_{m} & r_{o}
\end{array}
$$

The same whitelist serves physics identities, semiconductor device equations,
circuit transfer functions, and ML or AGI objectives.

Several physics and statistics operators are not native KaTeX macros. The
linter rejects the short forms and hints at `\operatorname{...}`. Always
write the upright operator form. The rejected short forms and the repaired
forms belong in a fenced example:

```text
Rejected: \Tr \tr \erf \erfc \diag \Var \Cov
Repaired: \operatorname{Tr} \operatorname{tr} \operatorname{erf}
          \operatorname{erfc} \operatorname{diag} \operatorname{Var}
          \operatorname{Cov}
Rejected unit: \mathrm{\AA}
Repaired unit: \text{\AA}
```

Supported domain macros include Dirac bra-ket forms `\bra`, `\ket`,
`\braket`, `\Bra`, `\Ket`, and `\Braket`; definition relations `\coloneqq`,
`\eqqcolon`, and `\triangleq`; and tensor or operator symbols `\bigoplus`,
`\bigotimes`, `\bigodot`, `\odot`, `\hslash`, `\rightleftharpoons`,
`\longmapsto`, `\dddot`, `\bm`, `\argmin`, and `\argmax`.

Cross-renderer portability: `\argmin` and `\argmax` pass in Antigravity
KaTeX. If the same notes will be shared to GitHub MathJax, Obsidian MathJax,
or plain LaTeX, prefer `\arg\min`, `\arg\max`, `\boldsymbol`, and
`\operatorname{...}`. Reserve `\operatorname*` for display blocks. An inline
star is banned by `BARE_STAR_INLINE`.

A repaired display that uses the upright trace and the Angstrom text form:

$$
\operatorname{Tr}(\rho) = 1,\qquad d = 1.5\,\text{\AA}
$$

## Inline Math and Emphasis Boundaries

Inline math is a short span on a prose line. Keep the span at most 110
characters. `OVERLONG_INLINE_MATH` fires above that length; promote the span
to a standalone display block.

`BARE_STAR_INLINE` fires on a bare `*` inside inline math. Write
`^{\ast}` instead. `BARE_PRIME` fires on a bare apostrophe in inline or
display math. Write `^{\prime}` instead. `BARE_VERT` fires on a bare `|`
inside inline math. Write `\vert`, `\lvert ... \rvert`, or `\mid`.
`IINT_INLINE` fires on `\iint` in inline math; promote the integral to a
display block.

`DOUBLE_SUPERSCRIPT` fires on stacked superscripts such as `x^{2}^{3}`.
Group the scripts. `HTML_LIKE_IN_MATH` fires on `<` immediately followed by
a letter. Write `I < J` with spaces.

`MATH_IN_HEADING` fires when a heading contains `$`. Keep headings free of
math. `ODD_DOLLAR` fires when a prose line has an odd number of unescaped
`$` delimiters. `SPACE_INSIDE_INLINE_MATH` fires on a leading or trailing
space inside `$...$`. `ASCII_ALNUM_TOUCHING_DOLLAR` fires when an ASCII
letter or digit touches a `$` delimiter. Leave a space or punctuation
between a word and the opening `$`.

`BOLD_WRAPPING_MATH` fires when `$...$` sits inside `**...**`.
`ITALIC_WRAPPING_MATH` fires when `$...$` sits inside `*...*`. Place the
math outside the emphasis markers. `BOLD_FLANK_COLLISION` fires when a bold
span opens or closes on punctuation that CommonMark cannot flank, including
CJK bold collisions. Keep bold markers on word characters, and keep a space
between CJK text and a bold span when punctuation would otherwise collide.

## Mechanical Auto-Fix

`amc.py fix` applies strictly mechanical repairs. The default mode is
`--dry-run`, which reports proposed changes and leaves the file untouched.
`--write` applies the repairs. The fixer can repair CRLF endings,
`\mathrm{\AA}`, non-native KaTeX operator macros, bare primes, all-red
`{\color{#e53935}\boxed{...}}` core equations missing inner `\color{black}`
(`RED_BOX_MISSING_BLACK_TEXT`), Mermaid labels with unquoted parentheses,
forbidden `<sup>`/`<sub>` wrappers around in-text citations, and legacy
`Author et al., Year` citation comma order. It never
edits fenced code other than Mermaid quoting, inline code, escaped `\$`, DOIs,
arXiv identifiers, or general prose wording. `--style-refs` is opt-in and
converts numeric page-range hyphens to en dashes only inside a level-2
References section.

## Mermaid Quoting and Repair Table

`MERMAID_UNQUOTED_PAREN` warns when a Mermaid node or subgraph label contains
unquoted parentheses. Quote the label as `id["Label (info)"]`. Keep diagram
identifiers ASCII. A repaired overview:

```mermaid
flowchart LR
  n1["Model (v2)"] --> n2["Verification gate"]
```

Use the table below as a before-to-after repair list. Every before cell is
rejected. Every after cell is the form this skill accepts.

| Rule ID | Before | After |
| --- | --- | --- |
| `INLINE_DISPLAY` | `$$ x = 1 $$` on a prose line | column-0 `$$` block with blank lines |
| `NO_BLANK_BEFORE_DISPLAY` | prose immediately above `$$` | blank line, then `$$` |
| `BARE_PRIME` | `$x'$` | `$x^{\prime}$` |
| `BARE_VERT` | `$|x|$` | `$\lvert x \rvert$` |
| `BARE_STAR_INLINE` | `$x^*$` | `$x^{\ast}$` |
| `UNWHITELISTED_KATEX_CMD` | short non-native operator macros | `\operatorname{Tr}` and kin |
| `MATHRM_NONLETTER` | unit written with `\mathrm` plus a command | `1.5\,\text{\AA}` |
| `MATH_IN_HEADING` | heading that contains `$...$` | heading in plain words |
| `BOLD_WRAPPING_MATH` | bold markers around `$...$` | math outside the bold span |
| `MERMAID_UNQUOTED_PAREN` | `n1[Model (v2)]` | `n1["Model (v2)"]` |
| `TAG_INSIDE_ALIGNED` | `\tag{1}` inside `aligned` | `\tag{1}` after `\end{aligned}` |
| `TAG_INSIDE_BOXED` | `\tag{1}` inside `\boxed{...}` | `{\color{#e53935}\boxed{\color{black} ...}} \tag{1}` |
| `RED_BOX_MISSING_BLACK_TEXT` | `{\color{#e53935}\boxed{...}}` (all-red text) | `{\color{#e53935}\boxed{\color{black} ...}}` |
| `MATH_THEME_UNSAFE_COLOR` | `\color{white}` anywhere, or standalone `\color{black}` outside colored `\boxed{...}` | `{\color{#e53935}\boxed{\color{black} ...}}` |
| `DISALLOWED_ENV` | `\begin{equation}` | `\begin{array}{cc}` or another allowed environment |
| `BROKEN_EQ_REF` | prose `Eq. (2)` while only `\tag{1}` exists | prose `Eq. (1)` matching a local tag |

After each repair, rerun `amc.py lint` in `--strict` mode. A remaining
warning fails the delivery gate.
