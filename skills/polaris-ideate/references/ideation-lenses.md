# Divergent Ideation Lenses

Use this reference during Stage 0 of `/polaris-ideate` after passing the
Information Sufficiency Gate. The goal is to generate **5 to 10 genuinely
distinct candidate questions** that challenge hidden assumptions rather than
listing buzzword variations on one method.

Separate four objects before generating candidates:

- **Topic**: a broad area ("ML force fields for electrochemistry").
- **Problem**: a consequential bottleneck or contradiction ("constant-charge
  MLFFs omit grand-canonical electronic response at finite electrode bias").
- **Hypothesis**: a testable causal or structural claim that could be wrong.
- **Project plan**: the engineering schedule used to test the hypothesis.

## Nine High-Leverage Ideation Lenses

Select 3 to 5 lenses that fit the researcher's state. For every generated
candidate, state (a) the sharp question in one sentence and (b) the hidden
assumption or tension it attacks in one sentence.

| Lens | Core trigger question | Typical STEM leverage |
| --- | --- | --- |
| **1. Importance x Tractability** | Which bottleneck both changes field practice and admits a decisive small-scale test? | Avoids trivial safe tweaks and intractable grand visions |
| **2. First-Principles Compatibility** | Which constraints follow from conservation laws or thermodynamics, versus historical modeling conventions? | Calibrates assumptions and bounds; never overrides primary literature evidence or competing hypotheses |
| **3. Assumption Challenge (Problematization)** | What does the mainstream literature treat as fixed, linear, equilibrium, or outside scope? | Exposes silent approximations (e.g., constant diffusion, zero Faradaic current, nominal PVT corner) |
| **4. Strong Inference (Competing Hypotheses)** | Which mutually exclusive mechanisms (H1, H2, H3) explain the same anomaly, and what single observation separates them? | Turns descriptive studies into decisive mechanism tests |
| **5. Boundary Probing** | Under what extreme scale, temperature, noise, corner, or OOD regime does the celebrated method break? | Reveals regime limits where new theory or architecture is required |
| **6. What-Changed Revisiting** | Which old negative result or abandoned physical model deserves re-testing because compute, datasets, or instrumentation changed? | Uncovers neglected high-leverage opportunities |
| **7. Cross-Field Structural Analogy** | What adjacent STEM discipline solves a mathematically isomorphic problem with stronger guarantees? | Transfers proven tools (e.g., statistical mechanics <-> generative sampling, control theory <-> circuit stability); always tag analogies `INFERRED` until verified |
| **8. Simplicity Collapse** | Which multi-stage neural or algorithmic stack collapses to a simpler, tighter baseline once one confounding defect is fixed? | High-impact negative/simplification discoveries |
| **9. Stakeholder Rotation** | Who must trust, verify, manufacture, or deploy this result (theorist, experimentalist, EDA flow, clinician), and what breaks for them? | Grounds abstract novelty in concrete utility |

## Working Rules for Divergent Sessions

1. Do not polish prose or pick a single favorite during divergence.
2. Require at least one **negative-control or simplification candidate** in every
   batch so the researcher sees whether added complexity is truly earned.
3. When a project is stuck or a pilot failed, pivot through **Boundary Probing**
   and **What-Changed Revisiting**: ask what physical or statistical assumption
   the failure just falsified, and whether that falsification is itself a
   stronger discovery than the original plan.
4. Keep first-principles reasoning calibrated as a check on conservation laws,
   dimensions, and boundary regimes — never as an excuse to skip literature
   retrieval or dismiss empirical counter-evidence.
