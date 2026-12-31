# Code Audit Rubric: Rigor, Correctness, Usability & Performance

Use this reference during `code` or `hybrid` audits under `/polaris-audit` to
evaluate an existing scientific/engineering codebase, algorithm, kernel, CLI,
library, simulation pipeline, or HDL/SPICE/EDA flow.

This rubric is read-only. Run safe, non-destructive verification commands
(tests, linters, type checkers, read-only profilers) whenever possible and
clearly distinguish `Executed` / `Measured` observations from `Static
Inspection` / `Static Estimate`.

---

## Pillar 1: Rigor (严谨性)

### 1.1 Contracts, Invariants & Domain Guards

- **Explicit Preconditions & Regime Guards**: Do public functions and physics/
  numerical kernels validate input shapes, dtypes, units, physical bounds
  (e.g., positive temperatures/energies, validity ceilings such as small-
  coupling limits), and domain invariants—failing loudly instead of silently
  returning plausible-looking garbage?
- **Fail-Closed Error Handling**: Check for swallowed exceptions (`except
  Exception: pass`), silent partial writes on failure, unvalidated external
  JSON/CSV/YAML schemas, or silent fallback to unverified defaults.
- **Reproducibility & Determinism**: Are random seeds propagated explicitly?
  Are sorting orders, floating-point reductions, config serialization, and
  artifact hashes deterministic where reproducibility matters?

### 1.2 Verification, Test & Falsification Depth

- **Non-Vacuous Tests**: Distinguish smoke tests that merely run without
  crashing from falsifying tests that check analytical identities, conservation
  laws, centered finite-difference gradients, boundary/corner inputs, and
  **negative controls** (confirming invalid regimes or perturbed constants
  actually fail).
- **Edge & Failure Coverage**: Check empty inputs, zero/tiny/huge magnitudes,
  singular matrices, degenerate geometry, non-UTF-8/BOM files, CRLF line
  endings, and missing optional dependencies.

### 1.3 Security, Provenance & Compliance Hygiene

- **Path & Command Safety**: Verify repository-root containment on output paths
  (preventing traversal), safe subprocess invocation (argument lists without
  shell injection, allowlisted flags), and zero hardcoded secrets/tokens.
- **Network & Exposure Posture**: Confirm local services bind to `127.0.0.1`
  with authentication when sensitive, and compliance policies (such as
  `legal_only` data/paper acquisition and license boundaries) fail closed.
- **Dependency Hygiene**: Audit unnecessary heavyweight dependencies, unpinned
  or leaky global state, and side effects on import.

---

## Pillar 2: Correctness (正确性)

### 2.1 Algorithmic, Mathematical & Physical Fidelity

- **Equation-to-Code Fidelity**: Check every implemented equation against its
  governing theory, paper, or specification (`amc-spec` when present):
  - Signs (`F = -grad U`, passive sign convention, time direction)
  - Prefactors (`2`, `2*pi`, `1/(2*d)`, normalization constants)
  - Physical constants & unit conversions (`eV` vs `J`, `nm` vs `cm`, `rad` vs
    `deg`, `C` vs `K`)
  - Tensor axis order, broadcasting semantics, and bit-width/endianness in HDL
- **Numerical Stability**:
  - Catastrophic cancellation (subtracting nearly equal large floats)
  - Overflow/underflow in `exp` / `log` / softmax / partition functions
    (missing log-sum-exp stabilization)
  - Division by zero, negative square roots, unguarded `NaN`/`Inf` propagation
  - Stiff integrators, CFL / timestep stability limits, convergence tolerances,
    and mixed-precision accumulation drift (`float16`/`bfloat16` sums)

### 2.2 Logic, State & Data Integrity Bugs

- **Control-Flow & State Defects**: Off-by-one indexing, unclosed resources/
  file handles, mutable default arguments, unintended tensor/array aliasing
  (in-place mutation of shared views), race conditions, or torn reads/writes.
- **ML / Experimental Leakage**: Train/val/test normalization leakage, group/
  temporal split contamination, label leakage, or metric aggregation bugs
  (micro vs macro averaging, masking padding tokens incorrectly).
- **Cross-Platform & Encoding Correctness**: Hardcoded POSIX separators or
  symlinks breaking Windows, locale-dependent encodings instead of explicit
  UTF-8, CRLF/LF drift, and environment-dependent temp paths.

### 2.3 Hybrid Doc-to-Code & Result-to-Log Alignment (`hybrid` mode)

When documentation, theory, or specs accompany the code:

- Verify every declared module, callable, symbol constant, sign convention,
  tensor shape/dtype, signal width, and port unit matches live source code.
- Verify reported metrics trace to saved run artifacts/logs without drift.
- Never alter a sign or physical constant silently to silence a check; trace
  whether theory, spec, or code owns the bug.

---

## Pillar 3: Usability (可用性)

- **API & CLI Ergonomics**: Are entry points, function signatures, parameter
  names, units, and return schemas self-documenting and consistent? Do CLI
  tools support `--help`, `--dry-run`, `--json`, clear exit codes, and safe
  overwrite guards (`--force`)?
- **Actionable Diagnostics**: When validation or execution fails, does the
  error message pinpoint the exact file/field/parameter and tell the user how
  to fix it—rather than surfacing a cryptic stack trace?
- **Documentation & Onboarding**: Can a new user install, configure, and run a
  minimal working example smoothly from the README, docstrings, and type
  annotations? Are prerequisites and optional adapters separated clearly from
  core requirements?
- **Maintainability & Modularity**: Check cohesion vs. god-files/god-functions,
  duplicated logic that invites drift, magic numbers without named constants,
  dead code, and clear separation between pure computation and I/O.

---

## Pillar 4: Performance Evaluation (性能评估)

Always separate **`Measured`** observations (from running a profiler or timed
reproducer) from **`Static Estimate`** findings (from inspecting code paths).
Never invent speedup multipliers or latency numbers!

### 4.1 Algorithmic Complexity & Scaling

- Identify asymptotic time and space complexity for dominant routines and input
  dimensions (`N`, batch size `B`, sequence/graph size, grid/mesh size, file
  count).
- Flag hidden quadratic or worse behavior: repeated linear scans inside loops
  (missing hash/set index), repeated string/list concatenation or re-sorting in
  inner loops, redundant parsing/re-compiling of regexes or ASTs, and
  unnecessary full-graph or full-corpus rescans.

### 4.2 Compute, Memory & I/O Bottlenecks

- **Vectorization & Batching**: Python/scalar loops over array elements that
  should be vectorized (NumPy/PyTorch/JAX) or batched; unnecessary host-device
  (`CPU <-> GPU`) synchronizations (`.item()`, `.cpu()`, per-step logging).
- **Memory Footprint & Allocation Churn**: Unnecessary full copies of large
  arrays/tensors/files, holding full intermediate histories when streaming or
  checkpointing suffices, missing `in-place` or buffer reuse where safe, and
  unbounded caches.
- **I/O, Serialization & Concurrency**: N+1 file/network reads, synchronous
  blocking inside parallelizable loops, redundant JSON/CSV re-loading, missing
  streaming for large artifacts, or lock contention / GIL-bound threading where
  multiprocessing or vectorized native kernels are appropriate.
- **Startup & Cold-Path Latency**: Heavy eager imports on CLI startup slowing
  interactive commands when lazy imports keep hot paths crisp.

### 4.3 Evidence-Backed Optimization Discipline

For every performance recommendation in the upgrade roadmap:

1. Name the exact hot-path locator (`file:line` / function) and dominant input
   parameter driving the cost.
2. State clearly whether the bottleneck is `Measured` (include command, input
   size, and observed timing/memory) or `Static Estimate` (include analytical
   complexity before vs. after).
3. Provide a **benchmark & correctness-preservation gate**: the exact profiling
   command to confirm speedup AND the numerical equivalence / regression test
   confirming optimization preserves accuracy and invariants.
