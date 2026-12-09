---
name: comp-paper-huawei-zh-docx
description: "华为杯中国研究生数学建模竞赛中文论文撰写（Word 模式）。沿用华为杯的逐问建模与求解深度要求，输出 paper/main.md 供 Word 导出。"
---

# 华为杯数学建模论文（Word / DOCX）

> **Cross-Agent Compatibility Note (MathAgent Modeling Kit)**: Ensure the workspace was initialized via `mma init <dir> --preset <preset>` (or MCP `init_workspace`), which creates `data/`, populates `_utils/` & `_templates/`, and writes `.mh/writing_spec.json` (single source of truth for `fast_mode`, `bigdata`, `stats_mode`, `problem_scope`, `preset`, mirrored into `AGENTS.md`/`CLAUDE.md`). **Always run Python scripts via `mma python <script.py>`** (uses the bundled 254+ pkg scientific runtime); treat `data/` and `user_data/` interchangeably (prefer `data/` when populated). Ignore any legacy desktop-backend/Modex wording below (`TaskOutput`, `后台自动还原`); invoke kit commands via `mma <subcommand>` or the `mathagent-modeling` MCP tools.
>
> **修改牵连同步与备选图铁律**：① 若对已成稿的论文公式、数值、假设或图表做出任何修改，必须立即运行 `mma impact check --workspace .`（MCP `check_change_impact`），逐项联动同步摘要、符号表、正文各问表格、图表引用与结论，并保留华为杯强制 AI 使用声明；② `figures/_optional/` 中的备选加分图必须经用户在展示台挑选并确认采纳（`mma figure adopt-optional`）后才编入正文。

根据题面、`PROBLEM_ANALYSIS.md`、`MODELING_REPORT.md`、真实结果和图表生成中文论文：**$ARGUMENTS**。
这是华为杯的独立 Word 写作分支，不把 LaTeX 模板命令写入正文，也不把国赛的 30 页规则套到华为杯。
开始前必须读取并遵守：

1. `_utils/huawei_cup_paper_contract.md`；
2. `_utils/modeling_paper_contract.md`；
3. `_utils/solver_procedure_writing.md`；
4. 题目含机理、几何、动力学或守恒关系时，再读取 `_utils/mechanism_derivation_writing.md`；
5. `_utils/quality_gate_contract.md`。Word 导出器负责将 Markdown 转为 DOCX；本技能只产出内容与排版意图，不在写作步骤中直接导出；
6. `_utils/abstract_writing_contract.md`：摘要的内容判据照它执行，字数按其中「华为杯」一条（不套用国赛 600--800 字）；
   摘要连同关键词应控制在一页内，过长时先精炼重复内容，不缩字号、行距或页边距。

## 产物边界

- 唯一写作主稿是 `paper/main.md`（UTF-8）；由后续 `docx-export` 生成 Word。
- 不得生成或修改 `paper/main.tex`、`paper/sections/*.tex`、`.cls`、`.sty`、`.bib`，不得调用 LaTeX。
- 公式使用 `$...$` 或 `$$...$$`；图片使用独立一行的 `![中文说明](figures/...)`。
- 每张图片前后至少有一段实质分析，不能连续堆图片；图片必须来自当前工作区真实产物。
- 具体数值只能来自当前 `RESULTS.md`、`results.json`、`figures/all_results.json` 或结果表，不能从历史稿件补数字。
- 数字以 `figures/*_results.json` 为准（RESULTS.md 的 `RESULTS_KEYS` 块是从这些 JSON 生成的登记）；RESULTS.md 正文与 JSON 冲突时按 JSON 写，并把冲突记进 `UPSTREAM_ISSUES.md`，本步不改 RESULTS.md 或 JSON。可先跑 `python _utils/results_consistency_check.py` 看有无前后不一致。

## 华为杯正文深度

华为杯优秀论文的篇幅差异很大，页数不是完成条件。对于四问机理题，**正文约 40--50 页（不含封面、摘要、参考文献和附录）是证据密度的软参考**；正文估算明显低于 40 页时，先逐问检查是否漏掉了真实推导、算法步骤、结果解释或验证，再决定是否补写。严禁用空白、重复段落、重复图表、放大字号或虚构公式凑页，也不得为了达到页数删掉必要推导。

每一问必须单独形成“问题目标 → 模型建立 → 求解方法 → 结果与验证”闭环；可以复用上一问的变量或结果，但必须明确复用关系以及本问新增的约束、数据和算法。

### 模型建立

说明变量、单位、必要假设和边界条件。机理题从原始定律、几何关系、守恒或题面规则开始，逐步给出代入、变形、离散/连续化和闭合条件；优化或评价题则明确决策变量、目标函数、约束和指标含义。只展示真实实现或真实题意支持的公式，不用公式数量代替推导质量。

### 求解方法（不能压成一句话）

模型建立之后，必须按以下顺序写成连续的逻辑段落，必要时分小节：

1. **方法选择理由**：结合规模、非线性/离散性、数据噪声、精度和可解释性，说明为什么选该算法或数值方法，以及另一类方法为何不合适。
2. **输入与初始化**：列出实际输入、离散步长/初值/候选解、参数来源和单位；不得只写“将数据输入算法”。
3. **核心计算**：给出与代码一致的更新式、递推式、残差/评分式、状态转移或最优性条件，并解释每个量的含义。
4. **执行顺序**：用自然语言或简短伪代码说明候选生成、目标计算、更新/接受、约束修复、事件切换、回退和重启的顺序。流程图只能帮助导航，不能替代这一段。
5. **停止与可信性**：写明停止准则、容差、最大迭代次数、无可行解时的处理，以及如何检查算法确实收敛或得到可行解。
6. **结果与独立复核**：说明结果从哪个真实产物得到，给出关键数值、约束余量、残差/误差、基线或交叉算法对比；解释变化原因和适用边界。

复杂多阶段算法要逐阶段展开；简单的成熟求解器可以简写通用教材部分，但不能省略本题的输入、参数、实际调用方式和结果证据。每个关键公式都要在正文中解释，而不是只把公式放在图注或附录。

## 图表与 Word 排版

- 图表按问题和求解阶段放置：控制关系/算法流程图服务于方法说明，曲线、对比表和误差图服务于结果验证。
- Markdown 中一张图片单独占一行，图片之间必须有解释段；不要把多张图片写在同一段或同一行。
- 图片 caption 使用中文且与正文编号一致；在图片前后写出至少一段“观察到什么—为什么—对结论意味着什么”。
- 长表格（超过 15 行）正文保留摘要和汇总，完整表放在附录；符号表不得截断。
- 导出前检查 `paper/main.md` 中没有相邻图片引用、残留 LaTeX 环境、错误路径或同一图片重复嵌入。

## AI 工具使用声明（按用户设置）

```bash
AI_DISC=off
grep -q 'MH_AI_DISCLOSURE=used' CLAUDE.md 2>/dev/null && AI_DISC=used
grep -q 'MH_AI_DISCLOSURE=none' CLAUDE.md 2>/dev/null && AI_DISC=none
echo "AI_DISC=$AI_DISC"
```

- `AI_DISC=off`（默认）→ 跳过本节，不产任何声明内容。
- `AI_DISC=used` / `none` → 读并**严格执行** `_utils/ai_disclosure_rules.md`，本项目是 **docx 版**：只从 `.mh/ai_disclosure.json` 读取用户确认的真实记录，调用 `_utils/build_ai_disclosure.py` 在 `paper/main.md` 的参考文献前插入简短声明，并在工作区根目录生成独立支撑材料 `AI工具使用详情.pdf`：
  ```bash
  cat _utils/ai_disclosure_rules.md 2>/dev/null || cat skills/shared-scripts/ai_disclosure_rules.md
  ```
  要点：正文只保留简短声明；详情不进入 Word 附录，也不进入参考文献。不得随机或自行补写模型、日期、用途和交互记录。若记录无效或独立 PDF 检查失败，本步骤必须失败并要求用户重新确认。

## 交付前检查

1. 四个问题（或题目实际问题数）逐问覆盖，模型—算法—结果一一对应；
2. 每问求解段包含方法选择、实际步骤、真实公式、停止/边界条件和至少一种独立验证；
3. 摘要中的方法和数字均能在正文及当前结果中找到；
4. 图片和表格均来自当前工作区，图片不重叠、不连续堆放；
5. 将稿件交给后续 `docx-export` 步骤检查 Word 页数、分页、图片位置、公式和表格，必要时根据导出报告修正 Markdown 或样式；
6. 记录正文实际页数与缺口检查结果，但不把页数本身写成论文结论。

证据不足时列出缺口并停止编造；不要用历史华为杯论文的数字、图片或页数替换当前题目的真实结果。
