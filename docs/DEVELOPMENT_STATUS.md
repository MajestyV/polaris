# POLARIS Development Status & Agent Handoff

> **Active Repository Root:** `~/.gemini/config/plugins/polaris` (GitHub target: `https://github.com/MajestyV/POLARIS`)  
> **Legacy Predecessor (Frozen v2.x):** `MajestyV/academic-markdown-composer` (synced to cloud as read-only legacy fallback)  
> **Last Updated:** 2026-12-30  
> **Current Status:** `v3.0.0` pushed to `origin/main` (`c8dd9d6`); **v3.1/v3.2 adapters & falsifier harness + visual identity suite + public STEM demo + v3.3 Track C craft + v3.4.0 P0–P2 executable epistemic firewall, `polaris promote`, numeric `results[]` drift binding & `.amc/runs.json` integrated & verified locally (`168/168 OK`)**

This document is the single source of truth for development progress across
sessions. When starting a new session directly inside the `POLARIS` workspace,
read this file first together with `docs/ARCHITECTURE_PLAN_V3.md`.

---

## 1. Completed Milestones

### Milestone A — v1 -> v2.1 Reliability Kernel (Migrated from Legacy AMC)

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
  (Round 0 blind critique -> source verification -> 2 critique rounds -> synthesis)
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
  - `/polaris`, `/polaris-ideate` (standalone MIT), `/polaris-compose`
    (standalone MIT), `polaris-diverge`, `polaris-audit`, and
    `rules/epistemic-gates.md` (`trigger: model_decision`).
- Initialized Git and pushed `v3.0.0` to `origin/main` (`c8dd9d6`).

### Milestone D — v3.1 Hardening, Optional External Adapters & v3.2 Falsifier Harness

Delivered via `/gemini-grok-collab` Mode A (3 implementation batches + Gemini
independent review + 3 rounds of high-effort Grok read-only reverse adversarial
audit):

- **Sibling `/gemini-grok-collab` Bridge Fix**:
  - Patched `~/.gemini/config/skills/gemini-grok-collab/scripts/grok_bridge.py`
    so `--add-dir` is never passed together with `-r` (`--resume`) on newer
    `grok` CLI versions; verified `13/13 OK` in `test_bridge.py`.
- **v3.1 Residual Hardening**:
  - `polaris_cli/cli.py`: narrowed clone fallback from bare `ImportError` to
    `ModuleNotFoundError` for missing `polaris_cli._mdspec` /
    `polaris_cli._mdspec.cli` only.
  - `research_profile.py`: added repo/cwd `.env` parsing for ScanSci keys with
    `config < .env < process env` precedence and fail-closed
    `SCANSCI_LEGAL_ONLY=false` override; narrowed LightRAG `LLM_BINDING`
    detection so generic app `.env` files (`LLM_BINDING` + `PORT`/`HOST`/`LLM_MODEL`)
    do not false-positive without LightRAG markers or binary.
- **v3.1 Optional External Adapter Helpers (`amc_mdspec/adapters.py`, CLI `polaris adapter ...`, `skills/polaris-compose/references/adapters-guide.md`)**:
  1. `parse-escalate` (`paper-processing` -> `MinerU`): objective degradation
     heuristics, stable `doc:{id}/tier:{t}/page:{p}/block:{b}` locators, hard
     `--allow-remote` consent gate, and `EXTRACTED` evidence ingest
     (`citation_eligible: false`).
  2. `scansci-queue` (`scansci-pdf`): queue-first `.amc/research/download-queue.json`
     (`polaris.download_queue/v1`), `--confirm` human gate, strict
     `ALLOWED_SCANSCI_EXTRA_FLAGS` allowlist (blocking value-slot flag
     smuggling, positional extras, `--config`/`-c`, grey-source flags, and
     `-`-prefixed queue identifiers with `--` separator), locked subprocess env,
     and `--emit-safe-config`.
  3. `contracrow` (`paper-qa`): two-step claim-conditioned runner accepting
     explicit claims, plain-text/bulleted/JSON claim files, or workspace claims,
     writing locator-anchored `EXTRACTED` excerpts and downgrading locator-free
     answers to `INFERRED`.
  4. `code-graph` (`graphify --code-only` + `graphify-mcp`): 0-LLM Track B
     impact accelerator partitioning Graphify languages from POLARIS-exclusive
     `amc-spec` contract languages (`VHDL`/`SPICE`/`Tcl`) with read-only
     `graph.json` callable auditing.
- **v3.2 Opt-In Curated Markdown Note Graph & Pre-Registered `>=200`-Paper LightRAG Falsifier (`amc_mdspec/benchmark_v32.py`, CLI `polaris eval-rag`, `evals/v32_lightrag_falsifier_protocol.md`)**:
  - `note-graph`: case-insensitive hard rejection of raw `.pdf` files
    (forbidding `pypdf`), mandatory token-cost disclosure + `--opt-in` gate for
    `graphify`, zero-LLM offline `local-links` mode, and mandatory `INFERRED` /
    `AMBIGUOUS` (`citation_eligible: false`) stamping on every ingested bridge.
  - `eval-rag`: enforces `>=200` unique normalized documents (clamped even if
    `--min-papers` is lowered; path/hash aliases rejected), `>=1` seeded
    contradiction query, shared-parser equivalence (`BLOCKED_PARSER_CONFOUNDED`),
    run completeness (`BLOCKED_INCOMPLETE_RUN`), unconditional LightRAG `.env`
    and posture security checks (`BLOCKED_SECURITY_NONCOMPLIANT`), non-vacuous
    provenance (every cited entry must be `EXTRACTED` with locator), non-vacuous
    cost/token measurement, both-run finite latency completeness, and monotonic
    `SMOKE_TEST_ONLY_NOT_ELIGIBLE_FOR_GATE` stamping under `--smoke-test`.
- **End-to-End Latent Atomic Dynamics Pilot & `evals/v3_pressure_cases.md` Stress Test**:
  - Executed isolated `/polaris` pilot generating valid `.amc/research/{domain-brief.md,questions.json,evidence.json,story.md}` (`doctor --profile research --strict`: `ok: True`), live online Crossref/arXiv citation verification (`8/8 ledger-verified`, catching and fixing a real `arXiv:2210.07237` year mismatch), offline `note-graph --mode local-links` cross-community bridge ingest (`INFERRED`), and Case 5 Chinese firewall manuscript lint (`3/3 ledger-verified`, 0 errors/0 warnings).
  - Executed blind dual-model (Gemini x Grok) Case 4 20-sentence inter-rater
    audit: Round 1 measured `75%` joint agreement (`15/20`), triggering the Case 4
    falsifier and exposing 3 boundary ambiguities in `review.md`; after
    clarifying those 3 general tie-breakers in `skills/polaris-compose/references/review.md`,
    a fresh blind 20-sentence STEM holdout set achieved **`20/20` (`100%`)**
    exact agreement across verb level, orthogonal qualifiers, and verdict.

### Milestone E — v3.3 Track C Visual Craft, Citation/Export Hardening & Pre-Registered Advisory Suite

Delivered via `/gemini-grok-collab` Mode B (2-round blind debate → `CONVERGED`) + Mode A (4 compact batches + Gemini independent diff review + high-effort Grok reverse adversarial code review → `CONVERGED`, all Medium & selected Low findings resolved):

- **P0 — Clean-Room CC-BY 4.0 Provenance (`NOTICE.md`, `absorption-map.md`)**:
  - Recorded conceptual-inspiration-only provenance for Princeton Zhuang Liu Lab's `figure-guide` and `writing-guide` (CC-BY 4.0) with explicit exclusion list and automated license-contamination grep falsifier (`0` hits).
- **P1 / P1b / P4 — Original MIT Visual & Manuscript Craft (`authoring-figures.md`, `SKILL.md`, `domain-fluency.md`, `manuscript.md`, `story-framing.md`, `review.md`, `agents/polaris-audit.md`, `authoring-citations.md`, `code-tracking-spec.md`)**:
  - Added on-demand cross-STEM [authoring-figures.md](../skills/polaris-compose/references/authoring-figures.md) covering scan-first calibrated captions, Layer-1 prohibition on generative text-to-image stand-ins for scientific data, anti-"AI-slop" diagram discipline, code-first provenance and optional multi-layout preview, vector-first plotting and accessible multi-channel encoding, and uncertainty-aware minimal-ink tables.
  - Added cross-STEM venue figure/table cues (Nature, IEEE, APS/AIP/ACS/SIAM, ML/CV) in `domain-fluency.md` keeping Markdown drafts venue-neutral until handoff.
  - Hardened `manuscript.md` with Introduction scope boundary, Conclusion-beyond-Abstract, Appendix governance/synchronization, minimal-diff revision default, LLM-disclosure check, and publication-handoff notes; added visual/generative-data/limitations audit gates in `review.md` and `agents/polaris-audit.md`.
- **P2 / P2b — Deterministic Citation Hygiene, Artifact Provenance & `export-bib` Repair (`citations.py`, `contract.py`, `verify_citations.py`, `__init__.py`)**:
  - Added offline `DUPLICATE_REF_IDENTIFIER` (error) for duplicate normalized DOIs/arXiv IDs and Layer-2 `DUPLICATE_WORK` (warning) for arXiv + matching `published_doi` pairings.
  - Extended optional `artifacts[]` provenance objects (`{path, id?, kind?, source?, claim?}`) with `CONTRACT_MISSING_ARTIFACT_SOURCE` and `manuscript`-tier `kind` validation (`plot|diagram|photo|table`), leaving `spec`-tier paths unaffected without forking a top-level `figures[]` key.
  - Added additive optional `work_type` capture under `amc.citations/v1` (Crossref `message.type`; OpenAlex `raw_type` → `primary_location.source.type`, never work-level `type`), repaired conservative `@inproceedings`/`booktitle` `export-bib` and `cite-format` proceedings formatting preserving full `volume`/`pages`, without silent `published_doi` substitution or silent duplicate drops.
- **P3 — Pre-Registered `--advisory` Suite (`writing.py`, `tests/test_polaris_v33.py`)**:
  - Added 6 opt-in `--advisory` (`severity="warning"`, silent by default) checks: `WRITING_EMPTY_IMAGE_ALT`, `WRITING_CONSENSUS_WITHOUT_CITE` (with parenthesis- and `et al.`-aware sentence splitting), anchored-only `WRITING_FIGURE_REF_MISMATCH`, narrow multiline-comment-safe `WRITING_UNRESOLVED_TODO`, tight `WRITING_TABLE_PRECISION_DRIFT`, and `WRITING_APPENDIX_REF_UNRESOLVED`.
  - Verified against the pre-registered ≥12-document mixed STEM Corpus A (`0.0%` FP per rule, `<5%` gate passed), Corpus B (`100%` recall), POLARIS self-docs (`0` hits), fused-ring demo (`0` hits), and the real-world Latent Atomic Dynamics report (`0` hits).

### Milestone F — v3.4.0 (P0–P2): Identity Sync, Stage-1 Host Contract, Executable Epistemic Firewall & Numeric Result Provenance

Delivered from the third-party Gemini × Grok convergence audit (`CONVERGED`) plus high-effort Grok read-only reverse code review (all 6 High and 13 Medium findings resolved):

- **P0 — External Identity Sync & Stage-1 Host Dependency Contract**:
  - Synchronized version uniformly to `3.4.0` across `plugin.json`, `pyproject.toml`, `polaris_cli/__init__.py`, `assets/badges/version.svg`, `assets/overview-hero.svg`, and `README.md`.
  - Updated `verify_citations.py` HTTP User-Agent to `polaris-research/3.4 (citation-verifier; stdlib)` and `cli.py` docstring while keeping `.amc/` paths and `amc.py` backward-compatible.
  - Added structured `stage1_host_dependencies` reporting in `research_profile.py` and `doctor --profile research` clearly declaring Stage 1 literature search/PDF I/O as a host dependency without failing offline core `doctor --strict`.
- **P1 — Executable Epistemic Firewall (D1 + D2 + D3) & `polaris promote`**:
  - **D1 (`citations.py`)**: Hardened `--require-claim-audit` to require both `Locator` and `Status`/`Verdict` columns (`CLAIM_AUDIT_FAILED`), reject empty/placeholder locators and `unsupported` / `misattributed` / `not supported` / trailing-negation verdicts, handle escaped pipes `\|`, multi-ref `[1], [2]` cells, and Chinese headers, and warn on `provisional` (`CLAIM_AUDIT_PROVISIONAL`).
  - **D2 (`citations.py`, `__init__.py`, `research_profile.py`)**: Compiled the epistemic firewall into offline governed `lint` (`EVIDENCE_FIREWALL_VIOLATION`): blocks advisory tokens (`synthesis:`, `note-graph:`, `graphify:`, `evidence:`, bare `ev-N`) in governed reference targets and Claim Audit locators (without false-positiving on paper titles containing `Evidence:`), fails closed if an existing `.amc/research/evidence.json` is unreadable/invalid, and blocks unverified governed DOIs/arXiv IDs (prefixed or bare) that appear only on `INFERRED`/`AMBIGUOUS`/`UNKNOWN` rows even without `--require-verified-citations` while allowing ledger-verified DOIs (`V4` negative control).
  - **D3 (`research_profile.py`, `citations.py`, `cli.py`)**: Flags abstract-only locators (`#abstract`, `#section:abstract`, `Sec. Abstract`, bare `abstract`) with `LOCATOR_DEPTH_INSUFFICIENT` (failing `doctor --profile research --strict` unless honestly stamped `support: "provisional"`, and failing `lint --strict --require-claim-audit`). Upgraded demo `review.md`, `theory.md`, and `evidence.json` (`ev-5`, `ev-6`) honestly.
  - **`polaris promote` (`promote.py`, `cli.py`)**: Fail-closed promotion bridge selecting only `EXTRACTED` entries with resolvable DOI/arXiv identifiers and explicit full-text locators, atomically buffering per-entry online upserts into `.amc/citations.json`, enforcing repository-root containment on `--ledger` and `--claim-audit-out`, and scaffolding Layer-4 Claim Audit Markdown rows + Springer Nature references.
- **P2 — Numeric Result Provenance Binding (`results[]` Drift) & Stdlib Run Ledger (`.amc/runs.json`)**:
  - Added pure-stdlib run ledger `runs.py` (`polaris.runs/v1`, `polaris record-run`, SHA-256 hashing, duplicate `id` rejection, repo-root containment, and `doctor` validation).
  - Extended `contract.py` `_validate_results` backward-compatibly with optional `sha256`, `run_id`, `json_path` (UTF-8 BOM-safe, dotted/indexed/nested paths), `csv_column` + `csv_row`/`csv_where` (quoted commas & embedded newlines), `expected_value`/`value`, and absolute `tol` (default relative `1e-6` with `1e-9` floor), emitting `CONTRACT_RESULT_DRIFT` on any hash, ledger, extraction, or numeric mismatch.
- **Post-v3.4.0 Enhancements (Tight Reference Layout & Standalone `/polaris-audit` Skill)**:
  - **Tight Line-by-Line Reference Formatting (`citations.py`, `verify_citations.py`, `fixer.py`, `promote.py`, `authoring-citations.md`, `SKILL.md`, demo docs)**:
    - Added `strip_ref_hard_break` supporting universal two trailing spaces (`  `), CommonMark trailing `\`, and `<br>`/`<br/>` without breaking URL/DOI/arXiv extraction or `export-bib`.
    - Added deterministic `REF_LINE_BREAK_MISSING` (error) and `REF_BLANK_LINE_GAP` (error) rules enforcing one reference per line with tight line spacing and zero blank-line paragraph gaps, plus mechanical auto-repair in `polaris fix --write` and tight multi-ref emission in `polaris promote`.
  - **Standalone `/polaris-audit` Skill (`skills/polaris-audit/`, `polaris_cli/installer.py`, `agents/polaris-audit.md`, `skills/polaris/SKILL.md`, `README.md`, `plugin.json`)**:
    - Promoted `polaris-audit` into a standalone, 100% copyable MIT skill evaluating already-formed manuscripts, codebases, and hybrid doc+code targets across four pillars (**Rigor**, **Correctness**, **Usability**, **Performance Evaluation**) and delivering a locator-anchored scorecard plus prioritized `P0`/`P1`/`P2` remediation roadmap.
    - Registered `polaris-audit` in `polaris_cli/installer.py` (`_SKILL_NAMES`) and aligned `agents/polaris-audit.md` and `/polaris` routing.

---

## 2. Current Verification Baseline

Run all three gates before any release or PR merge:

```bash
python3 -m unittest discover -s tests
python3 skills/polaris-compose/scripts/polaris.py lint README.md NOTICE.md skills/ evals/ agents/ rules/ docs/ examples/README.md examples/fused-ring-organic-semiconductors/README.md --tier index --strict --skip-invariants
python3 skills/polaris-compose/scripts/polaris.py doctor --profile research --strict
python3 skills/polaris-compose/scripts/polaris.py lint examples/fused-ring-organic-semiconductors/docs --repo-root examples/fused-ring-organic-semiconductors --strict --require-verified-citations --require-claim-audit --require-verified-derivations
```

| Check | Verified Result |
| --- | --- |
| Unit test suite (`python3 -m unittest discover -s tests`, incl. `test_polaris_v34.py` 12 tests) | `168 / 168 OK` (0 skips; includes v3.3 `<5%` FP falsifier + v3.4 V1–V7/V10/V11 + Grok adversarial edge cases) |
| Sibling `/gemini-grok-collab` bridge tests (`tests/test_bridge.py`) | `13 / 13 OK` (`-r` + `--add-dir` regression verified) |
| Real PEP 517 wheel + non-editable install outside clone | Verified (`adapters.py`, `benchmark_v32.py`, `adapter status`, `eval-rag --help`, host layouts) |
| Standalone copied `polaris-compose/` and `polaris-ideate/` full-tree strict lint | `PASS` (0 errors, 0 warnings; zero escaping `../../` links) |
| Governed repository Markdown self-lint (`--tier index --strict --skip-invariants`) | `PASS` (`28 file(s), 0 error(s), 0 warning(s)`) |
| Public STEM demo strict gates (`examples/fused-ring-organic-semiconductors/`) | `PASS` (`3 file(s), 0 error(s), 0 warning(s)`; 9/9 live DOIs, OTDV L2 `falsify-pass`) |
| Research profile offline gate (`doctor --profile research --strict`) | `ok: True` with zero external adapters installed |
| Case 4 dual-model blind claim-strength audit (`review.md`) | Holdout `20 / 20` (`100%` exact verb + qualifier + verdict agreement) |

---

## 3. Hard Repository Invariants (Do Not Violate)

1. **Zero third-party runtime dependencies** (`dependencies = []`, Python
   `>=3.10` stdlib only); core `lint` and `doctor --strict` must pass offline.
2. **Pure MIT core**: never vendor Apache-2.0/commercial-threshold ML weights
   (`MinerU`, `paper-qa`, `graphify`, `LightRAG`) or copy verbatim gallery
   checklists/tables.
3. **Standalone portability**: `skills/polaris-compose/`, `skills/polaris-ideate/`,
   and `skills/polaris-audit/` must each pass `lint <copied_dir> --tier index
   --strict --skip-invariants` when copied completely out of the repository
   (no escaping `../../` relative links inside any standalone skill tree).
4. **Domain neutrality**: zero private project/lab constants in skill docs or
   scripts (`test_scripts_have_zero_forbidden_tokens` enforces this).
5. **Epistemic firewall**: `.amc/research/evidence.json` (`EXTRACTED` /
   `INFERRED` / `AMBIGUOUS` / `UNKNOWN`) is strictly an advisory candidate pool
   and may never write directly into `## References` or `.amc/citations.json`.
6. **Compliance defaults**: `scansci-pdf` must enforce `legal_only`
   (`scihub_enabled=false`), and LightRAG must never bind wide (`0.0.0.0`)
   without authentication.

---

## 4. Roadmap & Remaining Execution Items

### Completed in This Cycle

- [x] Initialize Git in `~/.gemini/config/plugins/polaris`, create initial
  commit on `main`, and push to `git@github.com:MajestyV/POLARIS.git` (`c8dd9d6`).
- [x] Run an end-to-end `/polaris` pilot on the Latent Atomic Dynamics research
  direction (generating `.amc/research/{domain-brief.md,questions.json,evidence.json,story.md}`
  and stress-testing all 5 cases of `evals/v3_pressure_cases.md`, refining
  `review.md` to 100% holdout inter-rater agreement).
- [x] Add opt-in v3.1 external adapter helper commands/guides (`adapters.py`,
  `polaris adapter ...`, `adapters-guide.md`) for `MinerU`, `scansci-pdf`,
  `paper-qa (contracrow)`, and `graphify --code-only`.
- [x] Harden all 3 Grok Round 2 residual Low items (`.env` ScanSci +
  `SCANSCI_LEGAL_ONLY=false` override, narrowed `LLM_BINDING` LightRAG
  heuristic, narrowed `polaris_cli/cli.py` `ModuleNotFoundError`).
- [x] Apply 1-line fix in sibling `/gemini-grok-collab` bridge (`grok_bridge.py`)
  avoiding `--add-dir` with `--resume`.
- [x] Enable opt-in v3.2 `graphify` curated Markdown note-graph adapter
  (`note-graph`, raw `.pdf` rejected, bridges stamped `INFERRED` / `AMBIGUOUS`)
  and build the pre-registered `>=200`-paper LightRAG falsifier harness
  (`benchmark_v32.py`, `polaris eval-rag`, `evals/v32_lightrag_falsifier_protocol.md`).
- [x] Ship full visual identity & README showcase suite (`assets/`, `119.7 KB`
  total: SW-fade lift-off lockups, black-framed white graphite `assets/logo.svg`,
  offline badges, synced `overview-hero.svg`, v3.1/v3.2 Figure 1, and
  data-driven Figure 2) backed by the public reproducible STEM demo in
  `examples/fused-ring-organic-semiconductors/` (9/9 live-verified Crossref/OpenAlex
  DOIs, OTDV L2 `falsify-pass` with independent FD checks + negative control,
  and pure-stdlib `amc-spec` kernel).
- [x] Ship pure-stdlib interactive epistemic provenance constellation CLI
  (`polaris graph`: `amc_mdspec/graph.py` + `amc_mdspec/graph_ui.py`, `polaris.graph/v1`
  IR, zero-CDN offline single-file HTML with 3-lane constrained layout & XSS
  hardening, loopback-only `127.0.0.1` `--serve` live hot-swap with torn-JSON
  recovery, `--check` firewall invariant gate, `.github/workflows/pages.yml`
  auto-deploy on push without committing HTML bloat, and `tests/test_polaris_graph.py`).

- [x] **v3.4.0 P0–P2 Closure**: Synced version manifests/badges/README to `3.4.0` + `polaris-research/3.4` User-Agent + Stage-1 host dependency contract (`V10`), compiled executable D1/D2/D3 epistemic firewall + `polaris promote` (`V1`–`V6`), and added `results[]` numeric/hash drift binding + `.amc/runs.json` stdlib run ledger (`V7`).

### Pending Next Phase (P3–P5) & External Ops

- [ ] **P3–P5 Submission Delivery & Cross-File Polish**: Venue-neutral `export-tex --body-only` (`natbib` vs `numbered` + `abstract.txt`), `.amc/review/rebuttal.json` reviewer-response worksheet, and scoped `lint docs/ --cross-file` (keeping `adapters.py` and `benchmark_v32.py` frozen).
- [ ] **Live `>=200`-Paper External Benchmark Execution (Requires External Corpus & Installed Backends)**:
  Once a frozen `>=200`-paper shared-MinerU Markdown corpus and local
  `LightRAG` (`HOST=127.0.0.1` + `LIGHTRAG_API_KEY`) + `paper-qa` + `graphify`
  installations are mounted, run `polaris eval-rag --manifest ... --baseline ...
  --candidate ... --strict` to render the empirical Go/No-Go decision on adding
  a LightRAG adapter.
- [ ] **Release Cut (`v3.4.0`)**: Commit, tag `v3.4.0`, and publish release notes on GitHub when requested.
