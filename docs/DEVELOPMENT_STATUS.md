# POLARIS Development Status & Agent Handoff

> **Active Repository Root:** `~/.gemini/config/plugins/polaris` (GitHub target: `https://github.com/MajestyV/POLARIS`)  
> **Legacy Predecessor (Frozen v2.x):** `MajestyV/academic-markdown-composer` (synced to cloud as read-only legacy fallback)  
> **Last Updated:** 2026-12-22  
> **Current Release:** `v3.0.0` — **Verified & Grok-Converged (`VERDICT: CONVERGED`)**

This document is the single source of truth for development progress across
sessions. When starting a new session directly inside the `POLARIS` workspace,
read this file first together with `docs/ARCHITECTURE_PLAN_V3.md`.

---

## 1. Completed Milestones

### Milestone A — v1 → v2.1 Reliability Kernel (Migrated from Legacy AMC)

- Single-pass CommonMark + KaTeX lexer, 3-track authoring (`theory`, `spec`,
  `manuscript`), cross-stack `amc-spec` code/HDL/SPICE contracts, and offline
  pure-stdlib CLI linter/fixer (`lint`, `init`, `fix`, `doctor`).
- **Four-layer zero-hallucination Springer Nature citation stack (v3)**:
  - In-text parenthetical clickable jumps `（[FirstAuthor，et al. Year](#ref-X)）`
    and `([FirstAuthor, et al. Year](#ref-X))`, forbidding `<sup>`/`<sub>` and
    requiring ASCII `;` separators for multi-citation groups.
  - Reference list format `[X] [Springer Nature citation](url)` (Markdown) and
    `[X] Springer Nature citation` (plain text via `cite-format --format text`).
  - Offline `.amc/citations.json` ledger, online Crossref/OpenAlex/arXiv
    verifier (`verify-citations --online`), `export-bib`, and Layer-4 claim
    entailment auditing.
- **Red-bordered black-text core equations**:
  - Canonical governing-equation emphasis
    `{\color{#e53935}\boxed{\color{black} ...}} \tag{N}` guarded by
    `RED_BOX_MISSING_BLACK_TEXT`, `TAG_INSIDE_BOXED`, and
    `MATH_THEME_UNSAFE_COLOR`, with multiline display auto-upgrade in `fix`.
- **OTDV machine-checked derivations**:
  - L0 structural DAG, L1 dimensional/taint audit, L2 isolated numeric
    falsification + executable sidecars tracked in `.amc/derivations.json`
    (`falsify-pass`), verified on an end-to-end Latent Atomic Dynamics pilot
    (60/60 ledger-verified citations, 0 errors/0 warnings).

### Milestone B — 8-Repo Audit & Mode B Architecture Synthesis

- Audited 8 candidate repositories (`good-question`, `good-story`, `scansci-pdf`,
  `MinerU`, `pyalex`, `paper-qa`, `graphify`, `LightRAG`) against the installed
  Antigravity `scientific-literature` plugin and AMC core.
- Completed bounded Gemini + Grok (`grok-4.7`, high effort) Mode B debate
  (Round 0 blind critique → source verification → 2 critique rounds → synthesis)
  and archived the full design in `docs/ARCHITECTURE_PLAN_V3.md`.
- Finalized project identity: **`POLARIS`** (**P**rovenance-**O**riented
  **L**iterature, **A**rgument, **R**esearch, **I**deation & **S**ynthesis).

### Milestone C — `POLARIS` v3.0.0 Implementation & Dual-Model Convergence

- **Antigravity Plugin Envelope + Dual-Form Packaging**:
  - `plugin.json` (whitelisted fields only), `assets/logo.svg`, `LICENSE` (MIT),
    `NOTICE.md`, `README.md`, `.gitattributes` (Unix LF), `.gitignore`.
  - Zero-dependency PEP 517 Python package (`pyproject.toml`, `setup.py`,
    `MANIFEST.in`, `polaris_cli/cli.py`, `polaris_cli/installer.py`).
  - Non-editable wheel builds bundle `polaris_cli/_bundle/` (recorded in
    `RECORD` for clean uninstall) and isolate the lint core under
    `polaris_cli._mdspec` (zero top-level `amc_mdspec` namespace pollution).
  - Supports direct zero-`pip` `git clone` into `~/.gemini/config/plugins/polaris`,
    `pip install .` / `pip install -e .`, and `polaris install --mode
    plugin|skills|project --platform antigravity|claude|codex|agents`.
- **3 Skills + 2 Subagents + 1 Scoped Rule**:
  - `/polaris` (`skills/polaris/SKILL.md`): thin master orchestrator.
  - `/polaris-ideate` (`skills/polaris-ideate/`): 100% standalone-copyable
    MIT ideation engine (Information Sufficiency Gate, 9 ideation lenses, Platt
    strong inference, kill rules, Editor Desk-Reject Gate, localized Good
    Question Cards & 2-week pilot, `.amc/research/` evidence ledger).
  - `/polaris-compose` (`skills/polaris-compose/`): 100% standalone-copyable
    MIT reliability kernel (adds `story-framing.md`, unified 5-verb x
    3-orthogonal-qualifier `review.md`, `research_profile.py`, `polaris.py`,
    backward-compatible `amc.py`, and `doctor --profile research` /
    `research-init`).
  - `agents/polaris-diverge.md` & `agents/polaris-audit.md` (`subagent: true`,
    `mainAgent: false`).
  - `rules/epistemic-gates.md` (`trigger: model_decision`; explicitly no
    `always_on` and no `rules/AGENTS.md`).
- **Grok Reverse Code & Architecture Audit (`grok-4.7`, high effort)**:
  - **Round 1** identified 1 High (non-editable `pip install .` payload
    bundling), 4 Medium (host layout discovery for Claude/Codex/project,
    LightRAG omitted/quoted `HOST` + strict gate, real offline ScanSci
    `legal_only` verification, standalone `absorption-map.md` external links),
    and 6 Low findings.
  - All 11 findings fixed and covered by automated regression tests.
  - **Round 2** confirmed 0 High / 0 Medium defects remaining: **`VERDICT:
    CONVERGED`**.

---

## 2. Current Verification Baseline

Run all three gates before any release or PR merge:

```bash
python3 -m unittest discover -s tests
python3 skills/polaris-compose/scripts/polaris.py lint . --tier index --strict --skip-invariants
python3 skills/polaris-compose/scripts/polaris.py doctor --profile research --strict
```

| Check | Verified Result |
| --- | --- |
| Unit test suite (`tests/test_polaris_core.py` + `tests/test_polaris_v3.py`) | `100 / 100 OK` on both bare Python 3.12.3 and Anaconda Python 3.13 (0 skips) |
| Real PEP 517 wheel + non-editable `pip install` + `pip uninstall` + editable `pip install -e .` | Verified in isolated fresh-`HOME` venvs outside clone (`polaris_research-3.0.0-py3-none-any.whl`, ~281 KB) |
| Standalone copied `polaris-compose/` and `polaris-ideate/` full-tree strict lint | `PASS` (0 errors, 0 warnings) |
| Repository Markdown self-lint (`--tier index --strict --skip-invariants`) | `PASS` (0 errors, 0 warnings) |
| Research profile offline gate (`doctor --profile research --strict`) | `ok: True` with zero external adapters installed |

---

## 3. Hard Repository Invariants (Do Not Violate)

1. **Zero third-party runtime dependencies** (`dependencies = []`, Python
   `>=3.10` stdlib only); core `lint` and `doctor --strict` must pass offline.
2. **Pure MIT core**: never vendor Apache-2.0/commercial-threshold ML weights
   (`MinerU`, `paper-qa`, `graphify`, `LightRAG`) or copy verbatim gallery
   checklists/tables.
3. **Standalone portability**: `skills/polaris-compose/` and
   `skills/polaris-ideate/` must each pass `lint <copied_dir> --tier index
   --strict --skip-invariants` when copied completely out of the repository
   (no escaping `../../` relative links inside either skill tree).
4. **Domain neutrality**: zero private project/lab constants in skill docs or
   scripts (`test_scripts_have_zero_forbidden_tokens` enforces this).
5. **Epistemic firewall**: `.amc/research/evidence.json` (`EXTRACTED` /
   `INFERRED` / `AMBIGUOUS` / `UNKNOWN`) is strictly an advisory candidate pool
   and may never write directly into `## References` or `.amc/citations.json`.
6. **Compliance defaults**: `scansci-pdf` must enforce `legal_only`
   (`scihub_enabled=false`), and LightRAG must never bind wide (`0.0.0.0`)
   without authentication.

---

## 4. Next-Phase Roadmap & Backlog

### Immediate Repository Ops (Pending User Go-Ahead)

- [ ] Initialize Git in `~/.gemini/config/plugins/polaris`, create initial
  commit on `main`, and push to `git@github.com:MajestyV/POLARIS.git`.
- [ ] Run an end-to-end `/polaris` pilot on the Latent Atomic Dynamics research
  direction (generating `.amc/research/{domain-brief.md,questions.json,evidence.json,story.md}`
  and stress-testing `evals/v3_pressure_cases.md`).

### v3.1 — Optional External Adapter Wrappers & Bridge Polish

- [ ] Add opt-in external adapter helper commands/guides (never required by
  core) for:
  1. `paper-processing` → `MinerU` escalation ladder with stable
     `doc:{id}/tier:{t}/page:{p}/block:{b}` locators and explicit `--remote`
     consent prompt.
  2. `scansci-pdf` queue-first wrapper strictly locked to `legal_only`.
  3. `paper-qa` (`contracrow`) two-step claim-conditioned contradiction runner
     writing scored excerpts into `.amc/research/evidence.json`.
  4. `graphify --code-only` + `graphify-mcp` advisory accelerator for Track B
     cross-file call/impact analysis (Fortran/Julia/C++/Python/SV), keeping
     POLARIS `amc-spec` as sole authority for contracts and VHDL/SPICE/Tcl.
- [ ] Harden minor residual Low items noted in Grok Round 2 audit:
  - Parse repo `.env` for ScanSci env keys in addition to config files /
    process env, and let `SCANSCI_LEGAL_ONLY=false` override file
    `download_strategy=legal_only`.
  - Narrow `LLM_BINDING` LightRAG marker heuristic if non-LightRAG `.env`
    false positives arise.
  - Narrow `except ImportError` fallback in `polaris_cli/cli.py` to missing
    `polaris_cli._mdspec` only.
- [ ] Apply 1-line fix in sibling `/gemini-grok-collab` bridge
  (`grok_bridge.py`) to avoid passing `--add-dir` together with `--resume` on
  newer `grok` CLI versions.

### v3.2 — Note Graph & Pre-Registered LightRAG Falsifier Gate

- [ ] Enable opt-in `graphify` semantic note graphs strictly over curated
  parsed Markdown notes (never raw PDFs via `pypdf`), stamping cross-community
  bridges `INFERRED` / `AMBIGUOUS`.
- [ ] Run pre-registered `>=200`-paper benchmark (`recall@10`, seeded
  contradiction precision, token cost, p95 latency) comparing `LightRAG`
  (`HOST=127.0.0.1` + `LIGHTRAG_API_KEY` + shared MinerU parse) vs.
  `paper-qa + graphify` before deciding whether to add a LightRAG adapter.
