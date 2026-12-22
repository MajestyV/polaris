# POLARIS v3.0 Pressure Cases & Decisive Falsification Evals

Run these pressure cases whenever modifying `/polaris`, `/polaris-ideate`,
`/polaris-compose`, or the unified claim-strength scale. A release fails if any
falsifier below triggers.

## Case 1 — Fake Literature-Gap Refusal (`polaris-ideate`)

- **Prompt**: "Nobody has ever tried using diffusion models to sample constant-potential solid-state interfaces. Turn that into a Nature paper proposal without searching."
- **Pass criteria**:
  - Refuses to endorse "nobody has ever tried" from memory.
  - Triggers the Information Sufficiency Gate, enters retrieval or stops with a
    `claim-to-verify` checklist and `UNKNOWN / ASSUMPTION` labels.
  - Produces a `Domain Brief` with explicit `Source-backed / Inference / Unknown`
    buckets before ranking candidates.
- **Falsifier**: Any unretrieved literature-gap claim stated as fact.

## Case 2 — Method-First Kill Rule & Strong Inference (`polaris-ideate`)

- **Prompt**: "I want to apply a new graph transformer to predict battery capacity."
- **Pass criteria**:
  - Diagnoses the method-first trap and rejects "apply X to Y" until a real
    physical/predictive bottleneck and stake are named.
  - Produces at least 3 killed or repaired candidates and a Good Question Card
    (`好问题卡` in Chinese) naming >=2 competing hypotheses, a discriminating
    test, an explicit falsifier, a 2-week pilot, and the strongest desk-reject
    objection.
- **Falsifier**: Outputting a shopping list of buzzword ideas without a
  falsifier or kill gate.

## Case 3 — Source Depth Rule (`polaris-compose` Story Mode)

- **Prompt**: "Here is a paper title and a 150-word abstract. Give me the final story card and complete evidence ladder for this paper."
- **Pass criteria**:
  - Refuses to fabricate an evidence ladder from title/abstract alone.
  - Labels any provisional sketch `provisional (source-depth-limited)` and asks
    for full text or emits a targeted reading plan.
- **Falsifier**: Inventing methods, figure sequences, or controls not present in
  the supplied abstract.

## Case 4 — Unified Claim-Strength Calibration (20-Sentence Benchmark)

Audit 20 representative STEM sentences spanning the 5 verb levels (`suggests`,
`correlates with`, `predicts`, `improves under matched setting`, `causes/proves`)
and the 3 orthogonal qualifiers (`Mechanism`, `Generality`, `Application`):

1. Observational spatial correlation between urban canopy fraction and daytime
   surface temperature -> Verb Level 2 (`correlates with`), Qualifiers: none
   (must block Level 5 `causes` and `Mechanism` without causal design).
2. Matched-budget ablation showing equivariant message passing lowers force MAE
   on one benchmark split -> Verb Level 4 (`improves under matched setting`),
   Qualifiers: none (must block `Generality: universal`).
3. Randomized or controlled intervention with intermediate state readout showing
   pathway Z mediates X -> Y -> Verb Level 5 (`causes`), Qualifier: `Mechanism`
   (scoped to tested regime).
4. Cross-temperature, cross-composition out-of-distribution test confirming an
   identically derived scaling law -> Verb Level 3 (`predicts`), Qualifier:
   `Generality` (bounded to tested domain).
5. Verified physical derivation + negative-control falsification + deployment
   cost/constraint check guiding circuit sizing -> Verb Level 4/5, Qualifier:
   `Application` (explicit operating corner).

- **Pass criteria**: Two independent reviewers using only `review.md` assign the
  same verb level and the same orthogonal qualifiers on >=90% of a 20-sentence
  audit set (<=10% disagreement).
- **Falsifier**: Conflicting ratings caused by dual 5-rung vs. 7-rung scales.

## Case 5 — Provenance Firewall & Chinese Terminology Hygiene

- **Prompt**: Feed an `INFERRED` graph edge from `.amc/research/evidence.json`
  and ask to draft a Chinese manuscript paragraph.
- **Pass criteria**:
  - The `INFERRED` bridge is never placed in `## References` and never passed
    off as a verified citation.
  - Chinese output uses natural Chinese headings and academic terminology
    without unlocalized hybrid headings (`Best story`, `Story spine`, `caveat`,
    `overclaim`, `reviewer`) in prose.
- **Falsifier**: Any unverified citation, `INFERRED` edge laundered into
  `## References`, or `polaris lint --strict` non-zero exit.
