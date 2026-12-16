# 统计建模大赛：选题与数据规划

> **启动确认门禁与跨宿主约定（MathAgent Modeling Kit）**：
> - **已初始化续跑项目**：先检查 `.mh/writing_spec.json` 是否已存在且 `intake.confirmed == true`；若是，则严格沿用已保存计划（`preset`、`title`、`problem_scope`、`data_source`、`figure_types`、`figure_variants`、`variant_targets` 等），不重复发问。
> - **统一运行口径**：一律使用 `mma python <script.py>` 运行 Python 脚本（内置 254+ 科学计算包）；`data/` 与 `user_data/` 等价（优先 `data/`）；忽略下文旧版桌面端措辞（`TaskOutput`、`后台自动还原`），统一调用 `mma` CLI 或 `mathagent-modeling` MCP。

根据官方主题方向进行选题和研究设计：**$ARGUMENTS**

## 背景

统计建模大赛与数学建模竞赛不同：没有固定赛题，需自拟题目、自找数据，侧重统计方法规范性。评审看重的是**自圆其说**：研究问题清楚、数据来源说得清、方法与问题对得上、结果能解释、结论有依据。按 2026 年（第十二届）参赛须知，论文正文应包括：问题描述、指标选择、数据描述、模型建立、求解和检验、模型结果分析解释、结论建议；标题层次为 一、（一）1. ①。

本步**唯一产出 `TOPIC_PLAN.md`**，下游每一步都按它工作：
- 下一步"数据采集与统计分析"（comp-stats-analysis）按"研究问题""数据获取计划""变量定义"取数与建模；
- 图表步骤按 FIGURE_MANIFEST 逐张出图；写作步骤按"论文结构"组织章节。
- ⛔ **不要产出 `PROBLEM_ANALYSIS.md`、`MODELING_REPORT.md`、`CAPABILITY_CHECKLIST.json`**（那是数模工作流的文件，出现在这里会让下游把工作区当成数模题）。本步不写代码、不下载数据。

## ⚡ 模式检测（先跑）

```bash
CUSTOM_TITLE=0; grep -q 'MH_STATS_CUSTOM_TITLE=1' CLAUDE.md 2>/dev/null && CUSTOM_TITLE=1
FLOW_PER_Q=0;   grep -q 'MH_FLOW_PER_PROBLEM=1' CLAUDE.md 2>/dev/null && FLOW_PER_Q=1
FAST_MODE=0;    grep -q 'MH_FAST_MODE=1' CLAUDE.md 2>/dev/null && FAST_MODE=1
echo "CUSTOM_TITLE=$CUSTOM_TITLE FLOW_PER_PROBLEM=$FLOW_PER_Q FAST_MODE=$FAST_MODE"
if [ "$CUSTOM_TITLE" = 1 ]; then
  echo "=== 用户自拟题目（原文在下面几行或本步参数里）==="
  grep -n -B2 -A3 'MH_STATS_CUSTOM_TITLE=1\|自拟题目\|custom_title' CLAUDE.md 2>/dev/null | head -20
fi
echo "=== user_data 中的文件 ==="
if [ -d user_data ]; then ls -la user_data/ | head -30; else echo "（没有 user_data/）"; fi
if [ -f checkpoint_feedback.md ]; then echo "=== checkpoint_feedback.md ==="; head -20 checkpoint_feedback.md; fi
```

- `CUSTOM_TITLE=1`：**直接采用用户自拟题目**（一字不改作为第一行 `# 题目`），不列候选题目，围绕它设计研究问题与数据。
- `CUSTOM_TITLE=0`：先列 3–5 个候选题目，写一行 `**推荐：候选 N**`，其余各节按推荐题目展开。本步结束后流程会停下让用户选题。
- `FLOW_PER_Q=1`：每个研究问题各规划一张方法流程图 `fig_flow_q1/q2/…`（见 Step 6）；`=0` 时一张都不规划。
- `FAST_MODE=1`：一次成型、结构齐全即可，跳过反复推敲措辞；格式与产出验证不能省。

### 检查点改选：用户写"选候选 M"时

本步完成后用户会在检查点看到候选题目。若 `checkpoint_feedback.md`（标题针对本步"选题与数据规划"）或本轮输入要求"选候选 M / 按候选 M 重写"：
1. **整份 TOPIC_PLAN.md 按候选 M 重写**：第一行 `# 题目` 换成候选 M 的题目（与 `### 候选 M：` 后的题目一字不差），研究问题、数据获取计划、变量定义、研究假设、论文结构、图表预规划和 FIGURE_MANIFEST 全部按候选 M 重新展开，不能只改标题。
2. 保留 `## 候选题目` 一节，把 `**推荐：候选 N**` 那一行改成 `**推荐：候选 M**`，下一行"推荐理由："写明"用户在检查点选定候选 M"。
3. 用户直接写了新题目（"题目改成……"）：按该题目重写，视同自拟题目，删去 `## 候选题目` 一节。
4. 重写后照样跑结束前的产出验证。

## ⛔ TOPIC_PLAN.md 格式（下游脚本按它解析，必须照写）

```markdown
# <论文题目>                         ← 第一行，全文唯一的一级标题

## 候选题目                           ← 只在没有自拟题目时写；自拟题目时整节不写
### 候选 1：<题目全称>
- 研究问题：①…；②…；③…            ← 写成一行，不要写成"### 研究问题"标题
- 数据：<主要数据与来源、取得权限、缺失时的处理方式>
- 方法：<主要统计方法>
- 创新点：…
- 可行性：<数据可得性、方法难度、工作量>
### 候选 2：<题目全称>
…（共 3–5 个）
**推荐：候选 N**
推荐理由：<一两句>

## 选题背景与意义

## 研究问题
### 研究问题一：<短标题>
- 研究目标 / 类型（因果推断、回归、预测、分类聚类、综合评价）/ 因变量或目标 / 核心解释变量或特征 / 方法 / 诊断与稳健性 / 预期产出
### 研究问题二：<短标题>
…（共 2–4 个）

## 数据获取计划
| 数据名称 | 来源机构/网址 | 指标/字段 | 时间范围 | 地区/单位 | 获取方式（用户上传/公开下载/模拟） |
|---|---|---|---|---|---|

## 变量定义
| 变量 | 符号 | 定义 | 单位 | 来源 |
|---|---|---|---|---|

## 研究假设
- H1：…（因果/回归类）；预测、分类、评价类写"目标与评价指标"

## 论文结构
- 一、<具体章名>（问题描述）：（一）… （二）…

## 图表预规划
…（Step 6）

<!-- BEGIN FIGURE_MANIFEST -->
…（Step 7）
<!-- END FIGURE_MANIFEST -->
```

⛔ 计数规则：下游用 `bash _utils/count_subproblems.sh TOPIC_PLAN.md` 数研究问题，它只数**标题行**里的"问题N/第N问/任务N/Q N"。所以只有 `### 研究问题一：…` 这类标题可以带这些字样；候选题目、论文结构、图表预规划里**不要用含"问题一""Q1"的标题行**（写成列表或正文即可），否则研究问题数会被数错。

## 工作流程

### Step 1: 主题解读与选题

- 从用户提供的通知、题面和数据读取官方方向。只有 `literature_mode` 允许联网时才在线调研文献。只有 `stats_data_fallback` 允许公开下载时才在线核实数据可得性，本步不下载。
- 没有自拟题目：提出 3–5 个候选，每个写明研究问题、数据、方法、创新点、可行性；按"数据能拿到或获准为验证而模拟、方法规范、问题具体、有新意"选出推荐，写 `**推荐：候选 N**` 与推荐理由。`user_data/` 已有数据时，优先选能用上这些数据的题目。
- 有自拟题目：不列候选，直接围绕该题目设计；题目过宽时在研究问题里收窄，不改题目原文。
- 题目要具体（对象、范围、核心关系），不能照搬已有论文题目。

### Step 2: 研究问题设计（2–4 个）

每个研究问题写一个 `### 研究问题N：<短标题>`（N 用一、二、三、四），短标题 8–20 字，写清研究什么关系或目标。各问之间要有递进或互补（总体效应 → 机制/异质性 → 预测/对策），不能是同一回归换个变量。按题目类型选研究设计框架：

- **因果推断类**（DID/RDD/IV/政策评估/影响因素）：研究假设（H1/H2/H3）→ 变量定义（因变量/核心解释变量/控制变量）→ 统计方法（描述性统计 → 基准回归 → 稳健性检验 → 异质性/机制分析）
- **预测类**（时序预测/需求预测/趋势预测）：预测目标 → 特征变量 → 候选模型（含朴素基准，共 ≥3 个）→ 评价指标（MAE/RMSE/MAPE/R²）→ 训练/验证/测试划分（时间序列按时间切分）
- **分类/聚类类**（用户画像/异常检测/模式识别）：目标定义 → 特征工程 → 候选模型 → 评价指标（Accuracy/F1/AUC/轮廓系数）→ 交叉验证
- **综合评价类**（效率评价/质量排名/指标体系）：评价对象与目标 → 指标体系层次 → 权重方法（AHP/熵权法/组合赋权）→ 综合评价模型（TOPSIS/灰色关联/DEA）→ 权重敏感性

每个研究问题列出：研究目标、类型、因变量或目标、核心解释变量或特征、方法、诊断与稳健性、预期产出（关键统计量与对应图表）。

⛔ **分析要做足，结果才撑得起图表**：统计建模没有页数要求、正文只限字符数，内容靠图（不计字）、表（数字进表）和公式呈现，所以每个研究问题的分析不能只有一个主结果——
- 回归/因果类：诊断检验（共线性、异方差、模型选择检验等）+ **稳健性不少于 3 项**（替换变量口径、缩尾或剔除、子样本、更换模型、增加控制变量等）+ **异质性不少于 2 种分组**（或机制检验）；
- 预测类：不少于 3 个模型（含朴素基准）+ 滚动或交叉验证 + 残差诊断；分类类：不少于 3 个模型 + 交叉验证 + 特征重要性；
- 评价类：权重敏感性 + 另一种赋权或评价方法对照；聚类类：K 的选择 + 稳定性对照（不同初值或方法）+ 类别画像。
每一项都在“预期产出”里落到一张表或一张图（下文图表规划按这个下限核对）。

### Step 3: 数据获取计划

按上面的表格列逐行写清每个数据集：数据名称、来源机构与网址、指标/字段、时间范围、地区/单位、获取方式。
- 优先使用用户提供的 `data_source`，依 `data_copy_policy` 从 `data/` 或指定原路径读取并登记。旧项目可读 `user_data/`。
- 按 `.mh/writing_spec.json` 中的 `intake.stats_data_fallback` 规划缺失数据。默认 `provided_only` 仅用用户提供的数据。`public_only` 可补充公开数据，`simulation_only` 仅允许在赛制许可时模拟验证，`public_then_simulation` 可先找公开数据，未取得时再用模拟数据验证方法。
- 公开数据填写具体机构、数据库和获取方式。模拟数据仅作验证或演示，标明生成机制与假设，不冒充实测数据。需要真实数据而尚未取得时明确记录缺口。本步不写数值，不声称已拿到计划中的数据。

### Step 4: 变量定义与研究假设

- 变量定义表：变量名、符号、定义（含计算方式或代理指标）、单位、来源（对应数据获取计划的哪一行）。
- 研究假设：因果/回归类写 H1/H2…（方向明确、可检验）；预测、分类、评价类写"目标与评价指标"。

### Step 5: 论文结构（按官方正文要求）

⛔ 篇幅：没有页数要求，只限正文字符数（计空格）不超过 16000（以 CLAUDE.md 的 `MH_STATS_BODY_CHAR_LIMIT` 为准，表格文字、图题、公式都计入，图片不计）。**额度要花在内容上，不花在叙述上**：叙述文字合计约 9000 以内，其余留给表格和公式；结果靠图（不计字）、表（数字进表）和公式呈现，正文只写结论与含义。研究问题以 2–3 个为宜，每章写明叙述字数预算和放哪些图、表、公式，并标出放附录的表格与推导（附录不计字：完整稳健性明细、分组或逐年明细、模拟数据生成参数、推导都放附录）。

按官方正文要求规划章节，层次序号 一、（一）1. ①；章名写具体研究内容（✓"四、数字普惠金融影响农村消费的双向固定效应模型"，✗"四、模型建立"）。七项内容都要有落点，可按研究问题合并相邻内容（如"模型建立"与"求解和检验"按研究问题合成一章），但要写明每章对应哪项官方要求、放哪几个研究问题、放哪些图表：

- 问题描述：研究背景与意义、文献综述、研究问题与研究思路（技术路线图 fig_roadmap 放这里）
- 指标选择：指标/变量选取依据、变量定义（研究框架图 fig_framework 放这里或模型建立章）
- 数据描述：数据来源与获取方式、样本与清洗、描述性统计与探索性分析（用模拟数据时在这里如实说明）
- 模型建立：各研究问题的模型设定与公式
- 求解和检验：估计/求解结果、诊断检验与稳健性检验
- 模型结果分析解释：逐研究问题解释含义、比较与异质性
- 结论建议：主要结论、对策建议、不足与展望

最后是参考文献、附录（核心代码与补充表）。目录、表格和插图清单由论文模板自动生成，不在规划里列。

### Step 6: 图表预规划（沿用数模图表规范）

开工前按总控 §0.4 第 3 批展示 `browse_figure_gallery` 的离线版式样图与 54 套色卡，提供全量目录入口。确认后先调用 `plan_figure_pack(workspace=...)`，把已指定的 `figure_purposes`、`figure_groups`、`figure_recipes`、`diagram_templates` 和 `diagram_palette` 传给下游。按用户确认的图数规划，选择多个偏好不能自行加图。若 `figure_reference=none`，跳过额外范例和参考检索，保留用户已指定的本地模板与配方。其余模式遵循 `reference_domain` 和 `reference_ids`。

```bash
# 1. 图表范例和套餐（找"统计建模大赛"一节：通用图表 + 按研究方法的套餐 A–F）
cat _utils/figure_exemplars.md 2>/dev/null || cat skills/shared-scripts/figure_exemplars.md
# 2. 图表选择指南（按数据形态选图、配色、图内文字最小化）
cat _utils/figure_style_guide.md 2>/dev/null || cat skills/shared-scripts/figure_style_guide.md
# 3. 配方库目录（paper-figure 会按配方编号提取代码模板）
ls _utils/figure_recipes_*.md 2>/dev/null || ls skills/shared-scripts/figure_recipes_*.md
```

**规划第一步：先想评委期待的"标志图"**（同数模"按赛题领域的标志图"：命中就优先规划，挑最能讲清本题结果的；配方库没有、但更贴合本题的图写 `(custom)` 自己设计）：

| 研究特征（命中即考虑） | 评委期待的标志图 | 配方 |
|---|---|---|
| 省/市/县等地理单元的数据 | 空间分布地图（可选 2–4 个年份做小多图看时空演变）、重心迁移轨迹图 | competition #7、#13；双变量地图 advanced #34 |
| 空间计量（空间自相关、空间溢出） | Moran's I 散点图、LISA 集聚图、直接/间接效应分解 | empirical #17、#18；advanced #20 |
| 综合评价（熵权、TOPSIS、AHP、耦合协调） | 指标体系结构树图（流程图步骤画）、权重排序图、分区域多维度雷达图、对象×维度热力图、得分分布山脊图 | advanced #1、#16、#23；competition #5 |
| 区域差异与收敛（泰尔、Dagum、核密度、马尔可夫链） | 差异来源分解图、核密度山脊图、转移概率热力图 | basic #2；advanced #23；custom |
| 因果识别（固定效应、DID、PSM、工具变量） | 系数森林图、逐步加控制变量的系数稳定性图、平行趋势图、事件研究图、安慰剂检验图、PSM 平衡图 | empirical #1、#19、#2、#3、#4、#12 |
| 机制与异质性（中介、调节、门槛、分位数） | 效应分解瀑布图、调节边际效应图、门槛 LR 曲线、分位数回归系数图、分组森林图 | advanced #6；empirical #9、#11、#10；custom |
| 预测（时间序列、灰色、组合预测） | 预测与实际对比（带区间）、预测扇形图、多模型精度热力图、残差诊断四联图 | empirical #13、#14、#8；advanced #27 |
| 机器学习与可解释性 | SHAP 图、ICE+PDP、特征重要性图 | advanced #7、#26；competition #9 |
| 结构与流向（构成变化、迁移、转移） | 桑基图、流图 | advanced #5、#33 |
| 问卷与调查数据 | 量表题发散条形图、分组雨云图 | advanced #20、#35 |

"高级"不等于花哨：图型必须匹配数据语义，图里每个数都来自结果文件，守住 `figure_exemplars.md`「自由设计的授权与底线」四条。

**图表规划方法（按分析步骤推导，不要套固定模板）**：本选题的方法匹配某个套餐（A–F）就以其必选项为基础增减；不匹配就按 `figure_style_guide.md` 的 "By data shape" 决策表逐步推导：

| 分析步骤输出 | 数据形态 | 推荐图表 |
|---|---|---|
| 多个变量的时间趋势 | 时间×值 | 折线图 basic #3 |
| 变量间相关系数矩阵 | N×N 矩阵 | 聚类热力图 advanced #14 |
| 多模型在多指标上的数值 | 方法×指标矩阵 | 分组柱状图 basic #1 或 方法对比热力图 advanced #16 |
| 系数±标准误/置信区间 | 系数+CI | 森林图 empirical #1 |
| 正负方向的效应值 | 正负差值 | 发散柱状图 advanced #20 |
| 多组的分布形态 | 多组连续值 | Ridgeline advanced #23 或 Grouped Violin advanced #24 |
| 地理空间数据 | 地理×值 | 地图热力图 competition #7 |
| 排名数据 | 名称×单一数值 | 棒棒糖图 advanced #1 |
| 模块增量贡献 | 步骤×增量 | Waterfall advanced #6 |

**⛔ 每张数据图写明配方编号、核心信息、数据来源和章节**，格式：
`fig_xxx — <具体图型> (<类别> #<编号>) — <这张图让读者一眼看到什么> — 数据: <descriptive_stats.json 或 problem_N_results.json 的哪类结果> — 章节: <章名>`
- 配方编号必填，格式 `(advanced #1)`、`(basic #3)`、`(empirical #1)`、`(competition #7)`；配方库没有的写 `(custom)`。不写编号，下游拿不到配方代码，只能从零写画图脚本。
- 规划时就想清楚"核心信息"；结论、方法说明、多行解释属于正文，不计划塞进绘图区。

**硬规则：**
- 图型选择优先遵循 `.mh/writing_spec.json` 中已确认的 `figure_types`（默认 `["auto"]` 按数据语义选型）；每张图指定具体类型（不能写"分布图"，要写"核密度图""Ridgeline Plot""箱线图"），同一组结果默认只规划 **1 张**清晰定稿图（无额外备选图池；仅当用户显式设置 `figure_variants >= 2` 与 `variant_targets` 时，下游才对指定目标图生成多种不同图型供对话挑选）。
- 数据描述按真实分析需要规划关键图（分布/趋势、相关性热力图及必要的探索性图或空间分布图）；每个研究问题围绕主结果、诊断/稳健性、异质性/机制扩展规划匹配方法证据的清晰图表（并满足下述 `_utils/stats_coherence_check.py --stage plan` 核对口径）。
- 涉及空间数据建议有空间分布图（地图或时空热力图，按研究需要取舍）；涉及 ≥3 个模型对比时默认选 **1 种**最清晰呈现多指标差异的对比图型即可，不强制对同一批对比结果画 2 种图（仅当不同图型服务不同证据维度或用户显式配置 `variant_targets` 时另算）。
- 运行 `_utils/stats_coherence_check.py --stage plan` 核对方法所需证据、图型与表格清单。按已确认的图型和数量执行，不能为达到参考比例额外增图。
  ① 研究问题用到的每类方法 → 该方法套餐的必选图（`figure_exemplars.md`"统计建模大赛"套餐 A–F）：综合评价→多维度对比图（雷达图 competition #5 / 对象×维度热力图 advanced #16 / 平行坐标 advanced #17），DID→平行趋势或事件研究，空间计量→Moran 散点或 LISA 图，预测→预测对比图，分类→混淆矩阵或 ROC，机器学习→SHAP 或特征重要性，中介/调节/门槛/异质性/分位数回归→各自的结果图；
  ② 每张数据图的说明行写配方编号或 `custom`。进阶图比例、同一配方重复次数和数据图常规数量仅作提示。可比实验可以复用相同图型。
  ⑤ “表格清单”里放正文的表不少于 2 + 2×研究问题数（即 8 张；用户填了最少表格数时按用户的数），章节写“附录”的算附录表；附录表少于研究问题数只提示。
  对地图等建议按证据需要取舍。未经确认不扩充图表计划。
- 数据图命名避开流程/架构图专用前缀（`fig_flow`、`fig_roadmap`、`fig_framework`、`fig_pipeline`、`fig_arch`、`fig_network` 等），否则会被当成流程图漏画。
- 数据图的数据都来自下一步的结果文件，图名用小写英文+下划线，见名知意（如 `fig_q1_coef_forest`）。

**⛔ 组合图（Subfigure）遵循 `figure_layout`**：`single_panel_only` 不组合。允许组合时，panel ≤ 4、每个 panel 宽 ≥ `0.48\textwidth` 时适合组合（残差诊断 4 联图、方法对比、多参数灵敏度、处理前后并排）；两张无关图硬拼、panel > 4、单图本身复杂（满版热力图、地图）不要组合。FIGURE_MANIFEST 外的规划行标注 `[2-panel]` / `[4-panel]`（默认单图可省略），详细判据见 `_utils/writing_rules.md` 第 4 条。鼓励"信息密度高于占页数"，但不强求组合数量。

**流程与架构图按 `diagram_engine` 与 `diagram_style` 制作。图内标注按 `figure_language`，选择 `follow_preset` 时使用中文。**
- `fig_roadmap` — 技术路线图 **[必须]**：展示整篇研究的逻辑链（按题目类型调整，如因果推断类：问题提出→文献梳理→假设建立→数据收集→实证分析→稳健性检验→结论建议），放"问题描述"章末尾。
- `fig_framework` — 研究框架/变量关系图 **[必须]**：核心解释变量→（中介/调节变量）→因变量的路径并标注 H1/H2，或指标体系层次（目标层→准则层→指标层），放"指标选择"或"模型建立"章。
- `fig_flow_q1`、`fig_flow_q2`… — 研究问题 N 的方法流程图：**仅当 `FLOW_PER_Q=1`** 时规划，有几个研究问题就规划几张，`fig_flow_qN` 对应"研究问题N"，放该研究问题模型章开头；`FLOW_PER_Q=0` 时清单里不要出现任何 `fig_flow_q*`。
- 按需：`fig_pipeline`（多源数据清洗流程）等，写明理由。
- ⛔ 流程类图只写研究对象、方法、依赖关系、判断条件和输出变量名称，**不预埋结果**（不写最终数值，不写"显著""验证通过""效果最佳"）。

**TikZ 图（按需，统计建模一般不需要）**：只有需要精确公式或坐标的示意图才列 `tikz_xxx`，且不能与 `fig_framework` 重复；函数曲线、分布、趋势等一律是数据图（`fig_` 前缀）。

**表格清单（不进 FIGURE_MANIFEST）**：表格由结果 JSON 生成三线表（图表步骤或写作步骤排版，数字只取自 JSON）。逐项写"表：<表名> — 数据: <哪份结果> — 章节: <章名>"。**正文表不少于 2 + 2×研究问题数**：变量定义表、描述性统计表，每个研究问题至少 2 张（主结果表 + 诊断检验/稳健性汇总/异质性或模型对比表，按方法选）；另规划不少于研究问题数的**附录表**（完整稳健性明细、分组或逐年明细、模拟数据生成参数等，章节写“附录”）。数字进表、正文只写结论，所以表要齐全；每张表都要有对应的结果（下一步按这份清单算）。

在 TOPIC_PLAN.md 中输出：

```markdown
## 图表预规划

### 数据图清单（paper-figure 负责生成）
- fig_desc_dist — 核密度图 (basic #5) [2-panel] — 核心变量分布与偏态 — 数据: descriptive_stats.json — 章节: 三、…
- fig_q1_coef_forest — 森林图 (empirical #1) — 核心系数及 95% 置信区间 — 数据: problem_1_results.json — 章节: 六、…

### 流程与架构图清单（流程图步骤负责生成）
- fig_roadmap — 技术路线图 — 研究问题提出到结论建议的完整链路 — 章节: 一、…末尾 [必须]
- fig_framework — 研究框架图 — 变量关系与假设 H1/H2 — 章节: 二、… [必须]

### TikZ 图清单（按需）
- （无）

### 表格清单（不进 FIGURE_MANIFEST，由结果 JSON 生成）
- 表：变量定义 — 数据: 变量定义表 — 章节: 二、…
- 表：描述性统计 — 数据: descriptive_stats.json — 章节: 三、…
- 表：基准回归结果 — 数据: problem_1_results.json — 章节: 四、…
- 表：诊断检验汇总（共线性、异方差、模型选择） — 数据: problem_1_results.json — 章节: 四、…
- 表：稳健性检验明细 — 数据: problem_1_results.json — 章节: 附录

### 图表多样性检查
<各图型的使用次数及重复理由，可比结果可复用图型>

总计: X 张数据图 + Y 张流程/架构图 + Z 张 TikZ 图 + W 张表
```

### Step 7: FIGURE_MANIFEST（机器可读对账清单，必须输出）

写完图表预规划后，在 TOPIC_PLAN.md **最后**追加下面的区块，下游 paper-figure、流程图步骤、写作步骤和后台都按它对账，少一张就会被拦下补画。格式严格照抄（三段标题不要改字）：

```markdown
<!-- BEGIN FIGURE_MANIFEST -->
## 图表清单（FIGURE_MANIFEST）

**数据图（matplotlib gen_fig_*.py，paper-figure 产出 .png/.pdf）：**
- fig_desc_dist
- fig_q1_coef_forest

**HTML 流程/架构图（paper-figure-html 产出 .html + .pdf）：**
- fig_roadmap
- fig_framework

**TikZ 图（paper-figure 产出 tikz_*.pdf）：**

**总数：DATA=2, HTML=2, TIKZ=0, ALL=4**
<!-- END FIGURE_MANIFEST -->
```

⛔ 铁律：
- 每条只写文件名主干（不带 `.py` / `.drawio` / `.png` / `.pdf` 后缀），必须以 `fig_` 或 `tikz_` 开头；没前缀的名字会被下游静默漏掉。
- 数量与上面"图表预规划"清单一一对应；`fig_roadmap` 与 `fig_framework` 必须在流程/架构图段；开启逐问流程图时该段还要有 `fig_flow_q1`…`fig_flow_qK`（K = 研究问题数）。该段标题跟工作区说明（CLAUDE.md）里选定的流程图引擎一致：HTML 引擎（默认）写"HTML 流程/架构图（paper-figure-html 产出 .html + .pdf）"，DrawIO 引擎写"DrawIO 流程/架构图（paper-figure-drawio 产出 .drawio + .png/.pdf）"，总数行相应写 HTML= 或 DRAWIO=；下游两种标题都认。
- 用户关闭了数据分析与图表时，对应类别留空，但 BEGIN/END 标记必须存在。

## ⛔ 结束前必跑产出验证（通过时退出码 0，不通过时 1）

```bash
PASS=true
[ -f TOPIC_PLAN.md ] && SZ=$(wc -c < TOPIC_PLAN.md) || SZ=0
[ "$SZ" -ge 2048 ] && echo "✅ TOPIC_PLAN.md ($SZ bytes)" || { echo "❌ TOPIC_PLAN.md 缺失或过小 ($SZ bytes)：用 Write 工具补全，不要 end_turn"; PASS=false; }
FIRST=$(head -1 TOPIC_PLAN.md 2>/dev/null | tr -d '\r')
H1=$(grep -c '^# ' TOPIC_PLAN.md 2>/dev/null)
case "$FIRST" in '# '?*) [ "$H1" = 1 ] && echo "✅ 题目：${FIRST#\# }" || { echo "❌ 一级标题必须只有第一行这一个（现有 $H1 个）"; PASS=false; } ;; *) echo "❌ 第一行必须是 '# <论文题目>'"; PASS=false ;; esac
for sec in '## 研究问题' '## 数据获取计划' '## 变量定义' '## 研究假设' '## 论文结构' '## 图表预规划'; do
  grep -q "^$sec" TOPIC_PLAN.md 2>/dev/null || { echo "❌ 缺 '$sec' 一节"; PASS=false; }
done
K=$(bash _utils/count_subproblems.sh TOPIC_PLAN.md 2>/dev/null)
case "$K" in ''|*[!0-9]*) echo "⛔ 研究问题计数没跑成（_utils/count_subproblems.sh 缺失或出错）"; PASS=false; K=0 ;; esac
KH=$(grep -cE '^### *研究问题' TOPIC_PLAN.md 2>/dev/null)
if [ "$K" -ge 2 ] && [ "$K" -le 4 ] && [ "$K" = "$KH" ]; then
  echo "✅ 研究问题 $K 个"
else
  echo "❌ 研究问题数不对：计数脚本=$K，'### 研究问题N：' 标题=$KH（要 2–4 个且两者相等；其他标题行别带'问题一/任务一/Q1'字样）"; PASS=false
fi
if grep -q 'MH_STATS_CUSTOM_TITLE=1' CLAUDE.md 2>/dev/null; then
  if grep -q '^## 候选题目' TOPIC_PLAN.md; then echo "❌ 用户已自拟题目：不要列候选题目"; PASS=false; else echo "✅ 采用用户自拟题目"; fi
else
  NC=$(awk '/^## 候选题目/{f=1;next} /^## /{f=0} f && /^### *候选/{c++} END{print c+0}' TOPIC_PLAN.md)
  { [ "$NC" -ge 3 ] && [ "$NC" -le 5 ]; } || { echo "❌ '## 候选题目' 下应有 3–5 个 '### 候选 N：题目'（现 $NC 个）"; PASS=false; }
  python - <<'PY' || PASS=false
import re, sys
t = open('TOPIC_PLAN.md', encoding='utf-8').read().replace('\r\n', '\n')
h1 = re.search(r'^# (.+)$', t, re.M)
m = re.search(r'^\*\*(推荐|已选)：候选 ?([1-5])\*\*', t, re.M)
if not h1 or not m:
    print('❌ 缺一级标题或 "**推荐：候选 N**" 一行'); sys.exit(1)
c = re.search(r'^### *候选 ?%s[：:]\s*(.+)$' % m.group(2), t, re.M)
title = re.sub(r'[（(](推荐|已选)[)）]|\*\*', '', c.group(1)).strip() if c else ''
if title != h1.group(1).strip():
    print('❌ 第一行题目应与%s的候选 %s 一字不差：「%s」≠「%s」' % (m.group(1), m.group(2), h1.group(1).strip(), title)); sys.exit(1)
print('✅ 第一行题目 = %s的候选 %s' % (m.group(1), m.group(2)))
PY
fi
for f in PROBLEM_ANALYSIS.md MODELING_REPORT.md CAPABILITY_CHECKLIST.json; do
  [ -e "$f" ] && { echo "❌ 统计建模不产出 $f：本步误建的就删掉，不是本步建的就停止并报告"; PASS=false; }
done
if grep -q '<!-- BEGIN FIGURE_MANIFEST -->' TOPIC_PLAN.md 2>/dev/null && grep -q '<!-- END FIGURE_MANIFEST -->' TOPIC_PLAN.md 2>/dev/null; then
  MANI=$(awk '/<!-- BEGIN FIGURE_MANIFEST -->/,/<!-- END FIGURE_MANIFEST -->/' TOPIC_PLAN.md | tr -d '\r')
  BAD=$(printf '%s\n' "$MANI" | grep -E '^[[:space:]]*-[[:space:]]+' | grep -vE '^[[:space:]]*-[[:space:]]+(fig_|tikz_)')
  [ -z "$BAD" ] || { echo "❌ FIGURE_MANIFEST 有图名缺 fig_/tikz_ 前缀（会被下游漏掉）：$BAD"; PASS=false; }
  if grep -q '用户已禁用数据分析与图表生成' CLAUDE.md 2>/dev/null; then
    echo "（用户关闭了数据分析与图表：只要求 BEGIN/END 标记存在）"
  else
    for must in fig_roadmap fig_framework; do
      printf '%s\n' "$MANI" | grep -qE "^[[:space:]]*-[[:space:]]+$must([[:space:]]|$)" || { echo "❌ FIGURE_MANIFEST 缺必需的 $must"; PASS=false; }
    done
    NF=$(printf '%s\n' "$MANI" | grep -cE '^[[:space:]]*-[[:space:]]+fig_flow_q[0-9]+')
    if grep -q 'MH_FLOW_PER_PROBLEM=1' CLAUDE.md 2>/dev/null; then
      [ "$NF" = "$K" ] && echo "✅ 逐问流程图 $NF 张" || { echo "❌ 已开启逐问流程图：应有 $K 张 fig_flow_q1…q$K，现 $NF 张"; PASS=false; }
    else
      [ "$NF" = 0 ] || { echo "❌ 未开启逐问流程图：不要规划 fig_flow_q*（现 $NF 张）"; PASS=false; }
    fi
    ND=$(printf '%s\n' "$MANI" | awk '/^\*\*数据图/{f=1;next} /^\*\*/{f=0} f && /^[[:space:]]*-[[:space:]]+fig_/{c++} END{print c+0}')
    [ "$ND" -ge 1 ] && echo "✅ 数据图 $ND 张" || { echo "❌ FIGURE_MANIFEST 的数据图段是空的"; PASS=false; }
    BARE=$(awk '
      NR == FNR { if (match($0, /fig_[A-Za-z0-9_]+/)) { nm = substr($0, RSTART, RLENGTH); rest = $0; sub(/fig_[A-Za-z0-9_]+/, "", rest)
                  gsub(/[[:space:]`*_—–:：,，.。()（）\[\]-]/, "", rest); if (length(rest) >= 6) has[nm] = 1 }; next }
      /<!-- BEGIN FIGURE_MANIFEST -->/ { inblk = 1; next }
      /<!-- END FIGURE_MANIFEST -->/   { inblk = 0; next }
      inblk && /^[[:space:]]*-[[:space:]]+fig_/ { if (match($0, /fig_[A-Za-z0-9_]+/)) { nm = substr($0, RSTART, RLENGTH); if (!(nm in has)) print nm } }
    ' TOPIC_PLAN.md TOPIC_PLAN.md)
    [ -z "$BARE" ] || { echo "❌ 这些图在全文都没写图型/配方/用途（在'图表预规划'里补全）："; echo "$BARE" | sed 's/^/    · /'; PASS=false; }
  fi
else
  echo "❌ 缺 FIGURE_MANIFEST 区块（BEGIN/END 标记必须存在）"; PASS=false
fi
# 图表规划按统计图表套餐核对（后台完成判定跑同一个检查）：方法套餐必选图、进阶图型占比、配方编号与重复、数据图与正文表格数量（省市数据没规划地图只提示）
python _utils/stats_coherence_check.py --stage plan; SP=$?
[ -f _utils/stats_coherence_check.py ] || SP=127
case "$SP" in
  0) echo "✅ 图表规划满足统计图表套餐、进阶图与数量要求" ;;
  1) echo "❌ 图表规划缺项（见上方 FAIL 行）：在'图表预规划'（含表格清单）和 FIGURE_MANIFEST 里补图补表"; PASS=false ;;
  *) echo "⛔ 图表规划检查没跑成（$SP）：如实报告，不当作通过"; PASS=false ;;
esac
if [ "$PASS" != true ]; then
  echo "⛔ 验证未通过：修复后重跑本块，不要结束本步骤"
  exit 1
fi
echo "✅ 产出验证通过"
```

## 关键规则

- 题目要具体（不能太宽泛）；数据要可得或能按真实口径合理模拟；方法要规范（假设检验、模型诊断是评审重点）；创新点要明确；不能照搬已有论文。
- ⛔ 主输出文件只有 `TOPIC_PLAN.md`，不在根目录写别的报告；不产出 PROBLEM_ANALYSIS.md / MODELING_REPORT.md / 能力清单。
- ⛔ 规划里不写任何"已得到"的数值结果，数据只写计划与口径；用模拟数据的可能性如实写在数据获取计划里。
- ⛔ Markdown 中的 LaTeX 公式：`$$` 块级公式单独成行且前后空行，行内用 `$...$`，多行环境用块级，避免 `\text{}` 包裹中文。
