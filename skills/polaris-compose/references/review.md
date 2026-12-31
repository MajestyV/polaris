# Adversarial Review

This manual is the read-only critique pass for scientific and engineering
Markdown across all STEM fields. Review inspects claims, evidence, and
provenance. Review does not silently rewrite a claim, a sign, or a reported
number. Domain conventions live in [domain-fluency.md](./domain-fluency.md).
Story architecture lives in [story-framing.md](./story-framing.md). Drafting
guidance lives in [manuscript.md](./manuscript.md). Visual, diagram, plot,
table, and vector-export craft lives in
[authoring-figures.md](./authoring-figures.md). Citation rules live in
[authoring-citations.md](./authoring-citations.md). Theory authority lives in
[derivation-spine.md](./derivation-spine.md). Executable authority lives in
[code-tracking-spec.md](./code-tracking-spec.md). Rendering rules live in
[authoring-katex.md](./authoring-katex.md).

Open the draft, any `.amc/research/` artifacts (`domain-brief.md`, `story.md`,
`evidence.json`), the theory page, the spec page, and the saved logs. Produce
findings with locators. Ask the author to authorize any change to claim
strength, scope, or uncertainty. For a full standalone four-pillar audit of an
existing manuscript or codebase (rigor, correctness, usability, and performance
evaluation plus a prioritized `P0`/`P1`/`P2` upgrade roadmap), invoke
`/polaris-audit`.

## Three-Lens Review

Read the central claim through three lenses. Record a finding only when a lens
fails against a locator.

Internal validity asks whether the derivation and the evidence warrant the
central claim. Look for a single unverified linchpin: one identity, one
implementation branch, one RTL path, or one evaluation script whose failure
would collapse the claim. Look for a plausible alternative explanation, such as
a budget mismatch, a leaked feature, a mixed PVT corner, or a plotting choice
that hides a residual.

External validity asks whether claimed generalization matches the tested domain,
the temperature or noise regime, the dataset split, the process corner, and the
compute budget. A result on one split, one noise schedule, one architecture
family, or one nominal corner supports a scoped claim. It does not support an
unbounded claim.

Contribution asks what exact scientific, algorithmic, or engineering delta
exists before versus after this work. Name the prior capability, the new
capability, and the evidence that the delta is real. A restatement of a known
identity, a reimplementation with a new label, or a gain that vanishes under a
matched baseline is a weak contribution.

## Five-Dimension Rejection-Risk Audit

Score the draft on five dimensions. Write one action row per dimension.

| Dimension | Finding | Evidence/Locator | Action (pass / revise / new experiment) |
| --- | --- | --- | --- |
| Contribution depth | Delta is named or still vague | Abstract sentence 3; related-work paragraph | revise |
| Writing and reproducibility clarity | Seeds, splits, corners, and units present or missing | Methods evaluation subsection; config path | revise |
| Empirical or numerical strength | Reported delta traces to logs or does not | Table 1; run log directory | new experiment |
| Evaluation and ablation completeness | Each claimed module has a matching ablation | Table 2 versus method triad | new experiment |
| Method soundness and net value | Gain survives cost and failure-mode report | Figure 3; Discussion boundary | pass |

Replace the example findings with locators from the draft under review. An
action of `pass` still requires a locator. An action of `new experiment` names
the missing comparison, ablation, or stress test.

## Visual Integrity, Qualitative Evidence, and Limitations Audit

Apply these four visual and closing-scope checks alongside the five-dimension
table. Record a finding only against a locator.

1. **Figure–Caption–Body Alignment**: pixels or cells, caption, and body text
   match on data, units, split or corner, and uncertainty. Caption verb
   strength does not exceed the Results-as-Validation `Allowed Interpretation`.
   Table bolding respects reported uncertainty.
2. **Qualitative / Raw Visual Evidence**: claims that depend on visual,
   structural, waveform, or sample appearance include direct qualitative
   examples and honest failure cases alongside summary tables.
3. **Generative-Figure Evidence Firewall (Layer 1)**: the draft contains zero
   undisclosed text-to-image or diffusion stand-ins for experimental
   measurements, micrographs, waveforms, or simulation plots.
4. **Limitations, Failure Boundaries, and Appendix Sync**: explicit
   limitations and failure regimes appear in the closing discussion, and every
   main-text appendix pointer or number remains synchronized with the
   appendix.

## Unified Claim-Strength Conservation (5 Verb Levels x 3 Orthogonal Qualifiers)

During polishing, story framing, or revision, never shift a claim up or down
the evidential scale—or attach an unearned scope qualifier—without explicit
author authorization. POLARIS enforces **one canonical scale** unifying verb
strength and scientific scope so story framing and adversarial review never
drift apart:

### Primary Axis: Five-Level Evidential Verb Scale

| Level | Canonical verb family | Minimum evidence required |
| --- | --- | --- |
| **1** | `observes`, `suggests`, `is consistent with` | Direct observation, exploratory trace, descriptive curve fit without a correlation statistic, or unmatched-budget benchmark |
| **2** | `correlates with`, `is associated with` | Explicit statistical association metric or cross-sample regression without out-of-sample prediction or causal intervention |
| **3** | `predicts` | Out-of-sample, held-out, or forward quantitative prediction with error bounds |
| **4** | `improves under a matched setting` | Controlled comparison or ablation at matched budget, split, seeds, or PVT corner |
| **5** | `causes`, `proves` | Controlled causal intervention, rigorous mathematical proof, or falsified physical derivation |

### Orthogonal Axis: Three Scope Qualifiers (Never Conflated with Verb Level)

Attach any qualifier below **only** when its dedicated evidence gate is met:

| Qualifier | Meaning | Evidence gate required |
| --- | --- | --- |
| **`Mechanism`** | Explains *how* X produces Y through a specific mediating pathway or physical operator Z | Direct mechanistic readout, causal ablation/intervention on mediator Z, or verified physical derivation of a mediating mechanism—not a pure mathematical convergence theorem or black-box comparison |
| **`Generality`** | Pattern holds across multiple distinct systems, cohorts, datasets, compositions, or physical regimes | Multi-system, multi-cohort, or OOD validation explicitly bounding the tested domain—testing operating/PVT corners of a single device or architecture alone does not satisfy `Generality` |
| **`Application`** | Result guides practical design, control, synthesis, or policy | Explicit evaluation of realistic operating constraints, deployment cost/area/power/energy trade-offs, or clinical/production feasibility—matching a lab benchmark budget alone does not satisfy `Application` |

Dropping a scope caveat or uncertainty bound is equivalent to moving up the
scale. Adding an unwarranted hedge that buries verified evidence is a downward
drift. Keep bold claims when the study design, controls, and scope boundaries
directly support them; calibrate overclaims using the pattern
`Strong claim + tested scope + evidence basis + remaining uncertainty`.

When a sentence moves from Results into Discussion, copy the Allowed
Interpretation from the Results-as-Validation table in
[manuscript.md](./manuscript.md). If Discussion needs a stronger verb or an
extra orthogonal qualifier, add evidence first.

## Domain-Brief, Story-Depth & Provenance Firewall Check

When `.amc/research/` artifacts exist alongside a governed draft, audit four
additional promotion gates:

1. **Domain-Brief Alignment**: Did the manuscript's claimed gap, novelty, or
   related-work framing outrun the `Source-backed` rows of
   `.amc/research/domain-brief.md`?
2. **Source Depth**: Was any cited paper's story or comparison evaluated from
   full text (with locators), or only from an abstract?
3. **Provenance Firewall**: Confirm that zero `INFERRED` graph bridges and zero
   unverified RAG prose from `.amc/research/evidence.json` entered
   `## References` without passing `.amc/citations.json` verification.
4. **Derivation Honesty**: Confirm `struct-pass` (DAG syntax only) is never
   presented as mathematical or physical verification (`falsify-pass` /
   `kernel-pass`), and that 1D toy benchmarks are never stated as general
   high-dimensional theorems.

## Layer 4 Claim-Entailment Audit

Layer 4 is mandatory in `review` mode. A verified DOI or arXiv hit in
`.amc/citations.json` only proves bibliographic existence. It does not prove
that the paper supports the attributed claim.

Inspect each substantive citation with Antigravity `citation-checker`, local
PDF locators (`paper-processing` or `MinerU`), `.amc/research/evidence.json`,
or `search_web`. Record a passage, abstract, or table locator that verifies
entailment. If the cited work does not support the sentence, flag the citation
as `misattributed`, `unsupported`, or `over-claimed`.

CLI enforcement of a claim-audit table is opt-in. Enable it with
`--require-claim-audit` or `"require_claim_audit": true` in `.amc/config.json`.

| Ref | Claim in Draft | Locator | Entailment Status |
| --- | --- | --- | --- |
| `#ref-1` | State the attributed claim concisely | Section, page, table, or abstract locator | supported / partial / misattributed / unsupported |

## Seven AI-Assisted Research Failure Modes

Audit the draft explicitly against these seven failure modes before delivery:

1. **Fabricated citation or identifier**: an unverified DOI, arXiv ID, author,
   or year. Repair by verifying against live metadata or removing the claim.
2. **Misattributed claim**: a real paper cited for a statement it does not
   support. Repair by running Layer 4 entailment audit and checking full text.
3. **Silent approximation**: a simplification introduced without naming the
   small parameter, discarded term, and failure regime. Repair by updating the
   conventions block and propagating `approximate` taint.
4. **Sign or unit drift**: a convention flipped between theory, code, or
   manuscript tables. Repair by comparing `signs[]` and `symbols[]` across
   theory and spec pages.
5. **Unmatched comparison or leaky ablation**: a baseline run at lower budget,
   different split, or different corner, or an ablation that drops an unclaimed
   helper. Repair by logging matched-budget runs.
6. **Silent claim-strength inflation**: a verb or orthogonal qualifier upgraded
   between Results, Story framing, and Discussion without new evidence. Repair
   against the unified 5 x 3 scale above.
7. **Premature framing lock-in**: committing to one flattering narrative before
   checking alternative hypotheses, negative results, and domain-brief
   falsifiers. Repair by running `/polaris-ideate` kill rules and recording
   negative controls.

## High-Stakes Cross-Audit

Before approving changes to physical signs, unit conversions, tensor layouts,
signal widths, PVT corners, or numerical tolerances in governed `theory` or
`spec` documents, offer an optional `/gemini-grok-collab` cross-audit. For
final manuscript sign-off, pairing read-only `polaris-audit` with a
fresh-session multi-model audit via `/gemini-grok-collab` catches blind spots
missed in a single pass.
