# POLARIS Absorption & Provenance Map

This page is a maintenance-only traceability matrix. Daily authoring does not
load it. Open it when auditing license provenance, checking whether a new idea
belongs in the MIT core versus an external optional adapter, or verifying that
all skill prose remains domain-neutral. Repository attribution prose lives in
`NOTICE.md`, and the MIT license text lives in `LICENSE` at the repository root.

`POLARIS` ships original MIT prose, schemas, and pure Python standard-library
scripts. Absorbed sources contributed design problems and methodological
patterns, never copied tables, checklists, or external runtime binaries.

## Source-to-Destination Matrix (v2 Core + v3.0–v3.3 Expansion)

| Source | License & Boundary | Absorbed / Generalized | Excluded (Anti-Bloat / License / Compliance) | Destination in POLARIS |
| --- | --- | --- | --- | --- |
| `phact-markdown-docs` | MIT | Single-pass Markdown lexer; KaTeX and CommonMark QA architecture; clickable citation verification; spec-to-code contract binding | Project-local laboratory, hardware, and physics constants; domain invariant defaults | [authoring-katex.md](./authoring-katex.md), [authoring-citations.md](./authoring-citations.md), [code-tracking-spec.md](./code-tracking-spec.md), [`scripts/polaris.py`](../scripts/polaris.py) |
| `Research-Paper-Writing-Skills` | MIT | Paragraph-flow checks; reverse outlining; method-triad structure; falsifiable evaluation write-ups | Verbatim checklists, source templates, field-specific kits | [manuscript.md](./manuscript.md), [review.md](./review.md) |
| `PaperSpine` | MIT | Assertive scientific prose; results-as-validation; figure-as-argument | Verbatim tables and venue kits | [manuscript.md](./manuscript.md) |
| `academic-research-skills` | CC-BY-NC 4.0, conceptual inspiration only | Independent architectural goals: separate deterministic lint from advisory prompts; conserve claim strength; audit AI-assisted failure modes | Zero text, tables, scripts, schemas, or checklists copied | [review.md](./review.md), advisory writing diagnostics, repository `NOTICE.md` |
| `good-question` | MIT (2026, Rimagination) | Information Sufficiency Gate; 9 divergent ideation lenses; Platt strong inference; kill rules; Editor Desk-Reject Gate; `Source-backed / Inference / Unknown` evidence ledger; localized Good Question Card & 2-week pilot | PowerShell-only validators; Codex/Claude `$skill` syntax; ecology-centric examples; verbatim checklists | Sibling skill `skills/polaris-ideate/SKILL.md` |
| `good-story` | MIT (2026, Rimagination) | 6-beat Resolved Tension spine; 5-layer conflict hierarchy; Audience Contract; Source Depth Rule; 12 story diagnostics; Domain Calibration Packs; Chinese anti-Jinglish localization | Verbatim checklists; duplicate 7-rung scale (mapped orthogonally onto AMC's 5-verb scale in `review.md`) | [story-framing.md](./story-framing.md), [review.md](./review.md) |
| `scansci-pdf` | MIT (2024–2026); default includes grey sources unless `legal_only` is set | Queue-first human-confirmation workflow; systematic search protocol concept | Grey/shadow-library defaults (`fastest` / `scihub_enabled=true`), Tor, browser binaries, vendored code | Optional external adapter documented in `skills/polaris-ideate/references/evidence-gates.md`; `legal_only` verified by `doctor --profile research --strict` |
| `MinerU` | Apache-2.0 + commercial threshold (>100M MAU / \$20M monthly revenue) + online attribution clause | Locator-anchored progressive reading contract (`page`/`block`), privacy consent before `--remote` | Vendored code, ML/VLM/ONNX weights, custom-license contamination of MIT core | Optional external escalation CLI after built-in `paper-processing` |
| `pyalex` | MIT | Already covered by installed `literature-search-openalex` + existing `OPENALEX_API_KEY` support in `verify_citations.py` | Skipped as dependency (zero duplication) | None (skipped) |
| `paper-qa` (PaperQA2) | Apache-2.0 (FutureHouse) | Locator-anchored scored excerpt candidate pool; two-step claim-conditioned contradiction testing (`contracrow`) | Direct citation writing to `## References`, LiteLLM/vector-DB bundling | Optional external adapter feeding `.amc/research/evidence.json` |
| `graphify` | Apache-2.0 (historical portions MIT) | `EXTRACTED` vs `INFERRED` vs `AMBIGUOUS` edge provenance; cross-community surprise seeding; 0-LLM tree-sitter AST code-impact concept | Vendored tree-sitter runtime; raw PDF parsing via `pypdf`; VHDL/SPICE/Tcl replacement | Optional dual-purpose adapter (`--code-only` for Track B acceleration; opt-in curated Markdown note graph) |
| `LightRAG` | MIT (HKUDS); default `HOST=0.0.0.0` unauthenticated | Pre-registered >=200-paper corpus falsifier gate; localhost + API key + shared MinerU parser boundary | Excluded from v3.0–v3.1 core; never bundled as always-on server | External user-managed service only (deferred to v3.2+ falsifier) |
| `figure-guide` | CC-BY 4.0, Zhuang Liu Lab @ Princeton University, conceptual inspiration only | Scan-first figure and table clarity; calibrated self-contained captions; qualitative/raw STEM evidence; Layer-1 prohibition on generative stand-ins for data; anti-web-card single-concept diagram craft; code-first provenance and optional multi-layout preview; vector-first plotting and accessible multi-channel encoding; minimal-ink uncertainty-aware tables; venue-aware caption placement | Verbatim rules and checklists; `examples/` images, HTML/SVG, TeX, and Python scripts; third-party venue style files and LaTeX table macros; hardcoded lab hex/typeface defaults; universal table-captions-below rule; runtime plotting dependencies | [authoring-figures.md](./authoring-figures.md), [manuscript.md](./manuscript.md), [story-framing.md](./story-framing.md), [domain-fluency.md](./domain-fluency.md), [review.md](./review.md), [`contract.py`](../scripts/amc_mdspec/contract.py), [`writing.py`](../scripts/amc_mdspec/writing.py) |
| `writing-guide` | CC-BY 4.0, Zhuang Liu Lab @ Princeton University (with second-hop upstream writing acknowledgements), conceptual inspiration only | Introduction scope boundary; Conclusion-beyond-Abstract discipline; Appendix equal-standard and main-to-appendix sync governance; duplicate bibliographic identifier detection; conservative conference `@inproceedings` BibTeX typing; uncited-consensus, narrow `TODO`/`FIXME`, and tight table-precision advisories; venue LLM-disclosure check; minimal-diff revision discipline and publication-handoff notes | Verbatim checklists and prose; bibliography metadata stripping (dropping volume/pages or non-deterministic scraper workflows); reference-count quotas; universal related-work-at-end and no-subsubsection rules; global exact page-limit filling; cloud-editor sync workflows; social-media dissemination kits; naive STEM-unsafe word bans | [manuscript.md](./manuscript.md), [authoring-citations.md](./authoring-citations.md), [review.md](./review.md), [`citations.py`](../scripts/amc_mdspec/citations.py), [`verify_citations.py`](../scripts/amc_mdspec/verify_citations.py), [`writing.py`](../scripts/amc_mdspec/writing.py) |

## Original MIT Additions in POLARIS v3.3

- Original MIT cross-STEM figure, diagram, plot, and table authoring manual in
  [authoring-figures.md](./authoring-figures.md), including scan-first captions,
  Layer-1 generative-image red lines, anti-web-card diagram craft, vector-first
  handoff heuristics, and uncertainty-aware table highlighting.
- Optional manuscript `artifacts[]` provenance objects (`{path, id?, kind?, source?, claim?}`)
  that bind a rendered figure or table to a version-controlled source path
  (`CONTRACT_MISSING_ARTIFACT_SOURCE`), without adding a top-level `figures[]`
  key and without changing `spec`-tier netlist or STA artifact paths.
- Deterministic bibliography hygiene (`DUPLICATE_REF_IDENTIFIER`,
  `DUPLICATE_WORK`), additive Crossref/OpenAlex `work_type` capture under
  `amc.citations/v1`, and conservative `@inproceedings`/`booktitle` `export-bib`
  repair preserving full `volume` and `pages`.
- Cross-STEM venue figure and table presentation cues in
  [domain-fluency.md](./domain-fluency.md), Track C structural/appendix/handoff
  upgrades in [manuscript.md](./manuscript.md), and visual/generative-data audit
  gates in [review.md](./review.md) and `agents/polaris-audit.md`.
- Intent-router and rule-ID hops from `figures` / `tables` authoring to
  [authoring-figures.md](./authoring-figures.md).

## Original MIT Additions in POLARIS v3.0

- Dual-engine research architecture separating divergent `.amc/research/`
  artifacts from fail-closed governed `docs/` pages.
- Unified 5-verb x 3-orthogonal-qualifier (`Mechanism`, `Generality`,
  `Application`) claim-strength scale in [review.md](./review.md).
- Pure-stdlib `polaris` CLI (`polaris install`, `doctor --profile research`,
  `research-init`, `verify-derivation`, `verify-citations`, `cite-format
  --format md|text`, `export-bib`, `fix`, `lint`).
- Red-bordered black-text core equation standard
  `{\color{#e53935}\boxed{\color{black} ...}} \tag{N}` with `RED_BOX_MISSING_BLACK_TEXT`
  guard and multiline auto-fixer.
- Antigravity plugin envelope (`plugin.json` + 3 portable skills + 2 bundled
  subagents + `trigger: model_decision` rule) with single-repo `git clone`
  installation and zero external Python dependencies.
