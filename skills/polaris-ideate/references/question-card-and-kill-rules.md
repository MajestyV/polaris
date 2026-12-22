# Convergence Rubric, Kill Rules & Good Question Cards

Use this reference in Stage 0 after generating 5 to 10 candidate questions.
Converge ruthlessly: killing weak questions early saves weeks of compute,
algebra, and dead-end drafting.

## Six-Criterion Scoring Matrix (1 to 5)

| Criterion | What a 5 looks like |
| --- | --- |
| **Importance** | Answer changes a model, physical understanding, design rule, or field decision |
| **Feasibility** | Credible discriminating evidence is obtainable within declared resources |
| **Falsifiability** | Concrete observable outcomes exist that would decisively weaken or kill the idea |
| **Evidence leverage** | A small, cheap pilot shifts scientific belief substantially |
| **Originality** | Attacks a genuine assumption or transfers a non-trivial structure across fields |
| **Downside learning** | Even a negative or null result teaches a publishable boundary condition |

## Six Fatal Kill Rules (Drop or Park Immediately)

Discard or park any candidate that triggers a kill rule unless explicitly
repaired first:

1. **No stake**: nobody's theory, measurement, design, or decision changes if
   the answer is yes versus no.
2. **Gap-only novelty**: relies purely on "nobody has done X" without explaining
   why X matters or why prior work bypassed X.
3. **Unfalsifiable framing**: cannot state an observable result that would prove
   the core hypothesis wrong.
4. **Resource mismatch**: requires compute, fabrication, or data orders of
   magnitude beyond the researcher's declared constraints.
5. **Method-first trap**: selects a fashionable model or tool before validating
   that the underlying problem is real and unsolved by simpler baselines.
6. **Unpaid complexity**: adds architectural or mathematical machinery without a
   falsifiable ablation showing what the extra complexity buys.

## Editor Desk-Reject Gate

Before graduating the top 1 to 3 finalists, stress-test each against four
senior-editor rejection questions:

- Could a simpler baseline or known physical limit reproduce the expected gain?
- Is the claimed mechanism testable, or only an observational correlation?
- Is the scope clearly bounded, or does the pitch promise universal impact from
  one toy regime?
- What is the single strongest objection a skeptical domain reviewer will write
  in paragraph 1, and does the proposed two-week pilot directly answer it?

## Good Question Card Template (English)

```markdown
## Good Question Card

**Working title:** ...
**Research question:** ...
**Why it matters:** ...
**Core assumption challenged:** ...
**Competing hypotheses:** H1 ...; H2 ...; H3 ...
**Discriminating observation or experiment:** ...
**What would falsify it:** ...
**Two-week pilot:** ...
**Data / compute / resources needed:** ...
**Strongest reviewer objection:** ...
**Provenance status:** Source-backed / Inference / Unknown (list seeds if any)
**Best next action:** ...
```

## 好问题卡模板（中文默认输出）

当用户使用中文交流时，使用自然中文标题与术语，避免夹生英文标签：

```markdown
## 好问题卡

**暂定题目：** ...
**核心研究问题：** ...
**为什么值得做（学术或工程价值）：** ...
**它挑战了什么默认假设：** ...
**竞争性假说：** H1 ...；H2 ...；H3 ...
**关键判别观测或实验：** ...
**什么结果会直接推翻它（证伪条件）：** ...
**两周内可完成的最小验证方案（含去留门禁）：** ...
**所需数据、算力或实验资源：** ...
**审稿人最可能提出的最强质疑：** ...
**证据来源状态：** 已有文献支撑 / 推理假设 / 待检索核实
**下一步动作：** ...
```

## Graduation Schema (`.amc/research/questions.json`)

When saving to `.amc/research/questions.json` (`schema: "polaris.questions/v1"`),
keep early drafts at `"status": "candidate"` and record dropped ideas in
`killed_candidates[]` (negative-result memory). Promote a card to
`"status": "graduated"` only when all required fields (`working_title`,
`research_question`, `why_it_matters`, `core_assumption_challenged`, at least
two `competing_hypotheses`, `discriminating_test`, `falsifier`,
`two_week_pilot`, `strongest_rejection_risk`) are populated; `polaris doctor
--profile research --strict` checks this schema automatically.
