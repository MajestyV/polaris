# Manuscript Drafting

This manual guides scientific and engineering manuscript Markdown across all
STEM fields. Priority-domain evaluation and reporting conventions live in
[domain-fluency.md](./domain-fluency.md). Narrative framing, resolved tension,
source depth, and audience-contract rules live in
[story-framing.md](./story-framing.md). Visual, diagram, plot, table, and
vector-export craft lives in [authoring-figures.md](./authoring-figures.md).
A `manuscript` page states the claim, the method, and the evaluation gates.
Rendering rules live in [authoring-katex.md](./authoring-katex.md). Citation
rules live in [authoring-citations.md](./authoring-citations.md). After a
draft exists, run the adversarial pass and unified 5 x 3 claim-strength check
in [review.md](./review.md). Theory conventions remain in
[derivation-spine.md](./derivation-spine.md). Executable bindings remain in
[code-tracking-spec.md](./code-tracking-spec.md).

Keep the page domain-neutral. Bind laboratory constants, process corners,
hardware names, and project-specific cutoffs in the repository `docs/` pages
that own those numbers. The manuscript reports those numbers only after they
appear in a saved config, a logged run, and a table locator.

## Optional Results and Artifacts Bindings

A `manuscript` `amc-spec` fence may declare optional `results[]` and
`artifacts[]` fields. Use them to bind a reported table or figure metric to a
saved file inside the repository.

Each `results[]` entry defines `id`, `metric`, `unit`, and `path`. The path
must resolve to an existing file. A missing path emits
`CONTRACT_MISSING_RESULT`. Each `artifacts[]` entry accepts either a string
path or an optional provenance object
`{"path": "...", "id": "...", "kind": "plot|diagram|photo|table", "source": "...", "claim": "..."}`.
A missing `path` emits `CONTRACT_MISSING_ARTIFACT`. A declared missing
`source` emits `CONTRACT_MISSING_ARTIFACT_SOURCE`. Extra keys remain optional,
so `spec`-tier paths stay unaffected. Do not introduce a new top-level
`figures[]` key.

```json
{
  "schema": "amc.spec/v1",
  "tier": "manuscript",
  "authority": "manuscript",
  "results": [
    {"id": "main-mae", "metric": "MAE", "unit": "1", "path": "logs/table1.json"}
  ],
  "artifacts": [
    "logs/eval_run.txt",
    {
      "path": "figures/fig1.svg",
      "id": "fig-1",
      "kind": "plot",
      "source": "scripts/plot_fig1.py",
      "claim": "Matched-budget error falls on the held-out split."
    }
  ]
}
```

A number that appears only in prose, with no `results[]` path and no table
locator, is not yet a reported result.

## Paragraph Clarity and Reverse Outlining

Write one message per paragraph. State that message in sentence 1. Keep nouns
self-contained: a reader who skipped the previous paragraph should still know
what each named object is. Connect consecutive sentences by an explicit
relation: cause, contrast, consequence, or refinement. A paragraph that lists
facts without a relation is a note, not an argument.

After a section exists, reverse-outline it. List the thesis, then the topic
sentence of each paragraph, then the supporting evidence under that sentence.
Trim or rewrite any paragraph that fails the clarity test: if this paragraph
is removed, does the argument still stand? A paragraph that can vanish without
changing the claim is filler. A paragraph whose removal breaks the claim must
keep its topic sentence and its evidence locator.

Prefer concrete nouns over stacked modifiers. Name the operator, the dataset
split, the metric, and the unit. Replace a vague intensifier with the measured
delta and the comparison baseline.

## Backward-then-Forward Abstract and Introduction

Plan the abstract and introduction backward, then write them forward.

Backward planning starts from the technical bottleneck. Name the failure that
current methods exhibit under a stated setting. Then name the core insight
that removes that bottleneck. Then name the concrete mechanism that implements
the insight. Then name the verifiable gains, including the regime where the
gains are claimed and the regime where they are not.

Forward prose follows a different order. Open with the task and the setting.
Then state the specific failure mode of prior methods. Avoid a naive-baseline
plus incremental-patch framing: do not invent a weak straw method whose only
role is to make a small patch look large. Then introduce the proposed
framework or method as the mechanism that addresses the named failure. Close
with a summary of quantitative findings and the boundaries of those findings.

The abstract is a compressed form of that forward path. Every number in the
abstract must reappear in a table, a figure, or a logged result. Every
boundary sentence in the abstract must reappear in Discussion.

**Introduction Scope Boundary**: Keep method-level implementation details—
dataset versions, hyperparameters, library or tool versions, and low-level
ablation settings—out of the Introduction. If a reader needs context that has
not yet been introduced to parse a sentence in the Introduction, move that
detail to Methods or Experiments.

**Terminology Hygiene**: Avoid coining unnecessary new jargon or acronyms
when plain technical terms already exist; define every new domain term once
before reuse.

## Method Section Triad

Open the method section with a clean pipeline diagram or a Mermaid overview.
Decompose later subsections directly from the pipeline modules. A subsection
that does not correspond to a module, a data contract, or a training or
sampling step is usually misplaced background. Prefer specific, informative
headings for method and analysis sections over generic labels, and avoid
unnecessary single-child subsection wrappers unless a module boundary
genuinely warrants one.

```mermaid
flowchart LR
  n1["Task and data contract"] --> n2["Representation module"]
  n2 --> n3["Forward update"]
  n3 --> n4["Solve, train, or synthesize"]
  n4 --> n5["Evaluation gate"]
```

Every module subsection covers three parts in crisp sequence.

Motivation names the concrete bottleneck. State what fails, under which
setting, and why a generic extra layer, a longer schedule, or an unmatched
corner does not remove the failure.

Design names the representation, the symmetry, the circuit block, or the data
structure, then the forward pass: input, steps, and output. Keep tensor names,
signal widths, port units, and axis order aligned with the executable spec.
If the module consumes a score, a force, a current, or a residual, copy the
sign convention from the theory handoff.

Technical advantage states why the design improves stability, scaling,
accuracy, delay, power, or yield. Tie the advantage to a later ablation. An
advantage that no experiment tests is a hypothesis, not a result.

## Experiments, Minimal-Ink Tables, and Results-as-Validation

Experiments do three jobs.

First, compare against strong and fair baselines. Match budget, splits,
seeds, process corner, and measurement setup. A baseline trained for fewer
steps, evaluated on a different split, or timed at a different PVT corner is
not a fair comparison.

Second, ablate components one-to-one with the claimed mechanisms. If the
method section claims three modules, the ablation table tests those three
modules. An ablation that removes an unclaimed helper does not validate the
claim.

Third, stress-test out-of-distribution, harder, or off-corner regimes, and
report honest failure modes. A method that wins on the training distribution
and collapses on a shifted geometry, a slower clock, or a hotter corner must
say so.

Minimal-ink tables keep the reader inside the comparison. Put metric
direction in the header, such as error or MAE down, EDP, PPA, delay, or power
down, pass-rate or accuracy up, or residual after convergence down. Write
explicit units. Keep consistent decimal precision. Give one table one
message. Split a table that mixes a main comparison with an ablation.

Results-as-Validation is a working-note table. It is not a mandatory sidecar
file. Fill it before writing Discussion so Discussion never silently inflates
Results.

| Results Unit | Claim Tested | Concrete Evidence and Locator | Confirmatory Condition | Allowed Interpretation | Interpretation NOT Allowed |
| --- | --- | --- | --- | --- | --- |
| Main table row | Matched-budget gain | Table 1, seed-mean MAE or pass-rate | Same split, steps, seeds, or corner | Improves under the matched setting | Causes a general physical law |
| Ablation row | Module necessity | Table 2, module removed | Same budget as the full model | The module contributes on this task | The module is universally required |
| Stress figure | Regime boundary | Figure 3, shifted split or off-corner run | Same metric and unit as Table 1 | The gain shrinks outside the trained or nominal regime | The method fails in every shifted setting |

If a Results unit has no locator, it is not yet a result. If Discussion uses
a stronger verb than the Allowed Interpretation cell, rewrite Discussion.

## Figure as Compressed Argument

Plan each figure around one dominant scientific question. Give the figure a
hero panel that answers that question. Assign distinct panel roles: setup,
mechanism, comparison, ablation, and boundary. A panel that repeats the hero
panel in a second colormap is decoration. Full visual, diagram, plot, table,
and vector-export craft lives in
[authoring-figures.md](./authoring-figures.md).

Align pixels, caption, and body text on the same data, the same unit, and the
same uncertainty. If the body reports a standard error over seeds, the figure
must show that same uncertainty. If the caption names a split or a PVT
corner, the plotted points must come from that split or corner.

Core figures and tables require substantive, self-contained captions so a
scanner grasps the claim without decoding the full body text. Conserve verb
strength and orthogonal qualifiers as specified in [review.md](./review.md).
Reserve interpretation that exceeds the plotted evidence for Discussion, and
only at the strength allowed by the Results-as-Validation table.

Generative text-to-image stand-ins for scientific observations, micrographs,
waveforms, or plots are forbidden. That prohibition is a Layer-1 evidence
integrity rule.

## Conclusion, Appendix Governance, and Publication Handoff

**Conclusion Beyond Abstract**: The closing section (`Conclusion` or
`Conclusion and Discussion`) must go beyond paraphrasing the abstract:
synthesize implications, explicit limitations, failure boundaries, and
forward scientific or engineering consequences within the validated scope.

**Appendix Governance and Synchronization**: Apply the same writing, figure,
and evidence standards to the appendix as to the main body. Give every
appendix section or subsection framing prose, never a bare table or plot
dump. Verify that every main-text pointer (`Appendix A`, `附录 A`) resolves
and stays synchronized whenever main-text numbers or names change. Include a
concise appendix contents list when an appendix spans many pages.

**Minimal-Diff Revision Default**: When polishing or revising an existing
manuscript draft, present minimal, rationale-backed edit suggestions rather
than silently rewriting the author's voice, claims, signs, or reported
numbers.

**Publication Handoff Notes (Post-Markdown Submission)**: Before journal,
conference, or preprint submission, after `export-bib`, check the target
venue's LLM-use disclosure policy. Synchronize plain-text submission
abstracts by stripping raw LaTeX or Markdown commands and verifying symbols
and links. Strip author comments, `TODO` or `FIXME` notes, and stale files
from public source packages. Ensure any accompanying code repository README
states exact reproduction commands, license, links, and citation metadata.

## Assertive Scientific Voice and Advisory Diagnostics

Write directly by default. Match verb strength to evidence. Hedge only where
a causal or generalization inference changes the claim. Keep internal
assistant or workflow chatter out of the manuscript. The reader needs the
scientific claim, the evidence, and the boundary.

Optional writing diagnostics run with `polaris lint <draft.md> --advisory`
or the backward-compatible `amc.py lint <draft.md> --advisory`. They emit
non-blocking judgment prompts. They are never word bans and never authorship
detectors.

`WRITING_THROAT_CLEARING` flags redundant filler openers. Treat the warning
as a prompt to start with the claim.

`WRITING_VAGUE_INTENSIFIER` flags empty intensifiers. Replace the intensifier
with a measured delta, a baseline name, or a regime bound.

`WRITING_UNDEFINED_ACRONYM` flags a short all-caps token that appears twice
without a parenthetical definition. Define the acronym on first use, or
rewrite the token as ordinary words. The allowlist covers common STEM,
semiconductor, integrated-circuit, and AGI tokens such as MOSFET, CMOS, RTL,
STA, PPA, SPICE, AGI, and RLHF.

The following six prompts are opt-in `--advisory` findings. Each uses
`severity="warning"` and stays silent unless `--advisory` is passed.

`WRITING_EMPTY_IMAGE_ALT` flags embedded Markdown images (`![](...)`) with
empty alt text.

`WRITING_CONSENSUS_WITHOUT_CITE` flags uncited consensus assertions, such as
`"widely believed"`, `"commonly assumed"`, `"普遍认为"`, or `"众所周知"`,
that lack a `#ref-` citation in the same sentence.

`WRITING_FIGURE_REF_MISMATCH` checks prose figure references only against
explicitly anchored labels (alt text, caption line, or `artifacts[].id`). It
never infers numbers from image order.

`WRITING_UNRESOLVED_TODO` flags stray whole-word `TODO` or `FIXME` markers in
manuscript prose, outside fenced code blocks and reference blocks.

`WRITING_TABLE_PRECISION_DRIFT` flags a Markdown table column with at least
three plain decimal numbers showing inconsistent decimal precision. The check
skips scientific notation, `±` uncertainty cells, integers, and mixed-unit
cells.

`WRITING_APPENDIX_REF_UNRESOLVED` flags a prose pointer such as `Appendix B`
or `附录 B` that has no matching appendix heading in the same document.

A clean `--advisory` pass does not prove that the manuscript is true. It only
asks the author to inspect voice, specificity, acronym hygiene, figure
anchors, table precision, and appendix pointers. Claim strength, citation
verification, and numerical provenance remain review duties.

## Delivery Gate

Before treating a draft as ready, reverse-outline the argument, fill the
Results-as-Validation table, check figures and appendices, and lint the page.
Use `--strict` for rendering, citation, and hygiene findings. Use
`--advisory` only as a writing prompt.

The v2 citation workflow is: run `polaris verify-citations --online` (or
`amc.py verify-citations --online`) to write `.amc/citations.json`, format
jumps with `polaris cite-format` / `amc.py cite-format`, then run
`polaris lint --strict` / `amc.py lint --strict`. Optional gates are
`--require-claim-audit` and `polaris export-bib` / `amc.py export-bib` for
LaTeX journal submission. Hand the draft to [review.md](./review.md) before
any claim is strengthened during polishing.
