# 从研究问题到纸面实图

核心图应让读者在一页里核对判断。拿掉其中一个面板，读者会失去哪条证据？如果没有损失，就删去该面板。只有几个汇总值时，应把短句和表格列入比较。若用户已指定图型，提出替代建议并等用户决定。

## 开工前，先让用户看见选择

1. 读取已有计划。新任务用 MCP `figure_studio` 的 `action="menu"`，或 `mma figure studio menu --json`。把返回的版式图和全套色卡展示给用户。按问题挑选能解释不同关系的真实合成样图，逐一说明看哪里。用 `browse_figure_gallery(section="designs",include_images=true)` 分页查看，其余配方、图示、期刊设置仍可从原图库检索。无图片显示能力时给出本地文件路径并说明限制。
2. 先询问读者要做的判断、必要的反例、对象和单位、数据来源、印刷栏宽、语言、是否允许多面板、灰印、目标格式和正文位置。核实配色、组别顺序、主题、参考图、要展示几版及谁来定稿。用户可集中接受建议。尚未见到数据的条件先记为待核实。
3. 有参考图时，调用 `inspect_visual(reference_image=本地路径)`。实际打开参考图，区分留白、构图、字阶、线型和颜色。`reference` 返回宽高比、墨迹边距、近似色卡和几何线索。核对希望保留与舍弃的元素。用户允许时，把 `selection` 中的建议传给 `sample` 做视觉对照。避免把布景色当作系列色，不得搬用参考图的数值或结论。
4. 用同一组模拟数据试色。仅在用户希望比较时换另一套参数。`sample` 会将标记过的示例 PNG 写入临时目录，不读取任务表，不创建项目，不占结果候选名额。返回的 `theme` 展示实际参数。浅色细线、色觉差异和灰印风险需要换色或补形状、线型、直接标签。确定选择后写回开工确认单。

`mma figure studio sample --payload style.json` 的输入示例

```json
{"design":"trajectory","width_mm":155,"preferences":{"figure_language":"zh","figure_style":"soft_grid","figure_palette":"custom","figure_colors":["#146783","#D96033","#23866D"]}}
```

支持六个学术版式族与 nature。学术版式的 `figure_style_custom` 可调边框、网格、字号、背景、线宽、图例。nature 只调网格和线宽。`single_panel_only` 禁用拼图。系列跨图保持同色时，按组名设置 `brief.color_order`，从 0 开始为全稿各类别指定固定且不重复的色板位置。先核实每个系列都能取得可辨颜色。

## 逐图确认

例如将以下内容并入问卷。`variants` 是总数，包含最终采用的一种。未指定的图只画一个版本。允许用 `["auto"]` 保留数据就绪后再决定的空间。用户指定类型时按选择顺序执行，不能改名偷换方案。多个输出格式不增加候选数。

```json
{
  "figures": {
    "fig_error": {
      "purpose":"不同预测水平的偏差方向和幅度是否一致？",
      "variants":1, "types":["calibration"],
      "paper_location":"独立验证", "data_source":"data/holdout.csv",
      "data_profile":{"kind":"regression","has_truth":true},
      "brief":{"predicted":"pred","actual":"obs","width_mm":135,
               "labels":{"pred":"预测得分"},"units":{"obs":"分","pred":"分"}}
    }
  }
}
```

用户已授权按条件自动决定时，照确认的条件执行。出现超范围需求、结论可能因分组、单位、筛选或尺度改变时暂停核实。试色完成并不代表任务已确认。

## 在真实表上比较表达

`mma figure studio consult --workspace . --payload proposal.json` 的输入可以只含 `{"figure":"fig_error","data":"data/holdout.csv"}`。给出工作区相对路径。未初始化的独立咨询可在 `brief` 中填 `goal` 与列角色并提供 `preferences`。独立制图请加 `standalone`，按[原创图推导与实绘](original-figures.md)走 author.draw 或 render 和 accept。已有竞赛项目按确认规格执行。计划引用原表而实际使用转换表时，附上可复现的 `derivation`，核实后在登记时保持一致。

先审查 `discovery`、`support_checks` 和 `inventions`，再读取 `findings`、`cautions`、`excluded`、`questions` 和 `candidates`。优先展示能改变判断的对比，包括模板外的设计。回答每项方案的可读发现、额外信息、可疑假设和放弃条件。候选缩略图仍是合成数据。只有 `eligible` 的设计可交内置引擎。看到 `review_required` 就先解决实际问题。`acknowledge_risks` 只列已核实的具体代码，例如确认总体汇总后才写 `["pooled/site"]`。若要解释站点差异，应保留分层。

| 设计 | 实际列角色 | 要让读者核对的差异 |
|---|---|---|
| joint | x、y，可选 group | 组内外关系、范围交叠或按自变量分组后的条件分布。圈标坐标重合，不是分类误差 |
| calibration | actual、predicted | 回归残差取实测减预测，同时看绝对误差。二分类概率校准另画实际频率和分箱支持度 |
| seasonality | time 为周期编号，x 为周期内序号，y 为值，月度设 monthly 为真 | 偏离同位置均值的峰值与持续期。交代参照期和缺口，不能用未来资料建立预测基准 |
| trajectory | time、y，可选 group | 时点与相邻增量。保持真实间距，不跨缺测补线，不把差分当成速率 |
| distribution | y，可选 group | 实际点位、尾部与累计分布，小样本不平滑 |
| paired | pair、group、y、order | 有效配对、个体反向变化，按顺序解释差值 |
| frontier | x、y、directions 如 ["max","min"] | 可行观测间的支配与重复水平波动。含不可行点时单独分层定制，不可把阶梯插值当作可行方案 |
| interval | x、y、lower、upper、interval_kind | 位置、区间宽度和区间定义。分位区间与统计置信区间不同 |
| matrix | columns | 对应变量对的系数与有效样本数，需检查多重探索、异常值与非线性 |

当 `bin_sensitivity` 有多组结果时，报告箱数改变后是否仍有局部转折、端点差异及最宽组是否稳定。`denominator` 与横轴相同时检查原始分子。分面、权重、特殊约束与超出内置设计的研究问题走定制路线。附带权重的探索描述按原始行统计，不能据此报告加权估计。

## 实绘与重画

- 每步 CLI 为 `mma figure studio 操作名 --workspace . --payload 文件名`。MCP 为 `figure_studio(action=操作名,workspace=路径,payload=同一个对象,include_images=true)`。浏览的图片数量有限，余下各图按返回的路径查看。
- 对真实 CSV 或 TSV，向 `render` 传回原咨询输入，加上 `plan_id`、`choices`、`confirmed:true` 和实际的 `rationale`。确认没有变更后才操作。图表先进入 `.mh/studio/` 的独立目录。数据或计划改变重新咨询。
- 自主设计时先做小草图，标明每个变量的视觉通道、共用的尺度与零点、阈值来源、主次面板的连接方式。能用剖面读出变化率或阈值时，优先于遮挡的立体表面。选用局部放大需在全图标记区域，样本不足的区域必须留白。模型假设、反例和可行动作可以共用一个临界点。以 `benchmarks/figure_design/response.py` 的二维风险面和 `denominator.py` 的分母分解为例，须用当前任务数据重新推导，不照抄结论。
- 用 `plates.theme_for` 取得已确认主题。`plates.drawing` 内以 `plates.Sheet` 的毫米坐标排版。自定义脚本留在工作区 `code/`。`optics.finish` 回读实际 PDF 和灰度图，尝试有限次修正，留下每次的问题和改动，保留更好的结果。它不会替你调整统计口径。以下是自定义脚本的结构，`paint` 是作者编写的实际绘制函数。

```python
from mathagent_kit import plates, optics

def compose(frame, answers, workspace, width_mm, stem, paint):
    theme = plates.theme_for(answers, width_mm, workspace=workspace)
    with plates.drawing(theme):
        sheet = plates.Sheet({}, theme)
        canvas = sheet.canvas(100)
        paint(sheet, frame)
        return optics.finish(canvas, stem, width_mm=width_mm, dpi=400)
```

- 以下 proof 仅适用于已初始化竞赛中外部绘图程序的成稿。author.draw 已生成回执，不再重复 proof。自定义稿先按约定格式导出。多方案由用户先选，再用 `proof` 核实 `figures/图名.pdf` 或 PNG，载荷含 `figure` 和 `width_mm`。对已有成图只做诊断，必须回源修改。SVG 另行打开检查。Word 使用 PNG，无法直接提取位图字号。内置多方案先逐版读图，`accept` 后在对话展示所有版本，再由用户 `pick-variant`。任何情形都不代选。

## 读图和落版回读

逐一打开原宽彩色与灰度校样。先遮住正文，从图里读出关键数值和反例，再与源表复算。检查极端点、零值、分母、重复点、缺测、量纲、图例、轴限、对比度、有效印刷字号和多栏留白。图太空时检查是否缺必要对照，拥挤时删除冗余、移图例或拆分。非美观性问题应回到模型和数据核验。未看到实图、错误未消除或缺用户选择时保持待审。

`accept` 使用 `figure`、`receipt`、`proof_id` 与逐稿的 `observations` 数组。每一项都要独立填写 `readout`（图上读到什么）、`grayscale`（脱色后如何辨认）、`value`（换成单值或表格会漏什么）和 `limits`（不能推断什么）。修改已批准稿时用 `replaces` 指明旧 proof_id 并重走流程。已有竞赛项目或已用 standalone 通过 accept 的独立任务可用 `mma figure review` 或 `manage_evidence(action="figure_review")` 登记图名、实际设计 ID、表、列、脚本、单位、目的、发现、替代比较与读图依据。内置脚本路径为 `code/plot_图名.py`。

编译为 PDF 后用 `page` 回读实际页面，举例 `{"figure":"fig_error","paper":"paper/main.pdf","page":4,"box_mm":[30,65,165,146]}`。页码从 1 开始，矩形按页面左上角起算，四个值为图框左、上、右、下边界的毫米数。提供实际放置框，保留画布边缘，不含图注。核对实页和灰印，确认文字可辨、没有切边、缩放或正文压入，结合正文和图注复查。仅有 PNG 的自定义稿需提供同版单页 PDF 才能做自动对照。源图或论文重编后重新检查。机器无法凭四段文字证明真实读图，也无法替评委判定论证强弱。

## 证据先于图型

menu 返回九类 roles，可只用其中一项。先问一幅图能改变哪一个读者判断。用 consult 的 evidence 查看源表摘要、真实记录范围和可选建议。建议不等于测量结论。检查角色与单位后补到 brief.evidence，重新 consult，确认后才画图。选择 figure_roles=evidence_first 或已指定证据的图必须逐项写清。keys 是在当前范围唯一标识观测的原表列，合并后应能回到原行。

```json
{
  "role":"validation", "keys":["site","time"],
  "comparison":"同一站点同一时刻的两种预测误差",
  "baseline":"只使用前一周期实测值",
  "unit":"绝对误差，单位与原观测相同",
  "denominator":"两方法都有预测且存在真值的站点时刻对",
  "applies":"在发布预测时已知的站点，按时间留出",
  "falsifier":"优势集中于观测最密的一个站点",
  "change":"将权重从每记录相等改为每站点相等，比较方向"
}
```

建议先看原始支持范围，给最简单的判断，找最能推翻它的观测，再只改一个条件。没有增量就删去面板。跨情景同量保持同尺度，黑白下仍靠位置、线型、形状或直接标注读数。登记图表时使用一致的 unit，并把 keys 纳入列清单。重新生成数据后重新咨询。

visual_profile 的 no_in_figure_suptitle 在中文国赛默认打开。标题放在题注，多面板只保留 (a) 加至多八字。内置图移出的完整内容保存在 caption_notes，编写正文时核对。grid_2x2 可选 warn、avoid、allow，优先一主两辅或横向并列。minimum_gap_pt 指印刷点。column_mm 只收窄，不放大赛制版心。先按实际尺寸排版，编译后再检查正文内的阅读效果。自绘图不要用 fig.text 绕开标题限制，目视核对色条、双轴、旋转刻度和裁切。
