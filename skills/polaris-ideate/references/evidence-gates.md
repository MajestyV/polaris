# Evidence Gates, Domain Briefs & Safe Adapter Inputs

Use this reference when field facts, literature gaps, baselines, target venues,
or multi-paper contradictions influence question selection. Never equate "I do
not recall a paper on X" with "no one has studied X."

## Information Sufficiency Gate

Proceed without live retrieval **only** when:

- The user supplied all relevant domain facts, baselines, and constraints, OR
- The session stays strictly at the level of framing methodology and explicitly
  assumption-labeled scaffolds.

Otherwise, run targeted retrieval first via installed `scientific-literature`
skills (`literature-search-openalex`, `literature-search-arxiv`,
`pubmed-database`, `paper-finder`, `paper-processing`) or `search_web`, then
summarize into `.amc/research/domain-brief.md`.

## Compact Domain Brief & Evidence Ledger

Include 6 to 12 high-signal sources when available, and separate every domain
claim into three explicit buckets:

```markdown
**Evidence Ledger**
- Source-backed: claims directly verified in retrieved primary sources or user data.
- Inference: cross-paper synthesis or analogy not directly stated by a single source.
- Unknown / needs verification: unresolved facts, unretrieved papers, or unverified metrics.
```

For any source-backed claim that decides which question survives, add a short
**Source Audit** table recording source depth:

| Decisive Claim | Source / Identifier | Read Depth (`full-text` / `abstract-only`) | Directly Supported? |
| --- | --- | --- | --- |
| Claim wording | Verified DOI / arXiv / URL | `full-text` (page/block locator) or `abstract-only` | `yes` / `partial` / `no` |

## Safe Ingestion of Optional Stage-1 Adapters

Optional external tools (probed via `polaris doctor --profile research`) feed
`.amc/research/evidence.json` (`schema: "polaris.evidence/v1"`). They never
write directly to `## References` or `.amc/citations.json`.

### 1. PDF Parse Ladder (Locator-First)

1. Default to installed `paper-processing` (page-marked `.txt`, normalized
   `[0, 1]` bounding boxes, 300 PPI cropped figures).
2. Escalate to optional external `mineru` CLI only when dense LaTeX equations,
   scanned PDFs, Chinese typography, or multi-page tables degrade under the
   default parser.
3. Always record stable locators (`page`, `section`, or MinerU
   `doc:{id}/tier:{tier}/page:{p}/block:{b}`) and use progressive continuation
   reads instead of dumping entire PDFs into context. Never invoke MinerU
   `--remote` without explicit user consent.

```bash
polaris adapter parse-escalate paper.pdf --reason dense-math --json
polaris adapter parse-escalate paper.pdf --remote --allow-remote --json
polaris adapter parse-escalate --ingest mineru-out/content_list.json --doc-id paper-001 --json
```

### 2. Legal Paper Acquisition (`scansci-pdf` Boundary)

Default downloads use `paper-finder` (legal OA/preprint). If optional
`scansci-pdf` is invoked for Chinese databases (NCPSSD/CNKI/Wanfang/VIP) or
institutional WebVPN/CARSI/EZProxy/TDM channels:

- Enforce `download_strategy=legal_only` (`scihub_enabled=false`) by default.
- Present candidate queues and wait for user confirmation before batch
  downloads.
- Record the exact acquisition source in `.amc/research/evidence.json`.

```bash
polaris adapter scansci-queue --emit-safe-config scansci.yaml --json
polaris adapter scansci-queue --add 10.1000/example --repo-root . --json
polaris adapter scansci-queue --execute --confirm --repo-root . --json
```

### 3. Claim-Conditioned Contradiction Discovery (`paper-qa` / `contracrow`)

PaperQA2's `contracrow` profile tests a **supplied claim** against a local
10–200 PDF corpus; it is not an unsupervised all-pairs contradiction miner. Run
it as a two-step creative workflow:

1. Extract 3 to 8 crisp candidate assumptions or empirical claims from the
   Domain Brief or a seed paper.
2. Query optional `pqa --settings contracrow` on each supplied claim to recover
   page-anchored supporting or contradicting excerpts into
   `.amc/research/evidence.json` (provenance `EXTRACTED` when paired with a
   direct page locator).
3. Feed confirmed tensions into the Assumption Challenge and Strong Inference
   lenses. Post-draft manuscript citations still belong strictly to
   `/polaris-compose` `.amc/citations.json` and `citation-checker`.

```bash
polaris adapter contracrow --paper-dir papers --claim "Claim text here." --json
polaris adapter contracrow --ingest contracrow-results.json --repo-root . --json
```

### 4. Structural Surprise Seeding (`graphify`)

- Never use `graphify` (`pypdf` extra) as the raw PDF parser for papers.
- On **curated parsed Markdown notes** (with explicit user opt-in and token-cost
  disclosure), optional `graphify` community detection (`god_nodes`,
  `surprising_connections`) can surface cross-cluster analogy candidates.
- Stamp every graph-derived bridge `provenance: "INFERRED"` (or `"AMBIGUOUS"`
  for low-confidence edges) in `.amc/research/evidence.json` and
  `provenance_seeds` in `questions.json`. Neither `INFERRED` nor `AMBIGUOUS`
  bridges may be cited as literature evidence; they may only seed hypotheses
  or verification queries.

```bash
polaris adapter note-graph notes --mode local-links --ingest-to-evidence --json
polaris adapter note-graph notes --mode graphify --opt-in --execute --json
polaris adapter note-graph --ingest-graph note-graph.json --repo-root . --json
```
