# 从原始量到能复核的视觉论证

用户只需要总控入口。以下是作者的工作，勿要求用户写参数、选库或操作命令。

## 看懂再选

1. **盲读数据字典**。用一句问句说清读者要做的判断。标明一行是什么、单位、独立个体、重复观测、可行域与不能用于选择的数据。先写一个最可能推翻预期的情形。没有证据先提问题。
2. **让两种解释竞争**。先计算一个朴素读数，再找到它会隐去的冲突。例如分组与合并、分子与比例、局部与总体、平均误差与实际损失、模型允许和现实可行。先按相同分母重算，再有意改变一项条件。核实变化是数据、口径还是模型假设带来的。若没有逆转，照实展示稳定性。不要翻看最终留出集来挑模型、切点或故事。
3. **从等式或约束推图**。写出“什么情况下读者会改变判断”。选坐标让它成为能直接读的线、区域、重合、顺序或残差。用共同单位、刻度、样本标识或临界值把不同视角连起来。优先标明能改变判断的具体案例，保留不利样本。能让读者直接完成比较的单图优先。一般的柱图、图库样图、原量表格都要作为备选，逐一说清会丢什么。若一句话足够，建议删图。
4. **再做设计**。用 `figure studio menu` 的 `original_examples` 读取两个合成范例。第一幅可沿同一菱形从约束走到剖面，再读出动作切换。第二幅把比值的恒等式变成几何分界，最后给分层分母。这两种推理都可以改造或放弃。自己的研究可能只需一条不变量、一对反例或一段缺口。禁止借用样图数值、硬套三联板、给离散点补出虚假的连续边界，或只画推荐列表第一项。
5. **纸面验证**。对每个面板问“遮住它会失去哪条证据”。删掉重复装饰，主发现使用最强对比，背景数据退后。空白表达不可识别须有图例，别让人理解成零。图中文字用研究对象和自然单位，解释性长句写进图注。去色后还能读出例外、关键分界和方向。看不到实际图片就保留未审状态。

## 如何读咨询结果

把数据字典里的行单位、显式分组、配对顺序、权重、时间和比较口径放在一次咨询中。不得删掉分组以换取一个能用的模板。先读 `discovery` 的角色覆盖数、状态、下一步和 `support_checks`，再读 `inventions`。这是对照思路的数量，与交付张数无关。

- `confirm_roles` 表示一项结构假说。先按数据字典或生成公式核对 `evidence.matches`。即使 `confirm_roles` 提供了唯一候选也不自动采用。确认后补齐端点再 consult；若确定仅为相邻观测，设 `brief.row_kind="observations"` 重询。无法判定时只问能决定语义的问题。
- `need_roles` 或 `check_inputs` 先补依据，逐项排查类型、单位与范围。`insufficient_evidence` 说明当前检验没有揭示可用对照。回到研究定义，尝试从已确认的恒等式、守恒关系或可行域推导，不能将无证据写成无差异。仅有少数常数时优先正文或表格。
- `measured` 只表示程序算出了描述量。按 `question` 对照原问题和指定区间，读 `limits`、`blueprint` 和 `falsifier`，再决定采用、组合或放弃。例如组内权重须以本组为分母，配对必须保留不完整数，时间交集不能补零。`calendar_contrast` 用对称整年窗口作探索，用户指定分期时须按指定口径另算。禁止通过反复换组、换窗、删点美化发现。
- 本地原创函数可以用 `s.studies["方案 ID"]["evidence"]` 直接读本次剖析的数值和支持范围。每个函数收到独立副本，未经确认的假说不在其中。条件剖面 `primary.blocks` 给出各组实际左右界、中位位置、四分位和 n，`sensitivity` 可能为空。组间对照读取 `by_group` 或 `by_pair` 并先核对差的方向。即使复用数值，仍须用另一种算法复核关键读数，在 `s.facts` 和图注写清实际绘制的口径。把实验脚本、表、依赖和输入一起交付。
- 预先确定读者要在哪个量上做哪项判断。让一项挑战性复核实际出现在图或图注中，例如删去最大权重对象、改变支持集、给出相反方向的个体。若变化很小，明确显示稳定程度。按用户问题选取有效的检验，别为了复现咨询清单挤满画布。

### 核对对照有没有回答原问题

- 同一批对象上有多种同尺度方案时，宽表用 pair 声明每行唯一键、columns 列明可比量、units 逐列给出相同单位。paired_contributions 对比行内次序与累计差，保留差值两端的原键。先按字典确认对象可加性和指标方向，最大值未必最优。不同指标同单位也可能不可比。长表才用 pair、group、y 和事先确定的 order。不要让自动相关矩阵替代问题所需的差值。
- MCP 若返回 evidence_pages，按页取全需要的明细。计划编号绑定完整数据，同一输入翻页后应一致。不得把单页当全表，完整咨询可通过本地 CLI 或脚本读取。

- 沿同一有序坐标比较多个对象，提供 x、y 与 group。ordered_variation 分开记录全程范围、典型步长、局部极值及其原始位置。核对 positions 对应的单位和采样密度。若每个位置有重复，不应按文件行号擅自排序。
- frequency_magnitude 将每组相对共同参照的均值差拆成两侧频率与各自幅度。正、负、零分别计数。优先给出题设 threshold、sense 和 threshold_source。零和合并中位数仅是探索性算术参照。严格越界读取 above 或 below，不能用含等号的达标率代替。检查分母是否已排除了未报告的对象。
- 距离或间隔问题用 time（或有序位置 x）和 y。将题面给出的每个距离原样放入 offsets 正整数数组。日期需声明 cadence，数值刻度须为该单位的整数索引。按坐标相差指定距离配对，允许跨过空档比较端点，不能据此推断缺口内过程。按数值窗口比较时逐窗 consult，顶层 scope 写成 {"column":"坐标列","between":[下界,上界]}，先取含首尾窗口，再匹配两端。全表另算，勿合并窗口均值。相等和极值样本超过六对时示例有截断标志，回查原表取全。仅指定 cadence 时返回的二倍尺度是探索对照，绝不能代替指定距离。
- 时间判据建议同时声明 time、y、threshold、sense、threshold_source 和字典确认的 cadence（year、quarter、month、week、day 或 hour）。persistence 以日历期为单位，不跨未记录期、空值或未达标期。observed_labels 只表示坐标间距相符。核对采样时钟、样本截断、并列数和相邻不满足的记录。若原问题只问持续性，别让额外的周期分析转移焦点。
- 对于计算型问题，逐个检查用户要求的量是否确实出现在 evidence，记录不对应之处。缺原始量时先按题意制作可复算的派生表，用 derivation、dependencies 保留依据，再 consult。图上区分固定口径和探索比较。不要用数组非空来判成功。
- accept 返回的 review_fields 携带精确的 purpose、chart、data、code 等。登记时复用这些字段，另补实绘列、单位、实际观察和替代比较。仍须逐图复核。

## 直接可用的独立作图流程

用 `mma figure studio consult --workspace . --payload ask.json --json` 或 MCP 同名操作。`inspect` 只查风格、参考图和数据条件。`recommend` 只检索配方。读取真实表和提炼论证请用 `consult`。独立任务在用户确认或授权后加 `standalone`，不会初始化竞赛。已有项目删去 `standalone` 和 `preferences`，复用开工单。不要在有竞赛计划的目录伪装独立任务。

```json
{"figure":"fig_study","data":"measure.csv","standalone":{"variants":1,"types":["auto"]},
 "preferences":{"figure_language":"zh","figure_style":"soft_grid","figure_palette":"ocean","figure_format":"pdf_and_png"},
 "brief":{"goal":"响应时间的离散度随负载如何变化？","x":"load","y":"duration","width_mm":155}}
```

- 一个文件混有原始、汇总、复算、训练与留出行时先分表，或加顶层 `"scope":{"column":"split","equals":"dev"}`。对照 `population` 核对入选/排除数。源表另有转换，提交 `derivation`，将上游表和转换程序的工作区相对路径列入顶层 `dependencies`。脚本独立重算，应只使用允许的输入。变更上游必须重新咨询。
- `brief` 依据真实语义补列名。用 `x,y,response` 指两个自变量和响应，用 `y,denominator,numerator` 指比值、分母和原始分子，用 `weight,y` 表示行权重和被加权值。`threshold` 需配 `sense`（`<=` 或 `>=`）、`threshold_source`，来源应早于结果。多目标 `directions` 依 x、y 次序。不要把编号当数值轴。其他角色见[制图实操](figure-studio.md)。
- 先读 `support_checks` 与 `inventions` 的定量线索、构图推导、推翻条件与限制。和 `findings`、`risks` 一起复算。空列表仅表示自动方法缺少依据，仍按研究机理自主设计。`eligible` 只管内置渲染器。`custom` 不是可传给 render 的图型。不得因内置容易运行而放弃必要的研究对照。
- 选择原创时，在工作区保存可重放的本地 Python 脚本，例如 `code/plot_fig_study.py`。下方给出调用约定，`paint` 由作者据本题实现。请求保存实际确认的 `plan_id`，不要每次运行自动更新。若有额外问题，用 `resolutions` 按问题原文逐一说明核对结果，须确认的风险在 `brief.acknowledge_risks` 逐个填代码并重做 consult。内置图不适用本身不需要豁免。

```python
import json
from pathlib import Path
from mathagent_kit import author, geometry as g
root = Path(__file__).resolve().parents[1]
request = json.loads((root / "confirmed.json").read_text(encoding="utf-8-sig"))
# confirmed.json 在 ask.json 基础上加 plan_id、confirmed=true、rationale 和
# argument 对象，其中 contrast 写普通方案遗漏什么，construction 写如何从
# 约束推导几何表达，falsifier 写独立复算方法与反例。分开写，逐项回答。

def paint(s, frame):
    # 以下是接口示意。每项坐标、证据和布局均须由本次数据推导。
    s.canvas(88)                                 # 高度 mm，宽度 s.w 取确认值
    ax = s.axis(18, 12, s.w - 24, 61)           # 左、上、宽、高，以 mm 计
    x, y = s.b["x"], s.b["y"]
    # 仅演示已确认等权、需要观察局部离散度的数据。决策边界等需另行推导。
    cuts = frame[x].quantile([0, .2, .4, .6, .8, 1]).unique()
    if len(cuts) < 3:
        raise ValueError("不同取值不足，重新判断研究问题")
    s.facts["profile"] = g.profile(s, ax, frame[x], frame[y], cuts,
                                    xlabel=s.label(x), ylabel=s.label(y))
    s.notes.append("菱形为中位数，纵线为四分位间距，分箱按横轴样本分位点。")

if __name__ == "__main__":
    proof = author.draw(root, request, script=__file__, designs={"分位剖面与支持度":paint})
    print(json.dumps(proof, ensure_ascii=False))
```

`designs` 按确认顺序为每个图型提供不同函数。不用内置 ID 冒充新方案。每个函数只在 `s.canvas` 上作画，导出、诊断和修正自动完成。`s.full` 为假时只允许一个数据面板。用户指定了配方、图型、颜色映射或参考风格，需逐项对照，不合适先沟通。不要给 MCP 传代码执行。保留脚本和确认输入。`s.facts` 中应有实际有限数值。精确分数可以另存字符串，同时记录未显示舍入前的数值用于复算。

Windows 便携 Python 可能隔离脚本的同级模块。若复算程序拆为多个文件，先确认同目录辅助模块为本任务自编，在导入前用 `sys.path.append(str(Path(__file__).resolve().parent))` 显式加入脚本目录，并把辅助脚本列入 `dependencies`。勿改解释器的 `._pth` 或全局环境。到新的空目录实际重跑，核对源表与输出哈希。

一行若代表一个区段，明确提供 `x`、`x_end`、`y`、`y_end` 四列作为左、右位置及各自的段内单侧值。同一端点两侧可能不同，边界实际取哪一侧须按研究条件核实。只允许一条函数且区段不重叠。不要把端点当独立个体。日期表若存在缺口，用 `support_checks` 分辨表内空值与整行缺失。

### 可组合的几何工具

- `g.envelope({"甲": (a,b), "乙": (c,d)}, (lo,hi), sense="min")` 给出全域可行、单位一致的仿射目标 a+bx 等的精确优选区间和并列点。`g.plot_envelope(s, ax, env, xlabel=..., ylabel=...)` 后自行加图例。非线性或有约束时先独立求根并验证可行性，再用 `g.regions([(lo,hi,"选项")], (xmin,xmax))` 编码开区间。未观测区域留白，端点另行说明。
- `g.decision_strip(s, ax, {"情景":env}, xlabel=...)` 沿同一横轴比较何时改变动作。`g.profile(s, ax, x, y, edges, xlabel=..., ylabel=..., min_n=3)` 画等权行的条件中位数与中间 50% 范围，不等于置信区间。按实际边界分箱，报告 `outside`、`nonfinite` 与 `unlabelled`，检查改箱后的结论。
- 定好坐标范围后用 `g.witness(s, [(ax,x,y),(ax2,u,v)], tag="A")` 在两个坐标系标明同一对象。须先按 ID 对齐。工具返回的事实可放入 `s.facts`。超出这些几何时直接用 Matplotlib 写新的表达。

实际查看 `reviews` 各项 `files.png` 和 `files.gray`。按[读图与落版](figure-studio.md)完成 `accept`。独立多稿先给用户看全部校样并等选择，accept 附从 1 起的 `choice`，只导出选中稿。已有竞赛项目按原 `pick-variant` 流程。脚本、依赖、审阅文件或数据变化必须重新核验。独立任务通过 accept 后也可用 `figure review` 登记实际依据，无需初始化竞赛。交付成图、脚本、确认输入、数据处理说明、数值与局限。
