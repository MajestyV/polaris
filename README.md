# POLARIS

**P**rovenance-**O**riented **L**iterature, **A**rgument, **R**esearch, **I**deation & **S**ynthesis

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

## One-Step Installation (Windows / macOS / Linux / WSL2)

`POLARIS` has **zero third-party Python dependencies** (Python `>=3.10` stdlib
only) and supports two frictionless install paths:

### Option A — Instant Antigravity Plugin (Zero `pip`, Direct `git clone`)

Clone straight into your Antigravity plugins folder; `plugin.json`, all three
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

## Architecture: Creative Divergence + Fail-Closed Reliability

`POLARIS` resolves the tension between **creative exploration** and **scientific
rigor** by separating **divergent working artifacts** (`.amc/research/`, where
hypotheses, cross-field analogies, and candidate stories are encouraged and
explicitly tagged `EXTRACTED` / `INFERRED` / `UNKNOWN`) from **governed
deliverables** (`docs/`, where promotion requires verified identifiers, full-text
locators, falsified derivations, and calibrated claims).

| Component | Entry / Path | Role | Standalone Skill? |
| --- | --- | --- | --- |
| **Research Pilot** | `/polaris` (`skills/polaris/`) | Thin master orchestrator linking Stages 0 -> 1 -> 2 -> 3 | Yes (plugin orchestrator) |
| **Ideation Engine** | `/polaris-ideate` (`skills/polaris-ideate/`) | Information Sufficiency Gate, 9 ideation lenses, Platt strong inference, kill rules, Editor Desk-Reject Gate, localized Good Question Cards (`好问题卡`) & 2-week pilot | **Yes (100% copyable)** |
| **Reliability Kernel** | `/polaris-compose` (`skills/polaris-compose/`) | OTDV derivations with red-bordered black-text core equations, cross-stack code/HDL/SPICE `amc-spec` contracts, 6-beat story framing, unified 5 x 3 claim-strength review, 4-layer zero-hallucination Springer Nature citations, offline CLI linter/fixer | **Yes (100% copyable)** |
| **Subagents** | `agents/polaris-diverge.md`, `agents/polaris-audit.md` | Parallel divergent exploration vs. read-only adversarial gatekeeping | Bundled in plugin |
| **Scoped Rule** | `rules/epistemic-gates.md` | `trigger: model_decision` epistemic firewall (never `always_on`; zero token bloat in unrelated coding sessions) | Bundled in plugin |

---

## Core Capabilities

- **Zero-Hallucination Citation Stack**: In-text parenthetical jumps
  `（[FirstAuthor，et al. Year](#ref-X)）` / `([FirstAuthor, et al. Year](#ref-X))`
  (no `<sup>`/`<sub>`, ASCII `;` separator), clickable Springer Nature
  references (`--format md` and `--format text`), offline `.amc/citations.json`
  ledger, live Crossref / OpenAlex / arXiv verification, and Layer-4 entailment
  auditing.
- **Red-Bordered Black-Text Core Equations**: Highlights key governing
  equations with `{\color{#e53935}\boxed{\color{black} ...}} \tag{N}` (checked
  by `RED_BOX_MISSING_BLACK_TEXT`, `TAG_INSIDE_BOXED`, and
  `MATH_THEME_UNSAFE_COLOR`, and auto-upgradable via `polaris fix --write`).
- **OTDV Derivation Verification**: Machine-checked DAG (`L0` structure, `L1`
  dimensional/taint audit, `L2` isolated numeric falsification + executable
  sidecars in `.amc/derivations.json`).
- **Unified Claim-Strength Matrix**: Maps narrative framing and adversarial
  review onto one canonical scale—5 evidential verb levels (`suggests` ->
  `causes/proves`) x 3 orthogonal qualifiers (`Mechanism`, `Generality`,
  `Application`).
- **Graceful Optional Research Adapters**: `polaris doctor --profile research`
  probes (never installs) built-in `scientific-literature` skills and optional
  local CLIs (`mineru`, `scansci-pdf` under `legal_only`, `pqa` / `contracrow`,
  `graphify --code-only`, external `lightrag-server`). Core `polaris doctor
  --strict` and `polaris lint --strict` stay 100% green offline with zero
  external tools.

---

## Daily CLI Reference

```bash
# Environment & optional research-adapter readiness (never fails core on missing optional tools)
polaris doctor --strict
polaris doctor --profile research

# Scaffold project-local .amc/research/ workspace
polaris research-init --topic "Latent Atomic Dynamics"

# Scaffold governed theory / spec / manuscript templates or .amc/config.json
polaris init --tier theory --with-derivation --output docs/theory.md
polaris init --config --require-docs-tier --require-verified-citations

# Verify citations (online) and derivations (isolated subprocess + sidecar)
polaris verify-citations docs/theory.md --online --strict
polaris verify-derivation docs/theory.md --exec-sidecar --strict

# Strict offline lint & mechanical auto-fix
polaris lint docs/ --strict --require-verified-citations --require-claim-audit --require-verified-derivations
polaris fix docs/theory.md --write
```

*(Without `pip install`, invoke `python3 skills/polaris-compose/scripts/polaris.py ...` directly on macOS/Linux/WSL2, or `python skills\polaris-compose\scripts\polaris.py ...` on Windows.)*

---

## Verification & Tests

```bash
python3 -m unittest discover -s tests
python3 skills/polaris-compose/scripts/polaris.py lint . --tier index --strict --skip-invariants
```

Attribution and external-adapter license boundaries live in [NOTICE.md](./NOTICE.md) and [absorption-map.md](./skills/polaris-compose/references/absorption-map.md).  
Development progress, audit logs, and the v3.1/v3.2 roadmap are tracked in the repository under `docs/DEVELOPMENT_STATUS.md` and `docs/ARCHITECTURE_PLAN_V3.md`.
