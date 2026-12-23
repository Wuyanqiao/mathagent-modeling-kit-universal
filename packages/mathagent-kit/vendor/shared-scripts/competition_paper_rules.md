# 竞赛论文写作规则（从 writing_rules.md 迁出）

> 只给竞赛写作技能读：数模国赛、华为杯、MathorCup、统计建模、美赛等。
> 内容是 2026-10-11 从 `writing_rules.md` 原样迁出的竞赛段落，规则本身一个字没改。
> 共用的图文交织、图片嵌入、LaTeX 约束、续写、要点卡、去 AI 润色、参考文献流程仍在 `writing_rules.md`，两份都要读；两份冲突时，竞赛论文以本文件为准。
> 学术论文不读本文件，学术写法在工作区的 `WRITING_GUIDE.md`。

## 检查职责（原文件头）

检查职责与失败分类以 `quality_gate_contract.md` 为准。写作建议不是机械验收阈值；
示例中的段长、行数、比例和样式不能单独触发付费返修。竞赛 PDF 写作只做轻量源码收口，
最终数据、文风与版面检查由编译步骤统一执行；Word 在其导出流程完成版面检查。

## 摘要与标题（原 <abstract_requirements> 的竞赛部分）

### Chinese papers
- Non-competition theses follow their institution/template. Mathematical-modeling competition abstracts use the single contract in `abstract_writing_contract.md`: standard Chinese/CUMCM has a **600--800 hard range, a 680--760 generation target, and exactly one physical page**; the rendered abstract-to-keywords span should use at least 80% of the safe printable height. Statistics modeling is 500--700 characters.
- Content chain: 研究背景与意义 → 现有方法的不足 → 本文提出的方法 → 数据来源与处理 → 关键发现（must have specific numbers like 精度、R²、p值） → 应用价值
- English abstract: 350-500 words, faithful translation of Chinese abstract. Same principle — fit on one page with a small margin, do not overflow
- The abstract is the soul of the paper — reviewers read it first. It must be thorough, never just 2-3 paragraphs

**⛔ 论文标题规则：**
- 标题不能太简单笼统（如"车辆路径规划问题研究"）。必须体现具体的研究方法和创新点
- 不要用副标题（不要用"——"分隔的两段式标题），一句话说清楚
- 数模竞赛标题格式：一句话包含 `研究对象 + 核心方法/模型 + 研究视角`。例如：
  - ✗ "物流配送优化" → ✓ "基于改进遗传算法的冷链物流多目标配送路径优化研究"
  - ✗ "疫情传播模型" → ✓ "考虑人口流动与疫苗接种的新冠疫情 SEIR 改进传播模型"
  - ✗ "机器人竞技策略" → ✓ "基于多目标动力学建模与博弈决策的人形机器人竞技策略优化研究"
  - ✗ "数据分析" → ✓ "基于多期双重差分与空间杜宾模型的数据要素市场化配置效应研究"
- 标题应在建模求解/数据分析完成后，根据实际使用的方法和发现来拟定，不要在规划阶段就定死
- 标题长度：中文 15-30 字，简洁有力，不要超过 35 字

**⛔ 摘要页排版规则（中文论文）：**
- 摘要必须在封面之后、正文之前。数学建模论文统一不生成正文目录、插图目录或表格目录（例外两个：统计建模按参赛须知保留模板自带的目录与表格和插图清单；MathorCup 春季赛和大数据竞赛官方要求第二页为目录页，保留模板里的目录那一行）；
  不使用 `\tableofcontents`、`\listoffigures` 或 `\listoftables`，摘要结束后直接进入正文（上面两个例外照模板保留）。

**⛔ 防空白页规则（竞赛补充；通用的几条仍在 writing_rules.md）：**
- 数学建模论文摘要结束后可按模板自然换页，但不得生成目录，也不得再插入“目录后分页”（统计建模与 MathorCup 的目录由模板自带，照模板排）

- **⛔ 摘要必须分段，不要写成一整段。** 按论文类型分段：

  **数模竞赛（cumcm/huawei/mathorcup/apmcm）：**
  - 第 1 段：研究背景与问题概述（1-2 句，与 abstract_writing_contract.md 一致）
  - 第 2 段：针对问题一，方法+模型+关键数值结果
  - 第 3 段：针对问题二，方法+模型+关键数值结果
  - 第 4 段：针对问题三，方法+模型+关键数值结果
  - 第 5 段：模型推广、灵敏度分析、优缺点（1-2 句）
  - 每个子问题必须单独成段，不能把所有问题挤在一段里

  **统计建模大赛（工作区说明含 MH_STATS_MODE=1）：** 以 comp-paper-zh 统计建模段为准——500–700 字；可先用 1–2 句交代背景与数据（使用模拟数据须写明），随后每个研究问题单独一段，以"针对研究问题一"开头，写方法与关键数值结果；最后 1–2 句写总体结论与创新点（官方须知：摘要包括研究目的、方法、结果、结论、创新点）。下面的"学术论文"四段式不适用于统计建模大赛。
- 每段之间用 LaTeX 空行分隔（不要用 `\\` 或 `\vspace`）

### Competition papers (数模竞赛)
- Chinese/CUMCM abstract: 600-800 characters (aim for 680-760), every sub-problem must have specific numerical results, and the compiled abstract plus keywords must stay on one physical page without looking visibly sparse
- Summary Sheet (MCM/ICM): 300-400 words (aim for 330-380), self-contained with specific numbers, one full page

## 版面（原 <page_filling> 末句）

摘要独立遵守当前赛事单页及丰满度要求。

## 模型假设、符号说明与封面（原 <latex_constraints> 的竞赛部分）

- **⛔ 模型假设只使用小幅 `\needspace{8\baselineskip}`；符号说明不使用 `\needspace` 或 `\clearpage`**——compile_utils.sh 自动处理：
  - 模型假设：只防止标题孤悬页底，不把大半页推空
  - 符号说明：使用 `longtable` 自然跨页，章节只保留一句引导，表后不写尾段
  - 不要手动加 `\clearpage` 或 `\needspace`，compile_utils.sh 会自动处理
- **⛔ 模型假设是“现实简化”，不是参数表、方法表或运行报告**：
  - 数量按需，通常 4--6 条，不为凑数而写；给出假设及必要理由，不以条数或句数判错。
  - 建议编号使用短标签“（1）（2）……”；长标签先检查是否实际挤压，不能仅凭样式判错。
  - 参数范围移到参数说明；Pareto/加权/求解器移到模型与求解；结果与误差移到结果讨论
  - 禁止“可切换参数、对应开关、无需重写逻辑、审计状态、质量门”等内部工程表述
  - 题面已知事实、变量定义和子问题分工不是假设，不要重复包装
- **⛔ 封面信息不要用 tabular + `\cline`。** 封面的学校、队员、指导老师等信息用 `\makebox` 或 `\underline{\hspace{}}` 排版，不要用 tabular 表格。`\cline{2-2}` 在封面上会被渲染成文本 "cline2-2"。正确做法：
  ```latex
  参赛学校：\underline{\makebox[8cm][c]{[学校名称]}} \\[0.8em]
  参赛队员：\underline{\makebox[8cm][c]{[队员姓名]}} \\[0.8em]
  ```

## 竞赛论文沿用的原写法（writing_rules.md 里已改成学术口径的几句，竞赛论文照旧）

- 原 <latex_constraints>，正文禁用列表那一条（竞赛论文的模型假设可以用编号）：
- **⛔ 正文中禁止使用 `\begin{itemize}` 和 `\begin{enumerate}` 列表。** 黑点/编号列表是最典型的 AI 写作痕迹。学术论文正文必须用连贯的段落叙述。例外：模型假设（可用编号）、附录、算法步骤描述。
  - ✅ 正确：将每个要点展开为完整段落，用"首先...其次...此外..."等过渡词连接，或用"（1）...（2）...（3）..."行内编号
- 原 <figure_embedding>，TikZ 图的放法：
- 模型架构图/求解流程图/几何示意图 → method/model chapter (geometry → the relevant sub-problem section)
- 原 <de_ai_polish>：
- **⛔ `\begin{itemize}` / `\begin{enumerate}` in body text** — the #1 AI writing tell. Convert every bullet list to flowing paragraphs. Use "首先...其次...最后..." or "（1）...（2）...（3）..." inline numbering instead.
- "如表X所示" 后面没有分析 — 必须跟 2-3 句解读

## 竞赛示例（原 <figure_text_interleaving> 里的示例）

### Pattern (Chinese example)

```latex
为了分析各子问题的求解精度，我们将模型预测值与实际值进行对比，结果如图\ref{fig:compare}所示。

\begin{figure}[H]
  \centering
  \includegraphics[width=0.9\linewidth]{../figures/fig_compare.pdf}
  \caption{模型预测值与实际值对比}
  \label{fig:compare}
\end{figure}

从图\ref{fig:compare}可以看出，模型在问题一中的预测误差最小（RMSE=0.023），
而问题三由于数据稀疏性，误差相对较大（RMSE=0.156）。这表明模型对密集数据的
拟合能力较强，但在稀疏场景下仍有改进空间。

进一步地，我们对模型的关键参数进行灵敏度分析，结果见表\ref{tab:sensitivity}。

\begin{table}[H]
  \centering
  \caption{关键参数灵敏度分析}
  \label{tab:sensitivity}
  \begin{tabular}{lcc}
    \toprule
    参数 & 变化范围 & 目标函数变化 \\
    \midrule
    $\alpha$ & 0.1--0.9 & $<5\%$ \\
    $\beta$  & 0.01--0.5 & $<3\%$ \\
    \bottomrule
  \end{tabular}
\end{table}

表\ref{tab:sensitivity}显示，当参数$\alpha$从0.1变化到0.9时，目标函数值变化幅度
不超过5\%，说明模型对该参数不敏感，具有较好的鲁棒性。
```

### 组合图：竞赛专用场景

   - **多子问题最优方案并排**：每个子问题一张小图，整体看竞赛多问题的求解差异

### FIGURE_MANIFEST 示例（竞赛论文写法）

   **示例**（FIGURE_MANIFEST 写法，含本批新增 7 类典型）：
   - `fig_q2_residual_diag [4-panel] — 残差诊断（Q-Q / 残差-拟合 / 直方图 / 残差-时间）— basic #5 — 章节: 问题二模型验证`
   - `fig_q3_method_cmp [2-panel] — 算法对比（GA vs 模拟退火 收敛曲线 / 计算时间）— competition #1 — 章节: 问题三求解`
   - `fig_q1_data_dist [single] — 训练集 vs 测试集分布 — basic #7 雨云图 — 章节: 问题一数据探索`
   - `fig_train_curves [2-panel] — 训练曲线（Loss / Accuracy 共享 x=epoch）— basic #3 — 章节: 实验设置`
   - `fig_cls_eval [2-panel] — 分类评估（混淆矩阵 / ROC 曲线）— competition #10 + #14 — 章节: 模型评估`
   - `fig_eda_overview [4-panel] — EDA 概览（分布 / 缺失值 / 相关性 / 异常值）— basic #1 + #5 — 章节: 数据探索`
   - `fig_preproc_cmp [2-panel] — 预处理前后（原始分布 / Box-Cox 后分布）— basic #7 — 章节: 数据清洗`
   - `fig_space_time [2-panel] — 空间-时间联动（t=10 空间热图 / 选定点完整时序）— competition #8 — 章节: 问题二`
   - `fig_explain [2-panel] — 可解释性（特征重要性 / SHAP 摘要）— advanced #7 — 章节: 模型可解释性`
   - `fig_3d_views [3-panel] — 三维场多视角（俯视 / 侧视 / 等距）— competition #6 — 章节: 问题三可视化`

