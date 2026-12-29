# POLARIS v3.0 架构设计蓝图（Mode B 双模型综合报告）

> **档案说明**：本文件归档了 `POLARIS` v3.0 的前置架构论证与八大外部仓库实地源码审计结论，由 Antigravity（Gemini）与 Grok（`grok-4.7`，`effort=high`）按 `/gemini-grok-collab` Mode B（盲评 Round 0 → 源码核查 → 2 轮有界交叉质证 → 综合收口）共同形成。  
> **命名落地映射**：方案获批后正式定名为 **`POLARIS`**，草案中的占位名与已落地组件一一对应如下：`scientific-research-studio` → `POLARIS` 插件（`polaris`）；`/research-pilot` → `/polaris`；`/research-ideation` → `/polaris-ideate`；`/academic-markdown-composer`（新内核）→ `/polaris-compose`；`research-diverge` / `research-audit` → `polaris-diverge` / `polaris-audit`。实时实施状态见 `docs/DEVELOPMENT_STATUS.md`。

---

## 1. 核心目标与工程约束

将原有纯文档校验/写作技能升级为**能够让智能体做“可靠且富有创造力”科研的 Skill 套件与辅助科研智能体**，同时严格满足五项硬约束：

1. **保留 Skill 格式可插入性**：核心能力必须支持直接以标准 `skills/<name>/SKILL.md` 目录形式独立复制插入与 `/slash` 唤醒，跨平台兼容 **Windows、macOS、原生 Linux（Ubuntu）与 WSL2**。
2. **上下文窗口零膨胀（Progressive Disclosure）**：绝不将重型运行手册、GPU/VLM/服务器栈或全局 `always_on` 规则硬塞入日常工作上下文；保持“按需加载、每次最多打开一份主参考手册”的轻盈体验。
3. **离线零依赖可靠性内核不可破坏**：纯 Python 3.10+ 标准库离线校验器（`polaris lint` / `verify-derivation` / `fix` / `doctor`）100% 保持无外部第三方依赖、无网络强依赖。
4. **合规与许可证洁净**：核心保持纯 **MIT 协议**，严禁混入带商业阈值条款的源码（如 MinerU 附加条款），严禁默认开启灰色盗版文献下载渠道（Sci-Hub/LibGen/Tor）。
5. **通用理工科视野 + 六大优先熟练域**：面向全理工科科研工作者，优先深耕计算物理、生成模型、AI4Science、半导体物理及器件、先进集成电路（VLSI/EDA）与通用人工智能（AGI），且技能树内不硬编码任何项目/实验室私域常量。

---

## 2. 八大候选仓库实地审计与处置矩阵

> 审计基准：对照原有可靠性内核（三轨写作/推导/代码契约 + 4 层零幻觉引文 + OTDV 推导验算）以及 Antigravity 内置 `scientific-literature` 插件（`literature-search-openalex`、`literature-search-arxiv`、`literature-search-biorxiv`、`literature-search-europepmc`、`pubmed-database`、`paper-finder`、`paper-processing`、`citation-checker`、`dataset-curator`）。

| 编号 | 仓库 | 实测许可证与合规风险 | 运行时重量与依赖 | 相对核心与现有插件的独特价值 | 最终处置决策 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | `good-question` | **MIT**（2026, Rimagination） | 纯 Markdown + PS1 校验脚本（零运行时依赖） | **核心创造力与选题引擎**：信息充分性门禁、9 大发散透镜、Platt 强推论竞争假设、淘汰铁律、编辑拒稿门禁、`Source-backed / Inference / Unknown` 证据账本、本地化**好问题卡**与两周可证伪 Pilot。 | **深度吸收（原创 MIT 重写）**：落地为可独立复制技能 `/polaris-ideate`。 |
| **2** | `good-story` | **MIT**（2026, Rimagination） | 纯 Markdown + PS1 校验脚本（零运行时依赖） | **科学叙事架构与防夸大校准**：`已解决张力（Resolved Tension）` 六拍主干、5 层冲突优先级、三方读者契约、源深度铁律、12 项故事诊断测试、领域校准包、中文去夹生英文规范。 | **深度吸收（原创 MIT 重写）**：落地为 `/polaris-compose` 的 `references/story-framing.md`，并与 `review.md` 5 级动词尺度正交统一。 |
| **3** | `scansci-pdf` | **MIT**（2024–2026）；**高危合规风险**：默认策略 `fastest` 且部分配置启用 `scihub_enabled=true` | 重型 Python 3.11+ CLI + 20 工具 MCP + 反检测浏览器 + 可选 Tor | 补齐中文库（NCPSSD/知网/万方/维普）、高校 WebVPN/CARSI/EZProxy、Elsevier/Springer TDM 官方 API 车道与下载前人工确认队列。 | **混合（轻吸收 + 可选外部适配器）**：吸收“队列先行 + 人工确认”流程；`doctor --profile research --strict` 离线实查 `legal_only`（`scihub_enabled=false`）。 |
| **4** | `MinerU` | **Apache 2.0 + 附加商业条款**（MAU > 1 亿或月收入 > \$2000 万须商业许可 + 在线署名条款） | 重型本地 ML/VLM/ONNX/PyTorch CLI | 学术 PDF 复杂 LaTeX 公式恢复、多栏复杂表格、中英文 OCR、稳定页块定位器（`doc:{id}/tier:{t}/page:{p}/block:{b}`）与分段续读协议。 | **混合（吸收协议 + 外部升级车道）**：默认使用内置 `paper-processing`，仅在密集公式/扫描件/中文 PDF/复杂表格失败时升级外部 `mineru` CLI；`--remote` 须显式授权。 |
| **5** | `pyalex` | **MIT**（2022, Jonathan de Bruin） | 轻量 Python 库（`requests` + `urllib3`） | OpenAlex API 封装。实测核心 `verify_citations.py` 已支持 `OPENALEX_API_KEY`，且 `literature-search-openalex` 已完整覆盖检索。 | **跳过（零重复造轮子）**。 |
| **6** | `paper-qa`（PaperQA2） | **Apache 2.0**（FutureHouse） | 重型 Python 3.11+ RAG 引擎（LiteLLM + 向量库 + 外部 LLM/Embedding 费用） | 写前多 PDF 精准证据综合（页码锚定）以及 `contracrow` 条件论断支持/矛盾标定。 | **混合（吸收方法 + 可选外部后端）**：以两步流水线写入 `.amc/research/evidence.json`，严禁直接写入 `## References`。 |
| **7** | `graphify` | **Apache 2.0**（历史部分 MIT） | 中量 Python 3.11.5+ CLI + `graphify-mcp`（tree-sitter + NetworkX + Leiden；代码解析 0 LLM） | (1) 0-LLM 确定性代码 AST 图谱（含 Python/C++/Verilog+SV/Fortran/Julia）；(2) 拓扑惊奇桥接与 `EXTRACTED` / `INFERRED` / `AMBIGUOUS` 边溯源。短板：`[pdf]` 依赖弱 `pypdf`，且无 VHDL/SPICE/Tcl。 | **混合（双用途可选适配器 + 吸收边溯源原语）**：代码侧 `--code-only` 辅助 Track B（`amc-spec` 仍是契约与 VHDL/SPICE/Tcl 唯一权威）；笔记侧仅限已解析 Markdown 且 `INFERRED`/`AMBIGUOUS` 不可引用。 |
| **8** | `LightRAG` | **MIT**（HKUDS）；默认 `HOST=0.0.0.0` 无认证 | 超重型服务栈（FastAPI + WebUI + 逐块 LLM 抽取成本 + 外部数据库/Docker） | 面向 `>=200` 篇长期大文献库的 Local/Global 双层检索与增量重建。 | **v3.0–v3.1 跳过；保持用户外部自管**：v3.2+ 须通过预注册评测，且 `doctor --profile research --strict` 强制拦截 `0.0.0.0` 无认证暴露。 |

---

## 3. 核心架构：双引擎认识论科研操作系统

解决“发散创造力”与“科学零幻觉”矛盾的核心是**阶段隔离 + 统一认识论溯源主干（Epistemic Provenance Spine）**：

- **发散阶段（`.amc/research/`）**：允许大胆假说、跨学科结构类比与图谱惊奇桥接，强制标注 `EXTRACTED` / `INFERRED` / `AMBIGUOUS` / `UNKNOWN`，不施加排版束缚。
- **收敛与晋升门禁（`docs/`，Fail-Closed）**：任何产物晋升至受治理文档必须逐项通过：
  1. **存在性门禁**：标识符经联网核验写入 `.amc/citations.json`，严禁将 RAG 摘要或图谱边洗白为参考文献。
  2. **源深度与蕴含门禁**：重要引文与故事诊断基于全文页/块定位器，否则强制标 `provisional`。
  3. **数学与物理证伪门禁**：走零省略推导主干 + OTDV（`verify-derivation`）+ 独立负对照证伪脚本。
  4. **断言守恒门禁**：统一 **5 级动词强度 × 3 正交限定维度（Mechanism / Generality / Application）**，服从 `证据完整 > 断言校准 > 学术论证 > 叙事弧线 > 文风`。

```mermaid
flowchart LR
  S0["Stage 0: Diverge and Frame (/polaris-ideate)"] --> G0{"Evidence and Kill Gate (.amc/research/)"}
  G0 -->|"Pass: Good Question Card + Falsifier"| S1["Stage 1: Acquire and Synthesize (scientific-literature + optional adapters)"]
  S1 --> G1{"Locator and Contradiction Gate (evidence.json)"}
  G1 -->|"Source-backed Excerpts + INFERRED Seeds"| S2["Stage 2: Derive, Code and Falsify (/polaris-compose Tracks A and B + OTDV)"]
  S2 --> G2{"Falsify-Pass and Contract Gate (derivations.json + amc-spec)"}
  G2 -->|"Verified Backbone and Code"| S3["Stage 3: Story, Draft and Audit (/polaris-compose Track C + Strict Lint)"]
  S3 -->|"Killed Hypotheses or New Anomalies"| S0
```

---

## 4. 三阶段演进路线图

1. **阶段一（v3.0 — 已完成并收敛）**：零第三方依赖 MIT 核心落地——Antigravity 插件信封、`/polaris` + `/polaris-ideate` + `/polaris-compose` 三技能、`polaris-diverge` + `polaris-audit` 双子智能体、`trigger: model_decision` 按需规则、PEP 517 wheel 自含载荷与跨平台 `polaris install`、`doctor --profile research --strict` 离线合规门禁与 100 项自动化单测。
2. **阶段二（v3.1 — 下一阶段）**：接入可选外部适配器封装（`MinerU` 定位器升级、`scansci-pdf legal_only` 队列封装、`paper-qa contracrow` 两步矛盾检测、`graphify --code-only` Track B 加速），全程保持卸载后核心 100% 绿灯。
3. **阶段三（v3.2 — 预注册证伪门禁）**：开放已解析 Markdown 笔记的 opt-in `graphify` 语义类比图谱，并以 `>=200` 篇语料的预注册基准评测决定是否接入 `LightRAG` 可选适配器。
4. **后续演进（v3.3–v3.4 — 学术表达精炼与代码级认识论闭环）**：v3.3 融合论文插图规范、学术句段润色、会议论文集引文格式与 `--advisory` 启发式检查；v3.4 将认识论防火墙从规则文本升级为可执行代码门禁（Layer-4 `Locator` + `Status` 硬检查、`#abstract` 深度检查、`EVIDENCE_FIREWALL_VIOLATION`、`polaris promote`），并补齐 `results[]` 数值漂移校验与 `.amc/runs.json` 标准库实验台账，同时冻结外围重型适配器扩张。详细进度见 `docs/DEVELOPMENT_STATUS.md`。
