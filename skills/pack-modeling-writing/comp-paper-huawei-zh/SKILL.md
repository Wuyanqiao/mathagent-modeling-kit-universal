---
name: comp-paper-huawei-zh
description: "‘华为杯’中国研究生数学建模竞赛中文论文撰写。强调研究生层次的机理解释、逐问算法求解、模型改进和结果检验，使用华为杯专用模板。"
---

# “华为杯”中国研究生数学建模竞赛论文

> **Cross-Agent Compatibility Note (MathAgent Modeling Kit)**: Ensure the workspace was initialized via `mma init <dir> --preset <preset>` (or MCP `init_workspace`), which creates `data/`, populates `_utils/` & `_templates/`, and writes `.mh/writing_spec.json` (single source of truth for `fast_mode`, `bigdata`, `stats_mode`, `problem_scope`, `preset`, mirrored into `AGENTS.md`/`CLAUDE.md`). **Always run Python scripts via `mma python <script.py>`** (uses the bundled 254+ pkg scientific runtime); treat `data/` and `user_data/` interchangeably (prefer `data/` when populated). Ignore any legacy desktop-backend/Modex wording below (`TaskOutput`, `后台自动还原`); invoke kit commands via `mma <subcommand>` or the `mathagent-modeling` MCP tools.
>
> **修改牵连同步与备选图铁律**：① 若对已成稿的论文公式、数值、假设或图表做出任何修改，必须立即运行 `mma impact check --workspace .`（MCP `check_change_impact`），逐项联动同步摘要、符号表、正文各问表格、图表引用与结论，并保留华为杯强制 AI 使用声明；② `figures/_optional/` 中的备选加分图必须经用户在展示台挑选并确认采纳（`mma figure adopt-optional`）后才编入正文。

根据题目、建模报告、代码和真实结果撰写中文竞赛论文：**$ARGUMENTS**

本技能是华为杯独立版本，不把国赛/美赛的摘要、页数或章节习惯硬套进来。开始前先读取：

1. `_utils/huawei_cup_paper_contract.md`；
2. `_utils/modeling_paper_contract.md`；
3. `_utils/solver_procedure_writing.md`；
4. 题目对应的 `_utils/mechanism_derivation_writing.md`（仅当本题含机理/几何/动力学推导时）；
5. `_utils/abstract_writing_contract.md`：摘要的内容判据照它执行，字数按其中「华为杯」一条（不套用国赛 600--800 字）；
   编译步骤仍会检查摘要首句、末句与关键词在同一页，摘要写得过长会被要求精炼。

**模板来源（受保护依赖）**：华为杯 LaTeX 模板由已签名的
`comp-paper-zh/templates/huawei/` 提供，运行器会在本步骤开始前校验并物化
`gmcmthesis.cls`、`main.tex` 及其字体/图片资源。不要从外部安装目录、旧工作区
或普通 `ctexart` 模板替代；若模板校验失败，应停止并报告缺失内容，不得生成一个
看似可编译但不符合华为杯格式的自包含论文。

## 工作顺序

1. 读取题面、`PROBLEM_ANALYSIS.md`、`MODELING_REPORT.md`、实际代码和 `RESULTS.md`，建立题号—模型—求解—结果映射。任何数值只来自真实产物，不凭空补齐。**数字以 `figures/*_results.json` 为准**（RESULTS.md 的 RESULTS_KEYS 块是从这些 JSON 生成的登记）；RESULTS.md 正文与 JSON 冲突时按 JSON 写，并把冲突记进 UPSTREAM_ISSUES.md。可先跑 `python _utils/results_consistency_check.py` 看有无前后不一致。
   本步只写论文：不修改 code/、结果 JSON、RESULTS.md、MODELING_REPORT.md，不重跑求解（后台会还原对这些文件的改动）。
2. 按题号逐问写问题目标、变量与假设、模型建立、算法求解、结果分析与检验。上一问结果被复用时，写清复用关系；本问新增的约束、数据或算法步骤单独交代。
3. 对模型建立保持必要的公式、单位、边界和推导；对算法求解重点写方法选择理由、实际更新/递推公式、执行顺序、停止/回退条件及独立复核。模型建立没有缺口时，不为了篇幅重写它。
4. 对模型改进写出基线缺陷、改动的数学对象、求解流程变化、结果差异和适用边界；换一个算法名称不算改进。
5. 使用前面步骤已生成的图表（`figures/latex_includes.tex`），不重新生成图片。流程图只概括求解顺序，不能代替算法步骤；结果图必须在正文中解释变化原因、基准差异和限制。
6. 按华为杯模板写作，并自查：题号覆盖、模型关系保留、求解深度、结果溯源、图文一致性、引用真实性。PDF 编译与版式检查由后面的编译步骤完成，本步不必反复编译。

## 正文深度档（默认）

华为杯的“篇幅恢复”只恢复证据密度，不制造水分。对于包含四个问题的机理题，
通常以约 **40--50 页正文**（不含封面、摘要、参考文献和附录）作为软参考，
用于提醒作者检查是否漏写；它不是硬门禁，也不能靠空白、放大字号、重复图表或编造公式达成。
正文不足软参考时，按问题逐项检查并补齐真实缺口：方法选择依据、变量和离散化、
实际求解/迭代顺序、边界与停止条件、结果来源、误差或敏感性验证、适用边界。
每一问形成闭环后再编译，不因页数本身重复改写已经完整的内容。

## 每个非平凡问题的求解段最低内容

- **方法选择**：结合规模、结构、数据和精度说明为何用精确求解、数值法、动态规划、启发式、仿真或评价方法；说明不用另一类方法的具体原因。
- **实际步骤**：初始化/初始可行解 → 候选生成或离散化 → 目标/损失/残差计算 → 更新/递推/接受 → 约束、边界和事件处理 → 停止、回退或重启。
- **求解公式**：只展示真实实现的更新式、转移式、评分式、离散式、残差或最优性条件，不能只展示模型目标函数后宣布“得到结果”。
- **结果与检验**：说明最终数值从哪里产生，并用独立基准、残差/守恒、交叉算法、留出数据、敏感性或约束余量复核。

不设置固定公式数量、段落数量或页数。简单的现成求解器可以简写，但仍要说明模型结构、实际输入、求解状态和结果证据；复杂的多阶段算法必须按真实阶段展开，不能压成一句话。

## AI 工具使用声明（按用户设置）

```bash
AI_DISC=off
grep -q 'MH_AI_DISCLOSURE=used' CLAUDE.md 2>/dev/null && AI_DISC=used
grep -q 'MH_AI_DISCLOSURE=none' CLAUDE.md 2>/dev/null && AI_DISC=none
echo "AI_DISC=$AI_DISC"
```

- `AI_DISC=off`（默认，未开启）→ 跳过本节，不产任何声明内容。
- `AI_DISC=used` / `none` → 读并**严格执行** `_utils/ai_disclosure_rules.md`。本项目是 **LaTeX 版**：只从 `.mh/ai_disclosure.json` 读取用户确认的真实记录，调用 `_utils/build_ai_disclosure.py` 在参考文献前插入简短声明，并在工作区根目录生成独立支撑材料 `AI工具使用详情.pdf`：
  ```bash
  cat _utils/ai_disclosure_rules.md 2>/dev/null || cat skills/shared-scripts/ai_disclosure_rules.md
  ```
  ⛔ 不得随机或自行补写模型、日期、用途和交互记录；不得把详情放进论文附录，不得把 AI 工具列入参考文献。若记录无效或独立 PDF 检查失败，本步骤必须失败并要求用户重新确认。

## 交付物

- `paper/` 下的论文正文（引用前面步骤生成的图表）；
- 正文里每个模型、算法、结果都能追溯到 `MODELING_REPORT.md`、代码与结果 JSON（只引用，不修改这些上游文件）；
- 用户开启 AI 工具使用声明时，还有 `AI工具使用详情.pdf`（见上一节）；
- 若证据不足，列出缺口（写进 UPSTREAM_ISSUES.md）而不是编造公式、步骤或数值。
