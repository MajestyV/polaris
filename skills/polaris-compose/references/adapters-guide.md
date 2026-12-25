# Optional Research Adapters and LightRAG Falsifier

This manual is the self-contained reference for optional Stage-1 adapters and
the pre-registered LightRAG falsifier. Core `lint`, `doctor`, `verify-citations`,
and `verify-derivation` never require any external binary. Probe availability
with `polaris adapter status` or `polaris doctor --profile research`. Citation
rules live in [authoring-citations.md](./authoring-citations.md). The standalone
CLI lives at [polaris.py](../scripts/polaris.py).

Adapters may write only `.amc/research/evidence.json` or
`.amc/research/download-queue.json`. They never write `.amc/citations.json` or
Markdown `## References`. Every ingested candidate stays advisory until a
bibliographic identifier is verified into the citation ledger.

## Status Probe

```bash
polaris adapter status --json
polaris adapter status --strict --repo-root .
python3 scripts/polaris.py adapter status --json
```

`status` reports optional binaries (`mineru`, `scansci-pdf`, `pqa`, `graphify`,
`graphify-mcp`, `lightrag-server`), the parse ladder, ScanSci `legal_only`
posture, LightRAG bind/auth warnings, and `.amc/research/` artifact validity.
`--strict` exits 1 when security or compliance warnings exist.

## `parse-escalate` (MinerU)

Default PDF reading stays on installed `paper-processing`. Escalate to optional
`mineru` only for dense LaTeX, scanned pages, Chinese typography, or broken
tables. Locators use `doc:{id}/tier:{tier}/page:{p}/block:{b}`.

```bash
polaris adapter parse-escalate paper.pdf --reason dense-math --json
polaris adapter parse-escalate paper.pdf --remote --json                  # blocked until --allow-remote is passed
polaris adapter parse-escalate paper.pdf --remote --allow-remote --execute --json
polaris adapter parse-escalate --ingest mineru-out/content_list.json --doc-id paper-001 --repo-root . --json
```

`--remote` (or a remote backend name) is blocked unless `--allow-remote` is
also passed. Dry-run is the default. `--execute` runs the `mineru` binary when
it is on `PATH`. Ingest writes `EXTRACTED` evidence with MinerU locators and
`citation_eligible: false`.

## `scansci-queue` (legal-only downloads)

Default acquisition stays on `paper-finder`. Optional `scansci-pdf` is only for
Chinese databases or institutional WebVPN/CARSI/EZProxy/TDM entitlements.
The wrapper locks `download_strategy=legal_only` and `scihub_enabled=false`.

```bash
polaris adapter scansci-queue --emit-safe-config scansci.yaml --json
polaris adapter scansci-queue --add 10.1000/example --add arXiv:0000.00000 --repo-root . --json
polaris adapter scansci-queue --queue-file .amc/research/download-queue.json --json
polaris adapter scansci-queue --execute --confirm --repo-root . --json
```

`--execute` without `--confirm` is refused. `--extra-arg` enforces a strict
allowlist (rejecting `--config`, `-c`, `--scihub`, `--libgen`, `--tor`,
`--shadow`, `--unsafe`, `--strategy` / `--download-strategy` /
`--scihub-enabled`, positional extras, flag-like values, and unlisted flags),
queue identifiers starting with `-` are rejected (with `--` separating flags
from the identifier), and queue execution re-verifies
`download_strategy=legal_only` and `scihub_enabled=false` in the queue JSON.
Present the queue and wait for human confirmation before batch downloads.
Record the acquisition source in `.amc/research/evidence.json`.

## `contracrow` (claim-conditioned PaperQA)

`pqa --settings contracrow` tests a supplied claim against a local PDF corpus.
It is not an unsupervised all-pairs contradiction miner.

```bash
polaris adapter contracrow --paper-dir papers --claim "Claim text here." --json
polaris adapter contracrow --paper-dir papers --claims-file claims.txt --execute --json
polaris adapter contracrow --ingest contracrow-results.json --repo-root . --json
```

Extract 3 to 8 crisp candidate claims first. Locator-backed excerpts may be
stamped `EXTRACTED` in `.amc/research/evidence.json`. Locator-free answers are
downgraded to `INFERRED` with `citation_eligible: false`. Never copy RAG prose
into `## References`.

## `code-graph` (Graphify `--code-only`)

`polaris lint` (`amc-spec`) remains the sole authority for contracts, signs,
numeric literal drift, VHDL, SPICE, and Tcl. Optional `graphify --code-only`
is a 0-LLM advisory accelerator for Python, C/C++, Verilog, Fortran, and Julia.

```bash
polaris adapter code-graph --target-dir src --json
polaris adapter code-graph --graph-json graph.json --spec docs/spec.md --json
polaris adapter code-graph --target-dir src --execute --json
```

Dry-run lists advisory source files versus POLARIS-exclusive contract files.
A graph JSON audit matches nodes to `amc-spec` bound callables and reports
advisory impact neighbors.

## `note-graph` (curated Markdown only)

Never parse raw PDFs with Graphify `pypdf`. Note-graph runs only on curated
parsed Markdown notes, after token-cost disclosure.

```bash
polaris adapter note-graph notes --mode local-links --json
polaris adapter note-graph notes --mode local-links --ingest-to-evidence --repo-root . --json
polaris adapter note-graph notes --mode graphify --json
polaris adapter note-graph notes --mode graphify --opt-in --execute --json
polaris adapter note-graph --ingest-graph note-graph.json --repo-root . --json
```

Raw `.pdf` files in the notes path are rejected. `mode=local-links` is
stdlib-only and stamps cross-community bridges `INFERRED`, or `AMBIGUOUS` when
the target is unresolved or confidence is below `--min-confidence`. Graphify
execution requires `--opt-in` after reviewing the token estimate. Ingested
bridges always set `citation_eligible: false` and never stamp `EXTRACTED`.

## `eval-rag` (v3.2 LightRAG falsifier)

LightRAG stays an external user-managed service bound to `127.0.0.1` with
authentication. Approve an adapter only after a frozen `>=200`-paper corpus
parsed by one shared parser beats the simpler `paper-qa + graphify` stack.

```bash
polaris eval-rag --scaffold-dir evals/rag-templates --format json
polaris eval-rag --manifest corpus_manifest.json --baseline baseline_run.json --candidate candidate_run.json --repo-root . --format json
polaris eval-rag --manifest corpus_manifest.example.json --baseline baseline_run.example.json --candidate candidate_run.example.json --smoke-test --format json
polaris eval-rag --manifest corpus_manifest.json --baseline baseline_run.json --candidate candidate_run.json --repo-root . --strict
```

Decisions:

- `APPROVE_LIGHTRAG_ADAPTER`: gate-eligible `>=200`-paper corpus with at least
  one seeded contradiction query, complete per-query results/latencies/provenance,
  and passing provenance, quality, cost, and latency checks.
- `REJECT_KEEP_SIMPLE_STACK`: gate-eligible corpus and one or more checks fail.
- `SMOKE_TEST_ONLY_NOT_ELIGIBLE_FOR_GATE`: `--smoke-test` on a corpus smaller
  than 200 papers (cannot approve even if `--min-papers` is lowered). Threshold
  results appear as `would_pass_thresholds` and never approve the adapter.
- `BLOCKED_CORPUS_TOO_SMALL`: fewer than 200 papers without `--smoke-test`.
- `BLOCKED_INCOMPLETE_RUN`: baseline or candidate run omits one or more manifest
  query results.
- `BLOCKED_INVALID_MANIFEST`: corpus manifest failed schema, uniqueness, or
  document checks.
- `BLOCKED_PARSER_CONFOUNDED`: manifest, baseline, and candidate parsers differ.
- `BLOCKED_SECURITY_NONCOMPLIANT`: LightRAG host is not local or authentication
  is missing.

`--strict` exits 1 unless the decision is `APPROVE_LIGHTRAG_ADAPTER`.
