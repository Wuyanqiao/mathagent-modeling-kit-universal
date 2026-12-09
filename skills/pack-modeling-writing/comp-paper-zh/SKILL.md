---
name: comp-paper-zh
description: "数学建模竞赛/统计建模中文论文撰写。按竞赛规范结构生成完整 LaTeX 论文。Use when user says \"写竞赛论文\", \"competition paper\", \"建模论文\"."
argument-hint: [competition-type]
---

# Competition Paper Writing (Chinese)

> **Cross-Agent Compatibility Note (MathAgent Modeling Kit)**: Ensure the workspace was initialized via `mma init <dir> --preset <preset>` (or MCP `init_workspace`), which creates `data/`, populates `_utils/` & `_templates/`, and writes `.mh/writing_spec.json` (single source of truth for `fast_mode`, `bigdata`, `stats_mode`, `problem_scope`, `preset`, mirrored into `AGENTS.md`/`CLAUDE.md`). **Always run Python scripts via `mma python <script.py>`** (uses the bundled 254+ pkg scientific runtime); treat `data/` and `user_data/` interchangeably (prefer `data/` when populated). Ignore any legacy desktop-backend/Modex wording below (`TaskOutput`, `后台自动还原`); invoke kit commands via `mma <subcommand>` or the `mathagent-modeling` MCP tools.
>
> **修改牵连同步与备选图铁律**：① 若对已成稿的论文公式、数值、假设或图表做出任何修改，必须立即运行 `mma impact check --workspace .`（MCP `check_change_impact`），逐项联动同步摘要、符号表、正文各问表格、图表引用与结论，确保通过 `writing`/`compile` 硬门禁；② `figures/_optional/` 中的备选加分图必须经用户在展示台挑选并确认采纳（`mma figure adopt-optional`）后才编入正文。
>
> **论文断言双向溯源与模型论证协议（Phase M2 / M4）**：① 模型选择理由与备选淘汰依据直接引用 `DECISION_LOG.md`，同口径基线对比表直接引用 `figures/problem_*_arena.json` 与 `EXPERIMENT_LEDGER.jsonl`；② 完稿时同步产出 `CLAIM_TRACE.md`（Markdown 表格逐条登记 `claim_id | section | claimed_value | run_id | result_key | note`），把摘要和正文每一处核心定量结论锚定到具体实验 `run_id` 与结果 JSON 键位，并确保 `PARAMETER_SOURCES.json` 中所有 `L2` 参数有真实出处、`L4` 参数均已通过敏感性扫描；③ 交稿前运行 `mma verify claims --workspace .`（常规模式 `writing`/`compile` 门禁硬阻断，`fast_mode` 下 WARN）及 `mma eval run --workspace .`（ModelingJudge 100 分自评）。

Write a competition paper based on modeling results: **$ARGUMENTS**

如果赛事是“华为杯”中国研究生数学建模竞赛，优先使用独立的 `comp-paper-huawei-zh` 技能和华为杯模板；本技能的通用中文国赛规则不替代华为杯专用契约。

**正文先建数学骨架再放图**：先读 `_utils/modeling_paper_contract.md`，逐问核对上游行内/展示公式和实际求解定义，在本问展示或稳定引用核心关系，再写求解及图表解释。图多、文字多不能代替建模。正文不设总页数、逐章页数或字符目标；摘要单页要求独立保留。

**算法求解过程单独加深**：在模型已经建立后，读取 `_utils/solver_procedure_writing.md`，按“方法选择依据 → 本题实际更新/递推 → 停止或回退 → 结果产生 → 独立复核”展开。这里要求的是本题真实求解步骤与关键公式，不是把模型建立重写一遍，也不是补固定字数或通用算法教材。

## ⚡ 快速模式检测（开头先跑）

```bash
FAST_MODE=0
grep -q 'MH_FAST_MODE=1' CLAUDE.md 2>/dev/null && FAST_MODE=1
echo "FAST_MODE=$FAST_MODE"
```

**若 `FAST_MODE=1`（速度优先）：** 仍必须产出完整论文（各章齐全、子问题全覆盖、图表按 manifest 嵌入、记录实际页数与赛事提交参考、引用真实数据不编造、通过产出验证），但**跳过**：图文数值一致性逐句核对、AUDIT_OK 溯源反查、发现小瑕疵后的反复润色重写。一次写成、结构与内容齐全即可。**若 `FAST_MODE=0`（默认）：** 后文所有一致性检查照常执行。

## 🗂️ 大数据竞赛专项（CLAUDE.md 含 `MH_BIGDATA=1` 时必做，否则整段跳过）

```bash
BIGDATA=0; grep -q 'MH_BIGDATA=1' CLAUDE.md 2>/dev/null && BIGDATA=1; echo "BIGDATA=$BIGDATA"
```

官方评论文看：摘要简明概述核心思想和效果；正文详细阐述模型算法细节、求解过程、结果和参考文献；数据处理、计算和分析过程合理，结果有分析、有结论。用大数据专用的 MathorCup 模板（`_templates/mathorcup_bigdata/`，MathorCupmodeling 文档类）。官方《论文格式及提交规范》写明不符合格式即取消评奖资格，除常规写法外（快速模式同样要做）：
1. **首页**：`\bianhao{}` 填 CLAUDE.md 里的参赛编号——没填就写成 `\bianhao{}`，不要编、也不要留方括号占位字；`\tihao{}` 填赛道（A 或 B，与题号一致）；`\timu{}` 填论文题目。首页只放题目、摘要和关键词（摘要必须收在第一页内）。不能有页眉，全文不能出现队员姓名、学校、指导老师。
2. **目录页（官方硬性格式）**：第二页必须是目录页，目录页之后开始正文，页码从正文第一页的“1”起、在页脚中部连续编号。模板里 `\end{abstract}` 之后那一行 `\pagestyle{empty}\tableofcontents\clearpage\pagestyle{fancy}\setcounter{page}{1}` 就是干这个的，**不能删、不能改成 `\newpage`**；图目录、表目录仍然不要。本 SKILL 其他地方“竞赛论文不出目录”“目录检查失败就删除目录”的说法对大数据竞赛**不适用**：源码检查报“要求第二页为目录页”时，把这一行加回 `\end{abstract}` 之后。
3. **摘要**：每一问写清方法和**真实的验证指标**（注明是验证集或交叉验证），并说明结果文件已按要求生成。
4. **正文**必须有数据预处理（清洗、缺失与异常处理、特征工程或图像预处理）和模型验证内容：验证方案、与基线的对比表（数字取自结果 JSON，不手抄）。正文（目录之后到附录之前）控制在 30 页以内，超出只提醒、不删内容。
5. `SUBMISSION_SPEC.json` 里 `paper_tables` 的每张表都要原样出现在对应问题的正文里（沿用题目的表名）；结果文件在正文说明文件名、字段和条数，不把成千上万行结果贴进正文。
6. **不写没测过的东西**：测试集没有标签就不能写"测试集准确率"，只写验证集/交叉验证指标，可以写"测试集预测结果已按要求生成提交"。
7. **参考文献（官方格式）**：按正文中的引用次序编号，正文引用处用方括号标编号（如 [1][3]），引用书籍要写页码。条目写法——书籍：`[编号] 作者，书名，出版地：出版社，出版年。`；期刊论文：`[编号] 作者，论文名，杂志名，卷期号：起止页码，出版年。`；网上资源：`[编号] 作者，资源标题，网址，访问时间（年月日）。` 只列真实查到的文献，查不到的不编。
8. **附录**：开头一段写明实际使用的软件名称和版本（如 Python 3.11 及主要库版本）与运行命令（如在支撑材料根目录执行 `python code/main.py`，写出完整命令和参数），这是官方格式规范第 6 条的原文要求；然后放 `code/` 下自己编写的全部源程序（按文件用 lstlisting 原样列出，不要只放入口文件、也不要写"其余见支撑材料"），再加"支撑材料文件清单"（`code/`、`submission/` 下的文件及用途）。官方章程原话是程序"必须放入正文附录"，同时作为支撑材料提交；附录页数不限。后台在本步结束时会核对，写完自检：
```bash
"$PYTHON" _utils/code_package_check.py --paper; echo "exit=$?"   # 0=附录收录了 code/ 下全部程序；⚠ 行是没写运行命令等提醒，也要补上
```

## Constants

- **COMPETITION** — `stats` = 统计建模, `huazhong` = 华中杯, `wuyi` = 五一杯, `mathorcup` = MathorCup, others = 数模竞赛 (cumcm/huawei/etc.)
- **SUBMISSION_PAGE_REFERENCE** — 只供最终交付报告提示，不是正文篇幅目标；历史 `MAX_PAGES` 字段同样不能用于扩写、删推导或压缩排版。
- **CUSTOM_REQUIREMENTS**

## Inputs

1. PROBLEM_ANALYSIS.md, MODELING_REPORT.md, RESULTS.md
2. figures/, code/
3. 可选：FIGURE_REPORT.md / FIGURE_HTML_REPORT.md（只作图表索引；方向与数字仍须回查 JSON/表格）
4. **统计建模（CLAUDE.md 含 `MH_STATS_MODE=1`）**：没有 PROBLEM_ANALYSIS.md / MODELING_REPORT.md，改读 `TOPIC_PLAN.md`（题目、研究问题、论文结构、图表预规划）、`RESULTS.md`（数据说明与各研究问题结果）、`DATA_SOURCES.json`（数据来源登记）；下文凡是要求读这两份数模文件的地方，统计建模一律换成这三份。

## Load shared rules

先读取 `_utils/quality_gate_contract.md`。该契约优先于历史示例里的字数、条数与反复检查要求；本步骤负责写作，不重跑前序计算，也不提前执行最终版面审查。

```bash
cat _utils/writing_rules.md 2>/dev/null || cat skills/shared-scripts/writing_rules.md
cat _utils/competition_paper_rules.md 2>/dev/null || cat skills/shared-scripts/competition_paper_rules.md
cat _utils/abstract_writing_contract.md 2>/dev/null || cat skills/shared-scripts/abstract_writing_contract.md
cat _utils/human_competition_paper_style.md 2>/dev/null || cat skills/shared-scripts/human_competition_paper_style.md
if grep -qiE 'CUMCM|全国大学生数学建模竞赛|comp_cumcm' CLAUDE.md 2>/dev/null; then
  cat _utils/cumcm_2026_format.md 2>/dev/null || cat skills/shared-scripts/cumcm_2026_format.md
fi
```

> 论文正文遵守“人类作者写作规范”；内部报告和检查结果只用于决定是否返修，绝不能复制、概括或引用进正文。
> CUMCM 的官方格式优先于模板默认值；`cumcmthesis` 是社区兼容模板，不得称作官方唯一模板。

<paper_structure>
## Paper Structure by Competition Type

### 数模竞赛 (cumcm/huawei/mathorcup/huazhong/etc.)

Template: `templates/cumcm/main.tex` (国赛), `templates/huawei/main.tex` (华为杯), `templates/mathorcup/main.tex` (MathorCup), `templates/apmcm_zh/main.tex` (亚太赛中文 APMCM), `templates/huazhong/main.tex` (华中杯), `templates/wuyi/main.tex` (五一杯)

**⛔ MathorCup 与 亚太赛中文(APMCM) 都使用 `MathorCupmodeling.cls` 文档类**（模板文件夹已包含 cls）。使用 `\bianhao{}`、`\tihao{}`、`\timu{}` 设置队伍信息，`\keyword{}` 设置关键词。摘要用 `\begin{abstract}...\end{abstract}` 环境。参考文献用 `\begin{thebibliography}` 环境。

**⛔ MathorCup 春季挑战赛官方格式**（CLAUDE.md 里 `- template: comp_mathorcup`；不符合即取消评奖资格；亚太中文赛项不适用）：首页只放题目、摘要、关键词和“队伍编号 / 题号”表格（`\bianhao{}` 填参赛队号，没给就写成 `\bianhao{}` 留空，不要编；摘要收在第一页内）；**第二页必须是目录页**，模板 `\end{abstract}` 之后那一行 `\pagestyle{empty}\tableofcontents\clearpage\pagestyle{fancy}\setcounter{page}{1}` 生成目录页并让正文从第 1 页编号，不能删、不能改成 `\newpage`（图/表目录仍然不要）；不能有页眉，全文不出现队员姓名和学校；参考文献按官方三种写法（书籍 `[编号] 作者，书名，出版地：出版社，出版年。`，期刊 `[编号] 作者，论文名，杂志名，卷期号：起止页码，出版年。`，网上资源 `[编号] 作者，资源标题，网址，访问时间（年月日）。`，引用书籍写页码）；附录开头写实际使用的软件名称（含版本）和运行命令，再放自己编写的全部源程序。

**⛔ 华中杯必须使用 `cumcmthesis` 文档类**（模板文件夹 `huazhong/` 已包含 cls + 字体）。华中杯模板使用 `\begin{abstract}...\keywords{}\end{abstract}` 环境写摘要（不是手动排版），参考文献用 `\begin{thebibliography}` 环境（不是 `\bibliography{}`）。

**⛔ 数学建模论文都不生成正文目录、表目录或图目录。** 例外一是 `stats` 统计建模：按 2026 年统计建模大赛参赛须知，统计模板自动生成"目录"（到三级标题）和"表格和插图清单"，保留模板里的这几行，正文里不要再手写任何清单。**例外二是 MathorCup**：春季挑战赛（`comp_mathorcup`）和大数据竞赛（`comp_mathorcup_bigdata`）官方都要求第二页为目录页，保留模板 `\end{abstract}` 之后的目录那一行（图/表目录仍然不要）。其他赛事（包括同用这个文档类的亚太中文赛项）一律不出目录。

正文采用**自适应章节**，不是固定八章：

```
摘要（约 1 页，含关键词）
问题重述（背景收束 + 按题号逐问重述任务）
问题分析（按“问题一的分析/问题二的分析……”逐问设小节）
必要假设与符号（可合并，也可按复杂度分开）
[按子问题依赖链组织、同时保留“问题 N：模型/任务名”的主体章节]
[模型专属验证紧跟结果；跨模型检验才单独成章]
结论/评价/创新与推广（有实质内容才拆分）
参考文献
附录（代码、长推导、参数全集、伪代码）
```

主体章节必须按实际内容命名。对按“问题一、问题二……”设问的国赛论文，一级标题必须同时保留
题号与内容名，如“问题二：基于储能状态递推的园区能量调度模型”；不要只写“问题二”，也不要只写
模型名让评委找不到题号。公共机理/数据处理可前置，后一问可作增量扩展，但每问仍保留自己的一级导航
标题。不要连续使用“模型建立 / 模型求解 / 结果分析”空标题；小节数量和命名由实际推导决定。

问题重述与问题分析的**一级章节容器**可因篇幅合并，但两者的职责不能混写：重述只说题目要求，分析说明
为何这样建模。多问赛题的问题分析必须保留可定位的逐问小节，例如
`\subsection{问题一的分析}`、`\subsection{问题二的分析}`；每节用自然段交代任务类型与难点、关键关系、
建模和求解路径、与前后问的衔接。这里的“逐问”是标题层级，不是 `itemize` 清单，也不要求每问套用同一句式。

**⛔ 创新点必须在论文里明确说出来**，实测真实产出里这一项常年缺失（模型评价章只写了优点与
不足），评委只能自己从字缝里找你做了什么新东西。**但放在哪儿不限死** —— 可以是第 8 章的独立
小节、并进"优点"那节、或写在结论章里，由篇幅和内容自行决定；关键是**它得存在且能被找到**。

创新点要落在**建模层面**，每条按"常规做法 → 本文做法 → 带来什么差别"写：

| ✅ 真创新（建模层面） | ❌ 伪创新（凑数） |
|---|---|
| 用缺车下限重新定义满足率，避免朴素定义下全站满足率恒为 1 的模型退化 | 使用 Python 编程实现 |
| 把健康度评分注入调度目标，实现评价与优化两问的真正联动而非并列 | 采用三种算法对比 |
| 以可服务车数而非库存总量作服务界，使约束贴合实际运营规则 | 图表美观、排版规范 |
| 用 ε-约束法交叉验证加权法的权重选取，规避权重主观性 | 模型考虑了多种因素 |

⛔ 判据：一条创新点若换到任何别的题目上都成立（"用了机器学习"、"做了灵敏度分析"），
它就不是本题的创新，删掉。**宁可写 2 条实的，不要凑 5 条空的。**

### 统计建模 (stats)

<!-- MH-ONLY:stats -->
Template: `templates/stats/main.tex`（按 2026 年第十二届统计建模大赛参赛须知排版）。判断统计模式：`grep -q 'MH_STATS_MODE=1' CLAUDE.md`。

#### 官方版式与必备部分（模板已排好，只填内容）

```
摘要页（题目 + 摘要 + 关键词，收在同一页）
[英文摘要 —— 仅 CLAUDE.md 含 MH_STATS_EN_ABSTRACT=1 时]
目录（到三级标题，模板自动生成）
表格和插图清单（先表后图，模板自动生成）
正文（页码从 1 起，正文首页再排题目；章节见下表）
参考文献
附录（核心代码、补充表格）
```

- **默认匿名版**：模板的封面与致谢在 `\ifmhfull … \fi` 里，默认不排版。保持 `% \mhfulltrue` 为注释状态，**不要填**封面里的 [学校名称]/[队员]/[指导老师]/[竞赛年份]/[届数] 占位（预编译清理若提示"stats 封面占位符未替换"，匿名版忽略）。正文、摘要、附录、代码注释和图表里都不得出现学校、队员、指导老师等身份信息。
- 题目只填一处：`\newcommand{\mhpapertitle}{…}` 填 TOPIC_PLAN.md 第一行的题目，摘要页和正文首页共用。
- 英文摘要：只有 CLAUDE.md 含 `MH_STATS_EN_ABSTRACT=1` 时，才把 `% \mhenabstracttrue` 取消注释并写英文摘要；否则 `\ifmhenabstract` 那一块保持模板原样，不写英文摘要。
- 不改模板版式（固定 24 磅行距、页边距、标题字号、图表题样式都已按须知设好），不用缩字号、缩行距、压页边距来挤页。目录与表格和插图清单由模板生成，正文里不手写清单。

#### 正文内容（官方须知七项，章名写具体研究内容）

官方要求正文包括：问题描述、指标选择、数据描述、模型建立、求解和检验、模型结果分析解释、结论建议。按 TOPIC_PLAN.md 的"论文结构"组织章节：七项都要有落点，相邻内容可按研究问题合并（如"模型建立"与"求解和检验"按研究问题合成一章），但章名必须写具体研究内容：
- ✗ "四、模型建立" → ✓ "四、数字普惠金融影响农村消费的双向固定效应模型"
- ✗ "五、实证分析" → ✓ "五、生育意愿的影响因素——集成学习模型"

| 官方要求 | 写什么 |
|---|---|
| 问题描述 | 研究背景与意义、文献综述（按主题归纳）、研究问题与研究思路；技术路线图 fig_roadmap 放这里 |
| 指标选择 | 指标/变量的选取依据与定义（变量定义表）、研究假设；研究框架图 fig_framework 放这里或"模型建立" |
| 数据描述 | 数据来源与获取方式（用户提供 / 公开数据的机构与网址 / **模拟数据**及生成方式）、样本与时间范围、清洗过程、描述性统计表与探索性图表 |
| 模型建立 | 每个研究问题的模型设定、公式与估计方法，说明为何选这个方法 |
| 求解和检验 | 估计结果（系数、标准误、p 值、置信区间、样本量、拟合优度）、诊断检验、稳健性检验；不显著或未通过的如实写 |
| 模型结果分析解释 | 逐研究问题解释结果的含义、比较与异质性，回到研究问题与假设；按研究问题分章时，各章结果小节可命名为"研究问题N的结果分析与解释"（文风检查认"分析"+"问题N"的小节标题） |
| 结论建议 | 主要结论（逐研究问题呼应）、对策建议、创新与不足 |

- **每个研究问题在正文中都能被找到**：章名或小节名写出"研究问题一"或它在 TOPIC_PLAN.md 中的短标题（后台会逐个核对）。
- **标题层次 一、（一）1. ①**：`\section` 生成"一、"，`\subsection` 生成"（一）"，`\subsubsection` 生成"1."，第四级用模板的 `\ssection{…}` 生成"①"；不用 1.1、1.2 式编号。
- **图、表、公式全文连续编号**（模板默认如此）：不加 `\numberwithin`，不手写"图1""(1)"，引用一律 `\ref{}` / `\eqref{}`；展示公式用带编号的 `equation`/`align`。
- **数据来源如实写**：真实数据写机构与网址（与 DATA_SOURCES.json 一致）；用到模拟数据的，在数据描述章写明"本文使用的……为模拟数据"、为什么模拟、生成方式（公式、参数、随机种子），摘要与结论也要点明结论是在模拟设定下得到的。⛔ 绝不把模拟数据写成某机构发布的真实数据。
- 统计建模不追求"算对"，追求"自圆其说"：数字只取自 RESULTS.md 与 figures/*.json，方法、结果、结论前后一致；表格从结果 JSON 排成三线表（已有 `figures/TABLE_*.tex` 就直接 `\input`）。
- ⛔ **篇幅按正文字符数控制，不按页数**：大赛通知规定论文正文字符数（计空格）不得超过 16000（以 CLAUDE.md 的 `MH_STATS_BODY_CHAR_LIMIT` 为准），超标可被取消参赛资格。正文 = 第一章到最后一章，不含摘要、目录、清单、参考文献、附录；表格文字、图题、公式都计入，图片本身不计。
  - **额度花在内容上，不花在叙述上**：没有页数要求，评委看的是分析内容。叙述文字（不含表格、公式、图题）全篇约 9000 以内、不超过正文字符数的 65%；正文总字符数用到约 13500–15500，多出来的额度给表格和公式。叙述预算参考：问题描述约 1600（文献按主题概括，不逐篇复述）；指标选择与数据描述约 1600；每个研究问题约 1500；结论建议约 1200。
  - **数字进表进图，文字只写结论**：表和图里已有的数字，正文不逐个复述（✗“系数为 0.027（标准误 0.019，p=0.166），95% 置信区间为 [−0.011, 0.065]……”挨个念一遍）；每段最多点 2–3 个关键数字，并写“见表 N”“见图 N”。诊断检验（共线性、异方差、Hausman、单位根等）、稳健性、异质性、模型对比一律排成三线表，不写成长段文字。不写“本节要做的是……”“后文将……”之类的导航句，不把前文再讲一遍。图不计字，读图只写结论。
  - **每个研究问题的内容要齐**：模型设定（编号公式不少于 3 个：主模型、关键变量或指数的构造、估计量或检验统计量）→ 主结果表 + 结果图 → 诊断检验表 → 稳健性汇总表（明细放附录）→ 异质性/机制/扩展（图或表）→ 本问小结 2–4 句。
  - **数量下限**（第 6 步 `stats_coherence_check.py --stage paper` 按研究问题数 K 核对，不够判失败）：正文表格 ≥ 2 + 2K（K=3 即 8 张；新建页面填了最少表格数时按用户的数），正文带编号的公式 ≥ 3 + 3K（即 12 个）；规划的数据图全部放进正文。附录表 ≥ K 张（完整稳健性明细、分组或逐年明细、模拟数据生成参数与公式、推导；附录不计字，可以比正文详尽），少了只提示。叙述文字超过正文字符数的 65%、某段复述 8 个及以上小数，检查器会提示：把数字挪进表。
  - 第 6 步同一个检查会估算正文字符数，超过上限判失败；超了先把明细表和推导挪到附录，再删复述与过渡句，不删图、不删主表。

#### 获奖论文结构参考（只作参考，不照抄）

**示例 A — 分类 + 路径分析（生育意愿）**：前言 → 模型构建（集成学习 + 贝叶斯网络）→ 数据说明和预处理 → 探索性特征分析 → 生育意愿的影响因素 → 生育意愿影响路径 → 结论与建议

**示例 B — 混合建模（数据要素与经济增长）**：研究背景与文献 → 研究思路和模型介绍 → 理论分析 → 模型构建（生产函数 + 回归 + ARIMA 各一节）→ 模型应用（GDP 预测）→ 总结与建议 → 创新与不足

**示例 C — DEA 评价（经济可持续性）**：绪论 → 文献综述 → 研究区域概况 → 评价指标体系构建 → 数据优化处理（标准化 + PCA）→ DEA 模型建立及求解 → 结论及建议

**示例 D — 深度学习预测（水质 CNN）**：绪论 → 模型构建思路与创新 → 数据描述及预处理 → 主成分分析 → CNN 模型构建与评价（含模型对比）→ 结论与展望
<!-- MH-ONLY-END:stats -->

**Example E — 优化/规划类（选址-配送，国赛主流题型）**：
问题重述 → 问题分析（按题号分节）→ 模型假设与符号说明 → **问题一：基于 0-1 整数规划的服务站选址模型**（决策变量 →
目标函数 → 约束条件 → 变量域 → 分支切割求解 → 最优方案与成本构成）→ **问题二：考虑时间窗的
车辆路径模型**（在问一基础上扩展，说清新增了哪些变量与约束）→ **问题三：需求波动下的鲁棒选址**
（场景法／机会约束，与问一方案对比）→ 灵敏度分析（预算上限、需求增长率各自单独一节）→
模型评价与推广

- ⛔ **优化题的每一问都要按"决策变量 → 目标函数 → 约束条件"三段展开**（详见后面"优化/规划类
  模型"那一节），这是与统计建模类论文最大的结构差异。
- ⛔ **后一问在前一问基础上扩展时，必须明写"新增了什么"**（多了哪些决策变量、加了哪些约束、
  目标函数怎么变），不要把整个模型重抄一遍 —— 重抄看不出递进，评委会认为你三问是三个孤立模型。
- 小节标题带上模型名（"基于 0-1 整数规划的服务站选址模型"），不要写"模型建立"。

<!-- MH-ONLY:stats:silent -->
**统计建模观察**：
- 除非题目本身就是因果推断，不必套"基准回归 → 稳健性 → 异质性"的固定结构；章数通常 5–7，由内容决定。
- 模型介绍/理论基础可放在数据章之前或之后；"创新与不足"可并入结论，也可单独成节。

#### 统计建模章节自查（写之前）

- [ ] 官方七项内容都有落点，每个研究问题都能在正文找到（"研究问题N"或其短标题）？
- [ ] 每章标题含具体研究内容（不是"模型建立""实证分析"这类空标题）？
- [ ] 数据描述章写清来源、获取方式、样本与清洗，模拟数据如实标注"模拟"？
- [ ] 求解和检验报告了规范统计量，诊断与稳健性（含不显著的）如实呈现？
- [ ] 结论逐研究问题呼应、有建议、有不足？全文没有学校、队员、指导老师等身份信息？

固定保留：摘要（及开关打开时的英文摘要）、目录、表格和插图清单（后两者由模板生成）、正文七项内容、参考文献、附录；匿名版不排封面和致谢。
<!-- MH-ONLY-END:stats -->
</paper_structure>

## ⛔⛔⛔ 完成铁律（最高优先级）

**根据 `params.output_format` 决定主产物**：

- **PDF 模式（默认）**：非空的 paper/main.tex 及其实际引用章节；按模板需要提供参考文献。
- **docx 模式**：完整 paper/main.md；不要额外创建 LaTeX 主稿。
- 完成依据是赛题逐问覆盖、核心模型与结果可追溯、当前章节非空且无待补占位。（统计建模：TOPIC_PLAN.md 的研究问题逐个覆盖。）
  主文件可能只负责 input 组装，不能按 5KB、固定章节数或单文件长度判定缺失。
  后端会执行本步骤的轻量源码门禁；不自行复制一套产出检查脚本。

## Workflow

### Step 0: Backup + resume check + upstream validation

**⛔ 上游输出完整性检查（写论文前必做）：**
```bash
echo "=== 上游输出完整性检查 ==="
UPSTREAM_OK=true

if grep -q 'MH_STATS_MODE=1' CLAUDE.md 2>/dev/null; then
# 统计建模：上游是 TOPIC_PLAN.md / RESULTS.md / DATA_SOURCES.json（没有赛题分析和建模报告）
for f in TOPIC_PLAN.md RESULTS.md DATA_SOURCES.json; do
    if [ -f "$f" ]; then echo "✅ $f ($(wc -c < "$f") 字符)"; else echo "❌ $f 不存在！"; UPSTREAM_OK=false; fi
done
K=$(bash _utils/count_subproblems.sh TOPIC_PLAN.md 2>/dev/null)
RESULT_FILES=$(ls figures/problem_*_results.json 2>/dev/null | wc -l)
echo "研究问题: 规划=${K:-?（计数脚本没跑成）}, 结果文件=$RESULT_FILES"
grep -E '^### *研究问题' TOPIC_PLAN.md 2>/dev/null
grep -q '"origin": *"simulated"' DATA_SOURCES.json 2>/dev/null && echo "⚠ 含模拟数据：数据描述、摘要和结论都要如实写明'模拟数据'，不得写成真实机构发布的数据"
echo "数模上游检查（赛题分析/建模报告、子问题数与建模报告对照、能力验收、建模深度对照）：不适用（统计建模）"
else
# 1. 核心文件是否存在
for f in PROBLEM_ANALYSIS.md MODELING_REPORT.md RESULTS.md; do
    if [ -f "$f" ]; then
        sz=$(wc -c < "$f")
        echo "✅ $f ($sz 字符)"
        [ "$sz" -lt 500 ] && echo "  ⚠ 文件过小，内容可能不完整"
    else
        echo "❌ $f 不存在！"
        UPSTREAM_OK=false
    fi
done

# 2. 子问题覆盖度：赛题分析 vs 建模报告 vs 代码结果
#    统一口径（历史 bug：这里正则漏了 0-9，"问题1/问题2"数不出来 → 覆盖度检查静默失效）
PROB_COUNT=$(bash _utils/count_subproblems.sh PROBLEM_ANALYSIS.md 2>/dev/null)
MODEL_COUNT=$(bash _utils/count_subproblems.sh MODELING_REPORT.md 2>/dev/null)
RESULT_FILES=$(ls figures/problem_*_results.json 2>/dev/null | wc -l)
echo "子问题数: 分析=${PROB_COUNT:-?}, 建模=${MODEL_COUNT:-?}, 代码结果=$RESULT_FILES"
case "$PROB_COUNT:$MODEL_COUNT" in   # 计数脚本缺失/出错时输出为空，不能当成"覆盖一致"
  *[!0-9:]*|:*|*:) echo "⚠ 子问题计数没跑成（_utils/count_subproblems.sh 缺失或出错）：覆盖情况未核对" ;;
  *)
    [ "$MODEL_COUNT" -lt "$PROB_COUNT" ] && echo "⚠ 建模报告覆盖子问题数少于赛题分析"
    [ "$RESULT_FILES" -lt "$PROB_COUNT" ] && echo "⚠ 代码结果文件数少于子问题数" ;;
esac
fi

# 3. 图表文件是否存在
PDF_COUNT=$(ls figures/*.pdf 2>/dev/null | wc -l)
echo "PDF 图表: $PDF_COUNT 个"
[ "$PDF_COUNT" -eq 0 ] && echo "⚠ 没有 PDF 图表，论文将缺少图片"

# 4. all_results.json 是否存在
[ -f figures/all_results.json ] && echo "✅ all_results.json 存在" || echo "⚠ all_results.json 不存在，论文数值可能不准确"

# 5. latex_includes.tex 是否存在
[ -f figures/latex_includes.tex ] && echo "✅ latex_includes.tex 存在" || echo "⚠ latex_includes.tex 不存在，图表嵌入代码缺失"

echo "=== 上游检查完成 ==="
```

写作前读取已有能力验收结果及其来源。若有明确未实现的题目要求，说明具体缺口，
不要写成已经完成；不要为缺少某个历史标记重新运行全部代码。
（统计建模没有能力清单与能力验收：不适用，不要去找 CAPABILITY_* 文件，也不要在任何地方写"能力验收通过"。）
断点续写先核对实际引用的章节和已保存的要点卡，优先补充明确待补或缺失的内容。
短章节也可能完整，长章节也可能有占位；不按 500/2000 字符阈值覆盖或跳过。
保留已有源码；需要修改时先备份目标文件，不重新复制整套模板。

### Step 1: Copy template (based on COMPETITION type)

仅首次创建且 main.tex 不存在时复制模板。断点恢复使用已有模板，不能覆盖正文或用户改动。

```bash
mkdir -p paper/sections
if [ ! -s paper/main.tex ]; then
# Select template based on competition type — copy entire folder (tex + cls + fonts)
TMPL_BASE="_templates"
[ -d "$TMPL_BASE" ] || TMPL_BASE="templates"

if [ "$COMPETITION" = "stats" ] || echo "$ARGUMENTS" | grep -qi "统计建模\|stats" || grep -q 'MH_STATS_MODE=1' CLAUDE.md 2>/dev/null; then
    echo "Using stats template"
    cp "$TMPL_BASE/stats/"* paper/ 2>/dev/null
elif echo "$ARGUMENTS" | grep -qi "apmcm_zh\|亚太.*中文\|亚太赛中文" || grep -qi "apmcm_zh\|亚太.*中文\|亚太赛中文" CLAUDE.md 2>/dev/null; then
    echo "Using APMCM (Chinese) template (MathorCupmodeling.cls)"
    cp "$TMPL_BASE/apmcm_zh/"* paper/ 2>/dev/null
elif grep -q 'MH_BIGDATA=1' CLAUDE.md 2>/dev/null; then
    # 大数据竞赛：首页“队伍编号/赛道”、第二页目录、正文从 1 编页码（官方格式，模板里那一行不能删）
    echo "Using MathorCup bigdata template"
    cp "$TMPL_BASE/mathorcup_bigdata/"* paper/ 2>/dev/null
elif echo "$ARGUMENTS" | grep -qi "mathorcup\|MathorCup\|mathor" || grep -qi "mathorcup" CLAUDE.md 2>/dev/null; then
    echo "Using MathorCup template"
    cp "$TMPL_BASE/mathorcup/"* paper/ 2>/dev/null
elif echo "$ARGUMENTS" | grep -qi "huazhong\|华中杯" || grep -qi "huazhong\|华中杯" CLAUDE.md 2>/dev/null; then
    echo "Using huazhong template"
    cp "$TMPL_BASE/huazhong/"* paper/ 2>/dev/null
elif echo "$ARGUMENTS" | grep -qi "huawei\|华为杯" || \
     grep -qE "^## 竞赛规则.*华为杯|^- 赛事:\s*comp_huawei" CLAUDE.md 2>/dev/null; then
    # ⛔ 模板选择必须精确：只在"## 竞赛规则（华为杯...）"标题行或显式 "- 赛事: comp_huawei" 命中
    # 不能用泛泛的 `grep huawei CLAUDE.md` — 其他描述文字可能含"华为杯"字眼误触发
    echo "Using huawei template"
    cp -R "$TMPL_BASE/huawei/." paper/ || exit 1
elif echo "$ARGUMENTS" | grep -qi "wuyi\|五一杯" || grep -qi "wuyi\|五一杯" CLAUDE.md 2>/dev/null; then
    echo "Using wuyi template"
    cp "$TMPL_BASE/wuyi/"* paper/ 2>/dev/null
elif echo "$ARGUMENTS" | grep -qi "cumcm\|国赛" || grep -qi "cumcm\|国赛" CLAUDE.md 2>/dev/null; then
    echo "Using cumcm template"
    cp "$TMPL_BASE/cumcm/"* paper/ 2>/dev/null
elif echo "$ARGUMENTS" | grep -qi "changsanjiao\|长三角" || grep -qi "changsanjiao\|长三角" CLAUDE.md 2>/dev/null; then
    echo "Using changsanjiao template"
    cp "$TMPL_BASE/changsanjiao/"* paper/ 2>/dev/null
elif echo "$ARGUMENTS" | grep -qi "huashu\|华数杯" || grep -qi "huashu\|华数杯" CLAUDE.md 2>/dev/null; then
    echo "Using huashubei template"
    cp "$TMPL_BASE/huashubei/"* paper/ 2>/dev/null
elif echo "$ARGUMENTS" | grep -qi "diangong\|电工杯" || grep -qi "diangong\|电工杯" CLAUDE.md 2>/dev/null; then
    echo "Using diangongbei template"
    cp "$TMPL_BASE/diangongbei/"* paper/ 2>/dev/null
elif echo "$ARGUMENTS" | grep -qi "dongsansheng\|东三省\|辽宁" || grep -qi "dongsansheng\|东三省\|辽宁" CLAUDE.md 2>/dev/null; then
    echo "Using dongsansheng template"
    cp "$TMPL_BASE/dongsansheng/"* paper/ 2>/dev/null
elif echo "$ARGUMENTS" | grep -qi "shuwei\|数维杯" || grep -qi "shuwei\|数维杯" CLAUDE.md 2>/dev/null; then
    echo "Using shuweibei template"
    cp "$TMPL_BASE/shuweibei/"* paper/ 2>/dev/null
else
    echo "Using default template"
    cp "$TMPL_BASE/default/"* paper/ 2>/dev/null
fi
fi
# Rename to main.tex if needed
[ -f paper/main.tex ] && echo "Template copied: $(wc -l < paper/main.tex) lines" || echo "ERROR: template not found!"
```

模板首次复制后核对赛事文档类、必要资源和主文件是否存在。仅修复具体缺失项。
不要按前 20 行的差异数判断模板损坏；同一文档类可能服务多个赛事，不能按类名猜模板并覆盖。
用户增补宏包、修正字体映射与章节 input 属于合法修改，保留它们。

Read the copied template to understand its structure before writing:
```bash
cat paper/main.tex
```

**⛔ 你必须完整读取 main.tex 模板内容。后续写章节时，只修改 sections/*.tex 文件，不要重写 main.tex。**

Use the template as-is. Only modify:
- Replace bracket placeholders (`[论文标题]`, `[中文摘要内容]`, etc.) with actual content
- Replace `\input{sections/...}` filenames if your section files have different names
- Fill in the abstract and keywords

**⛔ CRITICAL TEMPLATE RULES (violation = broken PDF):**

1. **NEVER rewrite main.tex from scratch** — the template has 100+ lines of carefully tuned preamble (fonts, margins, section numbering, citation format). Writing from scratch will break fonts, margins, and formatting.

2. **NEVER add a separate table/figure list page** — do not use `\listoftables`, `\listoffigures`, or hand-written “表1/图1” lists. Put each table and figure beside the paragraph that interprets it.
   **统计建模例外**：stats 模板按官方须知自带 `\tableofcontents`、`\listoftables`、`\listoffigures`（目录、表格和插图清单），必须原样保留、不能删；也不要再手写任何清单。

3. **NEVER add a separate cover page for MathorCup** — MathorCup 官方格式没有独立封面。队伍编号表格+标题+摘要都在第一页。不要自己加 `\maketitle` 或写一个大标题封面。直接用模板里的格式：表格 → 分隔线 → 标题 → 摘要。

4. **NEVER change the cover page year/届数 format** — replace `[竞赛年份]` with the actual year (e.g., `2026`), `[届数]` with the actual number (e.g., `十二`).

5. 核对模板的赛事文档类、页边距、匿名与封面要求仍满足；合法宏包和字体修复无需还原。

6. **MathorCup 模板验证**：检查 main.tex 使用 `\documentclass{MathorCupmodeling}`，`\bianhao{}`/`\tihao{}`/`\timu{}` 已填写（CLAUDE.md 没给参赛编号/队号时 `\bianhao{}` 留空是对的，不要编；春季赛和大数据竞赛 `\end{abstract}` 之后的目录那一行要在）。

7. **华中杯模板验证**：检查 `\documentclass[withoutpreface,bwprint]{cumcmthesis}` 未被修改，摘要使用 `\begin{abstract}...\keywords{}\end{abstract}` 环境，参考文献使用 `\begin{thebibliography}{99}...\end{thebibliography}`，附录使用 `\begin{appendices}...\end{appendices}`，不要自己加 `\usepackage{geometry}`。

8. **⛔ 华为杯专属：模板与标题约束（gmcmthesis，只对华为杯生效）**：

   下面这段自检脚本**仅在华为杯工作流执行**（精确匹配赛事，避免别的赛事误命中）：

   ```bash
   # 仅华为杯触发以下标题检查（其他竞赛跳过）
   if [ "$COMPETITION" = "huawei" ] || grep -qE '^## 竞赛规则.*华为杯|^- 赛事:[[:space:]]*comp_huawei' CLAUDE.md 2>/dev/null; then
       title_line=$(grep -oE '\\title\{[^}]+\}' paper/main.tex | head -1)
       echo "[华为杯] Title: $title_line"

       # 1. 禁止 \\ 强制换行（避免第二行字号变小 bug，gmcmthesis v1.5.0+ 已支持自动按宽度换行）
       if echo "$title_line" | grep -qE '\\\\'; then
           echo "⛔ [华为杯] \\title{} 含 \\\\ 强制换行 — 改成单行让 cls 自动换行"
       fi

       # 2. 拦截 AI 美化标题（华为杯严禁自创标题，必须用赛题官方原标题）
       if echo "$title_line" | grep -qE '(基于.*的|.*的研究|.*的应用|.*的探索|.*：一种)'; then
           echo "⚠ [华为杯] 标题含 AI 风格修饰词 — 华为杯必须严格使用赛题官方标题，不能自创"
           echo "  反例：⛔ '基于 X 的 Y 研究' / ⛔ 'Y 的探索与应用' / ⛔ 'Y：一种基于 X 的方法'"
           echo "  正确：直接抄赛题题面给的官方标题（不改一个字）"
       fi

       # 3. 提示对照赛题原始文本
       if ls user_data/*_extracted.txt >/dev/null 2>&1; then
           echo "[华为杯] 赛题文件前 5 行（请确认 \\title{} 与赛题官方标题一致）:"
           head -5 user_data/*_extracted.txt 2>/dev/null | head -15
       fi
   fi
   ```

   **⛔ 华为杯标题硬约束（其他竞赛保持原本，不受影响）**：
   - `\title{...}` 必须使用赛题官方原标题（从 `user_data/*_extracted.txt` 抄），严禁自创 "基于 X 的 Y"
   - 不要在 `\title{}` 里写 `\\` 换行（cls v1.5.0+ 已支持自动按宽度换行，多行字号保持一致）
   - 题目长就一行写完，模板自动换行渲染

9. **五一杯模板验证**：检查承诺书页完整保留，摘要使用手动排版（`\noindent \textbf{关键词：}` 在上，`\noindent \textbf{摘\quad 要：}` 在下，不用 `\begin{abstract}` 环境），参考文献使用 `\begin{thebibliography}`，附录第一节是文件列表表格。**⛔ 五一杯额外检查**：(a) 不要加 `\usepackage{cite}`（和 natbib 冲突会导致编译错误），(b) 不要重复加载 `\usepackage{subcaption}` 和 `\usepackage{float}`（cls 已包含），(c) 不要加 `\maketitle`（五一杯用手写承诺书页，不用 cls 的 maketitle），(d) 不要删除 `withoutpreface` 选项。

**统计建模（stats）模板专用**：默认匿名版，封面与致谢包在 `\ifmhfull … \fi` 里不排版——保持 `% \mhfulltrue` 注释，**不替换**封面里的学校、队员、指导老师、年份、届数占位，下面"替换封面占位"的说明对统计建模不适用；题目只填 `\newcommand{\mhpapertitle}{…}`；英文摘要只在 CLAUDE.md 含 `MH_STATS_EN_ABSTRACT=1` 时把 `% \mhenabstracttrue` 取消注释后再写。

The cover page uses `\fzxbsong` (方正小标宋) and `\fsgb` (仿宋GB2312) fonts with `\cline{2-2}` underlines in a tabular. These fonts have fallback definitions — if the .ttf files are not installed, they fall back to `\heiti` and `\fangsong`.

When replacing cover page placeholders, ONLY change the text inside `[...]` brackets. Do NOT touch `\cline{2-2}`, `\\`, `&`, or any LaTeX commands:
```latex
% Template has (和 cover station.tex 格式一致):
参赛学校：&[学校名称]\\\cline{2-2}
% Replace ONLY the bracket text:
参赛学校：&某某大学\\\cline{2-2}
% NEVER remove \cline{2-2} (creates underline) or & (column separator)
```

Do NOT modify:
- `\documentclass` line (font size, paper size)
- `\usepackage[...]{geometry}` (page margins)
- `\ctexset{section=...}` (chapter numbering format)
- `\pagestyle` / `\fancyhf` (header/footer)
- `\usepackage[...]{natbib}` or `\usepackage[...]{gbt7714}` (citation format)
- Cover page structure (封面布局)
- Anything before `\begin{document}` (preamble)
- The cover page, abstract, and bibliography sections in main.tex — only replace placeholder text within them; never add a TOC/list page（stats 模板自带的目录、表格和插图清单保留原样，不另加）

Write all chapter content in separate `paper/sections/*.tex` files. The main.tex `\input{sections/...}` lines load them automatically. Do not paste chapter content directly into main.tex.

If you need to add packages, add them after the existing `\usepackage` block, before `\begin{document}`.

Do not write main.tex from scratch — the template handles fonts, spacing, margins, citation format, headers/footers.

Note: citation command depends on the template. **stats / huawei / dongsansheng / apmcm_zh / mathorcup / huashubei** load `natbib` with the `super`(or `\setcitestyle{super}`) option → use `\cite{key}` directly (auto-superscript; stats = `natbib[numbers,square,super,sort&compress]` + `gbt7714-numerical`, superscript numbers). **cumcm / wuyi** load `natbib[numbers]` **without** super → `\cite` gives inline `[1]`, so body text MUST use `\upcite{key}` to get superscript. **huazhong / apmcm / changsanjiao / diangongbei / shuweibei / mcm** use a manual `\@cite` superscript hack (or manual thebibliography) → use `\cite{key}` directly. ⛔ `\upcite` is ONLY defined in cumcm / huazhong / wuyi / dongsansheng — do NOT use `\upcite` in any other template (undefined → compile error); use `\cite` there.

Do not redefine LaTeX built-in commands (`\sin`, `\cos`, `\tanh`, `\log`, `\exp`, `\max`, `\min`, etc.) in math_commands.tex.

### Step 2: Abstracts

**⛔ CRITICAL: Do NOT write the abstract now.** Skip this step entirely. Write a placeholder `[摘要待正文完成后填写]` in the abstract section. The abstract MUST be written LAST (after Step 5) because it needs specific numerical results from all chapters. Writing it first = making up numbers.

Come back to fill the abstract in Step 5 (final check), after all body chapters are complete. At that point, read RESULTS.md and all section .tex files to extract the actual numbers.

<abstract_format>
The template uses manual typesetting for abstracts. Do not use two `\begin{abstract}` environments — ctexart shows "摘要" as title for both.

**⛔ 华中杯例外**：华中杯模板基于 `cumcmthesis` 文档类，使用 `\begin{abstract}...\keywords{}\end{abstract}` 环境。不要改成手动排版格式。正确写法：
```latex
\begin{abstract}
[中文摘要内容，硬范围600-800字、优先680-760字，写满但不超过一页 —— 见下方"数模竞赛摘要"]
\keywords{[关键词1]\quad [关键词2]\quad [关键词3]}
\end{abstract}
```
⛔ 本条讲的是**排版格式**（用 abstract 环境而非手动排版），**字数不因赛别而减** ——
旧版曾使用更短字数口径，那是笔误；华中杯没有单独缩短摘要的要求。

**⛔ 五一杯说明**：五一杯模板有承诺书页（第一页）和封面页（第二页）。**五一杯摘要使用手动排版（不用 `\begin{abstract}` 环境）**：关键词在上（`\noindent \textbf{关键词：}...`），摘要在下（`\noindent \textbf{摘\quad 要：}`）。这是五一杯官方格式，跟国赛/华中杯不同。承诺书页不要删除。

Manual-typesetting skeleton (CUMCM uses the Chinese block only; `stats` writes the English block only when CLAUDE.md contains `MH_STATS_EN_ABSTRACT=1` — the stats template already lays out its abstract page and its own `\ifmhenabstract` block, so for stats only fill the placeholders there instead of pasting this skeleton):
```latex
% === 中文摘要 ===
\begin{center}
{\zihao{3}\heiti 摘\hspace{2em}要}
\end{center}
\zihao{-4}\songti
[中文摘要内容，硬范围600-800字、优先680-760字，写满但不超过一页]
\noindent\textbf{关键词：}...

% === 英文摘要（仅当赛事要求时，新页）===
\newpage
\begin{center}
{\zihao{3}\bfseries Abstract}
\end{center}
[English abstract, 350-500 words, faithful to the same models, data and numerical results]
\noindent\textbf{Keywords:} ...
```

> 本节的内容判据以 `_utils/abstract_writing_contract.md` 为单一事实源；本 PDF 版只把加粗与排版
> 转成 LaTeX。通用赛事没有英文摘要要求时不得擅自增加；统计建模只在 CLAUDE.md 含 `MH_STATS_EN_ABSTRACT=1` 时生成，其他模板明确要求时才生成。

**数模竞赛摘要（国赛/MathorCup/APMCM/五一杯等通用）**：硬范围 **600-800 字**，
生成时优先落在 **680-760 字**；最终以编译页面为准，摘要正文至关键词应使用至少 80% 的
安全可排版高度，同时绝不能跨页。每个子问题必须给出具体数值结果。

> ⛔ 旧版短摘要口径与模板注释里的"600-800字，写满一整页"矛盾，
> 现已统一到 600-800。过度压缩会逼 AI 砍掉方法链条或误差分析，那恰好是评委用来判断
> "真做了没有"的部分。

**⛔⛔ 自适应段落预算（总量优先 680-760，不能只套三问模板）**：

| 段 | 字数 | 说明 |
|---|---|---|
| 开头段 | **45-75** | 1-2 句，只交代场景和总路线，不能超过摘要正文的 15% |
| 2 个子问题 | **每问约 260-310** | 方法推进与结果是主体 |
| 3 个子问题 | **每问约 190-220** | 保留题意映射、关键关系、求解与结果 |
| 4 个子问题 | **每问约 145-165** | 删除重复背景，保留完整方法链和量化结果 |
| 5 个子问题 | **每问约 120-135** | 按复杂度微调，任何一问都不能只写一句 |
| 结尾段 | **0-40** | 仅写跨问题的具体敏感性/推广结论，没有实质内容就不写 |
| 关键词 | 不计入 | — |

各子问题段合计至少占摘要正文的 75%。上述数字只用于起草分配，不是机械凑字。版面偏空时按“具名方法适用理由→关键条件/边界→
带单位结果→误差或对比证据→结果对题目决策的含义”补充；跨页时按相反顺序删除重复背景、
算法操作、形容词和正文复述。更完整的假设、求解和检验放在正文。

⛔ **实测校准**：真实工作区那篇摘要为 695 字，分布是 开头 85 / 问一 233 / 问二 205 /
问三 133 / 结尾 39 —— 这是**可达且达标**的分布。我按"每问 200-250 字"的旧口径写过一版，
结果 1209 字、编译成 2 页（开头 178、问二 347、结尾 225）。**教训是：三要素齐备不等于
每个环节都展开写**，方法链条只留"依据什么—怎么处理—怎么求解"三跳，不要连带解释为什么
这么选（那是正文的活）。

⛔⛔ **必须按问题分段，绝不允许所有问题挤成一大段。段间强制用 LaTeX 空行分隔**
（源码里空一行 = 一个新段落）。五一杯手动排版摘要，分段规则同样适用。

**每段该写什么，下面逐段给死判据 —— 这是摘要写得像不像获奖论文的分水岭。**

**【开头段】1-2 句，不要更长。开头只做两件事：**

| 句 | 写什么 | 能否省 |
|---|---|---|
| 第 1 句 | 交代现实场景和研究对象（一句话，别铺陈） | 不可省 |
| **第 2 句** | **概括总体路线** —— 主要分析什么关系、各问如何衔接 | **最重要，绝不可省** |

⛔ 开头只是引子，子问题段才是主体。开头总量不得超过摘要正文的 15%，不得在这里铺陈行业意义、
重复题面参数或提前汇总全部结果。第 2 句概括总路线即可，具体模型、推导、求解和数值留到对应问题段。

```latex
（✅ 范例 —— 三句齐备，第 2 句交代了分析过程与考虑范围）
高温作业服可以避免高温灼伤，在实际作业中有广泛应用。本文对高温作业服的优化设计
进行研究，分析作业服的传热过程，综合考虑各种传热方式、边界和初始条件，建立
\textbf{非稳态一维传热模型}，并应用于作业服厚度的优化设计。
```

```latex
（❌ 反例 —— 只有背景和模型名，没交代分析了什么、考虑了什么）
高温作业服可以避免高温灼伤。本文建立了传热模型并求解。
```

**【中间段】每个子问题独占一段，段内必须三要素齐备：**

每段第一句话必须直接以“针对问题一”“针对问题二”……开头（统计建模写“针对研究问题一”“针对研究问题二”……）；不要先写背景或过渡句，也不要
把“问题一/二”本身加粗。该固定导航只负责让评委定位，后面的具名模型、方法和关键结果才加粗。

1. **解决什么问题** —— 开头点明本段处理哪个子问题
2. **采用什么方法** —— 依据什么原理/定律、怎么处理数据、怎么离散、怎么求解。
   **用"首先…其次…最后"的过程式叙述串起来**，让评委看到推进路径
3. **得到什么结果** —— 具体数值 + 对结果做了什么分析（误差/检验/对比）

⛔ **方法要具名到定理与条件层面**，不要停在"建立了模型"。该出现的是：依据的定律
（Fourier 定律、能量守恒定律、牛顿冷却定律）、边界条件类型（Dirichlet / Robin 边值、
耦合条件）、离散与求解方法（隐式向后差分、追赶法、枚举法定系数）、以及参数取值（初值 37 度）。
这些细节是"真做了"的证据，泛泛的"建立模型求解"任何队都能写。

⛔ 可在需要时指向正文表号，但不在摘要罗列工作簿、脚本路径或内部产物文件名；“真做了”的依据是
具体数学关系、求解步骤和可核对结果，而不是文件清单。

```latex
（✅ 范例 —— 三要素齐备、过程式叙述、方法具名到定律与边界条件）
在问题一温度分布模型求解中。首先，基于 Fourier 定律和能量守恒定律，建立基于热传导
方程的温度分布模型；基于牛顿冷却定律，借助枚举法确定空气与皮肤表面的转化系数，并给出
初值温度 37 度、左边界 Dirichlet 边值条件、右边界 Robin 边值条件，及基于临界面热流量
密度和温度相等的耦合条件。其次，将连续定解区域作网格剖分，用隐式向后差分格式对原微分
方程组离散化，得到三对角线性方程组，借助追赶法求解，得到时间与空间维度下的温度分布。
最后，对模型进行误差分析，定义偏差指数 $f$ 并求得其值为
\textbf{0.4593}，最大误差为 \textbf{1.99}。
```

⛔ **字数要精炼** —— 三要素齐备不等于啰嗦。上例约 230 字就把问题、方法链条、结果与误差
分析全交代了。删掉任何一句都会丢信息，这才是标准。

**【结尾段】选写，但有灵敏度/检验/推广就该写：**

总结全文、突出亮点、适当推广。可写：对模型做了什么讨论/分析/检验、改进与推广方向、
以及由此得到的结论。

```latex
（✅ 范例 —— 灵敏度分析写出了"对什么敏感、对什么不敏感"及其含义）
最后，我们进行了灵敏性分析，发现一维复合介质热传导方程对厚度较为敏感，能够区分不同
分层在实际隔热过程中发挥的不同作用；对环境的对流换热系数 $h_I$ 不敏感，保证了 $h_I$
的拟合求解误差不会对模型的求解结果产生明显影响。
```

⛔ 结尾段不要写成"本文模型具有较好的实用价值和推广意义"这类空话 —— 那等于没写。
要么给出具体的敏感/不敏感结论，要么说明推广到哪类问题、需要改什么。

⛔⛔ **摘要关键内容加粗（只在摘要正文，用 LaTeX `\textbf{}`）**：评审快速扫读摘要抓重点，把最关键的方法与结果加粗是加分项。**只加粗以下三类"结论锚点"**：
1. **关键结果数值**（最终答案数字）：如 `\textbf{2376.8}`、`\textbf{98.7\%}`、`\textbf{12.4 km}`（注意 `%` 在 LaTeX 里要写 `\%`）
2. **核心方法/模型名**：如 `\textbf{NSGA-II}`、`\textbf{灰色预测 GM(1,1)}`——**每个方法名只在首次出现或结论处加粗一次**，不是每次提到都加
3. **关键结论的核心名词**

⛔ **加粗铁律（防加粗过多反而杂乱，宁少勿多）**：
- 每个子问题段 **1~3 处**，开头/结尾段 **0~1 处**，全篇 **≤ 12 处**。超了就是错。
- **禁止**：只加粗“问题一”等导航词、整句 `\textbf{}`、背景铺垫加粗、连接词加粗、同一方法名反复加粗。
- ⛔ 只用 `\textbf{}`（LaTeX），**不要用 markdown `**xxx**`**（LaTeX 下 `**` 不渲染成粗体、会原样显示）。
- ⛔ **不影响关键词行**：`\textbf{关键词：}` 那个加粗是标签本身，照旧。
- ⛔ `\textbf{}` 只包文字，**数字本身必须仍从正文如实摘出**，不能因加粗改动或编造。
- ⛔ 五一杯等手动排版摘要同样适用（`\textbf{}` 在正文任意位置都合法）。

正例：`本文建立成本—时效双目标模型，用 \textbf{NSGA-II} 求得近似 Pareto 前沿，折中方案成本为 \textbf{2376.8 万元}，较基线降低 \textbf{12.3\%}。`

⛔ **"最优"的用词**：只有精确求解且有最优性证书（求解器状态 optimal 且 gap = 0 或在声明容差内，或有解析证明）时才称"最优解/最优值"；NSGA-II、遗传算法、模拟退火等启发式，以及时限终止、未证最优的结果，写"近似最优解""满意解"或"当前最好解"。

⛔ **硬约束：一个自然段里绝不允许出现两个及以上"针对问题"。** 正反例：

```latex
（正确 ✅ — 每个"针对问题 X"之间空一行，各自独立成段）
本文针对……建立了……模型。

针对问题一，首先……，采用……算法求得满意解……，适应度达 0.917。

针对问题二，构建……模型，……MAPE 由 29.48\% 降至 14.93\%。

针对问题三，……预测结果为 952.8、1570.5、11030.9。

灵敏度分析表明……，模型评价显示……。
```

```latex
（错误 ❌ — 问题二/三挤在同一段，评委无法按问题快速定位）
针对问题二，构建……模型，MAPE 14.93\%。针对问题三，预测结果为 952.8、1570.5。
```

⛔ **写完摘要后跑自检（检测→修复→再检测闭环，用 `python` 不是 `python3`）**：
```bash
# 中文竞赛摘要通常在 main.tex 的 \begin{abstract} 环境（国赛/华中杯/MathorCup）
# 或 main.tex 手动排版段（五一杯），少数模板在 sections/0_*.tex — 定位逻辑已内置，直接跑：
# 采用当前统一检查器，不维护另一个会漏掉 input 摘要的临时正则脚本。

EMPH=_utils/abstract_emphasis_check.py
[ -f "$EMPH" ] || EMPH=skills/shared-scripts/abstract_emphasis_check.py
python "$EMPH" paper/

# 写作步骤只做无需编译即可判定的源码门禁；物理页、字体和版面由下一步
# comp-compile-zh 在同一份最终源码上统一判定，避免本步重复三遍编译。
POLICY=_utils/modeling_tex_policy.py
[ -f "$POLICY" ] || POLICY=skills/shared-scripts/modeling_tex_policy.py
python "$POLICY" check paper/ || exit 1
```
⛔ **本步闭环规则：任一源码自检 `exit 1` 都必须修复并重跑。** 分段失败时，在每个“针对问题 X”前补一个 LaTeX 空行；重点层级失败时，为对应子问题段选 1--3 个真实的模型/方法或关键数值加粗，移除“问题N”导航词和整句加粗，并把全文控制在 12 处以内。目录检查失败就删除正文/图/表目录（统计建模相反：模板自带的目录、表格和插图清单必须保留，检查报缺时把模板里的 `\tableofcontents` / `\listoftables` / `\listoffigures` 恢复回去；MathorCup 春季赛与大数据竞赛例外：检查报“要求第二页为目录页”时，把模板里的目录那一行加回 `\end{abstract}` 之后）。报"行尾只剩一个反斜杠"时，用 Edit 把报出的位置补成 `\\`。此处不得运行 `xelatex`、`bibtex`、`compile_check.sh`、`writing_check.sh` 或带 `--compiled` 的摘要检查；摘要物理单页、丰满度、溢出和字体嵌入由紧接着的最终编译步骤权威检查并返修。

以共享契约和检查退出码区分阻断与建议：重点加粗不能取消；仅有 WARN 的字数、数量或文风偏差不阻断、不单独追加模型返修。历史示例中的“硬范围”“铁律”不替代当前共享契约。

**⛔⛔ 摘要统一规则**：正文中的建模、求解和结果论证写得再深，也不改变摘要规范，
中文摘要仍须按 **600-800 字硬范围、680-760 字优先目标、每问独立一段、写满且收在同一物理页** 执行。每问保留
“问题—具名方法—真实量化结果”三要素，候选方法比较、完整假设、推导过程和检验细节放入正文；
不得通过扩大摘要隐藏正文建模不足，也不得绕过单页质量门。华为杯论文由 `comp-paper-huawei-zh`
按 `huawei_cup_paper_contract.md` 撰写，摘要字数不套用本条的 600-800 字（见 `abstract_writing_contract.md`），
编译后的摘要同页检查对它仍然生效。

**统计建模摘要**（`MH_STATS_MODE=1`）：中文 **500–700 字**，与题目、关键词收在摘要页同一页（宁可略短也不跨页）。段落安排（官方须知：摘要包括研究目的、方法、结果、结论、创新点）：开头段 1–2 句交代研究目的、研究对象、数据性质（用到模拟数据就直接写"基于模拟数据"）与总体思路 → **每个研究问题独占一段，段首直接写"针对研究问题一，"**（"针对研究问题二，"……），写具名方法 + 真实数值结果（系数与显著性、预测精度、排名等，只取自 RESULTS.md / 结果 JSON）→ 结尾段 1–2 句（约 40–60 字，必写；超过 60 字检查器会提示）点明总体结论与本文创新点——创新要明说（如“创新在于……”，写本题建模层面的具体做法），摘要里找不到创新表述检查器直接判不通过。加粗规则同上（每个研究问题段 1–3 处，全篇 ≤ 12 处）。关键词 3–5 个，按模板用"；"分隔。英文摘要**只在 `MH_STATS_EN_ABSTRACT=1` 时写**：350–500 words，忠实翻译中文摘要，方法、样本、指标和数值一一对应，单独一页。⛔ 统计建模摘要以本段为准；`writing_rules.md` 里"统计建模/学术论文"的四段式只适用于学术论文。
</abstract_format>

### Step 3: Figure inventory + evidence selection plan

Before writing any chapter, build a complete inventory of available figures:

```bash
echo "=== Available PDF figures ==="
ls -la figures/*.pdf 2>/dev/null || echo "No PDF figures found"
echo ""
echo "=== Available table files (PDF模式: .tex / Word模式: .md) ==="
ls -la figures/TABLE_*.tex figures/TABLE_*.md 2>/dev/null || echo "No TABLE files found"
echo ""
echo "=== latex_includes.tex content (figure→PDF mapping) ==="
cat figures/latex_includes.tex 2>/dev/null || echo "No latex_includes.tex"
echo ""
echo "=== TikZ 几何/算法/架构图 ==="
# TikZ 由 paper-figure-drawio 生成为 figures/tikz_diagrams.tex → 编译成 figures/tikz_diagrams.pdf（多图则 tikz_*.pdf / tikz_diagrams_N.pdf）
# 它们的 \includegraphics 图块已写进 latex_includes.tex，按 latex_includes.tex 嵌入即可。
ls figures/tikz_*.pdf 2>/dev/null && echo "→ 有 TikZ 图，必须嵌入" || echo "No TikZ diagrams"
```

**⛔ MANDATORY: Build a FIGURE USE PLAN before writing any chapter.** `figures/` 中本轮实际生成的图
**全部必须进入正文**；计划的作用是把图分散到正确的论证环节，而不是决定丢掉哪些图。把清单写入
`_tmp/figure_use_plan.tsv`，每行四列：`文件名<TAB>角色<TAB>目标章节<TAB>它独有的证据`。角色只能是：

- `model-process`：对象关系、机理、变量映射、整体路线或模型构造过程；
- `solve-process`：离散、搜索、迭代、调度或求解过程；
- `result-evidence`：核心结果、方案比较和问题答案；
- `validation-evidence`：误差、可行性、敏感性、鲁棒性或交叉验证。

示例：
```
fig_desc_stats.pdf       model-process       数据预处理              异常分布如何影响参数口径
fig_model_comparison.pdf result-evidence     问题二：模型选择          候选模型误差和稳定性差异
fig_search_trace.pdf     solve-process       问题二：求解与收敛       搜索如何进入稳定最优邻域
tikz_geometry.pdf        model-process       问题一：几何建模          弦长递推的对象与空间关系
```
> 表格按输出模式嵌入：PDF 模式使用 `\input{figures/TABLE_*.tex}`，Word/docx 模式使用
> `cat figures/TABLE_*.md`。实际生成的图表都要有明确章节和作用；超长表仍按长表规则正文放缩略版、附录放完整版。

**Rules:**
- **⛔ 图表 caption 必须是中文**（中文论文）。如果 `latex_includes.tex` 里的 caption 是英文，嵌入时必须翻译成中文
- **⛔ caption 要短**：流程图/路线图/架构图的 caption 只写图的类别/主题，**≤ 20 个汉字**（如「问题一求解流程图」「整体技术路线图」）。若上游 caption 是一长串方法描述，嵌入时必须精简成短标题，详细说明放进正文，**禁止让 caption 超过一行**
- **⛔ 必须使用 `latex_includes.tex` 里的 figure 代码块**，不要自己写 `\includegraphics`。直接复制整个 `\begin{figure}...\end{figure}` 块，只改两处：caption 为中文、图片路径前缀按下面一条改成 `../figures/`（width/height 等其余内容一字不改）
- **⛔⛔ 严禁改动 `\includegraphics` 的 `width`/`height` 参数**：那是 `fig_include_size.py` 按每张图的**真实长宽比**算好的（横图放宽、竖长条收窄），照抄即可。若你自己把竖长条流程图改成 `width=0.85\textwidth,height=0.9\textheight` 之类，会导致它按页宽拉伸后**撑满整页**（这正是过往「流程图占太大」的根因）。宽度只改 caption，尺寸一个字节都不动。
- **⛔ TikZ/流程图也必须全部嵌入**：几何关系、关键状态转移、整体路线与求解流程分别放在其首次被解释的位置；
  禁止集中堆到总览章。若上游生成了内容重复的图，应在图表阶段合并/重做，而不是写作阶段遗留
- **⛔ 交叉引用一律用 `\ref{}`，严禁 `\cref` / `\Cref` / `\autoref`**：正文里引用图表要写「如图~`\ref{fig:x}`~所示」——「图/表」字由你手写，`\ref` 只输出数字。模板（cumcm/huazhong/wuyi 等）对 figure 定义了 `\crefformat`/`\crefname`，一旦你写 `\cref{fig:x}`，它会自动再补一个「图」字 → 输出「图 图1」前缀重复。**只用 `\ref`，前缀自己写。**
- **⛔ 每个 `\label{}` 全文只能出现一次**：图/表块从 `latex_includes.tex` 复制进正文时，**同一个块只贴一次**。若把带 `\label{fig:x}` 的块贴了两遍，LaTeX 会静默取最后一个、导致图号错乱且不报错。嵌入前确认该 label 尚未出现过。
- **⛔ 图片路径必须是 `../figures/xxx.pdf`**（因为 sections/ 在 paper/ 下面）
- Only embed figures whose PDF files actually exist — do not create figure environments for PDFs that don't exist
- **⛔⛔ 图要由论证自然引出，而不是套模板句（铁律）**：每张图都要嵌在行文里，让正文的论证需要"顺理成章地"引出它，读者读到这里正好需要看这张图。判断标准只有一个——**读起来是流畅的承上启下，不是逐张贴标签**。
  - **✅ 要达到的三个目的（是目的，不是句式模板，更不是每张图都要照抄的固定结构）**：让读者明白 ①这张图在讲什么、②它承接上文的什么、③它支撑什么结论。怎么把这三点织进段落、按什么顺序、用什么句式，由你按当时的行文自由安排——可以先给结论再放图印证，可以先描述现象再引出图解释。**要变的是"怎么写"（句式、切入角度、顺序），不变的是"写多深"。**
  - **图表解释以实际论证为准**：结果图解释重要量、比较关系和含义；几何/流程图解释对象关系和推进顺序，不强加结果数值。一段说明可以引出或总结一组有关联的图表，说明放在前后均可。不能只堆图、不能编数字，但不要求每图两侧各有完整段落，也不设置 120 字门槛。

  - **⛔⛔ 严禁句式套路化（本次要根治的核心问题）**：绝对不许把每张图都写成同一个骨架的句子，尤其是「【图类型】（如图 N）+ 动词 + 一句结论」这种统一开头（例："瀑布图（如图 33）把……"、"雷达图（如图 34）对比……"、"热力图（如图 35）表明……"——连续几张图都这么起头就是失败）。**相邻的图、同一节里的图，引导句的切入角度和句式必须换着来**：有的从上文结论切入、有的从要回答的问题切入、有的从图里的反常现象切入、有的干脆把图揉进正在展开的论述里不单独起句。像好论文那样叙述，而不是给每张图发一张格式一样的说明卡。
  - **✅ 图号必须显式引用（学术规范，与"去套路化"并行不悖）**：每张图在正文里都必须被明确点名（"图 N"），让读者能把这段文字准确对应到是哪张图——这是数模/论文的硬规范，不能为了避免套路就把图号删掉。**要变的是引用的句式和位置，不是要不要引用**。至少在下面几种切入方式之间轮换，相邻两张图不要用同一种：
    - 句首带出：「图 3 所示流程中，第三阶段的双阈值门控……」
    - 句中括注：「……该前提基本成立（见图 2）：传播度与文本强度……」
    - 动词引导：「观察图 4 中的三条收敛曲线，其差异集中体现于……」
    - 图作主语：「图 5 对比了本文方法与基线在四项指标上的表现……」（**限量：整节最多一次，绝不能当默认开头；相邻两张图都以「图 N…」起句直接判违规**）
    - 后置印证：「……这一结论在图 6 中得到印证。」

    要点：图号一定要出现，但别让每张图都用「图 N + 动词 + 一句结论」这一种开头。
  - **⛔ 严禁套话占位**：像"如图 X 所示"、"下图展示了实验结果"、"图 X 是本文的流程图"这种不含任何实质信息、换成任何一张图都成立的句子，等于没写。说不出这张图独有的内容和作用，就说明这张图对论证没用，那就不该放（"放进去要有用，不然不如不放"）。
  - **⛔ 术语与代号必须通俗化**：正文首次出现的专业术语、内部代号、变量简写（如 C4、C14、blend、脊线分布、弱监督自洽上界、C~密度），必须先用一句大白话说清"它是什么/衡量什么"再用；严禁把建模流水线里的内部代号、临时命名不加解释直接搬进正文——论文是给评委看的，不是给流水线看的。
  - **图注（caption）宜简洁、自足**：用名词短语说明图的内容，必要时交代子图、单位与符号；较长的推导和结果讨论放正文。20 字仅作中文短题注的写作参考，不是失败阈值，不为凑字数删掉读图必需信息。题注换行本身不是错误，最终按可读性、缺字和实际溢出判断。
  - 相关图可以连续展示并在同一讨论段中解释；不得把无关图堆成图册。最终检查按实际引用上下文判断。

**⛔⛔⛔ DrawIO 图嵌入规则（最容易被遗漏，必须逐条检查）：**

DrawIO 图（技术路线图、求解流程图、Pipeline 图等）的 `\begin{figure}...\end{figure}` 代码块在 `latex_includes.tex` 的**末尾部分**（由 paper-figure-drawio 步骤追加）。你必须把它们嵌入到正确的章节：

| DrawIO 图类型 | 嵌入位置 | 章节文件 |
|--------------|---------|---------|
| 技术路线图 (fig_roadmap) | 全文建模路线首次讲清的位置 | 对应实际内容章（模板文件名可改） |
| 子问题求解流程图 (fig_flow_q1/q2/q3)<br>⛔ **默认不生成**，`latex_includes.tex` 里没有就跳过、不要凭空引用 | 对应模型首次建立处，先写 2-3 句概述本问题的求解思路和主要步骤，再放流程图 | 对应实际模型章（不要求 `problem1.tex`） |
| 数据处理 Pipeline (fig_pipeline) | 数据预处理章节 | 数据处理相关章节 |
| TikZ 几何/算法图 (tikz_diagrams.pdf) | 几何示意图→对应子问题章节开头；算法流程图→模型建立小节 | 对应子问题/模型章节 |

**⛔⛔ 铁律：每张子问题流程图必须贴着它所解释的模型，严禁集中堆在任意一个总览章。**
把 fig_flow_q1~q5 全塞进一个文件会让浮动图堆叠并把正文挤走。章节文件如何命名不重要；正确判据是每张流程图前后都有对应模型的引导与解释，且同一文件不连续堆多张大图。

按当前图表使用计划把图放到对应章节。不要在每章后分别执行 DrawIO 清单、图表缺失和图间字数三套重复检查。
最终编译统一核对实际引用与使用计划；扩展名省略、拆分 input 或一个章节含多个问题都不能靠裸 grep 判错。
如果明确发现引用缺失，补上该引用与必要讨论，不重新生成其他图表。

TikZ 图通过 `latex_includes.tex` 里的 `\includegraphics{tikz_diagrams.pdf}` 图块嵌入（不要用 `\input`）。按图的内容映射到章节：
- 技术路线图/研究框架图/问题关系图 → 问题重述章节末尾（`1_restatement.tex`），不要放到后面的子问题章节
- 各子问题求解流程图/几何示意图 → 对应模型首次建立处（章节文件按实际内容命名）
- 模型架构图 → 对应模型章节

### Step 3.5: 文献预检索（写正文之前必须完成）

**⛔ 在写任何 \cite{} 之前，必须先建立已验证的文献池。**

```bash
PYTHON=""; for _c in "$MH_PYTHON" python python3; do [ -z "$_c" ] && continue; if $_c -c "import sys" >/dev/null 2>&1; then PYTHON="$_c"; break; fi; done; [ -z "$PYTHON" ] && PYTHON=python
mkdir -p _tmp
# 根据论文主题搜索真实论文，建立引用池
# 示例（根据实际选题调整）：
#   $PYTHON "$SCHOLAR_SCRIPT" bibtex "你的核心方法关键词" --max 5
#   $PYTHON "$SCHOLAR_SCRIPT" bibtex "你的研究领域关键词" --max 5
```

搜索后创建 `_tmp/_verified_refs.txt`，写正文时只引用池子里的论文。需要新引用时先搜索验证再加入池子。

**兜底**：如果 `scholar_fetch.py` 搜不到或 `match_label="low"`，用 WebSearch 在 Google Scholar / Semantic Scholar 网站上搜索，手动核实标题+作者+年份后再加入池子。

### Step 4: Write each chapter

**⛔ 写正文前必须完整阅读自适应章节与建模证据契约：**

```bash
cat _utils/modeling_paper_contract.md 2>/dev/null || cat skills/shared-scripts/modeling_paper_contract.md
```

先按契约建立“子问题 → 模型 → 核心公式 → 结果 → 检验”映射，再决定章名与章数。
后端会将 `MODELING_REPORT.md` 与论文正文做确定性对照，并生成
`PAPER_MODELING_QUALITY_REPORT.md`；上游已有完整数学模型而正文退化成纯散文时，本步骤必须返修。

**统计建模（`MH_STATS_MODE=1`）**：没有 MODELING_REPORT.md，按"研究问题 → 数据与变量 → 模型设定与公式 → 估计结果 → 诊断与稳健性 → 解释与结论"建立映射：研究问题和论文结构读 `TOPIC_PLAN.md`，方法与数字读 `RESULTS.md`（含 `## 数据说明`）和 `figures/*.json`，数据来源读 `DATA_SOURCES.json`。上面的建模报告对照与建模深度报告对统计建模**不适用（统计建模）**，不要为它去补数模式的推导或约束。

**⛔ CRITICAL: ALL numerical results in the paper MUST come from `figures/*.json` or `RESULTS.md`.**

**⛔ NEVER `cat figures/*_results.json`.** These result files often contain full-precision time-series arrays (tens of MB / hundreds of thousands of lines); reading them whole blows up the context — local models fail outright, and GPT-via-transit chokes on protocol translation of the oversized payload and stalls on repeated `api_retry`. **The paper text only uses scalar values (fitness / optimal solution / solve time / metrics); the giant arrays are for figures, not prose.** Before writing any result chapter, run the `summarize` script below to get a KB-level overview (scalars shown verbatim — zero precision loss — only big arrays compressed to "length + range + first 3 samples"):
⛔ 先用 **Write** 工具把下面的内容原样存成文件，再运行后面的命令；不要改回 heredoc（`<< 'EOF'`）——本机 Bash 会把成对的反斜杠 `\\` 吃成一个（加引号也一样），正则、LaTeX 换行会被悄悄改坏。

（1）用 **Write** 把下面的脚本存成 `_tmp/comp-paper-zh-1.py`：
```python
import json, os, glob
def summarize(v, depth=0):
    if isinstance(v, list):
        n=len(v); nums=[x for x in v if isinstance(x,(int,float))]
        if nums: return f'list[{n}] range=[{min(nums):.4g},{max(nums):.4g}] sample={v[:3]}'
        if v and isinstance(v[0], (list,dict)): return f'list[{n}] of {type(v[0]).__name__}, first_shape={len(v[0]) if hasattr(v[0],"__len__") else "?"}'
        return f'list[{n}] sample={str(v[:3])[:80]}'
    if isinstance(v, dict) and depth<2:
        return 'dict{'+', '.join(f'{k}: {summarize(x,depth+1)}' for k,x in list(v.items())[:6])+'}'
    return f'{type(v).__name__}={str(v)[:60]}'
for f in sorted(glob.glob('figures/*_results.json')):
    sz=os.path.getsize(f); d=json.load(open(f,encoding='utf-8'))
    print(f'\n=== {os.path.basename(f)} ({sz//1024}KB) ===')
    if isinstance(d, dict):
        for k,v in d.items(): print(f'  {k}: {summarize(v)}')
    else: print(f'  {summarize(d)}')
```

然后运行：
```bash
cat RESULTS.md
python _tmp/comp-paper-zh-1.py
```
摘要仅用于定位，不能从数组 range/sample 推断未展示值。需要的数值从权威数据按键读取；允许有依据的单位换算、派生计算，以及按原值合理舍入（同一数字全文取同样的位数），记录其来源关系，不编造。

**⛔ 模板里的 `1_restatement.tex`、`4_problem1.tex` 等只是安全骨架，不是最终章节规范。**
允许按本题实际逻辑重命名/新增 `paper/sections/*.tex`，并同步修改 `paper/main.tex` 的 `\input{}`；
允许把问题重述与问题分析放在同一个一级章节容器中、合并假设与符号、把某模型的专属检验紧跟该模型结果；
但重述与分析必须各自可辨，多问中文竞赛论文的问题分析仍须按“问题一/问题二……”设置独立小节，不能把
所有问题压成一个总段，也不能把重述段直接当作分析。
不要改文档类、页边距、匿名信息与竞赛专用封面；不要留下仍被 `main.tex` 引用的空章节。
前置口径应先于使用它的公式，符号必须在首次使用前或紧邻处解释。

**模型假设数量与职责控制**：按需，通常 4-6 条，不为凑数而写，也不为压到 6 条删掉必要假设。每条交代假设及必要理由，建议用“（1）（2）……”短标签；连续叙述或 LaTeX 编号列表均可。只保留题面未完全规定、且会影响可行域/状态关系/结果解释的必要简化；参数区间回到参数说明，Pareto、加权、求解器等方法回到对应模型章节，结果和误差回到结果讨论。程序开关、内部字段、审计状态、质量门及“无需重写求解逻辑”等工程表述严禁进入正文。条数较多或出现算法名只能提示复核，不能据此判定模型错误。

**⛔ 符号说明表格控制**：只列跨段反复使用、直接进入核心目标或约束的数学符号，通常 12--20 个，
原则上不超过 25 个。
一次性派生量、局部下标在首次出现处解释；代码字段名、函数名、审计编号不得塞入符号表。符号表不是
“全文出现过的所有字符清单”，更不是约束审计报告。被选入符号表的核心符号必须完整保留，禁止用
「前 N 行 + `$\vdots$` + 后 N 行」截断；短表用 `table[H]`，确需跨页时才用 `longtable`。

**⛔ 符号表与约束彻底分离**：H1--H16、`validate_constraints()`、“全部通过”、断言条数、内部字段名等
只进入内部质量报告，不进入论文符号章。每个子问题的真实数学约束应在该问题的模型建立部分用短数学
符号逐条给出，并紧接现实含义；不能把四问约束汇总成一张“审计大表”。

**⛔ 符号说明章节只采用“标题 + 一句简短引导 + 符号表”**。引导句只说明表中列出跨章节复用的
核心记号，不超过一句；表后不得再写总结、约束说明或衔接下一章的过渡段。具体约束回到对应问题的
模型建立部分，避免长表跨页后只剩一行尾句占据大半页。

**⛔ 分页规则（所有章节通用）：**
- **不要在 section 文件内部加 `\newpage`、`\clearpage` 或 `\nopagebreak`** — 让 LaTeX 自动分页，手动干预容易产生空白页
- main.tex 里只在摘要后按竞赛规范换页，正文章节之间不要加
- compile_utils.sh 会自动移除 section 文件以及正文开始后的 main.tex 中多余的 `\newpage`/`\clearpage`
- 符号说明不是例外：长表依靠 `longtable` 自然跨页，不允许用强制分页控制位置

**⛔⛔ 符号说明表格格式（短表用 `table[H]`，跨页长表用 `longtable`）：**

⛔ **根因警告**：**所有数学建模竞赛模板**（国赛 / 华为杯 / MathorCup / 华中杯 / 五一杯 / 美赛 / 华数杯 / 统计建模 / 长三角 / 电工杯 / 东三省 / 数维杯 / APMCM 等 13 个模板）的 `main.tex` 都启用了 `\usepackage[section]{placeins}`，作用是"每个 section 末尾自动插 `\FloatBarrier` 阻止浮动跨节"——这本来是好规范（防止图表漂到下一节），**但会让浮动表无法跨节漂移**。如果 AI 用 `\begin{table}[!ht]` / `[!h]` / `[htbp]` 写符号说明等小节的表格，且表格高度 + 引导文字超出剩余页面空间，LaTeX 会：
1. 把 `[!ht]` 表格扔到本节内能放下的位置 → 通常是节末
2. 节标题 + 引导文字停留在节开头 → **当前页大段空白**
3. 评委看到的就是"4. 符号说明" + 一句话 + 大半页空白 + 翻页才看到表

⛔ **不是华为杯独有问题**：所有竞赛都有这个陷阱。本次华为杯模板为小四正文、1.38 倍基线距；必须以实际模板与编译结果判断可用高度，不能套用旧版 14pt/1.5 行距估算。

✅ **正确做法（务必遵守）**：
- **必须用 `\begin{longtable}` 而不是 `\begin{table}` + `\begin{tabular}`**
- longtable 不是 float，**不参与浮动**，就地排版 → 没有"漂走"问题
- longtable 天然支持跨页，标题永远在表格开头，不会出现标题和表格分离
- 不需要 `\centering`（longtable 自带居中）
- 只保留一句简短引导（例如“表中列出全文跨章节复用的核心记号。”），随后立即进入表格
- 表后不写总结或过渡段；章节衔接由下一节标题自然完成
- compile_utils.sh 会自动把 table+tabular 转成 longtable（兜底），但**源头写对最稳**

❌ **绝对反例**（任一出现都会引发空白页问题）：
```latex
\begin{table}[!ht]      % ❌ 漂浮，可能被推到节末
\begin{table}[ht]       % ❌ 同样漂浮
\begin{table}[htbp]     % ❌ 漂浮，加 b/p 让 LaTeX 决定页位
```

✅ **正确写法**：
```latex
\section{符号说明}
表中列出全文跨章节复用的核心记号，局部变量在首次出现处定义。
\begin{longtable}{clc}
\caption{主要符号说明}\label{tab:symbols} \\
\toprule
符号 & 含义 & 单位 \\
\midrule
\endfirsthead
\toprule
符号 & 含义 & 单位 \\
\midrule
\endhead
$N$ & 总数量 & 个 \\
$x_i$ & 第$i$个变量 & --- \\
... \\
\bottomrule
\end{longtable}
```

⛔ **写完符号说明章节后必跑自检**（在 paper/sections/ 里扫表格浮动反例）：
```bash
# 1. 符号说明短表允许 table[H]；禁止会漂移的 table[htbp]，长表使用 longtable
for f in paper/sections/*symbol*.tex paper/sections/*符号*.tex paper/sections/4_*.tex; do
    [ -f "$f" ] || continue
    if grep -Eq '\\begin\{table\}\[(htbp|!?ht?|tb|b|p)\]' "$f" 2>/dev/null; then
        echo "❌ $(basename $f): 使用了可漂移 table，短表改成 table[H]，长表改成 longtable"
    fi
done

# 2. 任何章节里的 \begin{table}[!ht] / [ht] / [htbp] 漂浮选项警告
BAD_FLOAT=$(grep -rEn '\\begin\{table\}\[(!?ht?|htbp|tb|b|p)\]' paper/sections/ 2>/dev/null)
if [ -n "$BAD_FLOAT" ]; then
    echo "⚠ 检测到表格用了漂浮选项（可能引发空白页）："
    echo "$BAD_FLOAT" | head -5
    echo "   建议：短表（< 半页）改用 \\begin{table}[H]（强制就地），长表 / 符号说明用 \\begin{longtable}"
fi
```

- 核心符号通常控制在 12-20 个、原则上不超过 25 个；能在半页内排清楚则用短表，确需跨页再用 longtable

**⛔ 写每个章节前，先读 MODELING_REPORT.md 和 RESULTS.md 对应部分的内容。** 不要凭记忆写——数值结果、公式推导、算法步骤都必须从这些文档中提取。（统计建模读 TOPIC_PLAN.md、RESULTS.md 和 DATA_SOURCES.json 的对应部分。）

**⛔ 公式可读性与编译硬门**：正文数学式必须使用短而稳定的数学符号，不得把
`GridPurchase`、`AvailableRenewable` 等代码标识符直接塞进公式。一个显示公式只承担一个逻辑任务；
长目标或约束用 `aligned`/`split`/`cases`/`multline` 主动换行，禁止两条长公式并排，禁止用缩小字号或
负间距掩盖问题。编译日志中任一 `Overfull \\hbox` 超过 5pt，或出现任一 `Missing character`，都必须
判定编译质量失败，修复后重新编译与逐页渲染。

**⛔ 跨章上下文 + 图数据绑定（防"两张皮"）：**
- **每写完一章**，立刻往工作区根目录 `_writing_context.md` 追加 3-5 行要点卡（核心论点／关键数字／新定义的符号术语／已讨论的图表）；**写下一章前先 `cat _writing_context.md`**，承接前文结论、复用已定义术语（不重复定义）、保持同一指标数字全文一致——详见 `_utils/writing_rules.md` 的 `<chapter_context_card>`。
- **写每张图/表的分析前**，先按 `<figure_data_binding>`：从 FIGURE_MANIFEST/latex_includes 认清"这张图画的是什么量" → 去 `RESULTS.md`／`figures/all_results.json` 定位它对应的真实数值 → 分析里只用这些真值，**禁止凭图形状/位置猜数、禁止编造坐标**。

Read RESULTS.md for exact numbers — ensure paper numbers match computation results.

**⛔ 数字以谁为准：** 以各问 `figures/problem_*_results.json`（及其汇总 `figures/all_results.json`）为准；RESULTS.md 末尾的 `RESULTS_KEYS` 块是从这些 JSON 生成的登记，可直接引用。RESULTS.md 正文与 JSON 冲突时按 JSON 写，并把冲突写进 `UPSTREAM_ISSUES.md`——本步不改 RESULTS.md 或 JSON。写前可跑 `python _utils/results_consistency_check.py`，退出码为 1 说明上游结果前后不一致，先在 UPSTREAM_ISSUES.md 记下再按 JSON 写。

**⛔ 图文数值一致性规则：** 描述图表内容时（如"从图X可以看出，模型A的RMSE为0.023"），数值必须从 `figures/*.json`、`figures/all_results.json` 或 `RESULTS.md` 中读取，不要凭记忆编写。写作阶段只按真实来源落稿；正式的跨文件一致性审计由最终编译步骤统一执行。

**⛔ 长表格处理规则（按数据行数分档，与 compile_utils.sh / table_slim.py 的实际处理一致）：**

数据表（调度方案、完整数据列表、逐步迭代结果等）按数据行数 n 处理：n ≤ 15 行正常用 `table[H]`；15 < n ≤ 20 行可以留在正文，直接写 `longtable` 跨页，否则编译前 compile_utils.sh 6.64 段也会把它转成 longtable（不截断）；n > 20 行正文只放缩略版、完整表进附录，否则 table_slim.py 会自动截成"前 5 行 + ⋮ + 末 3 行"并把完整表移进附录。列数 > 8 的超宽表由 table_slim.py 省略中间列或整体缩放。n > 20 时的处理方式：

1. **正文：只放缩略版**（前 3 行 + 后 3 行 + 中间 `$\vdots$` 省略），底部注明"完整结果见附录 X"
   > ⛔⛔ **符号说明表不在此列** —— 它必须完整，超长时改用 `longtable` 跨页而非截断。
   > 同样免截断：变量/参数**说明**表、记号说明、术语对照、缩略语表。
   > ⚠ 区分「参数**说明**表」（符号索引，免截断）与「参数**取值**表」（结果数据，照常截断）。
2. **附录：放完整表格**（用 longtable 环境，允许跨页）

示例（正文缩略版）：
```latex
\begin{table}[H]
\centering
\caption{问题一调度方案（部分）}
\begin{tabular}{cccc}
\toprule
任务 & 设备 & 开始时间 & 结束时间 \\
\midrule
1 & A & 0 & 5 \\
2 & B & 2 & 8 \\
3 & A & 5 & 12 \\
\multicolumn{4}{c}{$\vdots$} \\
28 & C & 45 & 52 \\
29 & A & 48 & 55 \\
30 & B & 50 & 58 \\
\bottomrule
\end{tabular}
\label{tab:q1_schedule_short}
\footnotesize 注：完整调度方案（30 条记录）见附录 B。
\end{table}
```

**判断标准：** 写表格前先数数据行数。如果 `figures/TABLE_*.tex` 或结果表格超过 **20 行**数据行，写作时就生成缩略版（前 3-5 行 + `$\vdots$` + 后 3 行，可再加一行**汇总统计**如均值/最优/总计 Makespan）+ 附录完整版（`longtable`，放 `paper/appendix/` 如 `A_code.tex` / 新建 `A_tables.tex`）；16–20 行的表可以留在正文、用 `longtable` 跨页。不要把 100+ 行的 longtable 直接嵌入正文章节。`compile_utils.sh`（15 < n ≤ 20 转 longtable）和 `table_slim.py`（n > 20 截断、完整表进附录）会兜底，但最好写的时候就按本规则处理好。

Follow the interleaving, embedding, and LaTeX rules from `_utils/writing_rules.md`.

**⛔ 图文并茂硬规则（每个章节都必须遵守）：**
- **浮动符（受控浮动）**：图用 `\begin{figure}[H]`（就地钉死），表用 `\begin{table}[H]`（就地）。图用 `[H]` 是为了钉在引出文字正下方、从机制上杜绝多图连排（`[htbp]` 会让 LaTeX 把多张图攒到一页、最伤可读性）；代价是极少数"图接近整页高+恰好落页底"时上方留一段空白，但图已限高在 `0.9\textheight` 内、且每张图前后都有引导/承接文字，此情形罕见且优于连排。模板已加载 `\usepackage[section]{placeins}`，每节末自动 `\FloatBarrier`（防残余浮动体跨节）。⛔ 表格不要用 `[htbp]`：会被 `\FloatBarrier` 逼到节末，在表上方留半页空白（符号表最常中招）；短表用 `[H]` 就地，超长表用 `\begin{longtable}`。伪代码 `\begin{algorithm}[H]` 保持就地。
- 图表需要明确引用和有实质内容的解释，可放在图前、图后或共同讨论段；不要求固定段长、位置或每图重复同一结构
- 图片用 `\includegraphics[width=0.85\textwidth,keepaspectratio]`（以宽度为主，高度自适应）。⛔ 不要再加 `height=0.38\textheight` 这种小高度限制——在 `keepaspectratio` 下 height 只会把图**压得更小**：方形或竖高的图（热力图、雷达图、森林图、混淆矩阵、竖排子图）会被 0.38 页高卡到只有半页宽，导致"图很小看不清"。只有当某张图确实接近整页高、可能溢出时，才加 `height=0.9\textheight` 作为防溢出兜底。**⛔ 此条只针对你新写的数据图；`latex_includes.tex` 里已给尺寸的图（流程图/路线图/TikZ 等）照抄其 `width`/`height`，别套这里的 `0.85`（见下方"图片宽度下限"的例外）。**
- **⛔ 禁止使用 LaTeX `subfigure`/`subcaption` 并排「多张独立 PDF」。** 每张图必须独占一个 `\begin{figure}[H]...\end{figure}` 环境，宽度 ≥ `0.85\textwidth`。不要用 `\begin{subfigure}{0.48\textwidth}` 把两张独立 PDF 缩成半页宽——这会导致图片太小看不清。如果确实需要对比两张图，分成两个独立的 figure 环境，中间加 2-3 句过渡分析文字。
  **✅ 例外（推荐做法）：多面板组合图（FIGURE_MANIFEST 标了 `[2-panel]` / `[4-panel]`）应当在 matplotlib 内一次性画出 —— 用 `plt.subplots(1, 2)` 或 `plt.subplots(2, 2)` + 每子图 `(a)(b)(c)(d)` 标签 —— 输出为「单个 PDF」，LaTeX 引用时仍是 `\includegraphics[width=0.85\textwidth]{fig_xxx.pdf}` 一行搞定。这种方式既能并排对比又能保持高分辨率，不属于禁令范围。详见 `_utils/writing_rules.md` 第 4 条。
  **🟡 数据图不是都要并排——默认单列，留白才触发**：数据结果图**默认一张一行**；只有当两张图**同类/可比**（如两变量分布、两场景同类曲线）、且**各自单列都只占半页、配文字后留半页以上白**时，才做成 2-panel 并排把版面填满。两张图不相关的，哪怕都很空也各自单列，不为凑页硬拼（详见 `_utils/writing_rules.md` 第 4 条决策流程 3.5 步）。
  **⛔ 但逻辑框图例外中的例外——流程图/架构图/技术路线图/TikZ 几何·算法·架构示意图（drawio 或 tikz 生成的逻辑框图）绝对单列独占，不论主题多相关都不并排**：它们靠节点文字和连线表意，缩成半栏字就糊了，并排没有信息收益。上面的✅ matplotlib 合成单 PDF 只针对**数据结果图**（柱状/折线/热力/混淆矩阵等）的并排对比，逻辑框图（含 tikz_*.pdf）不走这条、永远一张一行。
- **⛔ 图片宽度下限（仅限你自己新写的数据图）：** 对**你在本步新写 `\includegraphics` 的数据结果图**（柱状/折线/热力/散点等），`width` 不得小于 `0.8\textwidth`，`width=0.5/0.48/0.45` 都太小、应改 `0.85` 或 `0.9`——防数据图被缩得看不清。
  - **⛔⛔ 例外（最高优先级，压倒上面的下限）：凡图已在 `latex_includes.tex` 里给出 `\includegraphics`（尤其流程图 `fig_flow_*`、技术路线图 `fig_roadmap*`、架构图、TikZ 图），一律照抄它的 `width`/`height`，即使小于 `0.8` 也绝不改大。** 那些值是 `fig_include_size.py` 按每张图**真实长宽比**算好的——竖长条流程图本就该 `0.46~0.6\textwidth`，你若"嫌小"改成 `0.85`，`keepaspectratio` 下高度会顶到 `height` 上限、把图**撑满整页**（这正是"流程图占太大"的根因）。
  - **判定顺序**：① 这张图在 `latex_includes.tex` 里有吗？→ 有：照抄尺寸，本条下限**不适用**；② 没有、是你新写的数据图 → 才套 `≥0.8` 下限。与前文「严禁改 `\includegraphics` 的 width/height」是同一条铁律，冲突时**一律以"照抄 `latex_includes`"为准**。

> ⛔ 长表格处理规则见上方「长表格处理规则」一处（含缩略版示例 + 汇总统计行 + 附录 longtable + 脚本兜底）。阈值以编译脚本的实际行为为准：≤ 15 行正常排版，15 < n ≤ 20 行转 longtable 跨页，> 20 行截断、完整表进附录；不要在别处另设阈值。

After each chapter, check the modeling evidence rather than enforcing a character/page quota:
```bash
chapter="paper/sections/当前章节.tex"
echo "当前章节展示公式: $(grep -cE '\\begin\{(equation|align|cases|gather)' "$chapter" 2>/dev/null || echo 0)"
echo "当前章节图表: $(grep -cE '\\begin\{(figure|table|longtable)' "$chapter" 2>/dev/null || echo 0)"
# 人工核对：理论/机理起点 → 题意映射 → 原始关系 → 关键推导 → 完整模型 → 求解与验证是否闭环。
# 缺哪一环补哪一环；不得因为字符少机械扩写，也不得因为页数多删核心推导。
```

<exemplar_depth>
#### Writing depth reference

**国赛高质量正文（按证据完整性观察，不设逐章页数配额）**:
- 问题重述：用自己的话逐问提取任务、输入输出和问题依赖，不复制原题；问题分析按题号设小节，逐问说明难点、关键关系与建模路线
- 模型假设+符号说明：只保留会进入方程/约束/计算的假设和符号，每项有必要性与单位/类型
- Each sub-problem: theory/mechanism + problem mapping + derivation + complete formulation + real solution + validation；复杂问题自然写长，简单问题不凑页
- 灵敏度/稳健性：围绕真正影响结论的参数，给真实曲线/表格和量化解释，不为凑图做无关扰动
- 模型评价：结合本题结构写优势、局限、创新和推广，不写通用套话

**研究型竞赛**：按实际难点展开推导、灵敏度与方法比较，不设置篇幅配额。

**统计建模** — 按官方须知七项组织，章名写具体研究内容（见前文"统计建模 (stats)"一节的对照表）：

- 问题描述：真实背景、按主题归纳的文献、研究问题与研究思路（技术路线图）
- 指标选择：指标/变量的选取依据、定义与研究假设（研究框架图）
- 数据描述：数据来源与获取方式（模拟数据如实写"模拟"及生成方式）、样本、清洗过程、描述统计和探索性发现
- 模型建立：理论依据、模型设定与公式、估计方法的选择理由
- 求解和检验：估计结果与规范统计量、诊断检验、稳健性检验（不显著的也如实写）
- 模型结果分析解释：逐研究问题解释结果含义与比较，不仅写"如表所示"
- 结论建议：结论、对策建议、适用边界、不足与后续工作

Common traits of award-winning papers:
- Solid exploratory analysis (cross-tabulation, group comparisons, rich visualization)
- Core analysis takes the space it needs; numerical results have substantive interpretation
- Specific chapter titles ("基于集成学习的生育意愿影响因素分析" not "模型构建")
- Include "innovation & limitations" discussion (reviewer bonus points)

页数与字符数不作为生成质量门（唯一例外：统计建模的正文字符数上限是官方硬性规定，见"统计建模 (stats)"一节，超标判失败）。赛事官方若有提交上限，在最终编译报告中提示；引用数量也由实际使用的
理论、数据与方法决定，宁可少而真、逐条服务正文，也不要为达到固定数量堆无关文献。
</exemplar_depth>

<figure_usage_principles>
#### Figure/table usage by competition type

**统计建模**: Figures first, tables second. Figure/table selection is driven by the actual analysis methods used — regression uses forest plots + regression tables, prediction uses prediction comparison plots + accuracy tables, classification uses confusion matrices + ROC, evaluation uses radar charts + ranking tables. Every analysis step should have a corresponding figure or table. 表格从结果 JSON 生成三线表（`figures/descriptive_stats.json`、`figures/problem_N_results.json`；已有 `figures/TABLE_*.tex` 就直接 `\input`），表题置于表上、图题置于图下，数字只取自 JSON。

**数模竞赛**：先保证本题的数学论证，再按证据选择结果表或图，不要求每问同时有表和图。机理题不得用曲线代替推导；执行 `_utils/mechanism_derivation_writing.md` 的建模—求解交接与逐问复读。

Do not force figures where they are not needed (pure literature review, theoretical derivation). Claude decides figure count and placement based on content needs.
</figure_usage_principles>

<stats_figure_placement>
#### Stats modeling paper figure placement rules

Figure/table selection is driven by research content, not fixed type templates. Below are figures mapped to analysis methods:

**Data description stage** (almost all papers need these):
- Descriptive statistics table (required), data distribution plots / boxplots, correlation heatmap, time series trend plots

**Model results stage** (select based on actual methods used):
- Regression: regression result table + coefficient forest plot
- Prediction: prediction comparison plot (actual vs predicted) + model accuracy table (MAE/RMSE/R²) + error distribution plot
- Classification: confusion matrix + ROC curve + model comparison table (Accuracy/F1/AUC)
- Clustering: cluster scatter plot / t-SNE + silhouette score table
- Evaluation: comprehensive score ranking table + radar chart
- Causal inference: baseline regression table + robustness check table + heterogeneity comparison plot

**Model interpretation / diagnostics stage** (select as needed):
- Feature importance / SHAP plot, residual diagnostics, sensitivity analysis plot, ablation table

**Principle**: Core result figures/tables go in the body text. Appendix only for code and very long auxiliary tables.

**流程与架构图的位置（统计建模）**：`fig_roadmap`（技术路线图）放"问题描述"章讲研究思路处；`fig_framework`（研究框架/变量关系图）放"指标选择"或"模型建立"章讲变量与假设处；开启逐问流程图时 `fig_flow_qN` 对应"研究问题N"，放该研究问题模型小节开头，先写两三句该问的分析思路再放图。`figures/` 里没有的图不要引用。
</stats_figure_placement>

<chapter_writing_points>
#### Chapter writing points (universal, adapt to research logic)

**⛔ 写作风格铁律（所有章节都必须遵守）：**
- **禁止在正文中使用 `\begin{itemize}` 或 `\begin{enumerate}` 列表。** 黑点/编号列表是最明显的 AI 写作痕迹。必须用连贯的段落叙述。
  - 需要列举时用行内编号："（1）...（2）...（3）..."或"首先...其次...最后..."
  - 例外：模型假设列表（可用编号）、附录
- 段落长短服从论证；短定义、承接与结论可以只有一两句，不能为凑句数扩写。
- **连续段落不能以相同句式开头。** 如连续三段都以"本文..."开头，必须改。
- **图号必须显式引用、句式换着来（标准优秀论文口径）。** 每张图都要点名"图 N"让读者对上号（硬规范，别为避免套路删图号）；要禁的是"图X展示了……从图中可以看出……"这种图作主语+空话的单调重复，不是禁止一切图作主语。相邻两图引用句式必须不同，在括号旁注（首选）／句首带出／动词引导／图作主语（带实质结论时可用）／后置印证间轮换。详见 `_utils/writing_rules.md` 的"图表是论据"规则。
- **禁止元叙述和内部指令泄露。** 正文中不能出现"参赛者"、"参赛队伍"、"RESULTS.md"、"figures/*.json"、"CLAUDE.md"等内部文件名或工作流术语。用"本文"代替"我们团队"，论文是独立学术文档。
- **内部强检查，正文无痕表达。** `validate_*`、断言、质量门、审计报告、`ok=true`、"全部通过"等只属于生成过程。正文不得出现"约束验证/约束校验"独立小节，不得写"代码内置断言"、"单调性铁证"、"降维失败"。若某项检查有解释价值，只写具体结果及其现实含义；若只是确认程序没报错，正文不写。

**绪论/前言** (all papers):
- Research background (why this problem matters) → Literature review / research status (what others did, what gaps remain) → Research objectives / content / contributions → Paper structure overview
- Literature review organized by theme (≥15 citations), not chronologically listed

**数据与预处理** (almost all papers need this):
- Data source → Sample description (time range / sample size / variable count) → Variable definition / coding table → Missing value / outlier handling → Exploratory analysis (distribution plots / trend plots / cross-tabulation)
- Exploratory analysis is a key capability demonstration for reviewers — do not skip

**模型/方法 chapters** (organize by actual research content):
- Each model/method: theoretical basis (1-2 paragraphs) → mathematical formulas → parameter setting rationale → implementation details
- Multiple models: can introduce all models first then show results (Example B style), or give each model its own chapter with results (Example A style)

##### ⛔⛔ 优化/规划类模型：决策变量、目标函数、约束条件必须分段交代

**适用范围**：模型里出现 `\min` / `\max`、或有"最优/最省/最大化/选址/指派/排班/路径/调度/配比"这类
决策问题时**必须**照此写。**统计建模（评价指标体系 / DEA / PCA / 回归 / 预测）不适用**，按上面的
"theoretical basis → formulas → parameters"写即可。

> 依据：最优化问题的三要素就是**决策变量、目标函数、约束条件**。优秀论文通常按这条辨识顺序
> 组织；硬要求是三者各自清楚可辨。把三者混成一坨公式是评委最容易看出"没想清楚"的地方 ——
> 他扫一眼找不到"你到底在决定什么"。

**要求是"三者各自清楚可辨"，不是"必须切成三个小节"。** 惯用顺序是
决策变量 → 目标函数 → 约束条件 → 变量取值范围，照它写读者最省力；真正的硬线只有一条：
**评委扫一眼就能分清哪个是决策变量、哪个是目标、约束有几条**。

- 变量多、约束多的复杂模型（如四类变量九条约束）→ 分小节或用表格+公式承载，否则没法逐条核对
- 只有一两个变量、两三条约束的简单模型 → 一段文字 + 一个 `aligned` 公式就够，
  **不要为了凑结构硬切三个小节** —— 数模论文讲少而精，形式服务于内容

**⛔⛔ 怎么在"禁止 itemize/enumerate"的前提下把三要素分开写（必读，否则会写成一坨散文）**

上面的写作铁律禁止正文用黑点/编号列表，于是最容易出现的失败形态是**把四类决策变量和九条约束
全揉进一个自然段**（"决策变量有四类：$y_k$ 表示…；$x_{ijk}$ 表示…；模型须满足如下约束。
动用车辆数不超过 5 辆，即…。沿路线的累积载量…"）—— 信息都在，但评委无法逐条核对，
等于没写清楚。**这不是列表禁令的错，是选错了载体。** 正确做法：

| 要素 | 用什么载体 | 为什么不违反列表禁令 |
|---|---|---|
| 决策变量 | **三线表**（符号／含义／类型／下标范围）+ 表后一段讲类型理由 | 表格不是列表，全篇本来就要用表 |
| 0-1 变量的语义 | `cases` **公式** | 公式不是列表 |
| 目标函数 | `equation` 独立成式 + 一句话讲来源 | — |
| 约束条件 | 按现实机理分组；一个 `equation` 里用 `aligned` 逐条排开，组后成段解释各行含义 | 公式不是列表 |
| 变量取值范围 | 与约束同一个 `aligned` 的最后一行，或单独一式 | — |

这套载体正是运筹学论文的标准形态：**公式承担"逐条罗列"，散文承担"解释为什么"**。
⛔ 别为了守列表禁令而牺牲可核对性，也别用 `itemize` 去偷懒。

**⛔ 展示公式必须编号（PDF/LaTeX 硬线）。** 正文中的目标函数、状态方程、推导式和成组约束统一使用
非星号的 `equation` / `align` / `gather` / `multline`；禁止 `equation*`、`align*`、`\\[...\\]`
和 `$$...$$`。若多条约束只需要一个组号，用 `equation` 外层加 `aligned`；若每条都需要单独讨论，
用 `align` 逐行编号。后文会引用的公式必须加 `\\label{eq:语义名}` 并通过 `\\eqref{...}` 引用，
禁止手写固定数字。只有行内短符号和短定义不要求编号。

**⛔ 子问题章内部的小节标题要带上模型是什么，别写空标题。** 优化题最容易起成"模型建立"
"模型求解"这类谁都能套的题目，评委从目录上看不出你做了什么：

| ❌ 空标题 | ✅ 带信息的标题 |
|---|---|
| 模型建立 | 基于 0-1 整数规划的服务站选址模型 |
| 模型求解 | 分支切割法求解与最优选址方案 |
| 结果分析 | 选址方案的成本构成与覆盖率分析 |
| 灵敏度分析（作为子问题内的小节时） | 预算上限变动对选址数量的影响 |

⛔ **只管子问题章（第 4/5/6 章）内部的小节，不要拿去改章级标题。** 上面骨架里的
"1 问题重述""7 灵敏度分析与模型检验""8 模型评价与推广"是竞赛通行的章名，评委按它定位，
**照原样保留**。要带信息的是它们下面的小节，例如第 7 章内部可分
"需求波动 ±20% 下的方案稳定性""depot 位置切换的影响"。

**① 决策变量（先声明，这是全部推导的地基）**

必须交代五件事：**符号、含义、类型、下标范围、类型理由**。句式用"设 $x$ 表示…"或"记 $x$ 为…"。

- **类型理由不能省**：为什么必须取整（人数/车辆数不可分）、为什么是 0-1（选或不选，没有中间态）、
  为什么连续（可任意分割的流量/配比）。⛔ 只写"$x_j$ 为整数"不给理由 = 没想清楚。
- **0-1 变量一律用分段函数写清两种取值各自的现实含义**，不许只写"$y_j \in \{0,1\}$"：

```latex
设 $x_{ij}$ 表示是否把第 $i$ 个需求点指派给第 $j$ 个服务站，因"指派"只有成立与不成立
两种状态、不存在部分指派，故取 0-1 变量：
\begin{equation}
x_{ij}=\begin{cases}
1, & \text{第 } i \text{ 个需求点由第 } j \text{ 个服务站服务},\\
0, & \text{否则},
\end{cases}\qquad i=1,\dots,m;\ j=1,\dots,n
\end{equation}
```

**② 目标函数（独立成式，并说明"为什么是这个目标"）**

- 独立一个公式环境，带 `\min` / `\max`，不要和约束挤在一行。
- **紧跟一句话交代目标的来源**，引赛题原话（口径与 `MODELING_REPORT.md` 的目标溯源表一致）。
- 多目标要说清怎么处理（加权 / 分层 / Pareto），权重怎么定、量纲怎么统一。

```latex
题目要求"在满足全部需求点覆盖的前提下使总建设与运营成本最低"，故以总成本最小为目标：
\begin{equation}
\min\ Z=\sum_{j=1}^{n} f_j y_j+\sum_{i=1}^{m}\sum_{j=1}^{n} c_{ij} d_i x_{ij}
\end{equation}
其中第一项为服务站固定建设成本，第二项为需求点到服务站的运输成本。
```

**③ 约束条件（独立于目标、按现实机理分组，每组必须有业务含义）**

- 目标函数必须与约束分开。多条同类约束用一个 `equation + aligned`（或 `cases`）纵向罗列，默认整组
  共用一个可见编号；功率守恒、状态递推、终端条件等会被单独讨论的机理可各自独立编号。
- 默认不在论文里写 `C1/C2`、`H1/H2`、“审计项”“约束验证编号”等内部工程标签。只有正文后续确实要
  逐条引用时才设置语义化子编号，否则由公式承担罗列、由自然语言按顺序解释现实含义。
- **每组约束下面必须有业务解释**，说明各行对应题目里的哪个现实限制。
  ⛔ 只有公式没有解释 = 评委无法判断你有没有漏约束，这是最常见的扣分点。
- 每个优化子问题必须出现“独立展示的目标函数 + 至少一个约束公式组”，或明确通过 `\eqref{...}`
  说明沿用了哪些前序约束并只写新增约束；不能只用一句“满足前述全部条件”带过。
- 建议用"约束类型清单"自查有没有漏（**不是要求全都有，是用来查漏**）：

| 类型 | 典型表达 | 对应的现实限制 |
|---|---|---|
| 需求覆盖 | $\sum_j x_{ij}\ge 1$ | 每个需求点至少被服务一次 |
| 资源/预算上限 | $\sum_i b_i x_i\le B$ | 总投入不超过预算 |
| 容量约束 | $\sum_i d_i x_{ij}\le Q_j y_j$ | 单站服务量不超过其容量 |
| 总量固定 | $\sum_i x_i=k$ | 恰好选 $k$ 个 / 总量守恒 |
| 至多/至少选 | $\sum_{i\in S} x_i\le 2$ | 同一区域最多建 2 个 |
| 互斥 | $x_a+x_b\le 1$ | 两方案不能同时采用 |
| 逻辑联动（big-M） | $x_j\le M y_j$ | 未开设的站点不能有流量 |
| 时间窗 | $a_i\le t_i\le b_i$ | 必须在时间窗内到达 |
| 流量平衡 | $\sum_{\text{in}}=\sum_{\text{out}}$ | 节点不积压不凭空产生 |
| 度约束 / 子回路消除 | $\sum_{e\in\delta(S)}x_e\ge 2$ | 路径不能断成多个圈 |

- **线性化技巧必须解释,不能只丢公式**。`big-M`、分段线性、绝对值转换、
  `max` 转约束这些,都要说清"原来的非线性长什么样、为什么这样一改就等价"。
  例：$x_j\le My_j$ 的作用是"$x_j>0$ 时逼 $y_j=1$",从而把目标里只在开设时才计入的
  固定成本 $f_jy_j$ 变成线性项。⛔ $M$ 取多大也要给依据（取数据上界,不是随手写 99999）。

**④ 变量取值范围 + 模型定性（收口）**

- 非负/整数/上下界单独一行列出。
- 紧接一段说明：这是什么类型的问题（LP / ILP / MILP / NLP / 多目标 / 动态规划）、
  **规模多大**（变量数、约束数，按下标范围算出来）、**为什么选这个求解方法**
  （精确求解器还是启发式；若用启发式要说清为什么精确解不可行 —— NP-hard / 规模爆炸）。

**⛔ 反面写法（评委看不出你在决定什么）**：

```latex
（错误 ❌ — 三要素糊成一坨，决策变量从没定义过就直接用，约束没有业务含义）
本文建立如下优化模型：$\min\sum c_{ij}x_{ij}+\sum f_jy_j$，其中满足
$\sum_j x_{ij}=1$，$\sum_i d_ix_{ij}\le Q_j$，$x_{ij},y_j\in\{0,1\}$，
使用 Gurobi 求解得到最优解。
```
问题：$x_{ij}$ / $y_j$ / $c_{ij}$ / $f_j$ / $Q_j$ 全部没交代含义；没说为什么是 0-1；
两条约束不知道对应题目哪句话；没说模型类型与规模；"使用 Gurobi 求解"没说为什么能精确求解。

**⛔ 与上游一致性**：三要素的内容必须与 `MODELING_REPORT.md` 对得上 —— 目标函数要能在
它的**目标/约束原文溯源表**里找到对应行，约束条数不能少于建模阶段登记的关键约束数
（那些下游 `constraint_audit.py` 会复核）。⛔ 不许在论文里新编一个建模阶段没有的约束，
也不许把建模阶段有的关键约束在论文里悄悄漏掉。

##### ⛔⛔ 求解小节：写"解为什么可信"，不要复述算法原理

数模论文的核心是**建模**与**求解**，不是算法教学。评委关心的是"模型对不对、这个解可不可信"，
不是通用算法教学。**通用原理从简，但本题的求解变换、离散公式、初始化、事件处理与终止准则必须讲清楚。**

**⛔ 本问必须形成“方法选择—实际求解—结果复核”的闭环**（适用于国赛、五一杯、MathorCup、华中杯、华为杯等所有竞赛模板）：

1. 用本题规模、结构、数据条件或目标解释为什么选该方法；启发式、贪心或局部搜索要说明精确解不可行或不透明的具体原因，现成求解器要说明模型结构与求解器的对应关系。
2. 交代本题真实执行的初始化、候选生成/离散化、更新或迭代、可行性/边界检查、停止/回退，以及相对前一问保留和新增的步骤，不能只写“采用某某算法求解”。
3. 先给真实数值或方案，再说明如何用残差、冲突重算、约束复核、基准/敏感性、收敛或留出数据验证，并解释适用范围与限制。图表是证据，不替代过程。

质量检查会把缺少这三类信息的子问题标成求解深度缺口；写作者必须回到 MODELING_REPORT.md、RESULTS.md 和实际代码补齐真实证据，不得用固定字数、伪代码或编造数值填充篇幅。

| 该写（占求解小节大头） | 不该写（教科书内容，最多一句带过） |
|---|---|
| 为什么选这个解法（问题规模／NP-hard／精确解可行性） | 遗传算法的选择、交叉、变异怎么操作 |
| 能解释结果的比较：与基准/边界对照、误差、容量余量、参数变化 | 模拟退火的 Metropolis 准则推导 |
| 关键实现选择及其理由（怎么分解、怎么线性化、种子怎么构造） | 逐行伪代码、时间复杂度 $O(n^2)$ 的推导 |
| 结果的现实边界（容量余量、误差范围、适用条件） | 算法的历史沿革与文献综述 |

**仅通用算法背景可用“算法名 + 作用 + 引文”概述；不能将这个写法用于替代本题求解过程。** 例："用 OR-Tools 约束路由求解器\cite{xx}、
以几何种子初始化的模拟退火\cite{xx}、以及 CBC 整数规划\cite{xx} 三种原理不同的方法
交叉求解，三者收敛到同一目标值则可相互印证。"—— 不要再展开这三种方法各自怎么工作。

> ⛔ 上例的 `\cite{}` 只是占位写法。**实际用哪个引用命令看模板** —— 见后面"引用格式规则"：
> 模板已是上标样式（`gbt7714-numerical` / natbib 带 `super`）就用 `\cite{}`；模板是
> `plain/plainnat/unsrt` 才改用 `\upcite{}`。⛔ **`\upcite` 并非所有模板都定义**
> （实测 15 个中文模板里只有 cumcm / dongsansheng / huazhong / wuyi 在 cls 里定义了它），
> 在没定义的模板里直接写会报 undefined control sequence、整篇编译失败。

**⛔ 不要为了篇幅堆伪代码和复杂度分析。** 通用算法的逐行展开和完整参数表可放
`paper/appendix/`；但本题的状态更新、耦合顺序、事件处理、关键步长/容差及停止条件
必须在正文可追溯，必要时用短伪代码说明。随机种子等只按实际执行记录填写，不能用
“参数见附录”替代本题如何求解，也不能凭一句“可复现”宣告已经验证。

**要交代清楚的是下面这些事，怎么组织、放在哪个小节、要不要单独设节，由题目自己定：**

- 求解难度与方法选择的理由（规模、是否 NP-hard、精确解可行不可行）
- 关键实现选择及其依据（怎么分解、怎么线性化、多起点怎么构造）
- **结果的解释边界**：与基准或理论界的差异、误差范围、哪项容量最接近上限、结论在哪些参数范围内稳定。
  后台逐项检查仍必须运行，但正文只保留其中有数学或现实解释价值的数值，不写函数名和通过状态。

⛔ **不要套固定的小节名或固定条数。** 有的题一段话就说完（模型简单、调用现成求解器直接出解），
有的题需要单独讨论误差、敏感性或基准比较；单纯确认约束未被违反不值得另设一节。
判断标准只有一个：**读者能否确信这个解是对的**。数模论文讲少而精，
没内容的小节标题比没有小节更糟。

**不按字数比例裁剪推导与求解。** 本题特有的离散关系、分段事件、求解耦合和停止条件
属于必要论证，不是通用算法科普；与结果可信度检验一起写清，篇幅由实际复杂度决定。

**⛔ 诚实边界**：解析下界／松弛界**不是可行方案**，它与所得解的差值只能用来确认"所得解没有
异常偏低"，**不能解读成"还有这么多优化空间"**。这条写错是硬伤。

**结果分析 chapters**（以解释证据为准，不设篇幅比例）:
- Every result must have: numerical presentation (table/figure) → interpretation (2-3 paragraphs, not just "as shown in Table X") → comparison with expectations / other methods → reasoning
- Multi-model comparison: horizontal comparison table + rationale for selecting the best model

**结论与建议**:
- Main conclusions (echo research objectives) → Policy / application recommendations (specific and actionable) → Innovation points → Limitations and future work
- "Innovation & limitations" can be inside the conclusion or a standalone chapter (Example B style)
</chapter_writing_points>

**Expansion strategies** when content is thin (not padding — substantive content):
- Formula listed without derivation → add step-by-step derivation with physical meaning explanation
- Result with only "如表所示" → add 2-3 paragraphs of interpretation (numerical meaning, comparison with expectations, reasoning, comparison with other methods)
- Assumptions as bare list → add justification for each assumption
- Literature review only lists papers → add method summary for each and connection to this work

**补充真实缺口：建模推导、本题求解过程与结果可信度；不为篇幅扩写通用算法教程。**
数模论文的核心是建模与求解，算法原理是教科书内容。篇幅不够时该补的是：
模型假设的合理性论证、口径定义的推敲、结果与预期/基准的对比、灵敏度与鲁棒性、
约束松紧分析、结论的业务含义 —— 而**不是**把遗传算法的交叉变异步骤展开写、
不是加逐行伪代码、不是补时间复杂度推导（那些属附录）。
读者应能由模型复现本题求解输入与关键步骤，再核对结果证据；不以字数比例裁剪必要推导。

### Step 5: References

Follow the `<references_workflow>` in `_utils/writing_rules.md`.
Stats papers: ≥20 references（真实性优先，真检索不足就如实少写，不许编）. The stats template uses `natbib` with `[numbers,square,super,sort&compress]` + `\bibliographystyle{gbt7714-numerical}` + `\bibliography{references}` — use `\cite{key}` in body text (superscript numbers, GB/T 7714 顺序编码); do not use `\upcite` there. **cumcm / wuyi** load `natbib[numbers]` (no super) + `\bibliographystyle{gbt7714-numerical}` + `\bibliography{references}` — body text MUST use `\upcite{key}` (not `\cite`, which gives inline `[1]`). The huazhong template uses `\begin{thebibliography}{99}...\end{thebibliography}` — manually add `\bibitem` entries (do not use `\bibliography{}`); body uses `\cite`. ⛔ `\upcite` exists ONLY in cumcm / huazhong / wuyi / dongsansheng; every other template uses `\cite`.

**⛔ 使用 scholar_fetch.py 工具获取所有参考文献的 BibTeX。禁止凭记忆编造 BibTeX。**

**⛔ 引用编号必须按正文出现顺序排列（1, 2, 3, 4...），不能跳着来。** 使用 `\begin{thebibliography}` 的模板：`\bibitem` 的排列顺序必须跟正文中 `\cite{}` 首次出现的顺序一致。使用 `\bibliography{references}` 的模板：BibTeX 会自动按引用顺序编号（gbt7714-numerical / plainnat 都支持）。写完所有章节后，检查引用编号是否连续递增，如果不是，调整 `\bibitem` 顺序或 `.bib` 文件中的条目顺序。

**⛔⛔ 正文中引用编号必须全局递增出现（严格，不可违反）：**

写正文时每个引用编号必须比之前所有已出现的编号大（即首次引用必须按 [1], [2], [3], [4]... 顺序）：
- ✅ 正确：全文第一个引用 [1]，第二个 [2]，第三个 [3]...
- ❌ 错误：正文中先出现 [3]，然后出现 [8]，又回到 [1] — 引用编号跳跃
- ❌ 错误：前文已出现 [5]，后文再出现新引用为 [3] — 编号回退

**如何保证递增：**
- 所有引用的 key 在 .bib 文件或 thebibliography 环境中的排列顺序 = 它们在正文中首次出现的顺序
- 如果写作时发现某处需要一个新引用，它的编号会自动是当前已用编号的最大值+1
- 写完所有章节后，逐段扫描正文，确认引用编号 [N] 严格递增（只允许重复已出现的编号）

**⛔ 引用格式规则（中文竞赛论文必须上标）：**
- 必须用上标引用样式：`\bibliographystyle{gbt7714-numerical}` 或 natbib 的 `super` 选项
- 如果模板用的是 `plain/plainnat/unsrt`（非上标），正文中必须用 `\upcite{}` 或 `\textsuperscript{\cite{}}` 而不是 `\cite{}`
- 禁止：非上标样式 + 直接 `\cite{}` → 引用会显示为 `[1]` 而非上标 `¹`

**⛔ 多引用合并规则（合并必须按编号升序）：**

同一处引用多篇文献时：
- ✅ 正确：`方法A\cite{a,b,c}` — 一个 \cite 命令，多个 key 用逗号分隔，**且 a,b,c 对应的编号必须升序**（如 [1,2,5]）
- ✅ 正确：`方法A\cite{a,b}` — 编号不相邻（如 [3] 和 [7]）也合并成一个 \cite（编译检查会把连写的 `\cite{a}\cite{b}` 报为未合并）
- ❌ 错误：`方法A\cite{a}\cite{b}\cite{c}` — 同一处连续多个 \cite，必须合并成 `\cite{a,b,c}`
- ❌ 错误：`方法A\cite{c,a,b}` — 编号顺序错乱（如 [5,1,2]），必须改成 `\cite{a,b,c}`（[1,2,5]）
- ❌ 错误：`方法A\cite{a,b}` 但 a=[3]、b=[1] — 编号降序，必须改成 `\cite{b,a}`（[1,3]）

**合并的判定规则（严格）：**
1. 多引用里的 key 必须按其编号升序排列 → 如 [1,2,5] 对应 `\cite{key_of_1, key_of_2, key_of_5}`
2. 同一处引用多篇，不论编号相邻与否，都合并为一个 `\cite{}`（与 `_utils/writing_rules.md` 及编译检查同一口径）
3. 定不准编号顺序时，先按全文首次出现顺序排 key 再合并；错序合并和连写多个 `\cite` 都要改
4. 写作时难以预知最终编号，可先按 key 的出现逻辑合并，编译后用 compile_check.sh 检查并调整

**⛔ 引用写法规则：写正文时，citation key 必须包含描述性关键词，格式为 `作者姓_年份_主题关键词`。**
例如：`\cite{wang_2023_supply_chain_resilience}` 而不是 `\cite{wang2023supply}`。
不确定作者/年份时用 `TODO__` 前缀：`\cite{TODO__digital_economy_spatial_spillover}`。

```bash
# Step 5a: 收集所有引用 key
grep -roh '\\cite[tp]*{[^}]*}' paper/sections/*.tex paper/main.tex 2>/dev/null \
  | grep -oP '\{[^}]+\}' | tr -d '{}' | tr ',' '\n' | sed 's/^ *//;s/ *$//' | sort -u > _tmp/_cited_keys.txt
echo "引用 key 数量: $(wc -l < _tmp/_cited_keys.txt)"

# Step 5b: 逐个搜索并获取 BibTeX（用描述性关键词搜索）
PYTHON=""; for _c in "$MH_PYTHON" python python3; do [ -z "$_c" ] && continue; if $_c -c "import sys" >/dev/null 2>&1; then PYTHON="$_c"; break; fi; done; [ -z "$PYTHON" ] && PYTHON=python
while IFS= read -r key; do
    query=$(echo "$key" | sed 's/^TODO__//; s/_/ /g')
    echo "--- 获取: $key (搜索: $query) ---"
    $PYTHON "$SCHOLAR_SCRIPT" bibtex "$query" --max 3
    sleep 0.5
done < _tmp/_cited_keys.txt
```

处理每个搜索结果：
1. 检查 `match_label`：`"good"` → 直接使用。`"partial"` → 核实标题。`"low"` → 很可能搜错了，换关键词或用 WebSearch。
2. `match_score` < 0.3 说明大概率不是目标论文，不要盲目使用。
3. 将 .tex 中的 citation key 替换为 BibTeX 条目中的实际 key。
4. `bibtex_source=auto` 的条目加 `% [VERIFY]`。`match_label="low"` 的加 `% [LOW_MATCH]`。

### Step 5.5: De-AI polish

See `<de_ai_polish>` in `_utils/writing_rules.md`.

### Step 5.6: Write abstract NOW (after all chapters are complete)

**⛔ MANDATORY: NOW write the abstract.** Read RESULTS.md and all section .tex files. Extract the actual numerical results from each sub-problem. The abstract must contain ONLY numbers that appear in the body text — do NOT invent numbers. 按原值合理舍入，同一数字全文（摘要、正文、表格、结论）取同样的位数。

**⛔ 统计建模摘要**：先写中文摘要（500–700 字，开头段之后每个研究问题一段、段首写"针对研究问题N，"，见 Step 2 的"统计建模摘要"）。**只有 CLAUDE.md 含 `MH_STATS_EN_ABSTRACT=1` 时**，才在 main.tex 把 `% \mhenabstracttrue` 取消注释，并把中文摘要忠实翻译为英文摘要（350–500 words），所有数值结果、方法名称、结论一一对应；没有这个标记就不写英文摘要，`\ifmhenabstract` 那一块保持模板原样。数模竞赛（国赛/五一杯/MathorCup/华中杯等）只写中文摘要。

For math modeling competitions: each sub-problem must have its specific result in the abstract (e.g., "问题一采用XX算法求得满意解YY，空间利用率达ZZ%"；只有精确求解且有最优性证书——gap = 0/在声明容差内或有解析证明——时才写"最优解")。

Read `_utils/competition_paper_rules.md` for abstract rules (分段、长度、单页、标题), and the abstract layout part of `_utils/writing_rules.md` (首行缩进、关键词加粗).

### Step 5.7: AI 工具使用声明（仅当用户开启时）

```bash
AI_DISC=off
grep -q 'MH_AI_DISCLOSURE=used' CLAUDE.md 2>/dev/null && AI_DISC=used
grep -q 'MH_AI_DISCLOSURE=none' CLAUDE.md 2>/dev/null && AI_DISC=none
echo "AI_DISC=$AI_DISC"
```

- `AI_DISC=off`（默认，未开启）→ **完全跳过本步**，不产任何声明内容（与现状字节级一致）。
- `AI_DISC=used` / `none` → 读并**严格执行** `_utils/ai_disclosure_rules.md`。本项目是 **LaTeX 版**：只从 `.mh/ai_disclosure.json` 读取用户确认的真实记录，调用 `_utils/build_ai_disclosure.py` 在参考文献前插入简短声明，并在工作区根目录生成独立支撑材料 `AI工具使用详情.pdf`：
  ```bash
  cat _utils/ai_disclosure_rules.md 2>/dev/null || cat skills/shared-scripts/ai_disclosure_rules.md
  ```
  ⛔ 不得随机或自行补写模型、日期、用途和交互记录；不得把详情放进论文附录，不得把 AI 工具列入参考文献。若记录无效或独立 PDF 检查失败，本步骤必须失败并要求用户重新确认。

### Step 6: 章节源码收口并移交最终编译

本步骤的职责到“所有章节、摘要、图表引用和附录源码完整落盘”为止。不要在本步骤
编译 PDF，也不要运行最终版面、字体、图表遮挡或数字审计脚本；这些检查全部由下一步
`comp-compile-zh` 在固定的最终源码快照上执行。这样每次返修只编译一次权威版本，
不会因写作会话内的临时稿反复编译而空转。

移交前只确认写作事实，不启动新的审计：`paper/main.tex` 已按模板组装；每个实际子问题
都有非空章节；摘要、关键词、参考文献与必要附录源码均已落盘；计划采用的图表已写入
对应问题的叙述位置。正文只报告已由前序计算得到的能力和结果。字符数、页数、约束一致性、
能力声称、图表清单、模板完整性和版面均留给下一步一次性检查，不在这里逐项运行命令。

**统计建模（`MH_STATS_MODE=1`）移交前加跑一次源码级的前后一致性与匿名检查**（零额度、不编译；非统计工作区整块跳过）：

```bash
if grep -q 'MH_STATS_MODE=1' CLAUDE.md 2>/dev/null; then
  python _utils/stats_coherence_check.py --stage paper; SC=$?
  [ -f _utils/stats_coherence_check.py ] || SC=127
  case "$SC" in
    0) echo "✅ 论文覆盖了每个研究问题，数据性质标注一致，表格与编号公式数量达标（WARN 行的叙述占比、复述数字顺手改）" ;;
    1) echo "❌ 论文与规划/数据登记自相矛盾，或正文表格/编号公式不够（见上方 FAIL 行）：补表、补公式或修正文后重跑" ;;
    *) echo "⛔ stats_coherence_check 没跑成或判为不适用（$SC）：如实报告，不当作通过" ;;
  esac
  IDS=$(grep -nE '参赛学校|参赛队员|指导老师|指导教师|\[学校名称\]|\[队员1\]' paper/sections/*.tex paper/appendix/*.tex 2>/dev/null)
  [ -n "$IDS" ] && { echo "$IDS"; echo "❌ 正文/附录出现身份信息或封面占位：删掉（统计建模默认匿名）"; }
  # ⛔ 匹配式不写反斜杠（用 . 匹配命令前的反斜杠）：命令经工具执行时成对的反斜杠会被吞掉，检查会漏报或误报。
  grep -nE '^[[:space:]]*.mhfulltrue' paper/main.tex && echo "❌ 匿名版不能打开 mhfulltrue 开关：把那一行恢复成注释"
  if grep -q 'MH_STATS_EN_ABSTRACT=1' CLAUDE.md; then
    grep -qE '^[[:space:]]*.mhenabstracttrue' paper/main.tex || echo "❌ 要求英文摘要：取消 mhenabstracttrue 那行的注释并写英文摘要"
  else
    grep -qE '^[[:space:]]*.mhenabstracttrue' paper/main.tex && echo "❌ 没要求英文摘要：把 mhenabstracttrue 那行恢复成注释"
  fi
  for cmd in tableofcontents listoftables listoffigures; do
    grep -qE "^[[:space:]]*.$cmd[[:space:]]*$" paper/main.tex || echo "❌ 模板正文里的 $cmd 命令被删了：按模板恢复（目录、表格和插图清单是官方要求）"
  done
fi
```
- `❌` 项先修再移交；数模的能力声称、建模深度、约束与参数审计对统计建模**不适用（统计建模）**，不要补跑，也不要在任何地方写"通过"。

## ⛔ 数据核对由最终编译步骤闭环

写稿时必须直接读取真实 JSON/TABLE，不得凭记忆写结果，也不得反向修改结果数据来迁就正文。本步骤不生成数据核对标记、不另起审计会话；下一步 `comp-compile-zh` 会生成并读取 `PAPER_DATA_CHECKLIST.md`，逐项核对最终源码，并在确认后写入 `% DATA_CHECK_PASSED`。这样检查没有减少，只是从临时稿移到唯一的最终源码快照。
不得按页数比例触发扩写或删减；是否补内容只看建模、证据、结果解释和检验是否存在真实缺口。
所有赛事最终报告只显示实际正文页数和提交参考提醒。

⛔ **正文 vs 附录归档约束**：
- `paper/sections/` — 仅放正文章节（绪论 / 方法 / 结果 / 讨论 / 结论）
- `paper/appendix/` — 放代码 / 长数据表 / 求解日志 / 公式补充推导 / 算法伪代码
- 严禁把代码塞 sections/（会让页数预检虚高但实际正文薄）

⛔ **内容扩展约束（防幻觉）— 仅在真实内容缺口下写公式 / 加过程图 / 加灵敏度**：

| 扩展方向 | ✅ 允许 | ⛔ 禁止 |
|---|---|---|
| **补公式推导** | 从 MODELING_REPORT.md 抄推导链；中间步骤展开（如 (a)→(b) 的代数变换写明）；编号 (1)(2)(3) 连续 | 凭印象写新公式；编"假设 X 服从 Y 分布"等没有依据的统计假设；公式里编数字（如 ρ=0.873） |
| **增过程图** | 用 plot_utils 真画图（gen_fig_xxx.py 跑出 PDF/PNG）；流程图节点对应 comp-code 实际算法步骤；TikZ 流程图节点文本与代码注释一致 | 用占位符；编一个不存在的算法步骤；流程图数字不与 RESULTS 一致 |
| **加灵敏度** | 必须**真跑** sensitivity 代码，把结果存 `figures/sensitivity_*.json`；表格数字从 json 读 | 直接在正文写"参数 α 增加 10% 时目标值下降 5.2%" 而**没有真跑实验** |
| **充实结果讨论** | 解读已有结果（results.json / RESULTS.md）；对比基准方法；分析误差来源 | 重复说同一件事；加"如表所示"水文；编未做的对比实验 |

⛔ **进阶扩展方向（按题型分类，所有数字必须真跑代码产出）**：

**🔹 可选补充（仅针对真实证据缺口选择，不按页数扩展）**：

以下是规划参考，不是本步骤的新增实验清单。优先解释已经验证的产物；若确有未覆盖题目要求的计算缺口，应明确列出缺口并交回相应求解步骤，在协同模式下提出同范围确认卡。不在写作中自行启动多算法、重复采样或整阶段回跑。算法数、样本量和重复次数按误差精度、题意与既定计算预算确定；不为满足固定数量而增加调用。

| 扩展模块 | 内容 | 必须真做的事 | 推荐图表 |
|---|---|---|---|
| **数据预处理章节** | 异常值检测（boxplot/Mahalanobis）/ 缺失值处理（均值/KNN/多重插补）/ 归一化（min-max/z-score/robust）/ 特征工程（PCA/多项式/交互项）/ 数据划分（8:1:1 或 K-Fold） | comp-code 跑预处理脚本，保存 `figures/preprocess_*.json` | EDA 概览 4-panel（basic #1+#5）/ 预处理前后 2-panel / 缺失值热图 / 相关性矩阵 |
| **多算法对比** | 根据问题选择有意义的基线与候选方法，不规定算法个数 | 引用已完成的公平对比，记录适用的精度、运行时间或收敛信息 | 收敛曲线对比 / Performance Profile / 方法对比表 |
| **超参敏感性** | 学习率 / batch size / 正则化系数 / 树深度 / λ 罚项；用 grid search / 贝叶斯优化 / Optuna | 用 sklearn.model_selection 跑 GridSearchCV，保存 `figures/hpopt_*.json` | 超参敏感性热图 / 等高线图 / 学习曲线 2-panel |
| **消融实验**（ML 类必备） | 移除某组件看性能变化（完整方法 vs -A vs -B vs -C 各组件） | 真跑每个消融变体，保存 `figures/ablation_*.json` | Diverging Bar（adv #20）/ 消融对比表 |
| **复杂度分析**<br>⛔ **仅当题目本身考察计算效率时才进正文**（如大规模调度的可扩展性是题目要求之一）；否则放附录，正文一句"复杂度见附录"即可。数模论文的正文篇幅要留给建模与结果可信度 | 时间复杂度 O(N²)/O(N log N) / 空间复杂度 / 实测 wall clock time（不同 N 下） | 用 time.perf_counter() 真测，画 log-log 复杂度图 | 复杂度 log-log 图 / 内存占用曲线 |
| **理论支撑** | 收敛性证明（数值方法）/ 唯一性证明 / 可行性证明 / 稳定性分析 | 从 MODELING_REPORT.md 抄推导，不能新编；引文献 | TikZ 证明流程图（推导逻辑可视化） |
| **可解释性** | SHAP / LIME / PDP / 决策树可视化 / 注意力图（NN 类） | 用 shap.Explainer / lime 真跑，保存 `figures/explain_*.json` | SHAP 摘要图（adv #7）/ ICE+PDP（adv #26）/ 注意力热图 |

**🔹 工程优化类（A/B 题）专属扩展**：

| 扩展模块 | 内容 | 真做要求 |
|---|---|---|
| **多目标 Pareto** | 双目标 / 三目标 Pareto 前沿 + 决策偏好分析 | 用 NSGA-II / MOEAD 真跑（pymoo 库） |
| **鲁棒性分析** | 数据扰动 / 参数扰动下的解稳定性 | 使用已完成、精度与收敛依据明确的扰动实验，不固定重复次数 |
| **求解器对比** | Gurobi / CPLEX / SCIP / 自实现启发式 | 真跑各求解器对比 |
| **大规模数据扩展** | 100/1000/10000 实例规模下的算法表现 | 跑不同规模 benchmark |

**🔹 数据分析/ML 类（C/D 题）专属扩展**：

| 扩展模块 | 内容 | 真做要求 |
|---|---|---|
| **误差来源分解** | 偏差-方差权衡（bias-variance tradeoff）；噪声拆解 | 5×CV + 多模型测 bias 和 variance |
| **类别不平衡处理** | SMOTE / 欠采样 / 类别权重 | 真跑各方法对比 |
| **特征重要性** | 排列重要性 / SHAP / 信息增益 | 至少 2 种方法交叉验证 |
| **学习曲线诊断** | train / val 损失曲线，判断欠拟合 / 过拟合 | 真跑不同训练集大小 |

**🔹 综合建模类（E/F 题）专属扩展**：

| 扩展模块 | 内容 | 真做要求 |
|---|---|---|
| **多种建模思路对比** | 机理模型 vs 数据驱动 vs 混合模型；同一现象 3 种描述 | 真跑各建模思路 |
| **物理一致性检查** | 量纲检验 / 守恒律 / 边界条件 | 公式真验 |
| **仿真验证** | 数值仿真 vs 解析解 / 历史数据回测 | 真跑仿真代码 |
| **不确定性量化** | 蒙特卡洛 / Bootstrap / 贝叶斯后验 | 报告已完成实验的样本量、误差或收敛依据，不用固定次数替代可信度判断 |

⛔ **不要在本步骤重跑 `facts_audit`。** 扩展章节时仍只能引用当前结果文件中的真实
数值；下一步 `comp-compile-zh` 会在最终源码快照上统一执行结论一致性、事件来源和
数字溯源审计。审计失败时由最终步骤修改正文后再统一编译，不把临时稿重复送审。

⛔ **乱码防护（LaTeX 模式）**：

- 公式定界符：`\begin{equation} ... \end{equation}` 或 `$ ... $`（不要 markdown `$$...$$`）
- 特殊字符必须转义：`& → \&`、`% → \%`、`_ → \_`、`# → \#`、`~ → \~{}`、`^ → \^{}`
- 中英文混排：变量符号英文（如 R²、RMSE、α），描述中文；不要中英文之间多空格
- 中文标点和英文符号之间不加空格（如 `f(x)。` 而非 `f(x) 。`）
- 公式中含中文用 `\text{...}`（如 `\sum_{i \in \text{测试集}}`）
- ⛔ **中文引号必须用弯引号 `“…”`（U+201C/U+201D），禁止用 ASCII 直引号 `"…"`**：竞赛模板西文主字体是 Times New Roman，直引号会渲染成西文直立引号（两个一样的竖引号，很丑），而非中文全角引号。正例 `提出“在途重构”模型` ❌反例 `提出"在途重构"模型`。（编译前 paper-compile-zh 会用 `normalize_cjk_quotes.py` 兜底转换，但应从写作时就用对。）

图表清单、相邻图过渡、模板结构、浮动体、页数和编译后的视觉结果不在本步骤执行
脚本审计。写作时仍须把每张采用的图放入对应建模、求解或结果叙述中，不能做成图册；
下一步会对最终源码和 PDF 统一检查，缺图或模板损坏都会阻断交付并集中返修。

### Step 7: Output

数模竞赛: sections/ 按问题依赖链和实际模型命名；同步更新 main.tex 的 `\input{}`，不要求固定 `problem1.tex`
统计建模: sections/ 按 TOPIC_PLAN.md"论文结构"与官方七项内容命名（如 1_problem.tex、2_indicators.tex、3_data.tex、4_model_q1.tex…），同步更新 main.tex 的 `\input{}`；不再被引用的模板骨架章节不要留空

## Key Rules

- Use templates from `templates/`, do not write main.tex from scratch
- Chinese/English abstracts: manual typesetting, not two `\begin{abstract}` environments
- Citation format: use whichever the template provides (stats: natbib superscript numbers via `\cite{}` + gbt7714-numerical, cumcm: gbt7714 superscript, huazhong: thebibliography manual entries, wuyi: gbt7714-numerical)
- No `\hypersetup{colorlinks=true}` — conflicts with hidelinks
- 数学建模论文都不生成正文目录、表目录或图目录；统计建模例外：模板按官方须知自动生成目录与表格和插图清单，保留即可，正文不手写清单；MathorCup 春季赛和大数据竞赛例外：按官方格式保留第二页目录页，图/表目录仍不要；赛事页数只在最终报告提示，本地生成超出不阻断、不自动压缩，也不把参考页数当扩写目标
- No team info — use placeholders（统计建模默认匿名版：封面与致谢不排，正文、附录、图表都不出现学校、队员、指导老师）
- Tables: three-line style (booktabs)
- Primary output: `paper/` directory, temp files: `_tmp/`
- ⛔ **本步骤只写论文 .tex 文件，不要重新生成图表 PDF、不要修改 code/*.py、不要重新运行分析代码。** 图表和数据已由前序步骤（paper-figure / comp-code）生成完毕，直接引用即可
- Large files: Write a skeleton first (section headings + one unique placeholder line at the end), then fill it section by section with Edit (≤150 lines each). ⛔ Never write files with Bash heredocs (`cat << 'EOF'`): this machine collapses `\\` into `\` even when the tag is quoted
- ⛔ **.tex 章节一律用 Write 写、Edit 改，不要用 Bash heredoc（`cat << 'EOF' > paper/sections/x.tex`），加了引号也不行：**
  - 本机 Bash 工具会把成对的反斜杠 `\\` 吃成一个 `\`——带引号的 `'EOF'` 也照吃（2026-10-08 本机实测：写两行表格，行尾只剩一个 `\`）
  - 表格行尾的 `\\` 一丢，就报 `Misplaced \noalign` / `Extra alignment tab`；这是表格编译失败的最常见原因，40+ 处 `\\` 全变成 `\`，编译器只报第一个错就停了
  - 本步的源码自检 `modeling_tex_policy.py check`（见"写完摘要后跑自检"那段）会检查表格/公式行尾的 `\\` 是否丢了；报出文件和行号时用 Edit 在原处补回即可，不要整章重写

## ⛔ 数据可追溯性（写稿规则；终检由下一步负责）

> 防止「图文表面自洽但数据是历史版本」的 bug。详见 `_utils/error_prevention.md` 第九章。

正文、图表和附录中的具体数值须来自当前权威结果，或具有明确单位换算、公式推导和舍入依据。
不要求显示值能被 grep 逐字搜到，不把 AUDIT_OK 文字当作版本凭证，不删除历史结果文件来假装无漂移。
只使用当前版本的来源；历史文件保留供追溯，不能参与本轮结论。动态关系不得无依据替换为静态近似。

写作阶段只做三件事：读取当前权威结果文件、把同一数值在摘要/正文/结论中写成一致、
绝不反向修改 JSON 来迁就文字。不要在这里运行 `facts_audit.py`、
`fig_size_consistency_check.py` 或编译器。最终编译步骤会生成/读取
`PAPER_DATA_CHECKLIST.md`，并在同一份最终源码上完成数字溯源、事件来源、图尺寸、
历史结果漂移与 PDF 版面检查；发现问题时先批量修源码，再统一重编。
