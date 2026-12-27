# Domain Fluency Checklist

This on-demand second-hop checklist complements the domain-neutral spine in
[derivation-spine.md](./derivation-spine.md) and the executable contract in
[code-tracking-spec.md](./code-tracking-spec.md). Load it only when a page
needs field-specific conventions, silent-approximation traps, hardware or EDA
checks, or venue cues. The skill ships with no laboratory, process, or model
constants. Bind those values in the repository through `.amc/config.json` and
the local `docs/` pages that own them.

The six priority domains below receive first-class fluency. The same
discipline extends to every other STEM field.

## Six Priority Domains

Each subsection uses the same six lenses: core conventions and units, silent
approximation traps, limiting-case falsifiers, typical code or hardware
artifacts, canonical venues, and review red flags.

### Computational Physics

Core conventions and units: declare SI, atomic, or natural units before any
display equation. A common inverse-temperature definition is
$\beta = (k_{\mathrm{B}} T)^{-1}$. Conservative mechanics uses
$F = -\nabla U$ unless the conventions block records the opposite storage.
Periodic boxes need minimum-image distance, wrapped versus unwrapped
coordinates, and a stated lattice-vector rule.

Silent approximation traps: mixing unit systems inside one Boltzmann factor;
treating a non-symplectic integrator as energy-conserving; ignoring stiffness
or a CFL restriction; reporting a finite-size estimator as a thermodynamic
limit.

Limiting-case falsifiers: finite-size scaling, zero-temperature and
high-temperature limits, single-body reduction, and a recovered closed-form
energy or force on a known potential.

Typical code artifacts: Python, C++, CUDA, or Fortran solvers; trajectory and
energy logs; `symbols[]` for $\beta$, cutoffs, and timesteps; `acceptance[]`
residuals for conservation and force matching.

Canonical venues: *PRL*, *PRX*, *PRB*, *JCP*, *J. Comput. Phys.*, *SIAM*.

Review red flags: unsigned force, undeclared ensemble, missing error bars on
a stochastic estimator, or a continuum claim from one box size.

### Generative Models

Core conventions and units: declare Ito versus Stratonovich calculus, forward
versus reverse time, and whether the network predicts score, noise, or
velocity. Record whether the page minimizes $\operatorname{KL}(q \Vert p)$ or
$\operatorname{KL}(p \Vert q)$.

Silent approximation traps: equating a noise network to the score without the
noise-scale map; reversing time without rewriting the drift; comparing
likelihoods after unmatched discretizations or network evaluations.

Limiting-case falsifiers: Gaussian closed-form score, zero-noise collapse to a
deterministic map, and a continuous-time identity recovered as the step shrinks.

Typical code artifacts: PyTorch or JAX samplers; schedule tensors; NFE and
seed logs; `tensors[]` for state, time, and score layouts.

Canonical venues: *NeurIPS*, *ICML*, *ICLR*, *JMLR*.

Review red flags: unmatched NFE, hidden prompt or checkpoint leakage, or a
likelihood claim from a biased discrete sampler.

### AI4Science

Core conventions and units: declare $E(3)$ or $SE(3)$ action, parity, and
chirality before the network. State the coordinate frame and how
canonicalization breaks ties.

Silent approximation traps: frame-canonicalization discontinuities; treating a
direct non-conservative force head as energy-conserving; leaking polymorphs or
near-duplicate geometries across the split.

Limiting-case falsifiers: rigid-motion equivariance within a stated tolerance,
energy-force consistency by automatic differentiation, and rollout or
temperature stress tests outside the training support.

Typical code artifacts: PyTorch, JAX, or CUDA models plus DFT or MD datasets;
geometry hashes; `tensors[]` for coordinates and species; `results[]` paths.

Canonical venues: *Nat. Comput. Sci.*, *Nat. Mach. Intell.*, *JCTC*,
*Nat. Mater.*, *Sci. Adv.*

Review red flags: claimed conservation without a residual, chirality collapse,
or an out-of-distribution gain measured on leaked geometries.

### Semiconductor Physics and Devices

Core conventions and units: declare electron and hole signs, current
direction, band alignment, Fermi level, and vacuum reference. State Boltzmann
versus Fermi-Dirac statistics.

Silent approximation traps: using a non-degenerate mobility model in a
degenerate contact; treating drift-diffusion as valid under ballistic,
tunneling, or quantum-confinement transport; ignoring interface traps or
self-heating.

Limiting-case falsifiers: equilibrium or zero-bias current, low-field linear
response, high-temperature classical recovery, and a long-channel or
single-carrier reduction.

Typical code artifacts: TCAD decks, SPICE compact models in `.sp`, `.scs`, or
Verilog-A, plus `ports[]` for bias and current terminals.

Canonical venues: *IEDM*, *IEEE TED*, *IEEE EDL*, *J. Appl. Phys.*,
*Appl. Phys. Lett.*, *Nat. Electron.*

Review red flags: unsigned terminal current, mixed vacuum and Fermi
references, or a quantum-confinement claim from a classical compact model.

### Advanced Integrated Circuits (VLSI and EDA)

Core conventions and units: declare voltage, current, KCL, KVL, and port
polarity. Synchronous logic needs the clock domain, active edge, reset
polarity, and bit order `[MSB:LSB]`.

Silent approximation traps: quoting pre-synthesis numbers as post-layout
results; mixing PVT corners; ignoring setup or hold slack, IR drop,
electromigration, or parasitics; comparing PPA without matched node, corner,
and utilization.

Limiting-case falsifiers: idle or reset-state outputs, combinational KCL/KVL
on an extracted netlist, and STA slack that remains non-negative at the claimed
corner.

Typical code artifacts: RTL in `.sv`, `.v`, or `.vhd`; SPICE netlists; Tcl
`.tcl` flows; `signals[]`, `ports[]`, and `artifacts[]` for constraints, PDK
metadata, and STA reports.

Canonical venues: *ISSCC*, *VLSI*, *DAC*, *ICCAD*, *DATE*, *IEEE JSSC*,
*IEEE TCAD*, *ISCA*, *MICRO*.

Review red flags: unmatched corner, missing reset contract, or a power claim
without a stated activity and voltage.

### Artificial General Intelligence (AGI)

Core conventions and units: separate capability, alignment, and
generalization scope. Record scaling-law variables, compute-optimal FLOPs, and
token budgets before any headline metric.

Silent approximation traps: benchmark contamination; prompt or scaffold
leakage; reporting one decoding seed as a stable capability; treating an RLHF
or verifier reward as the true objective.

Limiting-case falsifiers: held-out contamination probes, seed and pass@k
variance, compute-matched baselines, and a reward-hacking or evaluation-gaming
stress test.

Typical code artifacts: Python or CUDA training and evaluation harnesses plus
`results[]` provenance for checkpoints, prompts, and metric logs.

Canonical venues: *NeurIPS*, *ICML*, *ICLR*, *ACL*, *AAAI*,
*Nat. Mach. Intell.*

Review red flags: leaked evaluation items, unmatched scaffolds, or an
alignment claim inferred only from a capability score.

## Venue Figure and Table Presentation Cues

POLARIS Markdown drafts remain venue-neutral. Apply venue-specific font,
column-width, and caption-position rules at publication handoff. The table
below records cross-STEM variance. No single venue is a global default.
Authoring craft for figures and tables lives in
[authoring-figures.md](./authoring-figures.md).

| Venue family | Table caption | Figure caption | Typography and layout cues |
| --- | --- | --- | --- |
| Nature family (*Nature*, *Nat. Comput. Sci.*, *Nat. Mach. Intell.*, *Nat. Mater.*, *Nat. Electron.*) | Title above the table | Caption below the figure | Sans-serif figure type with embedded editable vector fonts; panel letters bold lowercase (`a`, `b`, `c`) per venue style |
| IEEE (*IEDM*, *ISSCC*, *IEEE TED*, *IEEE EDL*, *IEEE JSSC*, *IEEE TCAD*) | `TABLE` title above the table | `Fig.` caption below the figure | Times, Helvetica, or Arial commonly accepted in figures; compact double-column width; clear units and PVT corners |
| APS / AIP / ACS / SIAM (*PRL*, *PRX*, *PRB*, *JCP*, *JCTC*, *APL*, *JAP*) | Caption above the table | Caption below the figure | Text-dense mathematical or theory papers need no figure on every page; match figure math symbols to body equations |
| ML / CV conferences (*NeurIPS*, *ICML*, *ICLR*, *CVPR*, *ICCV*, *ACL*) | Follow the annual author kit | Follow the annual author kit | NeurIPS and ICML typically place table titles above; CVPR and ICCV templates often place captions below both figures and tables |

- Confirm caption placement against the current author kit. Never assume that
  table captions sit below tables at every venue.
- Keep figure math, units, and axis symbols identical to the body equations
  and to the Results-as-Validation locators.
- Where visual generation or perception is claimed, preserve qualitative
  examples and honest failure cases beside aggregate metrics.
- At handoff, match column width, embedded fonts, and panel-letter style to
  the target venue. Leave the Markdown draft unchanged until that step.

## General STEM Extension Pattern

Apply the same six lenses to chemistry, materials science, applied
mathematics, optics and photonics, robotics and control, bioengineering,
computer architecture, or any other STEM field:

1. Write core conventions and units before the first derivation or contract.
2. Name silent approximation traps that commonly hide in that field.
3. Choose limiting-case falsifiers that a wrong convention cannot survive.
4. Bind typical code, data, or hardware artifacts in the `spec` fence.
5. Record canonical venues and review red flags, then add any extra
   repository-specific guards as `.amc/config.json` custom invariants.

Keep the skill default empty of project constants. A repository adds only the
invariants and artifact paths that its own documents need.
