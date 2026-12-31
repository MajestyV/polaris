<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/polaris-lockup-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="./assets/polaris-lockup-light.svg">
    <img src="./assets/polaris-lockup-light.svg" alt="POLARIS" width="760">
  </picture>
</p>

<p align="center">
  <a href="./plugin.json"><img src="./assets/badges/version.svg" alt="POLARIS v3.4.0" height="24"></a>
  <a href="./LICENSE"><img src="./assets/badges/license.svg" alt="License: MIT" height="24"></a>
  <a href="#one-step-installation-windows--macos--linux--wsl2"><img src="./assets/badges/python.svg" alt="Python >=3.10 stdlib" height="24"></a>
  <a href="#epistemic-provenance--core-capabilities"><img src="./assets/badges/deps.svg" alt="Dependencies: Zero" height="24"></a>
  <a href="#one-step-installation-windows--macos--linux--wsl2"><img src="./assets/badges/platforms.svg" alt="Platforms: Windows, macOS, Linux, WSL2" height="24"></a>
</p>

<p align="center">
  <a href="#overview">Overview</a> &nbsp;·&nbsp;
  <a href="#architecture-creative-divergence--fail-closed-reliability">Architecture</a> &nbsp;·&nbsp;
  <a href="#epistemic-provenance--core-capabilities">Provenance &amp; Capabilities</a> &nbsp;·&nbsp;
  <a href="#reproducible-public-stem-demo">Live Demo</a> &nbsp;·&nbsp;
  <a href="#one-step-installation-windows--macos--linux--wsl2">Installation</a> &nbsp;·&nbsp;
  <a href="#daily-cli-reference">CLI Reference</a> &nbsp;·&nbsp;
  <a href="#verification--tests">Verification</a>
</p>

# POLARIS — Provenance-Oriented Literature, Argument, Research, Ideation & Synthesis

*I Aim at the Stars. -- Wernher von Braun.*

## Overview

<p align="center">
  <img src="./assets/overview-hero.svg" alt="POLARIS Overview: Creative Divergence. Fail-Closed Science. Quickstart CLI, cross-platform support (Windows, macOS, Linux, WSL2), and core reliability architecture." width="100%">
</p>

`POLARIS` is a zero-dependency, cross-platform **scientific research skill suite
and Antigravity plugin** designed to help AI agents conduct **creative yet
fail-closed STEM research**—from problem discovery and literature synthesis to
machine-checked first-principles derivations, spec-to-code/HDL/SPICE contracts,
honest scientific story framing, and zero-hallucination manuscripts.

It is domain-neutral across science and engineering, with priority fluency in
**computational physics**, **generative models**, **AI4Science**,
**semiconductor physics & devices**, **advanced integrated circuits
(VLSI/EDA)**, and **AGI**.

---

## Architecture: Creative Divergence & Fail-Closed Reliability

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/architecture-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="./assets/architecture-light.svg">
    <img src="./assets/architecture-light.svg" alt="Figure 1: Dual-engine architecture of POLARIS separating the divergent .amc/research/ sandbox from fail-closed governed docs/ deliverables via an epistemic firewall, with optional pure-stdlib adapter wrappers and the pre-registered LightRAG falsifier gate." width="100%">
  </picture>
</p>

<p align="center">
  <em>Figure 1: Dual-engine architecture of POLARIS separating the divergent exploration sandbox (<code>.amc/research/</code>) from fail-closed governed deliverables (<code>docs/</code>), enforced by <code>rules/epistemic-gates.md</code> and <code>polaris-audit</code>, alongside optional <code>polaris adapter</code> wrappers and the pre-registered <code>polaris eval-rag</code> gate.</em>
</p>

`POLARIS` resolves the tension between **creative exploration** and **scientific
rigor** by separating **divergent working artifacts** (`.amc/research/`, where
hypotheses, cross-field analogies, and candidate stories are encouraged and
explicitly tagged `EXTRACTED` / `INFERRED` / `AMBIGUOUS` / `UNKNOWN`) from
**governed deliverables** (`docs/`, where promotion requires verified
identifiers, full-text locators, falsified derivations, and calibrated claims).

| Component | Entry / Path | Role | Standalone Skill? |
| --- | --- | --- | --- |
| **Research Pilot** | `/polaris` (`skills/polaris/`) | Thin master orchestrator linking Stages 0 -> 1 -> 2 -> 3 | Yes (plugin orchestrator) |
| **Ideation Engine** | `/polaris-ideate` (`skills/polaris-ideate/`) | Information Sufficiency Gate, 9 ideation lenses, Platt strong inference, kill rules, Editor Desk-Reject Gate, localized Good Question Cards (`好问题卡`) & 2-week pilot | **Yes (100% copyable)** |
| **Reliability Kernel** | `/polaris-compose` (`skills/polaris-compose/`) | OTDV derivations with red-bordered black-text core equations, cross-stack code/HDL/SPICE `amc-spec` contracts, 6-beat story framing, unified 5 x 3 claim-strength review, 4-layer zero-hallucination Springer Nature citations, optional `adapter` / `eval-rag` harnesses, offline CLI linter/fixer | **Yes (100% copyable)** |
| **Audit Engine** | `/polaris-audit` (`skills/polaris-audit/`) | Standalone read-only four-pillar auditor (**Rigor**, **Correctness**, **Usability**, **Performance**) for existing manuscripts and codebases, with locator-anchored findings and prioritized `P0`/`P1`/`P2` remediation roadmaps | **Yes (100% copyable)** |
| **Subagents** | `agents/polaris-diverge.md`, `agents/polaris-audit.md` | Parallel divergent exploration vs. read-only adversarial gatekeeping | Bundled in plugin |
| **Scoped Rule** | `rules/epistemic-gates.md` | `trigger: model_decision` epistemic firewall (never `always_on`; zero token bloat in unrelated coding sessions) | Bundled in plugin |

---

## Epistemic Provenance & Core Capabilities

<p align="center">
  <a href="https://majestyv.github.io/POLARIS/"><img src="./assets/provenance-constellation.svg" alt="Figure 2: Real POLARIS epistemic provenance constellation generated from examples/fused-ring-organic-semiconductors/, tracing EXTRACTED, INFERRED, AMBIGUOUS, and UNKNOWN nodes across the fail-closed gate into 9/9 verified DOIs, OTDV L2 falsify-pass Marcus Eq. (2), and governed docs." width="100%"></a>
</p>

<p align="center">
  <em>Figure 2: Data-driven epistemic provenance constellation generated directly from <a href="./examples/fused-ring-organic-semiconductors/"><code>examples/fused-ring-organic-semiconductors/</code></a> (9/9 live-verified DOIs, OTDV L2 <code>falsify-pass</code>, <code>amc-spec</code> stdlib kernel, and all four tags <code>EXTRACTED</code> / <code>INFERRED</code> / <code>AMBIGUOUS</code> / <code>UNKNOWN</code>).<br>
  <strong>Interactive Explorer:</strong> <a href="https://majestyv.github.io/POLARIS/">Open Live Constellation (GitHub Pages, auto-rebuilt on push)</a> &nbsp;·&nbsp; Local live hot-swap: <code>polaris graph examples/fused-ring-organic-semiconductors --serve</code></em>
</p>

- **Zero-Hallucination Citation Stack & Executable Epistemic Firewall**:
  In-text parenthetical jumps `（[FirstAuthor，et al. Year](#ref-X)）` /
  `([FirstAuthor, et al. Year](#ref-X))` (no `<sup>`/`<sub>`, ASCII `;`
  separator), clickable tight line-by-line Springer Nature journal and
  conference proceedings references (`--format md` and `--format text`;
  hard-break line separation without blank-line gaps enforced via
  `REF_LINE_BREAK_MISSING` / `REF_BLANK_LINE_GAP` and auto-fixed by
  `polaris fix --write`), offline `.amc/citations.json`
  ledger, live Crossref / OpenAlex / arXiv verification, hardened Layer-4
  Claim Audit enforcement (`Locator` + `Status` required; `CLAIM_AUDIT_FAILED`,
  `LOCATOR_DEPTH_INSUFFICIENT`), executable firewall against advisory tokens or
  unverified `INFERRED`/`AMBIGUOUS`/`UNKNOWN` leakage
  (`EVIDENCE_FIREWALL_VIOLATION`), and `polaris promote` to verify eligible
  `EXTRACTED` full-text entries into `.amc/citations.json` and scaffold Claim
  Audit rows.
- **Red-Bordered Black-Text Core Equations**: Highlights key governing
  equations with `{\color{#e53935}\boxed{\color{black} ...}} \tag{N}` (checked
  by `RED_BOX_MISSING_BLACK_TEXT`, `TAG_INSIDE_BOXED`, and
  `MATH_THEME_UNSAFE_COLOR`, and auto-upgradable via `polaris fix --write`).
- **OTDV Derivation Verification & Numeric Result Provenance Binding**:
  Machine-checked DAG (`L0` structure, `L1` dimensional/taint audit, `L2`
  isolated numeric falsification + executable sidecars in
  `.amc/derivations.json`), paired with `amc-spec` `results[]` drift auditing
  (`sha256`, `json_path`/`csv_column`, `expected_value`, `tol`, `run_id` ->
  `CONTRACT_RESULT_DRIFT`) and a lightweight pure-stdlib run ledger
  (`.amc/runs.json` via `polaris record-run`).
- **Unified Claim-Strength Matrix & Manuscript Polish**: Maps narrative framing
  and adversarial review onto one canonical scale—5 evidential verb levels
  (`observes/suggests` -> `causes/proves`) x 3 orthogonal qualifiers
  (`Mechanism`, `Generality`, `Application`)—complemented by opt-in
  `--advisory` manuscript writing, table precision, and figure hygiene audits.
- **Stage-1 Host Dependency Contract & Fail-Closed Optional Adapters**: Stage 1
  literature search and full-text PDF acquisition rely on **host literature
  skills** (such as Antigravity's `scientific-literature` suite or
  user-supplied retrieval tools) rather than bundling a PDF/search stack into
  POLARIS's MIT core. `polaris doctor --profile research` transparently reports
  host literature-skill readiness without failing offline core `doctor --strict`
  or `lint --strict`. Pure-stdlib `polaris adapter` wrappers (`status`,
  `parse-escalate` for MinerU with `--allow-remote`, `scansci-queue` locked to
  `legal_only` + `--confirm`, `contracrow` for claim-conditioned PaperQA,
  `code-graph` for 0-LLM Graphify advisory AST, and `note-graph` for curated
  Markdown only) remain frozen and write strictly to `.amc/research/`
  (`evidence.json` / `download-queue.json`), never `.amc/citations.json` or
  `## References`. External `LightRAG` stays gated behind the pre-registered
  `>=200`-paper `polaris eval-rag` falsifier.

### Reproducible Public STEM Demo

Every node and inspector field in **Figure 2** is generated directly from the
self-contained public demonstration in
[examples/fused-ring-organic-semiconductors/](./examples/fused-ring-organic-semiconductors/)
(**Fused-Ring Molecular Organic Semiconductors**: categories, properties,
deposition methods, applications, and future vision):

- **Divergent `.amc/research/` workspace**: domain brief, graduated Good Question
  Card (`Q1`), advisory `evidence.json` spanning all four provenance tags
  (`EXTRACTED` / `INFERRED` / `AMBIGUOUS` / `UNKNOWN`), and 6-beat `story.md`.
- **Governed `docs/` deliverables**: [review.md](./examples/fused-ring-organic-semiconductors/docs/review.md)
  (9/9 live-verified Crossref/OpenAlex DOIs + Layer-4 claim audit + canonical
  `5 x 3` claim calibration), [theory.md](./examples/fused-ring-organic-semiconductors/docs/theory.md)
  (red-bordered Marcus-Einstein Eq. (2) with OTDV L2 `falsify-pass` + negative
  control), and [spec.md](./examples/fused-ring-organic-semiconductors/docs/spec.md)
  bound to pure-stdlib [marcus_kernel.py](./examples/fused-ring-organic-semiconductors/src/marcus_kernel.py).

```bash
cd examples/fused-ring-organic-semiconductors
python3 ../../skills/polaris-compose/scripts/polaris.py doctor --profile research --strict
python3 ../../skills/polaris-compose/scripts/polaris.py verify-derivation docs/theory.md --exec-sidecar --strict
python3 ../../skills/polaris-compose/scripts/polaris.py lint docs/ --strict --require-verified-citations --require-claim-audit --require-verified-derivations

# Interactive Epistemic Constellation: live local hot-swap (127.0.0.1, ~0.5-1s refresh) or single-file offline export
python3 ../../skills/polaris-compose/scripts/polaris.py graph --serve --open
python3 ../../skills/polaris-compose/scripts/polaris.py graph --out graph.html --check
```

*(On native Windows PowerShell, replace `python3 ../../...` with `python ..\..\skills\polaris-compose\scripts\polaris.py ...`, or invoke `polaris ...` directly after `pip install .`.)*

---

## One-Step Installation (Windows / macOS / Linux / WSL2)

`POLARIS` has **zero third-party Python dependencies** (Python `>=3.10` stdlib
only) and supports two frictionless install paths:

### Option A — Instant Antigravity Plugin (Zero `pip`, Direct `git clone`)

Clone straight into your Antigravity plugins folder; `plugin.json`, all four
slash-command skills, both subagents, and the on-demand rule load automatically:

```bash
# macOS / native Linux / WSL2
git clone https://github.com/MajestyV/POLARIS.git ~/.gemini/config/plugins/polaris
```

```powershell
# Native Windows PowerShell
git clone https://github.com/MajestyV/POLARIS.git "$env:USERPROFILE\.gemini\config\plugins\polaris"
```

### Option B — Standard `pip install` (Adds Global `polaris` CLI + Auto-Install)

Works with either a standard non-editable wheel (`pip install .` or direct `pip install git+https://...`) or an editable checkout (`pip install -e .`), bundling the full plugin and skill payload cleanly:

```bash
git clone https://github.com/MajestyV/POLARIS.git
cd POLARIS
pip install .                          # or `pip install -e .` for local development
polaris install                        # installs Antigravity plugin (default; works from any directory)
# Or install standalone portable skills for other hosts:
# polaris install --mode skills --platform antigravity|claude|codex|agents
# polaris install --mode project       # installs into <repo>/.agents/skills/
```

---

## Daily CLI Reference

```bash
# Environment & optional research-adapter readiness (never fails core on missing optional tools)
polaris doctor --strict
polaris doctor --profile research
polaris adapter status --json

# Scaffold project-local .amc/research/ workspace and promote verified EXTRACTED evidence
polaris research-init --topic "Fused-Ring Organic Semiconductors"
polaris promote --json                                       # offline dry-run preview + Claim Audit scaffold
polaris promote --online --json                              # verify eligible EXTRACTED DOI/arXiv entries into .amc/citations.json

# Record experiment outputs into the stdlib run ledger (.amc/runs.json) for results[] drift checks
polaris record-run --id table1-s42 --path logs/table1.json --command "python3 eval.py --seed 42" --seed 42 --split test

# Optional fail-closed adapter wrappers (dry-run planning / human-gated queue)
polaris adapter parse-escalate paper.pdf --reason dense-math --json
polaris adapter scansci-queue --add 10.1000/example --json   # queues only; download requires --execute --confirm
polaris adapter note-graph notes --mode local-links --json

# Scaffold starter templates for the pre-registered >=200-paper LightRAG falsifier
polaris eval-rag --scaffold-dir evals/rag-templates --json

# Scaffold governed theory / spec / manuscript templates or .amc/config.json
polaris init --tier theory --with-derivation --output docs/theory.md
polaris init --config --require-docs-tier --require-verified-citations

# Verify citations (online) and derivations (isolated subprocess + sidecar)
polaris verify-citations docs/theory.md --online --strict
polaris verify-derivation docs/theory.md --exec-sidecar --strict

# Strict offline lint & mechanical auto-fix
polaris lint docs/ --strict --require-verified-citations --require-claim-audit --require-verified-derivations
polaris fix docs/theory.md --write

# Interactive Epistemic Provenance Constellation (zero-CDN single-file export or live 127.0.0.1 hot-swap)
polaris graph --out graph.html --check
polaris graph --serve --open           # loopback-only live reload (~0.5-1s) as you iterate on .amc/ and docs/
```

*(Without `pip install`, invoke `python3 skills/polaris-compose/scripts/polaris.py ...` directly on macOS/Linux/WSL2, or `python skills\polaris-compose\scripts\polaris.py ...` on Windows.)*

---

## Verification & Tests

```bash
# 1. Full zero-dependency unit, structure, adapter, and wheel regression suite
python3 -m unittest discover -s tests

# 2. Strict repository Markdown & research-profile self-checks (100% offline)
python3 skills/polaris-compose/scripts/polaris.py lint README.md NOTICE.md skills/ evals/ agents/ rules/ docs/ examples/README.md examples/fused-ring-organic-semiconductors/README.md --tier index --strict --skip-invariants
python3 skills/polaris-compose/scripts/polaris.py doctor --profile research --strict

# 3. End-to-end strict gates on the public STEM demo (9/9 verified DOIs + OTDV falsify-pass + amc-spec + graph invariants)
python3 skills/polaris-compose/scripts/polaris.py doctor --profile research --repo-root examples/fused-ring-organic-semiconductors --strict
python3 skills/polaris-compose/scripts/polaris.py verify-derivation examples/fused-ring-organic-semiconductors/docs/theory.md --repo-root examples/fused-ring-organic-semiconductors --exec-sidecar --strict
python3 skills/polaris-compose/scripts/polaris.py lint examples/fused-ring-organic-semiconductors/docs --repo-root examples/fused-ring-organic-semiconductors --strict --require-verified-citations --require-claim-audit --require-verified-derivations
python3 skills/polaris-compose/scripts/polaris.py graph examples/fused-ring-organic-semiconductors --check
```

*(On native Windows PowerShell, use `python` instead of `python3` and `\` path separators, or run `polaris ...` directly after `pip install .`.)*

Attribution and external-adapter license boundaries live in [NOTICE.md](./NOTICE.md) and [absorption-map.md](./skills/polaris-compose/references/absorption-map.md).  
Optional adapter and falsifier contracts live in [adapters-guide.md](./skills/polaris-compose/references/adapters-guide.md) and [v32_lightrag_falsifier_protocol.md](./evals/v32_lightrag_falsifier_protocol.md).  
Development progress, audit logs, and the roadmap are tracked in [DEVELOPMENT_STATUS.md](./docs/DEVELOPMENT_STATUS.md) and [ARCHITECTURE_PLAN_V3.md](./docs/ARCHITECTURE_PLAN_V3.md).
