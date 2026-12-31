---
name: polaris
description: >-
  Master research-pilot orchestrator for POLARIS (Provenance-Oriented
  Literature, Argument, Research, Ideation & Synthesis). Activate via /polaris
  when a researcher wants an end-to-end creative yet fail-closed scientific
  workflow: question discovery, source-audited domain briefs, legal full-text
  evidence synthesis, machine-checked derivations, code-tracking specs, honest
  story framing, and strict manuscript audit across all STEM disciplines.
license: MIT
---

# POLARIS Research Pilot

`POLARIS` coordinates a dual-engine scientific research loop that separates
**divergent creativity** from **fail-closed reliability gates**. Divergent
artifacts live under `.amc/research/` and may explore bold hypotheses and
cross-field analogies. Governed `docs/` pages (`theory`, `spec`, `manuscript`)
accept only verified citations, falsified derivations, and calibrated claims.

This file is a thin plugin-level orchestrator. Do not load every sibling manual
at once. Route to the active stage skill or dispatch the bundled subagents
(`polaris-diverge`, `polaris-audit`) on demand.

## Closed-Loop Stage Router

| Stage | User intent | Delegate / load | Output artifact & gate |
| --- | --- | --- | --- |
| **Stage 0 — Diverge & Frame** | Rough idea, stuck project, thesis/grant topic, contradiction search | `/polaris-ideate` (or subagent `polaris-diverge`) | `.amc/research/domain-brief.md`, `.amc/research/questions.json` (Good Question Card with rivals, falsifier, 2-week pilot) |
| **Stage 1 — Acquire & Synthesize** | Literature search, PDF download, equation/table extraction, multi-PDF evidence or contradiction check | Installed `scientific-literature` skills; optional adapters probed via `polaris adapter status` or `polaris doctor --profile research` | `.amc/research/evidence.json` (locator-anchored excerpts + `EXTRACTED`/`INFERRED` provenance) |
| **Stage 2 — Derive, Code & Falsify** | First-principles derivation, OTDV check, executable falsification sidecar, spec-to-code/HDL/SPICE contract | `/polaris-compose` (Tracks A & B); optional `/gemini-grok-collab` blind audit | `docs/*.md` (`theory`/`spec`), `.amc/derivations.json` (`falsify-pass`) |
| **Stage 3 — Story, Draft & Audit** | Paper story, figure order, manuscript draft, overclaim audit, citation check, strict lint | `/polaris-compose` (Track C: `story` / `manuscript` / `review`) + `/polaris-audit` (or subagent `polaris-audit`) | `.amc/research/story.md`, `docs/*.md` (`manuscript`), `.amc/citations.json` (`ledger-verified`) |
| **Standalone Audit & Upgrade** | Already-drafted manuscript, report, or codebase needing rigor, correctness, usability, and performance evaluation + upgrade plan | `/polaris-audit` (or subagent `polaris-audit`) | Read-only 4-pillar scorecard, locator-anchored findings, and prioritized `P0`/`P1`/`P2` remediation roadmap |

## Evidence & Adapter Partition (Zero-Bloat Ladder)

Run `polaris adapter status` or `polaris doctor --profile research` (or
`python3 ../polaris-compose/scripts/polaris.py adapter status`) once per project
to inspect available optional adapters. Invoke wrappers as `polaris adapter ...`
(`parse-escalate`, `scansci-queue`, `contracrow`, `code-graph`, `note-graph`).
Keep LightRAG behind `polaris eval-rag`. Core workflows never require any
external adapter. The compose adapter manual is
[adapters-guide.md](../polaris-compose/references/adapters-guide.md).

1. **Discovery**: Prefer installed `scientific-literature` skills
   (`literature-search-openalex`, `literature-search-arxiv`, `pubmed-database`)
   and `/polaris-compose` stdlib `verify-citations --online`.
2. **Download**: Prefer `paper-finder` (legal OA/preprint). Use optional
   `scansci-pdf` only for Chinese databases or institutional WebVPN/CARSI/EZProxy
   entitlements, and **always enforce `download_strategy=legal_only`
   (`scihub_enabled=false`)** with user confirmation before batch downloads.
3. **PDF Parsing**: Default to installed `paper-processing` (page-marked text,
   normalized `[0, 1]` boxes, 300 PPI figures). Escalate to optional external
   `mineru` CLI only for dense LaTeX formulas, scanned/Chinese PDFs, or broken
   tables; keep stable page/block locators and ask before `--remote`.
4. **Pre-Writing Multi-PDF Synthesis & Contradictions**: When 10–200 local PDFs
   are available, optional `paper-qa` (`pqa`, e.g., `contracrow` on explicit
   candidate claims extracted from a seed paper) writes locator-anchored
   candidates to `.amc/research/evidence.json`. Never copy RAG answers directly
   into `## References`.
5. **Code & Note Structure**: `/polaris-compose` Track B remains the sole
   authority for `amc-spec` contracts, signs, units, and VHDL/SPICE/Tcl checks.
   Optional `graphify --code-only` (0 LLM credits) may accelerate call/impact
   tracing (especially Python/C++/Verilog/Fortran/Julia). Opt-in note-graph
   `surprising_connections` may run only on curated parsed Markdown notes (never
   raw PDFs via `pypdf`) with token-cost disclosure and mandatory `INFERRED`
   seed tags.
6. **External Large-Library RAG**: Keep `LightRAG` strictly as an external
   user-managed service (bound to `127.0.0.1` with `LIGHTRAG_API_KEY` and shared
   MinerU parsing) unless a frozen >=200-paper corpus benchmark proves it beats
   the simpler stack.

## Promotion Rules (`.amc/research/` -> Governed `docs/`)

Never promote a divergent draft into a governed `theory`, `spec`, or
`manuscript` page until every applicable gate passes:

- Every bibliographic identifier is verified into `.amc/citations.json` and
  formatted with `/polaris-compose` Springer Nature jump syntax.
- Every attributed claim has a full-text passage locator (`paper-processing`,
  `MinerU`, `evidence.json`, or `citation-checker`).
- Every core theoretical identity passes OTDV (`verify-derivation --strict`) or
  explicitly remains in unnumbered `note` scope.
- Every narrative claim obeys the unified 5-verb strength scale and 3 orthogonal
  qualifiers (`Mechanism`, `Generality`, `Application`) in
  [review.md](../polaris-compose/references/review.md).
- Every `INFERRED` graph bridge or RAG summary stays advisory until backed by a
  primary source or a falsification check.

## Quick Start in Any Project

```bash
polaris research-init --topic "Your Research Topic"
polaris doctor --profile research
polaris adapter status
polaris eval-rag --help
```
