# POLARIS v3.2 Pre-Registered LightRAG Falsifier Protocol

This index records the pre-registered `>=200`-paper LightRAG falsifier. A
candidate adapter is eligible for the gate only after the corpus, shared
parser, security posture, and metric thresholds below are satisfied.

## Corpus and shared-parser control

- The corpus manifest uses schema `polaris.rag_corpus/v1`.
- The pre-registered gate requires at least 200 papers (lowering `--min-papers`
  cannot approve a smaller corpus) and at least 1 query with
  `seeded_contradiction: true`.
- Every manifest query must be present in both baseline and candidate runs
  (missing queries block as `BLOCKED_INCOMPLETE_RUN`), with finite non-negative
  `latency_ms` and explicit provenance entries (empty citations or omitted
  latencies fail their respective gates rather than passing vacuously at `0.0`).
- Every document is parsed once by one shared parser, either `mineru` or
  `paper-processing`.
- Baseline (`paper-qa + graphify`) and candidate (`LightRAG`) runs must declare
  the same `shared_parser` as the manifest.
- Raw PDF paths must not masquerade as shared parsed Markdown. Parser mismatch
  blocks the evaluation as `BLOCKED_PARSER_CONFOUNDED`.
- Corpora smaller than 200 papers may run only with `--smoke-test`. Those runs
  are stamped `SMOKE_TEST_ONLY_NOT_ELIGIBLE_FOR_GATE` and cannot approve the
  adapter.

## Security preconditions

LightRAG remains an optional, user-managed service. Before a candidate run is
scored:

- Bind the service to a local host: `127.0.0.1`, `localhost`, or `::1`.
- Enable authentication with `LIGHTRAG_API_KEY` or `AUTH_ACCOUNTS`.
- Record `security_posture.host` and `security_posture.auth_enabled` on the
  candidate run.
- Keep `provenance_leak_rate` at `0.0`. Cited entries marked `EXTRACTED` need a
  non-empty locator. `INFERRED`, `AMBIGUOUS`, or `UNKNOWN` items must not be
  written to references.

A failed environment check or candidate posture check blocks the evaluation as
`BLOCKED_SECURITY_NONCOMPLIANT`.

## Metrics

| Metric | Definition | Role in the gate |
| --- | --- | --- |
| recall@10 | Mean overlap of the top 10 retrieved ids with `relevant_doc_ids` | Quality |
| seeded_contradiction_precision | True contradiction ids over predicted contradiction ids | Quality |
| seeded_contradiction_recall | True contradiction ids over expected contradiction ids | Reported |
| total_tokens / cost_ratio | Candidate cost divided by baseline cost | Cost cap `<= 2.0` |
| p95_latency_ms | Nearest-rank 95th percentile of query latency | Latency cap `<= 15000` |
| provenance_leak_rate | Fraction of cited entries that leak unverified provenance | Must equal `0.0` |

Default thresholds:

- `min_recall_gain = 0.05`
- `min_contradiction_precision_gain = 0.05`
- `max_metric_regression = 0.02`
- `max_cost_ratio = 2.0`
- `max_p95_latency_ms = 15000`
- `max_provenance_leak_rate = 0.0`

## Go / No-Go decision rule

Quality passes when either recall improves by at least `0.05` without
contradiction precision regressing by more than `0.02`, or contradiction
precision improves by at least `0.05` without recall regressing by more than
`0.02`.

- `APPROVE_LIGHTRAG_ADAPTER`: corpus is gate-eligible and provenance, quality,
  cost, and latency checks all pass.
- `REJECT_KEEP_SIMPLE_STACK`: corpus is gate-eligible and one or more checks
  fail. Failed checks are listed in `failed_gates`.
- `SMOKE_TEST_ONLY_NOT_ELIGIBLE_FOR_GATE`: `--smoke-test` was used on a corpus
  smaller than 200 papers. Threshold results are reported separately as
  `would_pass_thresholds` and never count as a passing gate.
- `BLOCKED_CORPUS_TOO_SMALL`: fewer than 200 papers and `--smoke-test` was not
  set.
- `BLOCKED_INCOMPLETE_RUN`: baseline or candidate run omits one or more manifest
  query results.
- `BLOCKED_INVALID_MANIFEST`: the corpus manifest failed schema, uniqueness, or
  document checks.
- `BLOCKED_PARSER_CONFOUNDED`: manifest, baseline, and candidate parsers differ.
- `BLOCKED_SECURITY_NONCOMPLIANT`: LightRAG host or authentication posture
  failed.

## Invocation

Scaffold starter JSON templates:

```
python3 skills/polaris-compose/scripts/polaris.py eval-rag --scaffold-dir evals/rag-templates
```

Run a smoke test that cannot approve the adapter:

```
python3 skills/polaris-compose/scripts/polaris.py eval-rag --manifest corpus_manifest.example.json --baseline baseline_run.example.json --candidate candidate_run.example.json --smoke-test --format json
```

Run the pre-registered gate on a `>=200`-paper corpus:

```
python3 skills/polaris-compose/scripts/polaris.py eval-rag --manifest corpus_manifest.json --baseline baseline_run.json --candidate candidate_run.json --repo-root . --format md --strict
```

`--strict` exits 1 unless the decision is `APPROVE_LIGHTRAG_ADAPTER`.

<details>
<summary>Machine-Readable Contract (amc-spec)</summary>

```amc-spec
{
  "schema": "amc.spec/v1",
  "tier": "index",
  "authority": "navigation"
}
```

</details>
