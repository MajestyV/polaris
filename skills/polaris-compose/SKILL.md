---
name: polaris-compose
description: >-
  Reliability kernel of POLARIS for deriving, structuring, documenting, and
  auditing scientific and engineering Markdown across all STEM fields (priority
  fluency in computational physics, generative models, AI4Science, semiconductor
  physics and devices, VLSI/EDA, and AGI): OTDV verified derivations with
  red-bordered black-text core equations, cross-stack spec-to-code/HDL/SPICE
  docs/ contracts, honest story framing, unified claim-strength review,
  four-layer zero-hallucination Springer Nature citations, and offline stdlib
  CLI QA. Activate via /polaris-compose.
license: MIT
---

# POLARIS Compose

`POLARIS Compose` is the standalone, zero-dependency authoring and verification
kernel of `POLARIS`. Track A records first-principles theory and machine-checked
derivations. Track B maintains spec-to-code and hardware `docs/` contracts for
Python, C/C++/CUDA, Verilog/SystemVerilog, VHDL, SPICE, and Tcl. Track C
frames honest scientific stories, drafts manuscripts, and runs read-only
adversarial reviews.

Read this file first. Open at most one primary mode reference. Open
[domain-fluency.md](./references/domain-fluency.md) as an optional second hop
only when domain-specific conventions, traps, or hardware/EDA checks apply.
Keep everyday scratch work in `note` mode without any JSON fence or extra
manuals.

## Intent-Driven Mode Router

Route from the user request. Ask at most one clarifying question, and only when
two modes remain genuinely ambiguous after reading the prompt.

| Intent | Mode | Primary reference |
| --- | --- | --- |
| Scratch derivation, working identity, short calculation | `note` | none; stay in this file |
| First-principles theory, conventions, OTDV derivation | `theory` | [derivation-spine.md](./references/derivation-spine.md) |
| Repository `docs/`, software, HDL, SPICE, EDA contracts | `code-docs` | [code-tracking-spec.md](./references/code-tracking-spec.md) |
| Story spine, figure sequence, audience contract, abstract framing | `story` | [story-framing.md](./references/story-framing.md) |
| Paper or report draft, method triad, results tables | `manuscript` | [manuscript.md](./references/manuscript.md) |
| Figure, diagram, plot, or table authoring | `figures` / `tables` | [authoring-figures.md](./references/authoring-figures.md) |
| Adversarial audit (in-loop Track C review; for standalone 4-pillar manuscript/code audit + upgrade roadmap, use `/polaris-audit`) | `review` | [review.md](./references/review.md) |
| Lint, verify, promote, record-run, scaffold, doctor, fix, export, research-init | `cli` | this file, then [polaris.py](./scripts/polaris.py) |
| Optional adapters, note-graph, LightRAG falsifier | `adapter` / `eval-rag` | [adapters-guide.md](./references/adapters-guide.md) |

The optional second hop is [domain-fluency.md](./references/domain-fluency.md).
Rendering rules live in [authoring-katex.md](./references/authoring-katex.md).
Citation rules live in [authoring-citations.md](./references/authoring-citations.md).
Figure and table authoring rules live in [authoring-figures.md](./references/authoring-figures.md).

## Core Non-Negotiables

- Keep the skill general across STEM. Hardcoded project or laboratory constants
  stay out of the skill and remain pluggable through `.amc/config.json`.
- Record theory and conventions before code or hardware implementation.
- Apply the four-layer zero-hallucination citation discipline:
  - Never fabricate DOIs, arXiv IDs, authors, years, or claims.
  - Write inline parenthetical citations with NO superscript (`<sup>`) or
    subscript (`<sub>`). Place the comma before `et al.` with a space before
    the year, and separate multiple refs with ASCII `;`. In Markdown drafts,
    link every in-text citation to its end-of-document reference anchor. Exact
    syntax lives in [authoring-citations.md](./references/authoring-citations.md):

```text
Chinese (Markdown):   （[FirstAuthor，et al. Year](#ref-X)）
English (Markdown):   ([FirstAuthor, et al. Year](#ref-X))
Multi-ref (Markdown): （[Simmons，1963](#ref-1); [Dennard，et al. 1974](#ref-2)）
Plain text (non-MD):  （FirstAuthor，et al. Year） / (FirstAuthor, et al. Year)
```

  - End the document under a level-2 References heading (`## References` or
    `## 参考文献`) with Springer Nature entries, **tightly packed one entry per
    line with NO blank lines between entries**:
    - Markdown: `<a id="ref-X"></a>[X] [Springer Nature bibliographic metadata](url)`
      — end every **non-final** consecutive reference line with **two trailing
      spaces (`  `)** (universal Markdown hard line break; CommonMark trailing
      `\` is also accepted) so entries render tightly on separate lines instead
      of collapsing into one paragraph block or adding blank-line gaps
      (`REF_LINE_BREAK_MISSING`, `REF_BLANK_LINE_GAP`; auto-fixed by
      `polaris fix --write`).
    - Non-Markdown plain text: `[X] Springer Nature bibliographic metadata`
  - Verify metadata with `polaris verify-citations --online` (or
    `python3 scripts/polaris.py verify-citations --online`), `search_web`, or
    installed Antigravity `scientific-literature` skills, then format with
    `cite-format --format md|text`. `lint` stays strictly offline and reports
    `citation_metadata:` honestly.
  - Evidence candidate entries in `.amc/research/evidence.json` (from RAG or
    parsers) are advisory only and never substitute for `.amc/citations.json`.
- Highlight core governing equations and final master results with a
  cross-renderer red border and black formula text
  `{\color{#e53935}\boxed{\color{black} ...}} \tag{N}` (keeping `\tag{N}`
  outside `\boxed{...}`, placing `\color{black}` before multi-line environments
  such as `aligned`, and leaving routine intermediate algebra unboxed). See
  [authoring-katex.md](./references/authoring-katex.md) and
  [derivation-spine.md](./references/derivation-spine.md).
- Respect the 5-layer framing hierarchy (`Evidence integrity > Claim
  calibration > Research argument > Narrative arc > Style`) and the unified
  claim-strength matrix (5 verb levels plus 3 orthogonal qualifiers) in
  [review.md](./references/review.md).
- Write UTF-8 with Unix LF (`\n`). Redact secrets. Offer optional
  `/gemini-grok-collab` cross-audit before changing high-stakes signs, units,
  layouts, or tolerances.

## Rule-ID and Reference Routing

| Task or rule IDs | Open this file |
| --- | --- |
| `THEORY_CONVENTIONS_MISSING`, `THEORY_EXECUTABLE_AUTHORITY`, OTDV derivation spine | [derivation-spine.md](./references/derivation-spine.md) |
| Domain conventions, traps, hardware/EDA checks | [domain-fluency.md](./references/domain-fluency.md) |
| `TIER_UNDECLARED`, `SPEC_FIELD_MISSING`, `CONTRACT_*` (including `CONTRACT_RESULT_DRIFT`), `INVALID_RUN_LEDGER`, `SPEC_SIGNS_EMPTY`, `INVALID_TIER`, `DUPLICATE_SPEC_FENCE`, `MERMAID_UNQUOTED_PAREN` | [code-tracking-spec.md](./references/code-tracking-spec.md) |
| `MATH_IN_HEADING`, `BOLD_WRAPPING_MATH`, `NON_ASCII_MATH`, `UNWHITELISTED_KATEX_CMD`, `BARE_VERT`, `NO_BLANK_BEFORE_DISPLAY`, `TAG_INSIDE_BOXED`, `RED_BOX_MISSING_BLACK_TEXT`, `MATH_THEME_UNSAFE_COLOR`, `BROKEN_EQ_REF` | [authoring-katex.md](./references/authoring-katex.md) |
| `CITATION_DEBT`, `REF_*`, `REF_LINE_BREAK_MISSING`, `REF_BLANK_LINE_GAP`, `DOI_MISMATCH`, `ARXIV_MISMATCH`, `BROKEN_REF_JUMP`, `INTEXT_SUB_SUP_FORBIDDEN`, `INTEXT_ETAL_STYLE`, `INTEXT_AUTHOR_MISMATCH`, `INTEXT_YEAR_MISMATCH`, `CITATION_UNVERIFIED`, `CITATION_METADATA_MISMATCH`, `CITATION_RETRACTED`, `CLAIM_AUDIT_MISSING`, `CLAIM_AUDIT_FAILED`, `CLAIM_AUDIT_PROVISIONAL`, `LOCATOR_DEPTH_INSUFFICIENT`, `EVIDENCE_FIREWALL_VIOLATION`, `DUPLICATE_REF_IDENTIFIER`, `DUPLICATE_WORK` | [authoring-citations.md](./references/authoring-citations.md) |
| Figure and table authoring, visual provenance, `CONTRACT_MISSING_ARTIFACT_SOURCE`, `WRITING_EMPTY_IMAGE_ALT`, `WRITING_TABLE_PRECISION_DRIFT` | [authoring-figures.md](./references/authoring-figures.md) |
| Story tension, source depth, audience contract, 12 story diagnostics | [story-framing.md](./references/story-framing.md) |
| `WRITING_*`, manuscript structure, figure-as-argument | [manuscript.md](./references/manuscript.md) |
| Unified claim-strength scale, silent approximation, review pass | [review.md](./references/review.md) |
| License provenance, absorbed sources | [absorption-map.md](./references/absorption-map.md) |
| Optional `adapter` / `eval-rag` commands | [adapters-guide.md](./references/adapters-guide.md) |

## Mandatory Pre-Delivery CLI Gate

Run the gate before delivering governed Markdown. Treat `--strict` as the
default for `docs/` pages. Both `polaris` (after `pip install .` or
`pip install -e .`) and standalone `python3 scripts/polaris.py` (or
backward-compatible `scripts/amc.py`) support every subcommand below:

```bash
# macOS / native Linux / WSL2 (standalone or installed)
python3 scripts/polaris.py doctor --strict
python3 scripts/polaris.py doctor --profile research
python3 scripts/polaris.py promote --json
python3 scripts/polaris.py record-run --id table1-s42 --path logs/table1.json --command "python3 eval.py --seed 42" --seed 42 --split test
python3 scripts/polaris.py adapter status --json
python3 scripts/polaris.py verify-citations path/to/doc.md --online --strict
python3 scripts/polaris.py verify-derivation path/to/theory.md --exec-sidecar --strict
python3 scripts/polaris.py lint path/to/doc.md --strict --require-verified-citations --require-claim-audit --require-verified-derivations
python3 scripts/polaris.py fix path/to/doc.md --dry-run
```

```powershell
# Native Windows PowerShell
python scripts\polaris.py doctor --strict
python scripts\polaris.py doctor --profile research
python scripts\polaris.py adapter status --json
python scripts\polaris.py verify-citations path\to\doc.md --online --strict
python scripts\polaris.py verify-derivation path\to\theory.md --exec-sidecar --strict
python scripts\polaris.py lint path\to\doc.md --strict --require-verified-citations --require-claim-audit --require-verified-derivations
python scripts\polaris.py fix path\to\doc.md --dry-run
```
