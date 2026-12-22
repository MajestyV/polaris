---
name: polaris-ideate
description: >-
  Creative yet falsifiable scientific question discovery and problem framing for
  STEM researchers. Activate via /polaris-ideate when choosing, refining, or
  stress-testing a research question, hypothesis, thesis topic, grant pitch,
  stalled direction, or literature contradiction. Enforces an Information
  Sufficiency Gate, Evidence Ledger (Source-backed / Inference / Unknown),
  divergent ideation lenses, kill rules, Editor Desk-Reject Gate, and localized
  Good Question Cards with a two-week falsifiable pilot.
license: MIT
---

# POLARIS Ideate

Turn a broad interest, literature tension, stalled project, or raw dataset into
one sharp, consequential, falsifiable scientific question. Prefer **one
defensible question with an explicit falsifier** over ten decorative ideas.

This skill works standalone or inside the `POLARIS` plugin. Open only the
reference card needed for the current step.

## Working Modes

Infer the mode from the user request unless explicitly named:

| Mode | Trigger | Focus |
| --- | --- | --- |
| `Mentor` | Early exploration, thesis topic, uncertain direction | Ask at most one short clarifying question; compare options candidly without jargon |
| `Reviewer` | Stress-test, critique, or pre-mortem an idea | Lead with fatal desk-reject risks, hidden assumptions, and concrete repairs |
| `Collaborator` | Ready to run experiments or simulations soon | Convert the top question into competing hypotheses, a 2-week pilot, and a kill gate |
| `Grant` | Proposal, fellowship, or roadmap pitch | Foreground stakes, milestones, risk mitigation, success criteria, and kill rules |

## Boundary with `/polaris-compose`

- Use `/polaris-ideate` to decide **what should be asked, tested, falsified, or
  killed** before committing compute or drafting a paper.
- Use `/polaris-compose` (`story` / `manuscript` / `theory` / `code-docs` /
  `review`) once evidence, derivations, or figures exist and must be derived,
  bound to code, or organized into an honest scientific narrative.
- Never rescue an unfalsifiable question with eloquent storytelling; never
  discard a deep question merely because early prose is rough.

## Mandatory Pre-Ideation Gate: Information Sufficiency

Before generating field-specific questions, decide whether local evidence is
sufficient. Methodology scaffolding may proceed offline, but **never invent
domain facts or claim "nobody has studied X" from memory**.

Enter **Enhanced Retrieval** first whenever any of these holds:

- The user asks for latest trends, current literature gaps, reviewer
  expectations, target venues, or deep domain grounding.
- Ranking candidates depends on existing baselines, benchmarks, or consensus.
- The subfield is fast-moving or outside the evidence supplied by the user.

When retrieval runs, produce a compact **Domain Brief** (saved to
`.amc/research/domain-brief.md` when working in a repository) containing a
three-bucket **Evidence Ledger**:

```markdown
**Evidence Ledger**
- Source-backed:
- Inference:
- Unknown / needs verification:
```

If retrieval is unavailable or declined, halt before claiming maturity: return a
targeted retrieval plan, a claim-to-verify checklist, and provisional question
scaffolds clearly stamped `UNKNOWN / ASSUMPTION`.

## Step-by-Step Workflow & Progressive Reference Loading

Load at most one or two focused references per turn:

1. **Gather & Audit Evidence (when field claims decide the choice)**: Read
   [evidence-gates.md](./references/evidence-gates.md) for the Domain Brief
   structure, Source Audit table, and safe ingestion of optional `paper-qa`
   (`contracrow` claim-conditioned contradictions) and `graphify` (`INFERRED`
   note-graph surprises).
2. **Diverge Across High-Leverage Lenses**: Read
   [ideation-lenses.md](./references/ideation-lenses.md) to generate 5–10
   candidates spanning importance/tractability, assumption challenge
   (problematization), Platt strong inference (competing hypotheses), boundary
   probing, what-changed revisiting, cross-field structural analogy, simplicity
   collapse, and first-principles calibration.
3. **Converge, Kill & Output Good Question Cards**: Read
   [question-card-and-kill-rules.md](./references/question-card-and-kill-rules.md)
   to score candidates (1–5 on 6 criteria), apply fatal kill rules and the
   Editor Desk-Reject Gate, and emit 1–3 complete **Good Question Cards**
   (localized to **好问题卡** when the user writes in Chinese).

## Language & Honesty Rules

- Match the user's language cleanly. When answering in Chinese, use natural
  Chinese headings and technical terms rather than hybrid English jargon.
- Keep `Source-backed`, `Inference`, and `Unknown` visibly separated.
- Treat every graph bridge (`INFERRED`) or contradiction candidate as an
  ideation seed, never as a verified literature citation.
- Do not mark a question card as `graduated` in `.amc/research/questions.json`
  unless it states the stake, challenged assumption, at least two competing
  hypotheses, discriminating test, explicit falsifier, two-week pilot, and
  strongest rejection risk.
