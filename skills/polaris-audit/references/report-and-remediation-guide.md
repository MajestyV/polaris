# Audit Report Schema & Actionable Upgrade Roadmap Guide

Use this reference to format the final `/polaris-audit` report so every finding
is locator-anchored, every score is evidence-calibrated, and every improvement
proposal is concrete, prioritized, and verifiable.

Match the user's language naturally: use the English template when the user
writes in English, and the localized Chinese template (`四维审计报告与参考提升方案`)
when the user writes in Chinese.

---

## Severity & Rating Calibration

### Pillar Rating Scale

| Rating (EN) | Rating (ZH) | Meaning |
| --- | --- | --- |
| `Pass` | `通过 (Pass)` | No P0 blockers and no unresolved P1 structural defects; ready for release or submission within stated scope |
| `Acceptable with Revisions` | `基本通过 / 建议小修` | Core soundness holds, but targeted P1/P2 clarity, usability, or optimization improvements are warranted |
| `Major Revision` | `需重点修改 (Major Revision)` | Substantive gaps in rigor, baseline/test coverage, usability, or scaling that materially weaken confidence |
| `Blocked` | `阻断 / 需重做 (Blocked)` | One or more P0 correctness, epistemic-integrity, security, or reproducibility blockers invalidate delivery |

### Finding Severity Levels

| Severity | Priority Tier | Criteria |
| --- | --- | --- |
| `Critical` / `High` | **P0 — Blocker** | Wrong equation/sign/unit, numerical breakdown, logic/data-leakage bug, fabricated or misattributed citation, generative data stand-in, security/firewall breach, silent claim inflation invalidating the headline claim |
| `Medium` | **P1 — High-Leverage Upgrade** | Missing negative-control test or key ablation, unmatched cost/performance evaluation, severe O(N^2) or memory/I/O bottleneck, ambiguous API/CLI contract, unclear manuscript spine or broken reference layout |
| `Low` | **P2 — Polish & Hardening** | Modularity cleanup, minor ergonomic/doc polish, micro-optimizations, optional cross-platform/tooling hardening, appendix or table-precision polish |

### Evidence-Basis Tags (Mandatory on Every Score & Finding)

- `Executed`: verified by running a test suite, linter, typechecker, or
  derivation check (cite exact command and exit status).
- `Measured`: verified by actual runtime/memory profiling (cite command, input
  scale, and observed numbers).
- `Static Inspection`: verified by reading source files, formulas, or prose.
- `Static Estimate`: analytical complexity/bottleneck reasoning not yet
  benchmarked; explicitly state what benchmark will confirm it.
- `Provisional (source-depth-limited)`: full-text cited sources, data logs, or
  runtime environments were unavailable; state what is needed to close the gap.

---

## English Report Template

```markdown
# POLARIS Audit Report: <Target Name>

- **Audit Mode**: `manuscript` | `code` | `hybrid`
- **Inspected Scope**: `<paths / sections / commits>`
- **Diagnostics Executed**: `<exact read-only commands & outcomes, or "Static inspection only (reason)">`
- **Gate Decision**: `PASS` | `REVISE` | `RE-RUN / BENCHMARK / RETRIEVAL REQUIRED`

## 1. Four-Pillar Scorecard

| Pillar | Rating | Evidence Basis | Headline Assessment |
| --- | --- | --- | --- |
| **Rigor** | ... | Executed / Static Inspection / Provisional | ... |
| **Correctness** | ... | Executed / Static Inspection | ... |
| **Usability** | ... | Executed / Static Inspection | ... |
| **Performance** | ... | Measured / Static Estimate | ... |

## 2. Locator-Anchored Findings

| ID | Severity | Pillar | Locator | Evidence Basis | Finding | Impact |
| --- | --- | --- | --- | --- | --- | --- |
| F-01 | Critical | Correctness | `path/file.py:42` or `Sec. 2, Eq. (3)` | Executed / Static | ... | ... |

## 3. Prioritized Improvement Roadmap

### P0 — Must-Fix Blockers (Immediate)

1. **[U-01 -> F-01] <Short Imperative Title>**
   - **Target Locator**: `...`
   - **Actionable Repair / Experiment**: Concrete code/equation/text repair or patch sketch.
   - **Expected Gain**: Exact correctness, rigor, or risk reduction achieved.
   - **Verification Gate**: Exact test, lint, derivation check, or entailment locator that proves closure.
   - **Effort / Risk**: Low / Medium / High; note any sign/API compatibility risk.

### P1 — High-Leverage Upgrades

1. **[U-02 -> F-02] <Short Imperative Title>**
   - ...

### P2 — Polish & Long-Term Hardening

1. **[U-03 -> F-03] <Short Imperative Title>**
   - ...

## 4. Next-Step Handoff

- State explicitly that no source files or claims were modified during this read-only audit.
- Ask which P0/P1 items the user authorizes to apply (handing governed document rewrites to `/polaris-compose` or applying approved code patches directly).
- For high-stakes signs, units, tolerances, or final manuscript sign-off, offer an optional multi-model blind cross-audit (`/gemini-grok-collab`).
```

---

## Chinese Report Template (中文输出模板)

```markdown
# POLARIS 审计评估报告：<对象名称>

- **审计模式**：`manuscript`（文稿） / `code`（代码） / `hybrid`（文稿+代码联合）
- **检查范围**：`<文件路径 / 章节 / 模块>`
- **已执行的只读诊断**：`<实际运行的测试/lint/性能分析命令及结果，或说明仅静态审查的原因>`
- **门禁结论**：`PASS（通过）` | `REVISE（需修订）` | `RE-RUN / BENCHMARK / RETRIEVAL REQUIRED（需补充实验、基准测试或全文检索）`

## 1. 四维评估总览

| 评估维度 | 评级 | 证据基础 | 核心结论 |
| --- | --- | --- | --- |
| **严谨性 (Rigor)** | ... | 已执行 / 静态审查 / 受限于资料深度 | ... |
| **正确性 (Correctness)** | ... | 已执行 / 静态审查 | ... |
| **可用性 (Usability)** | ... | 已执行 / 静态审查 | ... |
| **性能评估 (Performance)** | ... | 实测 / 静态复杂度分析 | ... |

## 2. 问题定位清单

| 编号 | 严重度 | 维度 | 精确定位 | 证据基础 | 发现的问题 | 潜在影响 |
| --- | --- | --- | --- | --- | --- | --- |
| F-01 | Critical | 正确性 | `file.py:42` 或 `第 2 节 Eq. (3)` | 已执行 / 静态审查 | ... | ... |

## 3. 分级参考提升方案

### P0 — 阻断项（必须优先修复）

1. **[U-01 对应 F-01] <具体改进标题>**
   - **目标位置**：`...`
   - **具体改进方案**：给出可直接落地的公式修正、代码补丁思路或补充实验设计。
   - **预期收益**：明确说明在严谨性、正确性、可用性或性能上的量化/定性收益。
   - **验证门禁**：给出验证修复生效的具体测试命令、断言、全文定位或基准指标。
   - **改动成本 / 风险**：低 / 中 / 高，说明是否影响接口兼容、物理符号或复现基线。

### P1 — 高价值重点提升

1. **[U-02 对应 F-02] <具体改进标题>**
   - ...

### P2 — 体验打磨与长期加固

1. **[U-03 对应 F-03] <具体改进标题>**
   - ...

## 4. 下一步建议

- 明确说明本次审计为**只读分析**，未擅自修改任何原稿论断、符号、数值或源代码。
- 询问用户授权落地哪些 P0/P1 改进项（文稿规范重构可衔接 `/polaris-compose`，代码优化可直接实施并跑通回归测试）。
- 若涉及高风险物理符号、单位换算、数值容差或投稿前终审，可提示启用多模型盲审（`/gemini-grok-collab`）。
```

---

## Quality Self-Check Before Delivering Any Audit

1. Did every finding include a real locator and honest evidence-basis tag?
2. Did you refrain from fabricating any DOI, test result, or speedup figure?
3. Are all four pillars (**Rigor**, **Correctness**, **Usability**,
   **Performance**) evaluated explicitly, with zero conflation between
   `Measured` and `Static Estimate`?
4. Does every `P0` and `P1` upgrade include a concrete repair blueprint AND a
   falsifiable verification gate?
5. Did you preserve read-only discipline without silently altering claims,
   signs, units, or source files?
