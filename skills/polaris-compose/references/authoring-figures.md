# Figure, Diagram, Plot, and Table Authoring

This manual is the cross-STEM figure, diagram, plot, and table authoring
guide for `POLARIS Compose`. Manuscript claim discipline lives in
[manuscript.md](./manuscript.md). Story sequence and figure-as-argument
framing live in [story-framing.md](./story-framing.md). Claim-strength review
lives in [review.md](./review.md). Venue presentation cues live in
[domain-fluency.md](./domain-fluency.md). Executable artifact binding lives in
[code-tracking-spec.md](./code-tracking-spec.md).

POLARIS Markdown drafts stay venue-neutral. Font family, column width, and
caption placement are applied at publication handoff. When presentation goals
conflict, honor the five-layer priority hierarchy: Evidence integrity >
Claim calibration > Research argument > Narrative arc > Style. A cleaner
layout never overrides a missing locator, a mismatched unit, or an inflated
caption verb.

Keep every syntax example inside a fenced code block. Do not add a live
reference heading to this index manual.

## Scan-First Clarity and Calibrated Self-Contained Captions

A reader who scans only the core figures, tables, and captions should recover
the central empirical or conceptual claim without decoding the entire body
text. If that scan fails, the visual argument is incomplete even when the
prose is careful.

Core results figures and tables require substantive, self-contained captions.
Each caption covers four parts:

1. What is shown: the plotted quantity, the compared methods or regimes, and
   the panel roles.
2. The experimental or simulation setting, including the split, ensemble,
   operating point, or PVT corner.
3. The metric, the unit, and the uncertainty definition, such as seed
   standard error, bootstrap interval, or instrument repeatability.
4. The key comparison the reader should inspect, named in the same units as
   the pixels or cells.

Claim-strength conservation applies inside captions. A caption must never
raise the verb level, and must never attach an unearned orthogonal qualifier
(`Mechanism`, `Generality`, or `Application`), beyond what the
Results-as-Validation table in [manuscript.md](./manuscript.md) and the
unified 5 x 3 scale in [review.md](./review.md) sustain. A matched-budget
gain remains a matched-budget gain. Interpretation that exceeds the plotted
comparison belongs in Discussion, and only at the strength those tables
allow.

Align pixels, caption, and body prose on the exact same data, units,
split or corner, and uncertainty representation. If the body reports a
standard error over seeds, the figure shows that same uncertainty. If the
caption names a split or a PVT corner, every plotted point comes from that
split or corner. A caption that names one metric while the axis shows another
is a Layer-1 reporting failure.

## Layer-1 Evidence Integrity: Qualitative Evidence and Generative-Image Red Line

Never use a text-to-image model or a generative diffusion model to fabricate,
enhance, or stand in for experimental observations, micrographs, device
photographs, waveforms, simulation field maps, or numerical plots. Treat any
undisclosed generative stand-in for scientific data as a Layer-1
evidence-integrity failure. If a conceptual non-data schematic uses an
illustrative asset, mark it explicitly as an illustrative schematic. Never
present that asset as measured or simulated data.

Show raw or qualitative evidence when appearance is the claim. Across STEM,
that includes micrographs from SEM, TEM, or AFM; chip layouts and die
photographs; oscilloscope or SPICE waveforms; molecular or crystal
structures; simulation snapshots; and vision or audio generation outputs.
Place direct qualitative samples and honest failure cases beside aggregate
metrics. A mean score without a representative success and a representative
failure hides the regime where the claim actually holds.

When an algorithm, solver loop, or numerical kernel is concise, include clean
pseudocode or a short self-contained code block. Align symbols and signs with
the Track B `spec` page. Do not bury the update inside dense prose when a
reader needs the exact recurrence, residual, or stopping rule.

## Anti-Slop Diagram Craft and Single-Concept Visual Discipline

Reserve Figure 1, or the core schematic, for the single defining idea or
mechanism. Move exhaustive multi-stage training pipelines, data loaders, and
auxiliary blocks to a dedicated later figure or to an appendix. Do not pack
every box and hyperparameter into one cluttered multi-row wall. A hero figure
that cannot be read at a glance is a note dump, not an argument.

When explaining a methodological or physical difference, prefer a side-by-side
prior-versus-proposed visual comparison with concrete quantities over
abstract boxes. Name the operator, the width, the residual, or the measured
delta. A pair of unlabeled rectangles does not show a scientific contrast.

Use a clean academic diagram grammar:

- Default to high-contrast pure black, or dark ink, for text, crisp thin
  borders, and sharp, short, gap-filling arrows. Reserve muted gray strictly
  for secondary hierarchy so gray is never the darkest stroke.
- Eliminate typical AI-generated web-card artifacts: all-caps micro-category
  badges with wide letter spacing, drop shadows or glows, decorative bolding
  across entire label categories, pale gray curved arrows, and unnecessary
  internal divider lines. Prefer subtle light fill blocks separated by clean
  whitespace gaps.
- Fit text cleanly to container geometry. Avoid tiny labels floating inside
  oversized boxes or cramped text that clips a border. Keep boxed callouts
  and prompt blocks cleanly enclosed.

Prefer version-controlled vector source code, such as Python or Matplotlib,
SVG, HTML or CSS printed to vector PDF, or TikZ, co-located next to the
rendered figure artifact. Opaque manual slide decks hide the data path and
make later corrections untraceable. As an optional agentic workflow
heuristic, generate three or four distinct candidate layouts side by side on
one preview sheet and let the researcher pick the cleanest structure before
refining details.

A compact orientation diagram quotes every label that contains parentheses:

```mermaid
flowchart LR
  n1["Prior method (matched budget)"] --> n2["Proposed update"]
  n2 --> n3["Held-out comparison"]
```

## Quantitative Plotting and Vector-First Handoff Heuristics

Plotting geometry and font-export rules below are recommended engineering and
publication-handoff heuristics. Override them whenever the physical scale,
the data topology, or the target venue requires otherwise.

- Choose readable, manually set round tick intervals on linear axes instead
  of awkward auto-generated float ticks. Preserve logarithmic or decade ticks,
  and physical constants, where those ticks carry the scientific meaning.
- Match aspect ratio to the data. Slightly wider-than-tall landscape
  rectangles work well for two-dimensional response or scaling curves. Square
  or portrait geometries remain appropriate for phase diagrams, spectra,
  correlation matrices, micrographs, or chip floorplans.
- Keep bar geometries crisp and avoid rounded bars. Add subtle low-contrast
  dashed reference grids only when they aid value readout. Match label, tick,
  and legend typography so the figure remains legible near caption scale at
  100 percent of the final print width.
- Never rely on color alone to distinguish series or regimes. Pair a
  colorblind-safe or perceptually uniform palette, such as a blue-orange
  diverging map or a perceptually uniform sequential map, with distinct
  markers, line styles, direct annotations, or hatching. Avoid a red-green
  sole contrast.
- Export plots and technical diagrams as vector graphics, `PDF` or `SVG`,
  with embedded selectable or editable fonts. In Matplotlib, a common
  handoff setting is TrueType `pdf.fonttype=42`, with tight bounding-box
  cropping through `bbox_inches="tight"` or a later `pdfcrop` pass. Never
  rasterize vector HTML or SVG through PNG into PDF. Reserve high-DPI raster
  (`PNG` or `JPG`) strictly for genuinely raster content: photographs,
  microscopy, field renders, and generated image samples.

A missing axis label, a cropped uncertainty band, or a legend that covers the
comparison region is a reporting defect, not a style preference.

## Minimal-Ink Tables and Uncertainty-Aware Highlighting

Omit vertical rules by default unless a target venue explicitly specifies
them. Maintain clean horizontal spacing, uniform numeric column widths,
explicit units, metric-direction cues such as higher or lower better, and
consistent decimal precision within each column. Mixed precision in one
column, such as `0.12` beside `0.1200` without a stated reason, is precision
drift.

Bold at most the best value per column. Never bold entire rows or all
headers. Apply that emphasis only when the lead is meaningful relative to
the reported uncertainty, standard error, or confidence interval. If multiple
methods overlap within uncertainty, highlight the ties honestly or omit
bolding rather than visually overclaiming a winner.

Keep one table focused on one scientific message. Do not mix a main
comparison and a module ablation into one overloaded grid. Split the table
and give each grid its own caption, locator, and Results-as-Validation row.

## Venue-Aware Layout, Caption Placement, and Cross-Referencing

Font family, sans-serif versus serif, and caption placement are
venue-governed. Consult [domain-fluency.md](./domain-fluency.md) for Nature,
IEEE, APS, AIP, ACS, and ML or CV conference conventions. Never assume that
table captions go below tables at every venue. Apply those rules at
publication handoff. Keep the Markdown draft venue-neutral until that step.

Reference every figure and table at least once in body prose. Place
post-Introduction figures close to their first discussion. Give hero figures
full row width so that one row carries one concept. Pair secondary ablations
with aligned visual centers and caption baselines.

Balance visual rhythm naturally across empirical papers. Do not force
decorative figures into legitimately text-dense theory or mathematical
papers. A derivation page that already carries the argument in equations does
not need a filler schematic on every screen.

## Machine-Readable Provenance Binding

A `manuscript` page may declare optional `artifacts[]` entries. Each entry is
either a string path or a provenance object. Extra object keys are optional.
This keeps `spec`-tier artifacts such as netlists and STA reports unaffected.
Do not introduce a new top-level `figures[]` key.

Use a provenance object when a rendered figure or table must bind to a
version-controlled source and to the claim it supports:

```json
{
  "schema": "amc.spec/v1",
  "tier": "manuscript",
  "authority": "manuscript",
  "artifacts": [
    "figures/layout.svg",
    {
      "path": "figures/fig1.pdf",
      "id": "fig-1",
      "kind": "plot",
      "source": "scripts/plot_fig1.py",
      "claim": "Matched-budget error falls on the held-out split."
    },
    {
      "path": "figures/table1.md",
      "id": "table-1",
      "kind": "table",
      "source": "logs/table1.json",
      "claim": "The lead remains inside the reported seed uncertainty."
    }
  ]
}
```

Allowed `kind` values are `plot`, `diagram`, `photo`, and `table`. The
`path` field names the rendered artifact. The `source` field names the
script, log, or vector file that produced it. The `claim` field restates the
caption-level comparison without raising verb strength.

A missing rendered path remains a contract failure. A declared `source` that
does not resolve is a visual-provenance failure. Keep image alternative text
non-empty on every embedded figure so a scan of the Markdown still recovers
the claim. Keep table decimals consistent with the caption and with the
logged metric.

After binding artifacts, lint the page and hand claim-strength questions to
[review.md](./review.md). Venue font and caption-position rules remain in
[domain-fluency.md](./domain-fluency.md) until publication handoff.
