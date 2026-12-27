# Honest Scientific Story Framing

Use this manual in `story` mode of `/polaris-compose` to turn verified
evidence, derivations, figures, or draft results into the strongest scientific
narrative that the evidence can honestly sustain. A scientific story is not
marketing hype; it is the **logical tension and resolution** that helps readers
understand why a result changes what the field can believe, predict, or build.

## Core Rule: Resolved Tension & Priority Hierarchy

Structure the central scientific story as a six-beat resolved tension:

1. **Field belief or operational need**: what the community currently relies on.
2. **Consequential gap or contradiction**: the specific barrier, paradox, or
   failure regime that matters now.
3. **Decisive approach**: the theoretical derivation, experiment, architecture,
   or design move that attacks that barrier directly.
4. **Clarifying evidence**: the quantitative observations, controls, ablations,
   or falsification checks that move belief.
5. **Calibrated claim or model**: the exact conclusion warranted by the
   evidence (neither inflated nor timidly buried).
6. **Scoped consequence**: what readers can now think, measure, simulate, or
   design differently within the validated boundary.

When framing goals conflict, enforce this strict five-layer priority order:

1. **Evidence integrity and transparent reporting** (highest authority)
2. **Claim calibration** (unified 5-verb scale plus 3 orthogonal qualifiers in
   [review.md](./review.md))
3. **Research argument** (why the delta matters to the field)
4. **Narrative arc** (reader logic from problem to resolution)
5. **Style and memorability** (lowest authority)

Lower layers may sharpen higher layers, never override them. If an attractive
story requires evidence the author does not yet have, label it a **candidate
story** and name the missing proof explicitly.

## Source Depth Rule

When asked to diagnose, extract, or compare the story of an existing paper,
report, or dataset:

1. Read the deepest accessible source (full text, methods, results, figures,
   limitations, and relevant supplements via `paper-processing`, `MinerU`
   locators, or local files) before writing a final story card.
2. Never fabricate an evidence ladder from a title, abstract, press release,
   citation record, or parametric memory alone.
3. If only a title or abstract is available, state the exact access limit, mark
   any sketch as **provisional (source-depth-limited)**, and provide a reading
   plan or request the full text instead of issuing a final diagnosis.

## Three-Way Audience Contract

A strong paper story satisfies three readers simultaneously without splitting
into three conflicting narratives:

- **Editor**: sees immediately why the gap is consequential and timely.
- **Reviewer**: verifies that every pivotal claim is backed by matched controls,
  ablations, qualifiers, and direct answers to obvious objections.
- **Field reader**: retains one crisp, accurate takeaway they can reuse a year
  later.

## Twelve Story Diagnostics

Stress-test every candidate story before drafting or reorganizing a manuscript:

1. **One-sentence test**: can the core contribution be retold accurately in one
   sentence?
2. **So-what test**: does the result change a concrete belief, prediction,
   measurement, or engineering practice?
3. **Gap-lock test**: do the Results answer the exact gap posed in the
   Introduction?
4. **Evidence-ladder test**: does each figure or table make the next claim more
   believable in reader order?
5. **Antagonist test**: is there a real obstacle, contradiction, or failure
   mode, rather than generic "little is known"?
6. **Causality test**: are causal or mechanistic verbs backed by causal or
   mechanistic evidence (see [review.md](./review.md))?
7. **Scope test**: is the claim as broad as the tested regime and no broader?
8. **Audience-contract test**: are editor stakes, reviewer warrant, and reader
   memory all satisfied?
9. **Autobiography test**: does the draft follow reader logic rather than
   chronological lab history?
10. **Narrative-risk test**: have negative results, null controls, alternative
    explanations, or failure boundaries been preserved honestly?
11. **Memory test**: what accurate phrase or visual insight will persist?
12. **Time-layer test**: does strength come from a durable foundational problem,
    decisive evidence, modern framing craft, or their combination?

In story mode, the ordered figure sequence is part of the evidence ladder. A
reader who scans only that sequence and the captions should follow the
six-beat resolved tension without leaping ahead of the evidence or inflating
verb strength. Scan-first figure and caption readability lives in
[authoring-figures.md](./authoring-figures.md).

## Domain Calibration Packs (General STEM Boundary)

Story grammar is universal across STEM; **domain calibration** adjusts
vocabulary, evidentiary norms, controls, and reviewer risks without turning the
skill into a single-discipline template. Pair this manual with
[domain-fluency.md](./domain-fluency.md) when calibrating stories in
computational physics, generative models, AI4Science, semiconductor devices,
VLSI/EDA, AGI, or any adjacent discipline.

## Default Story Output & Chinese Localization Hygiene

When framing a paper or early project, draft **2 to 4 candidate story spines**
first, rank them by evidence strength and retellability, then output:

1. **Best honest story** (one sharp paragraph)
2. **Why this story works** (tension, turn, evidence, audience contract,
   scoped consequence)
3. **Six-beat story spine** (context to consequence)
4. **Evidence map** (`Claim | Verb Level (1-5) | Orthogonal Qualifiers |
   Evidence & Locator | Caveat`)
5. **Fragilities and reviewer resistance**
6. **Targeted rewrites** (title, abstract, section order, figure sequence, or
   key paragraphs)

**Chinese Academic Localization Rule**: When the user writes in Chinese, write
clean, idiomatic Chinese prose with Chinese section headings (例如：`最佳诚实故事`、`为何成立`、`六拍故事主干`、`证据映射表`、`薄弱环节与审稿风险`、`外科式改写目标`). Do not leave untranslated writing-framework jargon such as `Best story`, `Story spine`, `Evidence map`, `turn`, `caveat`, `overclaim`, or `reviewer` inline in Chinese prose; retain English only for paper titles, author names, standard acronyms, or established technical terms introduced once in parentheses.
