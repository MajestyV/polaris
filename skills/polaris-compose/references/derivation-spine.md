# Derivation Spine

This manual is the first-principles method for theoretical Markdown across all
STEM fields. A `theory` page records conventions, derives every display
equation from a named predecessor, compares competing closures, and closes
with falsifiers plus a handoff to an executable `spec`. Scratch work may stay
in `note` mode. A governed theory page declares `tier: theory` as described in
[code-tracking-spec.md](./code-tracking-spec.md). Priority-domain conventions,
traps, and venues live in [domain-fluency.md](./domain-fluency.md).

## Upfront Conventions Block

Open every derivation with a conventions block. The machine-readable form uses
`conventions.units_or_domain`, `exact_identities`, `approximations`, and
`failure_regimes`. The prose form repeats the same commitments so a reader can
audit later algebra without opening the JSON fence.

Record, in this order:

1. Units or domain, including dimensionless groups and coordinate charts.
2. Sign, polarity, orientation, and gauge choices, including time direction.
3. Exact identities that later steps may invoke without a new citation.
4. Controlled approximations, each with the small parameter that justifies it.
5. Failure regimes where the identities or closures are not claimed.

These five commitments apply to continuous and discrete dynamics, conservation
laws, fields and circuits, stochastic processes, and symmetries.

### Units and Dimensional Groups

State the unit system and the coordinate chart. Name every dimensionless group
that later algebra will treat as small or large. Keep one energy, length, and
time unit throughout a Boltzmann factor, a Reynolds number, or a normalized
device bias. A common inverse-temperature identity is

$$
\beta = (k_{\mathrm{B}} T)^{-1}
$$

If a later line writes $\beta U$, $U$ must be an energy in the same unit
system as $k_{\mathrm{B}} T$.

### Sign, Polarity, Orientation, and Gauge

Force, current, voltage, score, and time signs must be explicit. The
conservative mechanical convention used on this skill's theory pages is

$$
F = -\nabla U
$$

A page that stores the gradient of $U$ as the force must say so in the
conventions block and in the downstream `signs[]` list. Circuit pages record
passive sign convention or the opposite choice. Stochastic pages record time
orientation and the stochastic integral. Geometric pages record the frame and
the group action.

### Exact Identities versus Controlled Approximations

Name the identities that later steps may invoke: conservation laws, circuit
laws, integration by parts, the continuity equation, or a cited theorem.
Then name each controlled approximation with its small parameter. A finite
step, a linearized constitutive law, a compact-model fit, and a trained
surrogate are approximations, not identities.

### Domain-Specific Conventions

Field-specific traps, limiting cases, and artifacts belong in
[domain-fluency.md](./domain-fluency.md). Open that checklist when the page
needs computational-physics ensembles, generative-model parameterizations,
AI4Science symmetries, semiconductor statistics, VLSI/EDA timing and polarity,
AGI evaluation scope, or the matching conventions of another STEM field.

## Zero-Omission Deductive Spine

Every display equation follows from a preceding definition, an exact identity,
or a verified primary citation. Allowed exact identities include integration by
parts, the continuity equation, Kirchhoff laws, Jensen's inequality, and the
Euler-Lagrange equation. Name the identity in the sentence that introduces the
display.

Do not stack disconnected formulas. If a line cannot be justified from the
previous line, insert the missing definition or stop the derivation.

Mark every transition from an exact identity to a controlled approximation.
Typical transitions include replacing a continuous integral by a finite step,
replacing a field solve by a compact model, and replacing a true operator by a
trained surrogate. Write the small parameter, the discarded term, and the
regime where the remainder is claimed to stay small.

A compact pattern for a justified step is:

1. Restate the current exact object.
2. Name the identity or citation that produces the next object.
3. Display the next object. Wrap only **core governing equations and final
   backbone identities** in a red border with black formula text
   `{\color{#e53935}\boxed{\color{black} ...}} \tag{N}` (keeping intermediate
   algebraic rearrangements unboxed) so readers and developers can immediately
   trace the deductive spine.
4. If an approximation entered, label it and point back to the conventions block.

Citations that support a non-obvious identity must be verified. Never invent a
DOI or an arXiv identifier. Rendering details belong in the KaTeX authoring
manual; this spine only requires that the displayed identity remain readable
and dimensionally consistent.

## Side-by-Side Formulation Comparison

When two closures or algorithms compete, place them in one table before
choosing a default. Compare the governing operator, exactness or bias, scaling,
failure modes, and numerical stability.

| Question | Analytical or compact model | Numerical discretization or TCAD |
| --- | --- | --- |
| Governing operator | Closed-form constitutive or device law | Mesh, timestep, or circuit solve of the parent PDE or DAE |
| Exactness or bias | Exact only inside the fitted regime | Converges as the mesh or step is refined, within model error |
| Scaling | Cheap evaluation; limited geometry coverage | Cost grows with degrees of freedom and bias points |
| Failure modes | Extrapolation outside the fit window | Unresolved layers, stiffness, or poorly chosen boundaries |
| Numerical stability | Sensitive to parameter corners | Sensitive to mesh quality, timestep, and solver tolerances |

| Question | Stochastic dynamics | Deterministic dynamics |
| --- | --- | --- |
| Governing operator | Drift plus noise, or a Monte Carlo kernel | ODE, PDE, or probability-flow velocity |
| Exactness or bias | Recovers the target law under regularity and mixing | Exact in continuous time for the stated vector field |
| Scaling | Many noisy samples; mixing limited by barriers | Fewer deterministic steps; stiff solves possible |
| Failure modes | Discretization bias; poor mixing | Solver error; missed rare events |
| Numerical stability | Step size limited by stiffness and noise scale | Step size limited by stiffness; no diffusion smoothing |

| Question | Conservation built in | Unconstrained surrogate |
| --- | --- | --- |
| Governing operator | Update that preserves mass, charge, energy, or probability | Direct map from inputs to outputs |
| Exactness or bias | Residual stays near zero by construction | Bias appears unless a penalty or projection is added |
| Scaling | Extra structure; sometimes a harder solve | Often cheaper to evaluate |
| Failure modes | Wrong conserved quantity; broken discrete stencil | Drift, leak, or unphysical extrapolation |
| Numerical stability | Sensitive to the discrete conservation identity | Sensitive to training support and normalization |

After the table, state which column the rest of the page will derive, and why
the rejected column fails a stated requirement.

## Limiting-Case and Dimensional Falsifiers

Pair every derivation with concrete sanity checks. A derivation that cannot
survive its own limits is not ready for a `spec` handoff.

Dimensional homogeneity comes first. Every term in a sum must share units.
Every exponent must be dimensionless.

Conservation and circuit laws are falsifiers, not decorations. Check mass,
energy, and charge conservation, KCL and KVL, and probability normalization.
If the continuous dynamics conserves a quantity, the discrete update must
state the residual that measures the error.

Then apply closed-form physical or device limits that the page claims to
contain:

- Zero-noise limit: the stochastic kernel collapses to a deterministic map.
- Equilibrium or zero-bias limit: driven currents or fluxes vanish.
- Low-field or linear-response limit: the constitutive law recovers its slope.
- High-temperature or classical limit: quantum or degenerate corrections fade.
- Single-body or ideal-device limit: many-body or parasitic terms drop out.

Symmetry and invariance checks follow. A claimed rigid-motion, gauge, or
permutation symmetry must move the output by the stated action, within a
declared tolerance.

Numerical falsifiers close the loop with code. Compare an analytic residual
with an automatic-differentiation residual, and compare both with a centered
finite difference, each against a declared absolute or relative tolerance. A
mismatch is a failed derivation or a failed implementation; the theory page
must say which comparison the downstream spec will run.

## Bridge to Executable Specs

Close every `theory` note with a handoff section. The handoff is short and
operational. It lists:

- Derived quantities that the `spec` page must bind as `symbols[]`.
- Sign conventions that the `spec` page must copy into `signs[]`.
- Dimensionless groups and unit choices that later code must not silently rescale.
- Tensor, signal, or port names, axis or bit order, and units that later
  modules consume, recorded as `tensors[]`, `signals[]`, or `ports[]`.
- Acceptance comparisons, including the limiting cases above, that become
  `acceptance[]` gates.

Link the downstream spec by path once it exists. Until then, name the intended
`docs/` file and the modules that will own the update. Theory authority remains
`theory`. Executable authority begins only on a `spec` page whose callables
resolve in the repository.

A theory page that cannot name its symbols, signs, and falsifiers is still a
working note. Keep it in `note` mode until the conventions block and the
handoff are complete.
