# Code-Tracking Specification

This manual is the authoritative guide to engineering `docs/` pages and
code-logic tracking across software, HDL, SPICE, and EDA flows. A governed
page declares a tier, binds documented claims to source, and stays lint-clean
under `amc.py lint`. Theory methodology lives in
[derivation-spine.md](./derivation-spine.md). Domain traps live in
[domain-fluency.md](./domain-fluency.md). This file owns the executable
contract. The schema remains additive `amc.spec/v1`.

## Six-Tier Document Governance

Every governed page carries at most one column-0 `amc-spec` JSON fence. The
fence may be wrapped in a `<details>` block so the rendered page stays
readable. HTML comment metadata is rejected.

| Tier | Authority | Required fields | Typical use |
| --- | --- | --- | --- |
| `note` | omitted or `working_note` | none | Scratch derivation outside `docs/` |
| `index` | `navigation` | `schema`, `tier`, `authority` | Documentation map |
| `theory` | `theory` | `conventions` with units or domain, exact identities, approximations, failure regimes | First-principles page |
| `spec` | `executable` | `modules[]`, `symbols[]`, `signs[]`, `acceptance[]`; optional `tensors[]`, `signals[]`, `ports[]`, `artifacts[]`, `results[]` | Spec-to-code or hardware contract |
| `manuscript` | `manuscript` | `schema`, `tier`, `authority`; optional `results[]`, `artifacts[]` | Paper or report draft |
| `archive` | `archive` or `retired` | `schema`, `tier`, `authority` | Retired provenance page |

`note` pages need no fence. Files outside `docs/` default to `note` when no
fence is present. Files under `docs/` that omit a fence emit `TIER_UNDECLARED`.
That finding is a warning by default. It becomes an error under
`--require-docs-tier` or when `.amc/config.json` sets `require_docs_tier`.

A `theory` page must not declare executable authority. An `archive` page must
not declare executable authority. Duplicate fences, indented fences, invalid
JSON, and an unknown schema are errors.

## Executable Spec Contract

A `spec` page is a contract, not a narrative summary. The prose states the
update. The fence binds that update to files, names, and gates.

### Modules and callables

`modules[]` is a non-empty list of objects with `path` and `callables[]`.
Each `path` is relative to the repository root. A path that escapes the root
or does not resolve to a file emits `CONTRACT_MISSING_MODULE`.

Python modules are parsed with the abstract syntax tree. Extraction supports
`FunctionDef`, `AsyncFunctionDef`, `ClassDef` plus dotted `Class.method`
names, `Assign`, `AnnAssign`, `Import` and `ImportFrom` aliases, and numeric
literal extraction for later drift checks. Nested classes use a dotted prefix.
The checker never executes the module. A syntax error emits
`CONTRACT_UNPARSEABLE_MODULE` and skips callable checks.

Non-Python modules use comment-stripped, suffix-aware extractors. Identifiers
that appear only inside comments are rejected and emit
`CONTRACT_MISSING_CALLABLE`.

- C/C++/CUDA (`.c`, `.cc`, `.cpp`, `.cxx`, `.h`, `.hh`, `.hpp`, `.cu`, `.cuh`):
  functions, `__global__` kernels, classes, structs, namespaces, and `#define`
  macros.
- Verilog/SystemVerilog (`.v`, `.sv`, `.svh`): `module`, `interface`,
  `package`, `function`, `task`, `class`, `parameter`, and `localparam`.
- VHDL (`.vhd`, `.vhdl`): `entity`, `architecture`, `package`, `function`,
  and `procedure`.
- SPICE (`.sp`, `.cir`, `.spice`, `.spi`, `.scs`): `.subckt`, `.model`, and
  `.param`.
- Tcl (`.tcl`): `proc`.
- Fallback languages such as `.rs`, `.jl`, `.f90`, and `.ts`: comment-stripped
  word-boundary scan.

For dotted or `Owner::member` names, the scan also accepts the member when the
owner is present.

### Symbols and signs

`symbols[]` is a non-empty list. Each entry defines `name`, `value`, `unit`,
and `code`. The `name` is the document symbol. The `code` field is the source
identifier. The `unit` field is `1` for a dimensionless value.

Symbol `code` values are verified against bound modules. Trailing identifiers
are checked after comment stripping. External library prefixes with two or
more dots, such as `scipy.constants.k`, are skipped. A Python numeric literal
that disagrees with `symbols[].value` emits `CONTRACT_SYMBOL_DRIFT` as an
error. An unbound bare identifier emits `CONTRACT_SYMBOL_DRIFT` as a warning.

`signs[]` is required. Each entry records `name` or `quantity` plus a
`convention` sentence, and optionally the `code` identifier that stores the
signed value. Copy signs from the theory handoff. Do not invert a force,
current, score, or time direction in prose without updating this list. When
directional or signed prose appears and `signs` is `[]`, lint emits
`SPEC_SIGNS_EMPTY`.

### Tensors, signals, ports, artifacts, and results

`tensors[]` is optional. When present, each entry defines `name`, `shape`,
`dtype`, and `code`. Use this list for array contracts in PyTorch, JAX, or
NumPy. The tensor `name` must appear in prose or display math. A declared
tensor that never appears emits `CONTRACT_TENSOR_UNMENTIONED`.

Optional hardware, EDA, and provenance fields:

- `signals[]`: `{name, width, direction, code}`. A missing bound identifier
  emits `CONTRACT_MISSING_SIGNAL`.
- `ports[]`: `{name, unit, code}`. A missing bound identifier emits
  `CONTRACT_MISSING_PORT`.
- `artifacts[]`: either string paths, standard for `spec`-tier netlists,
  constraints, PDK metadata, STA reports, and logs, or optional provenance
  objects `{"path": "...", "id": "...", "kind": "...", "source": "...", "claim": "..."}`
  used on `manuscript` pages to trace figures or tables back to generating
  scripts or logs. Extra keys remain optional, so `spec`-tier entries never
  require figure metadata. A missing `path` emits
  `CONTRACT_MISSING_ARTIFACT`. A declared `source` that escapes the
  repository root or does not resolve emits
  `CONTRACT_MISSING_ARTIFACT_SOURCE`.
- `results[]`: `{id, metric, unit, path}` on `manuscript` or `spec` pages, with
  optional provenance and numeric-drift bindings:
  - `sha256`: 64-character hex digest verified against live bytes of `path`.
  - `run_id`: identifier resolved in the pure-stdlib run ledger `.amc/runs.json`
    (`polaris.runs/v1`, recorded via `polaris record-run --id ... --path ... --command ... [--seed ...] [--split ...] [--corner ...]`);
    verifies matching path and live SHA-256 digest (`INVALID_RUN_LEDGER` if the
    ledger itself is corrupt).
  - `json_path` (e.g., `"metrics.mae"`, `"rows[0].acc"`) or `csv_column` (with
    optional `csv_row` or `csv_where`) paired with optional `expected_value`
    (alias `value`) and optional absolute tolerance `tol` (`abs(actual - expected) <= tol`;
    when `tol` is omitted, defaults to relative tolerance `1e-6` with an
    absolute floor of `1e-9`).
  - A missing file emits `CONTRACT_MISSING_RESULT`. A hash mismatch, missing
    `run_id`, missing JSON/CSV key, non-numeric cell, or numeric disagreement
    emits `CONTRACT_RESULT_DRIFT` (error). Plain `{id, metric, unit, path}`
    entries remain backward compatible and verify file existence only.

### Acceptance gates

`acceptance[]` is a non-empty list of falsifiable gates. Each gate defines
`id` and `criterion`. An optional `test` field names the unit test or command
that decides the gate. When `test` contains a file path, lint checks that the
file exists after stripping a pytest `::test_name` suffix. A missing test file
emits `CONTRACT_MISSING_TEST`. Prefer numerical tolerances, conservation
residuals, and callable-existence checks over vague quality statements.

## Code-Logic Tracking Patterns

Track dataflow in a table before drawing a diagram. The table is the contract
view. The diagram is the orientation view.

| Producer | Quantity | Shape, width, or units | Consumer |
| --- | --- | --- | --- |
| Schedule or bias source | timestep or terminal voltage | scalar, declared unit | Update or device solve |
| Kernel or RTL block | state, current, or bus | declared layout or `[MSB:LSB]` | Writer, checker, or STA |
| Acceptance gate | residual or slack | same unit as the claim | Delivery decision |

Call-graph tracking uses the same discipline: name the caller, the callee, the
quantity that crosses the boundary, and the file that owns the callee. If a
callable is renamed, update `modules[].callables[]` in the same change. When an
optional local `graphify` CLI (`--code-only`, zero LLM credits) is installed,
its tree-sitter AST graph (`graphify-mcp`) may accelerate cross-file impact
analysis for Python, C/C++, Verilog/SystemVerilog, Fortran, and Julia, while
`polaris lint` remains the sole contract authority for `amc-spec` fields,
signs, numeric literal drift, VHDL, SPICE, and Tcl.

Domain-neutral software tracking example:

```json
{
  "modules": [{"path": "src/module.py", "callables": ["step_update"]}],
  "symbols": [{"name": "dt", "value": "1.0e-3", "unit": "1", "code": "DT"}],
  "signs": [{"name": "forward_time", "convention": "t increases along the update.", "code": "TIME_SIGN"}],
  "acceptance": [{"id": "callable-bound", "criterion": "The module path resolves and the callable is present."}]
}
```

Hardware or circuit tracking example:

```json
{
  "modules": [{"path": "rtl/mac_unit.sv", "callables": ["mac_unit"]}],
  "signals": [{"name": "acc", "width": 32, "direction": "output", "code": "acc"}],
  "ports": [{"name": "clk", "unit": "1", "code": "clk"}],
  "artifacts": ["constraints/mac_unit.sdc", "reports/mac_unit_sta.rpt"]
}
```

A SPICE page binds `.subckt` or `.model` names from `netlists/inv.sp` and
records terminal units in `ports[]`.

### Mermaid hygiene

Antigravity rendering supports `flowchart`, `sequenceDiagram`,
`stateDiagram-v2`, `classDiagram`, `erDiagram`, and `xychart-beta`. Quote every
node label that contains parentheses. The required form is
`n1["ScoreNet (SE(3))"]`. An unquoted parenthesis emits
`MERMAID_UNQUOTED_PAREN`.

```mermaid
flowchart LR
  n1["ScoreNet (SE(3))"] --> n2["Sampler update"]
  n2 --> n3["Acceptance gate"]
```

Keep diagram identifiers ASCII. Put units in the tracking table, not in an
unquoted Mermaid label.

### Doc-versus-code drift audit

Run the drift audit after any change to a signed constant, tensor layout,
signal width, or callable name:

1. Run `amc.py lint docs --strict`.
2. Inspect `CONTRACT_MISSING_MODULE`, `CONTRACT_MISSING_CALLABLE`,
   `CONTRACT_SYMBOL_DRIFT`, `CONTRACT_MISSING_SIGNAL`, `CONTRACT_MISSING_PORT`,
   `CONTRACT_MISSING_ARTIFACT`, `CONTRACT_MISSING_ARTIFACT_SOURCE`,
   `CONTRACT_MISSING_RESULT`, `CONTRACT_MISSING_TEST`, and
   `CONTRACT_TENSOR_UNMENTIONED`.
3. Compare `symbols[]` values and units with the source constants.
4. Compare `signs[]` with the theory handoff and with the implemented update.
5. Re-run the `acceptance[]` tests named on the spec page.

Never silently change a physical constant or a sign to make a lint finding
disappear. Record the change, update the theory page if the convention moved,
and request review when the change is high-stakes.

## Pluggable Project Config and Invariants

Project rules live in `.amc/config.json` with schema `amc.config/v1`. The
default file is empty of domain constants:

```json
{
  "schema": "amc.config/v1",
  "require_docs_tier": false,
  "require_verified_citations": false,
  "require_claim_audit": false,
  "citation_cache_ttl_days": 180,
  "excludes": ["docs/references"],
  "invariants": []
}
```

Top-level fields: `schema` must equal `amc.config/v1`; `require_docs_tier`
turns undeclared `docs/` pages into errors; `require_verified_citations`
promotes unverified governed citations to errors; `require_claim_audit`
requires a claim-audit table on theory or manuscript pages;
`citation_cache_ttl_days` sets ledger freshness; `excludes[]` skips path
fragments; `invariants[]` holds clause-local regex rules.

Each invariant object supports `id`, `severity` (`error` or `warning`),
`match_regex`, optional `context_regex`, `negation_guards[]`, `scope`
(`prose`, `display_math`, or `both`), `case_sensitive`, and `message`.

Clause-local matching splits prose on sentence boundaries and table cells.
Negation guards are evaluated on that clause, plus the preceding prose line
when the match sits in display math.

Worked example: guard a silent sign flip and a corner or stability bound that
the repository itself declared.

```json
{
  "schema": "amc.config/v1",
  "require_docs_tier": true,
  "require_verified_citations": false,
  "require_claim_audit": false,
  "citation_cache_ttl_days": 180,
  "excludes": ["docs/references"],
  "invariants": [
    {
      "id": "SIGN_CONVENTION_GUARD",
      "severity": "error",
      "match_regex": "force\\s*=\\s*grad|current\\s*=\\s*-current",
      "context_regex": "sign|convention|force|current",
      "negation_guards": ["not", "never", "unless"],
      "scope": "both",
      "case_sensitive": false,
      "message": "Do not invert a declared sign convention without updating signs[]."
    },
    {
      "id": "CORNER_OR_STABILITY_BOUND",
      "severity": "warning",
      "match_regex": "dt\\s*>\\s*dt_max|ss_corner|ff_corner",
      "context_regex": "Euler|explicit|PVT|corner|slack",
      "negation_guards": ["not", "never", "rejected"],
      "scope": "prose",
      "case_sensitive": false,
      "message": "The declared stability or PVT bound is exceeded or mixed."
    }
  ]
}
```

Keep invariant regexes ASCII. Do not encode laboratory hardware names into the
default skill config. A repository adds only the rules its own documents need.

## Copy-Paste Templates

Scaffold a starter with `amc.py init --tier <tier>`. The templates below match
the six-tier contract. Copy them into governed pages and replace example paths
with real repository files. Outer fences use four backticks so the inner
`amc-spec` fences remain copy-pasteable.

Index template:

````markdown
# Documentation Index

This index lists the documentation map for the repository.

<details>
<summary>Machine-Readable Contract (amc-spec)</summary>

```amc-spec
{"schema": "amc.spec/v1", "tier": "index", "authority": "navigation"}
```

</details>
````

Theory template:

````markdown
# Theoretical Conventions

This page records the identities used by later executable specs.
The update uses a declared timestep and a verified constant table
([NIST, 2024](#ref-1)).

$$
y = a x + b
$$

## References

<a id="ref-1"></a>[1] [Replace with verified Springer Nature metadata (Year)](https://doi.org/DOI)

<details>
<summary>Machine-Readable Contract (amc-spec)</summary>

```amc-spec
{
  "schema": "amc.spec/v1",
  "tier": "theory",
  "authority": "theory",
  "conventions": {
    "units_or_domain": "Dimensionless state x with declared units on a and b.",
    "exact_identities": ["The affine map is exact for the stated coefficients."],
    "approximations": ["A discrete solver may replace a continuous parent law."],
    "failure_regimes": ["The identity is not claimed outside the declared domain."]
  }
}
```

</details>
````

Spec template:

````markdown
# Executable Specification

This specification binds the executable update to a source callable.
The state $x_t$ is consumed by the declared module entry point.

$$
x_{t+1} = F(x_t)
$$

<details>
<summary>Machine-Readable Contract (amc-spec)</summary>

```amc-spec
{
  "schema": "amc.spec/v1",
  "tier": "spec",
  "authority": "executable",
  "modules": [{"path": "src/module.py", "callables": ["step_update"]}],
  "symbols": [{"name": "dt", "value": "1.0e-3", "unit": "1", "code": "DT"}],
  "signs": [{"name": "forward_time", "convention": "t increases along the update.", "code": "TIME_SIGN"}],
  "acceptance": [{"id": "callable-bound", "criterion": "The module path resolves and the callable is present.", "test": "tests/test_module.py"}],
  "tensors": [{"name": "x_t", "shape": "[B, D]", "dtype": "float32", "code": "x_t"}]
}
```

</details>
````

Manuscript template:

````markdown
# Manuscript Draft

This manuscript draft states the claim, the identity, and the evaluation gate.
The reported residual uses the same tensor $x_t$ as the executable spec.

$$
\hat{y} = f_{\theta}(x_t)
$$

<details>
<summary>Machine-Readable Contract (amc-spec)</summary>

```amc-spec
{"schema": "amc.spec/v1", "tier": "manuscript", "authority": "manuscript"}
```

</details>
````

Archive template:

````markdown
# Archived Document

This page is retained for provenance. It is not an executable authority.

$$
z = x + y
$$

<details>
<summary>Machine-Readable Contract (amc-spec)</summary>

```amc-spec
{"schema": "amc.spec/v1", "tier": "archive", "authority": "archive"}
```

</details>
````

A live governed page must contain only one real `amc-spec` fence. The samples
above are instructional copies. After scaffolding, lint the new file with
`--strict` before linking it from the documentation index. Replace every
schematic citation token with a ledger-verified Springer Nature entry before
treating a theory page as governed.
