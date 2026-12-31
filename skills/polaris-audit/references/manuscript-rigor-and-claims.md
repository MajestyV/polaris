# Manuscript Audit Rubric: Rigor, Correctness, Usability & Performance

Use this reference during `manuscript` or `hybrid` audits under `/polaris-audit`
to inspect an existing paper, technical report, thesis chapter, literature
review, or governed theory/manuscript document.

This rubric is read-only. Never silently rewrite claims, signs, units,
equations, or reported numbers. Every finding must cite an exact locator
(section, line number, equation tag, table/figure ID, or artifact path).

---

## Pillar 1: Rigor (严谨性)

### 1.1 Three-Lens Structural Scrutiny

- **Internal Validity**: Identify any single unverified linchpin (one
  derivation step, one code path, one evaluation script, one measurement
  assumption) whose failure collapses the headline claim. Check for plausible
  alternative explanations (compute/budget mismatch, train/test leakage, mixed
  PVT corners, hidden tuning, plotting choices hiding residuals).
- **External Validity**: Check whether claimed generalization matches the
  tested datasets, physical/noise regimes, temperatures, process corners, and
  budgets. One split, one architecture family, or one nominal corner supports a
  scoped claim, not a universal law.
- **Contribution Depth**: Name the exact delta before versus after this work.
  Flag restatements of known identities, rebranding of existing methods, or
  gains that vanish under matched baselines.

### 1.2 Unified Claim-Strength Conservation (5 Verb Levels x 3 Orthogonal Qualifiers)

Audit every major claim across Abstract, Introduction, Results, Captions, and
Discussion against one canonical scale. Dropping a scope caveat or uncertainty
bound is equivalent to upward inflation.

#### Primary Axis: Five-Level Evidential Verb Scale

| Level | Canonical verb family | Minimum evidence required |
| --- | --- | --- |
| **1** | `observes`, `suggests`, `is consistent with` | Direct observation, exploratory trace, descriptive curve fit without a correlation statistic, or unmatched-budget benchmark |
| **2** | `correlates with`, `is associated with` | Explicit statistical association metric or cross-sample regression without out-of-sample prediction or causal intervention |
| **3** | `predicts` | Out-of-sample, held-out, or forward quantitative prediction with error bounds |
| **4** | `improves under a matched setting` | Controlled comparison or ablation at matched budget, split, seeds, or PVT corner |
| **5** | `causes`, `proves` | Controlled causal intervention, rigorous mathematical proof, or falsified physical derivation |

#### Orthogonal Axis: Three Scope Qualifiers

| Qualifier | Meaning | Evidence gate required |
| --- | --- | --- |
| **`Mechanism`** | Explains *how* X produces Y through a specific mediating pathway or physical operator Z | Direct mechanistic readout, causal ablation/intervention on mediator Z, or verified physical derivation of a mediating mechanism (not a pure mathematical convergence theorem or black-box gain) |
| **`Generality`** | Pattern holds across multiple distinct systems, cohorts, datasets, compositions, or physical regimes | Multi-system, multi-cohort, or OOD validation explicitly bounding the tested domain (operating/PVT corners of one device or architecture alone do not satisfy `Generality`) |
| **`Application`** | Result guides practical design, control, synthesis, or policy | Explicit evaluation of realistic operating constraints, deployment cost/area/power/energy trade-offs, or production/clinical feasibility (matching a lab benchmark budget alone does not satisfy `Application`) |

Calibrate overclaims using: `Strong claim + tested scope + evidence basis +
remaining uncertainty`.

### 1.3 Source Depth, Layer-4 Citations & Epistemic Firewall

1. **Source Depth Rule**: Never treat an abstract-only, title-only, or press-
   release reading as full-text verification. Flag unsupported depth as
   `LOCATOR_DEPTH_INSUFFICIENT` or stamp the audit `provisional
   (source-depth-limited)`.
2. **Existence vs. Entailment**: A valid DOI/arXiv record proves only that a
   paper exists; verify passage-level entailment so real papers are never
   misattributed to claims they do not support.
3. **Provenance Firewall**: When `.amc/research/` artifacts exist, verify that
   zero `INFERRED`, `AMBIGUOUS`, or `UNKNOWN` graph bridges or advisory RAG
   outputs leaked into governed citations or unsupported literature-gap claims.
4. **Domain-Brief & Desk-Reject Gate**: Flag literature gaps claimed without
   source-backed retrieval, unfalsifiable problem statements, or missing rival
   explanations.

### 1.4 Visual Integrity, Qualitative Evidence & Seven AI Failure Modes

- **Figure–Caption–Body Alignment**: Data, units, splits/corners, uncertainty
  bars, and table bolding must agree across figure, caption, and prose; caption
  verb strength must not exceed the validated Results interpretation.
- **Generative-Figure Firewall (Critical / P0)**: Reject any undisclosed
  text-to-image or diffusion stand-in for scientific observations, micrographs,
  waveforms, or simulation plots.
- **Qualitative & Failure Evidence**: Appearance-dependent claims must include
  raw/qualitative samples and honest failure cases alongside summary tables.
- **Explicit Limitations & Appendix Sync**: Verify failure boundaries are
  stated openly and every main-text appendix pointer/number matches the
  appendix.
- **Seven AI-Assisted Research Failure Modes**: Check explicitly for (1)
  fabricated identifier/citation, (2) misattributed claim, (3) silent
  approximation, (4) sign or unit drift, (5) unmatched comparison or leaky
  ablation, (6) silent claim-strength inflation, and (7) premature framing
  lock-in.

---

## Pillar 2: Correctness (正确性)

### 2.1 Mathematical & Physical Derivation Audit

- **OTDV Verification Honesty**: Distinguish structural syntax checks
  (`struct-pass`) from independent numeric/physical falsification
  (`falsify-pass` with negative controls). Never treat formatting or DAG syntax
  as mathematical proof.
- **Dimensional Homogeneity**: Every additive term shares units; every argument
  of `exp`, `log`, `sin`, or power series is dimensionless.
- **Sign, Orientation & Gauge Consistency**: Verify force/gradient signs,
  passive circuit sign conventions, time orientation, and coordinate frames stay
  consistent across conventions block, derivations, figures, and code specs.
- **Controlled Approximations & Limiting Cases**: Every approximation must name
  its small parameter, discarded remainder, and breakdown regime. Check limiting
  behaviors (zero-noise, equilibrium/zero-bias, linear-response, classical/high-
  temperature, single-body/ideal limits) and conservation laws.
- **No Toy-to-General Leaps**: Flag 1D or synthetic linear benchmarks restated
  as high-dimensional or general nonlinear theorems.

### 2.2 Empirical, Statistical & Numeric Provenance Audit

- **Fair Baselines & One-to-One Ablations**: Verify compute budget, parameter
  count, training steps, data splits, random seeds, hardware, and PVT corners
  are matched. Confirm every claimed method component has a matching ablation.
- **Uncertainty & Statistical Soundness**: Check seed counts, confidence
  intervals or standard errors, statistical tests where significance is claimed,
  and table bolding consistency (never bold a tie within error bars).
- **Internal & External Numeric Consistency**: Verify numbers match across
  Abstract, Main Text, Tables, Figures, and Appendix. In `hybrid` audits or
  repositories with `.amc/runs.json` / `amc-spec` `results[]`, verify reported
  metrics trace to live logged files with zero numeric or hash drift.

---

## Pillar 3: Usability (可用性)

- **Argument Spine & Paragraph Flow**: Does each section advance one clear
  thesis? Can a busy reviewer reverse-outline the paper from section headings
  and topic sentences without decoding buried implementation details in the
  Introduction?
- **Self-Contained Visuals & Tables**: Are captions scan-ready? Do tables state
  metric directions (`up`/`down`), explicit units, and consistent decimal
  precision without mixing main comparisons and ablations?
- **Terminology, Acronym & Rendering Hygiene**: Are acronyms defined on first
  use? Are formulas cleanly readable without broken KaTeX/LaTeX syntax? In
  Markdown manuscripts, are references formatted cleanly with clickable
  in-text jumps and tightly packed one-reference-per-line layout (hard line
  breaks on non-final lines, no clumped paragraph blobs, no blank-line gaps)?
- **Reproducibility & Handoff Ergonomics**: Can an independent researcher
  reproduce the workflow from documented datasets, splits, hyperparameters,
  seeds, hardware/corner specs, and code/artifact pointers?

---

## Pillar 4: Performance Evaluation (性能评估)

For manuscripts presenting algorithms, models, solvers, hardware, or systems,
audit how performance itself is measured and reported:

- **Cost & Resource Transparency**: Are wall-clock latency, throughput, peak
  memory, FLOPs/MACs, sample efficiency, energy, or VLSI PPA (power,
  performance, area) reported alongside accuracy under explicitly stated
  hardware and precision settings?
- **Matched-Budget Fairness**: Do runtime or efficiency comparisons use the
  same hardware, batch size, precision, compiler/framework settings, and
  warm-up protocol across all baselines?
- **Scaling & Bottleneck Honesty**: Does the manuscript evaluate scaling with
  problem size, resolution, sequence/graph length, or system scale—and identify
  the true bottleneck rather than extrapolating from a single small benchmark?
- **Trade-Off Frontier Clarity**: Are accuracy-vs-cost or quality-vs-latency
  trade-offs plotted or tabulated honestly (including regimes where the
  proposed method is slower or heavier than simpler baselines)?
- **Upgrade Opportunities**: Identify concrete experimental additions (matched
  profiling table, scaling sweep, Pareto plot, ablation of overhead-heavy
  modules) that materially strengthen the paper's empirical standing.
