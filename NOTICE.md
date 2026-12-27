# Third-Party Notices and Attribution

`POLARIS` (Provenance-Oriented Literature, Argument, Research, Ideation &
Synthesis) is released under the MIT License (see [LICENSE](./LICENSE)). All
Markdown guidance, schemas, tests, and Python standard-library scripts in this
repository are original MIT-licensed rewrites and additions.

## Methodological Inspirations (Rewritten as Original MIT Prose)

- **`phact-markdown-docs`** (MIT): Inspired the single-pass Markdown lexer,
  KaTeX hygiene checks, clickable citation verification, and spec-to-code
  contract validation architecture.
- **`Research-Paper-Writing-Skills`** (MIT): Inspired paragraph-flow clarity,
  reverse outlining, method-triad decomposition, and falsifiable evaluation
  structure.
- **`PaperSpine`** (MIT): Inspired assertive scientific voice,
  results-as-validation, and figure-as-compressed-argument framing.
- **`good-question`** (MIT, Copyright 2026 Rimagination): Inspired the
  Information Sufficiency Gate, multi-lens problem framing, Platt strong
  inference workflow, kill rules, Editor Desk-Reject Gate, three-bucket
  evidence ledger, and localized Good Question Cards.
- **`good-story`** (MIT, Copyright 2026 Rimagination): Inspired the six-beat
  resolved-tension spine, five-layer conflict priority hierarchy, three-way
  audience contract, source-depth rule, twelve story diagnostics, and Chinese
  anti-Jinglish terminology hygiene.
- **`academic-research-skills`** (CC-BY-NC 4.0, conceptual inspiration only):
  High-level design goals—separating deterministic lint from advisory judgment
  prompts, conserving claim strength during polishing, and auditing common
  AI-assisted failure modes—were addressed independently. Zero text, tables,
  scripts, schemas, or checklists from that CC-BY-NC work are included in this
  repository.
- **`figure-guide`** (CC-BY 4.0, Zhuang Liu Lab @ Princeton University,
  conceptual inspiration only): High-level figure, diagram, plot, and table
  presentation problems were addressed independently as original MIT prose.
  Zero text, checklists, tables, LaTeX macros, scripts, or example assets from
  that guide are copied into this MIT repository.
- **`writing-guide`** (CC-BY 4.0, Zhuang Liu Lab @ Princeton University,
  conceptual inspiration only): High-level manuscript structure, appendix
  governance, uncited-consensus and duplicate-reference hygiene, LLM-disclosure
  checks, and venue-handoff problems were addressed independently as original
  MIT prose. Zero text, checklists, tables, LaTeX macros, scripts, or example
  assets from that guide (or its cited upstream writing guides) are copied into
  this MIT repository.

## External Optional Adapters (Not Vendored)

`POLARIS` contains zero vendored source code, binaries, or model weights from
the optional external tools probed by `polaris doctor --profile research`. Each
optional external tool remains governed strictly by its own upstream license
and terms of use if installed independently by the user:

- **MinerU**: Licensed under Apache License 2.0 with additional commercial
  threshold and online-service attribution terms (`LicenseRef-MinerU-Open-Source-License`).
- **PaperQA2 (`paper-qa`)**: Licensed under Apache License 2.0 (FutureHouse).
- **Graphify (`graphifyy`)**: Licensed under Apache License 2.0 (with
  historical MIT portions).
- **ScanSci PDF (`scansci-pdf`)**: Licensed under MIT. `POLARIS` defaults to
  `legal_only` (`scihub_enabled=false`) and does not endorse or enable grey
  download sources.
- **LightRAG (`lightrag-hku`)**: Licensed under MIT (HKUDS); kept strictly
  external and user-managed.
