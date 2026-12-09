---
name: comp-code
description: "数学建模竞赛编程实现。根据建模报告编写代码、执行计算、收集结果。Use when user says \"编程\", \"写代码\", \"code implementation\"."
argument-hint: [modeling-report-or-topic]
---

# 竞赛编程实现

> **Cross-Agent Compatibility Note (MathAgent Modeling Kit)**: Ensure the workspace was initialized via `mma init <dir> --preset <preset>` (or MCP `init_workspace`), which creates `data/`, populates `_utils/` & `_templates/`, and writes `.mh/writing_spec.json` (single source of truth for `fast_mode`, `bigdata`, `stats_mode`, `problem_scope`, `preset`, mirrored into `AGENTS.md`/`CLAUDE.md`). **Always run Python scripts via `mma python <script.py>`** (uses the bundled 254+ pkg scientific runtime); treat `data/` and `user_data/` interchangeably (prefer `data/` when populated). Ignore any legacy desktop-backend/Modex wording below (`TaskOutput`, `后台自动还原`); invoke kit commands via `mma <subcommand>` or the `mathagent-modeling` MCP tools.
>
> **建模求解与实验台账硬协议（Phase M1 / M3）**：① 优先复用工作区 `_utils/algorithms/` 下 32 个已验证纯 Python 核心算法（调用前先用 `mma model algo-spec <函数名>` 或 MCP `recommend_modeling_methods(mode="algorithm_spec", algo_ref=...)` 查看实时反射签名、精确 `return_keys` 与可运行示例，杜绝猜错字段名；大数据竞赛提交包仍遵守不依赖 `_utils/` 的独立封装规定）；② 严格遵循 **Baseline Gate → 残差/约束诊断 → Improved/Final 升级** 闭环：每跑完一次实验必须用 `mma exp log <qN> <baseline|improved|final|ablation|sensitivity> <method_id> --metrics '{...}' --code-file code/problemN.py --workspace .`（MCP `manage_experiments`）写入不可变台账 `EXPERIMENT_LEDGER.jsonl`，跑 `mma exp compare <qN>` 生成同口径对比表 `figures/problem_N_arena.json` 并用 `mma exp promote <run_id>` 晋升可行优胜模型；③ `mma gate code` 常规竞赛模式下 `baseline_arena_check` 与 SymPy `math_sanity_check` 均为 **HARD FAIL**（`fast_mode=1` 下 `baseline_arena_check` 降为 WARN），同时对所有 `L4` 参数完成敏感性扫描并在 `PARAMETER_SOURCES.json` 标记 `sensitivity_tested: true`。

根据建模报告编写代码并执行计算：**$ARGUMENTS**

## 补充说明：保留原流程，按证据防止无效返工

原有步骤、案例及检查清单保留。执行时以 `_utils/quality_gate_contract.md` 为准：
同一版本的验证证据可复用，不因多个报告名重复求解。缺标记、关键词、原样数字
或预期形状不等于错误；检查器故障先修检查器。有效硬约束与真实任务覆盖不能跳过。
原文“唯一方法/唯一修法”指保持数学合同，不禁止经说明的等价实现或数值稳定化；
改变目标、约束、题设数据或用户决定仍需确认。诊断条件不符合题设时应修条件并留依据。
机理、PDE、连续事件、反问题、可靠性阈值题额外按需读取
`_utils/mechanism_accuracy_addendum.md`，只选会影响当前答案的检查，不全量套用。
沿用建模报告中的适用风险和验证计划；首次缺少这部分时在现有逐问检查中补上，
记录“本问风险 → 题意依据 → 检查方法 → 实际证据路径/状态”。不用新增报告或
为填表重跑求解；空泛的“已通过”不能代替实际回代、误差或可行性证据。

该补充的 16.10—16.15 也覆盖离散调度、实验设计、光学近似及时间目标，不限于 PDE。
按本问机制执行已选的最小有效检查：从最终方案回放关键资源/时序，从实际轨迹重算
功率/时间窗，或将反演参数代回观测。重复出现同一风险不新开一轮求解。
先区分题设要求、已确认假设与经验提示；待确认/检查不可用不自动判模型错误。
局部任务只核授权问题，未授权的全局报告/合同不因这份补充被改写。

## ⛔⛔⛔ 任务规模警示（先读这段, 再读后面所有内容）

**这不是简单任务。** 数学建模竞赛的 comp-code 步骤要把建模报告里**每个**子问题落地成可跑的代码 + 真实结果。
子问题数量由 MODELING_REPORT.md 决定（一问也可能, 多问也可能）, 不是固定的。

⛔ **判断你是否真的做完了**, 在 `end_turn` 之前自问：
1. MODELING_REPORT.md 里有几问？你是不是真的为每问都写了独立的 .py？
2. `figures/` 下是不是每问都有对应的 `problem_*_results.json` 且文件非空？
3. RESULTS.md 是不是已经存在, 包含每问的方法和数值结果？
4. 跑过完成铁律最后那段 bash 验证脚本了吗？

**任何一项答 "否" → 不得声称完成。** 在剩余预算内补缺；达到明确的求解/返修预算后，保存已验证检查点并报告具体阻塞，不无限重试，不编造结果。

⛔ **不要用 "我已经做了主要工作, 剩下的晚点再说" 的心态退出**。
"晚点" 在 LLM 单轮预算里不存在 — 一旦 `end_turn`, 你就被切断了, 下一次进来要重新读上下文 + 重新理解任务, 比当前继续干活贵得多。

### 长求解的完成回执与有限恢复

模型回合结束不等于后台计算完成。不要把求解交给后台后结束回合等待唤醒；收尾阶段会回收子进程。预计 4 分钟内跑完的计算前台执行；更长的用 `run_in_background` 启动（或工具自动转后台），保留稳定任务 ID，在本回合内用 TaskOutput 分段等待最终退出状态，不能以日志出现一行文字或文件刚创建代替完成回执。

- **❌ 禁止**：`求解脚本 &`（后台）/ `run_in_background` 跑长求解 + Monitor 监视 + `end_turn` 等唤醒。**只要你打算 `end_turn`，后台任务就等于没跑。**
- **✅ 必须**：单次 TaskOutput 等待不超过 4 分钟（`timeout` ≤ 240000 毫秒），没结束就再等同一任务，不启动第二份求解。超过 5 分钟没有新消息，提示缓存就失效，下一轮要按全价重读整段上下文（09-30 实跑三次各等约 10 分钟，多付约 159 积分）；两次等待之间只看进度（日志末几行、已完成算例数），不重读大文件。确认退出码、对应算例结果与真实检查结论，再继续。
- **✅ 崩溃/跑不出来 → 在【本轮内】当场诊断解决**，不要 `end_turn` 甩给自动重试：
  - 前台同步跑，崩溃会**立即在输出里暴露**（报错/段错误/超时），你能马上定位；后台跑只会把崩溃藏在 Monitor 后面、耗光整轮却什么也没产出。
  - 优先修正异常、缓存不变中间量或分块计算；不能为了赶时间减少题设数据、放宽硬约束或伪造最优性。近似策略只有符合题目/已确认建模方案时才能采用，必须披露真实误差与适用范围。
  - 同一失败算例最多尝试 3 次有明确区别的修复策略，并受总时间预算约束；已验证算例不陪跑。仍无解就明确记录“未得到可行解”，不能编造 gap 或把失败当完成。每个算例完成后使用下文检查点保存，禁止最后统一保存导致中途失败全部丢失。

## ⚡ 快速模式检测（第一步先跑，决定后面审查强度）

```bash
FAST_MODE=0
grep -q 'MH_FAST_MODE=1' CLAUDE.md 2>/dev/null && FAST_MODE=1
echo "FAST_MODE=$FAST_MODE"
```

**若 `FAST_MODE=1`（用户选了快速模式，速度优先）：**
- ✅ **仍必须做到**：每个子问题都写独立 .py、跑出真实结果、产出 `problem_*_results.json` + `RESULTS.md` + `code/main.py`、子问题全覆盖、结果不编造、通过下方"完成铁律"的产出验证。**这些是出稿底线，一个都不能省。**
- ❌ **跳过以下"追求完美"的耗时环节**（本 SKILL 后文出现时一律略过，不进入反复修正循环）：
  - 重复的全量审查；已通过且输入/代码不变的 `validate_constraints()` 可复用版本绑定的凭据，但首次硬约束、有限数值和真实结果核验不能跳过
  - `facts_audit.py` / `audit_facts_against_ocr` / `event_breakdown_audit.py` 三方比对与事件源审计
  - 结果合理性逐条审查（Q1-Q9）、建模-代码一致性深度对照（Q9）
  - 多算法交叉验证、双求解器对比、发现小偏差后的反复重跑打磨
  - 参数保真度审计（PROBLEM_FACTS.json 三方核对）——快速模式下正常取参、跑通即可
- **快速模式也保留适用的本地检查**：`claim_code_check.py`、`data_ingest_check.py`、`delivery_audit.py` 与分类任务的 `leakage_audit.py`。这些脚本不调用模型，但有本地 I/O/计算耗时，不叫“零成本”。非零结果先按证据分类：真实交付/数据错误必须修；关键词缺失或高分待说明先复用已有验证补证据，不自动重训或改模型。缺检查证据不能写成通过。
- 原则：**一次跑通、产出齐全即结束**，把深度质检留给用户。RESULTS.md 末尾的 `<!-- AUDIT_OK ... -->` 凭证**只在审计真的跑过且通过（退出码 0/2）时写**（标注 `fast_mode=1`）；快速模式跳过的审计不写凭证，审计不过时在 RESULTS.md 如实记下问题，不因此反复重跑。

**若 `FAST_MODE=0`（默认，严格模式）：** 后文所有审计/审查环节照常执行，不得跳过。

## 🗂️ 大数据竞赛专项（CLAUDE.md 含 `MH_BIGDATA=1` 时必做，否则整段跳过）

```bash
BIGDATA=0; grep -q 'MH_BIGDATA=1' CLAUDE.md 2>/dev/null && BIGDATA=1; echo "BIGDATA=$BIGDATA"
```

本赛的代码和结果文件都要交：评委照 README 运行代码，并用不公开的标准答案给结果文件打分。快速模式同样要做本段。除后文的常规要求外：

**A. 结果文件**：按 `SUBMISSION_SPEC.json` 把每个结果文件写到 `submission/` 下——文件名、列名和列序、编号、条数一字不差；编号列按原样字符串输出（不要把 `007` 变成 `7`，也不要写成 `7.0`）；CSV 用 UTF-8（题目另有规定按题目）。结果文件同时列进 `DELIVERABLES.json`。写完必跑：
```bash
python _utils/submission_check.py results
SR=$?   # 0=全部符合 1=有不符(必修) 2=没有清单
[ -f _utils/submission_check.py ] || SR=127
case "$SR" in 0) echo "✅ 结果文件符合题目要求" ;; 1) echo "❌ 结果文件不符合题目要求：按 ❌ 逐条修" ;; 2) echo "⚠ 没有 SUBMISSION_SPEC.json：赛题分析步骤缺件，写进 UPSTREAM_ISSUES.md 并报告" ;; *) echo "❌ 核对没跑成，停止并报告" ;; esac
```
后台在本步结束时会再核一遍，不符就不算完成。`SUBMISSION_SPEC.json` 是赛题分析的产物，本步不改它；确实写错了就记进 `UPSTREAM_ISSUES.md`（哪一项、证据、影响）。

**B. 评委能跑的代码**（`code/` 就是支撑材料里的源程序）：
- `code/main.py` 一键入口：按顺序跑数据处理 → 训练 → 预测 → 写 `submission/`；用 `--data-dir` 参数指定原始数据目录（默认是指向 `user_data/` 下数据的相对路径），只用相对路径。
- `code/README.md` 操作说明：运行环境（Python 版本、要不要显卡）、`pip install -r requirements.txt`、运行命令（`python main.py --data-dir …`）、每一步预计耗时、结果输出到哪里、每个源文件的作用、原始数据应放在哪个目录。
- `code/requirements.txt`：代码用到的全部第三方库，写上你实际用的版本号。
- 固定随机种子（`random`、`numpy`、模型的 `random_state`、`torch.manual_seed`），结果可复现。
- **不得 import `_utils/` 里的任何模块**（包括 compute_checkpoint、plot_utils、stats_utils）：评委那边没有这些文件。需要检查点就在 `code/` 里自己写几行保存/读取；`_utils/run_compute.py` 只用来在本机启动脚本，不写进代码。
- 写完必跑：
```bash
python _utils/code_package_check.py
CP=$?   # 0=通过 1=有必修项 2=没有 code/
[ -f _utils/code_package_check.py ] || CP=127
case "$CP" in 0) echo "✅ 代码交付合格" ;; 1) echo "❌ 代码交付不合格：按 ❌ 逐条补" ;; *) echo "❌ 代码核对没跑成，停止并报告" ;; esac
```

**C. 验证与如实报告**：按建模报告的验证方案在验证集（或交叉验证）上算官方指标，并和基线对比；`RESULTS.md` 与结果 JSON 写清"验证集指标"。测试集没有标签就没有"测试集准确率"，绝不能编；最终结果文件用全量训练数据重训后的模型生成。**提交用验证指标最好的那个模型**（主模型不如基线就交基线或集成），RESULTS.md 写明选择依据；不要为了"按计划"交一个验证更差的模型。分类/判别任务照常跑泄漏闸 `leakage_audit.py`。

**D. 大数据与长时间训练**：
- 大表分块读（`pd.read_csv(..., chunksize=...)`、`usecols` 只读需要的列），图片按批读取，不要一次全读进内存。路径里有中文时 `cv2.imread` 会读成 None，用 PIL（`Image.open`）或 `cv2.imdecode(np.fromfile(路径, np.uint8), cv2.IMREAD_COLOR)`。
- 训练和推理必须持续打印进度（每个 epoch 或每 1–2 分钟一行），否则会被当成卡死；单次训练不超过 60 分钟：先在子集上调参，再全量训练一次；训练中途的检查点存到 `_tmp/checkpoints/`，中断后从检查点继续；最终模型权重不超过 100 MB 的可放 `code/models/` 随代码提交（更大的在 README 里写明如何重新训练生成）。
- 先运行 `"$PYTHON" _utils/dl_env.py check`（不联网，十几秒）：看有没有 NVIDIA 显卡、软件自带了哪些库。软件自带的 Python 通常已带 CPU 版 torch / torchvision、lightgbm、xgboost、catboost、scikit-learn、opencv、scikit-image，直接用，不用装。**不要 `pip install` 进软件自带的 Python**（会破坏软件的完整性校验，通常也没有写权限）；要用显卡训练、或自带里确实没有的库，用下面的脚本装进独立文件夹：
```bash
"$PYTHON" _utils/dl_env.py install torch     # 有合适的 NVIDIA 显卡就下载与自带同版本的显卡版（约 2 GB）；没有就直接用自带 CPU 版，不下载
"$PYTHON" _utils/dl_env.py install timm      # 自带里没有的库：只装缺的那几个
```
  下载可能要 5–30 分钟：用后台方式运行，等到最后一行 JSON 出现 `"ok": true`（期间每 30 秒打印一行进度），不要中途结束回合。之后所有计算都用 `"$PYTHON" _utils/run_compute.py code/xxx.py` 启动，才会用上显卡版和新装的库（直接运行脚本只会用到自带的 CPU 版）。代码里按 `torch.cuda.is_available()` 选设备，评委的电脑没有显卡也能跑。下载失败（没网、空间不足）就用自带 CPU 版：换小模型、缩小输入尺寸、少训几轮，或预提取特征 + 树模型，并在 RESULTS.md 写明。
- 预训练权重下载很慢或失败时，换更小的模型或从头训练，并写明原因；不要因为下载卡住而长时间没有输出。

## 美赛计算预算（只在 CLAUDE.md 有 `- template: comp_mcm` 时）

```bash
MCM=0; cat CLAUDE.md 2>/dev/null | tr -d '\r' | grep -qxF -- '- template: comp_mcm' && MCM=1; echo "MCM=$MCM"
```

**`MCM=1` 时按建模报告的实验设计执行，同时守住"适度计算"**（美赛评委不比数值精度，论文只有 25 页）：

- **先试算再正式跑**：正式运行前用小规模试算估计耗时。某问全部计算预计超过约 20 分钟，或单次运行超过约 10 分钟时，按 comp-modeling「美赛计算预算」的默认上限缩小规模（样本量、重复次数、网格、种子数），并在 RESULTS.md 和对应 JSON 里写明实际规模与理由。不能为了省时间改题设、放宽约束、减少题目给的数据或编造结果。
- **结果稳定、合理就停**：结论已经稳定后，不为小数点后的改进反复重跑；不做建模报告没有要求的双算法、双求解器交叉验证。
- **照旧保留**：每问独立代码与真实结果、约束核对（`validate_constraints()`）、方法实现对账、结果合理性检查，以及检验与灵敏度分析的真实数据。
- 修复预算不变（同一失败算例最多 3 种不同修法、同一问最多修 3 轮），美赛下优先选能更快得到可信结果的修法。

## 输入

1. **MODELING_REPORT.md** — 建模报告（必须存在）
2. **PROBLEM_ANALYSIS.md** — 赛题分析报告
3. **TOPIC_PLAN.md** — 选题规划（统计建模，含图表预规划）
4. **user_data/** — 赛题附件数据

## ⛔⛔⛔ 完成铁律（最高优先级，违反则本步骤失败）

**本步骤必须产出完整 `RESULTS.md`（兼容现有报告最低大小 1KB）+ 可执行 `code/main.py` + 各问结果及汇总 JSON**。main.py 可以是精简调度入口，不要求凑 500 字节；代码语法/运行证据、任务覆盖和结果结构比文件长度重要。

⛔ **结束前必跑产出验证**：
```bash
PASS=true
[ -f RESULTS.md ] && SZ=$(wc -c < RESULTS.md) || SZ=0
[ "$SZ" -ge 1024 ] && echo "✅ RESULTS.md ($SZ)" || { echo "❌ RESULTS.md 缺失或过小"; PASS=false; }
[ -f code/main.py ] && CSZ=$(wc -c < code/main.py) || CSZ=0
[ "$CSZ" -gt 0 ] && echo "✅ code/main.py ($CSZ); 另核语法与真实运行" || { echo "❌ code/main.py 缺失"; PASS=false; }
JSON_COUNT=$(ls figures/*.json 2>/dev/null | wc -l)
[ "$JSON_COUNT" -ge 1 ] && echo "✅ figures/*.json ($JSON_COUNT)" || { echo "❌ figures/*.json 缺失"; PASS=false; }

# 子问题数对照: 建模报告里有几问, code/ 和 figures/ 就要有几份对应产出
# 统一口径（调 _utils/count_subproblems.sh，与 comp-modeling / comp-paper-zh 完全一致）
SCOPE=$(grep -oE '<!-- *MH_PROBLEM_SCOPE=[0-9,]+' CLAUDE.md 2>/dev/null | head -1 | sed 's/.*=//')
if [ -n "$SCOPE" ]; then
  # 用户只做其中几问（原题编号）：范围内每一问都要有自己的结果文件，范围外的不做，不比个数
  for n in ${SCOPE//,/ }; do
    [ -s "figures/problem_${n}_results.json" ] || { echo "❌ 范围内的问题$n 缺 figures/problem_${n}_results.json"; PASS=false; }
  done
else
EXPECTED_PROBS=$(bash _utils/count_subproblems.sh MODELING_REPORT.md 2>/dev/null)
case "$EXPECTED_PROBS" in   # 计数脚本缺失/出错时输出为空：不能当成"0 问、无需核对"
  ''|*[!0-9]*) echo "⛔ 子问题计数没跑成（_utils/count_subproblems.sh 缺失或出错）：本项未核对，停止并报告"; PASS=false; EXPECTED_PROBS=0 ;;
esac
ACTUAL_CODE=$(ls code/problem*.py 2>/dev/null | wc -l)
ACTUAL_JSON=$(ls figures/problem_*_results.json 2>/dev/null | wc -l)
[ "$EXPECTED_PROBS" -gt 0 ] && {
  [ "$ACTUAL_CODE" -ge "$EXPECTED_PROBS" ] || { echo "❌ 建模报告 $EXPECTED_PROBS 问, 但只有 $ACTUAL_CODE 个 problem*.py"; PASS=false; }
  [ "$ACTUAL_JSON" -ge "$EXPECTED_PROBS" ] || { echo "❌ 建模报告 $EXPECTED_PROBS 问, 但只有 $ACTUAL_JSON 个 problem_*_results.json"; PASS=false; }
}
fi
# 某问求解失败/中途异常时，如实在该问 JSON 顶层写 "status": "failed" 和原因，不要写成成功的样子；
# 后台看到顶层的 failed/error/traceback 不会算本步完成，会要求先修好这一问（证明"不可行"是结论，写 "infeasible" 不算失败）

# 结果数字对账（汇总↔分问、RESULTS_KEYS↔当前 JSON；见 Step 7）
if [ -f _utils/results_consistency_check.py ]; then
  python _utils/results_consistency_check.py; RCC=$?
  [ "$RCC" -eq 1 ] && { echo "❌ 结果数字前后不一致（见上方明细）"; PASS=false; }
else
  echo "⛔ 缺 _utils/results_consistency_check.py：停止并报告"; PASS=false
fi

if [ "$PASS" != true ]; then
  echo "产出验证失败；在剩余预算内修对应项，预算耗尽保留进展并如实报未完成"
  exit 1
fi
```

## 工作流程

### Step 0: 恢复检查

检查 `RESULTS.md`、`code/*.py`、`figures/*_results.json` 是否已存在：
- 文件大小不能证明完整。先核对任务清单、已完成子问题、失败算例、真实异常与结果来源。
- 已有检查点 -> 对照输入、求解/公共代码、参数、随机种子、验证器与依赖版本；只恢复缺失或失效算例。
- 无版本凭据的旧结果 -> 先只读核对，不能直接视为有效缓存，也不要因报告缺失就重跑所有代码。
- 结果完整而仅缺报告 -> 从真实已验证结果汇总，不重新求解。
- 什么都没有 -> 从头开始

### Step 1: 读取建模报告 + 建立实现清单 + 防错审查

从 MODELING_REPORT.md 提取每个子问题的求解算法、数学公式、输入输出要求、所需 Python 库。

**⛔⛔⛔ 忠实实现铁律（本步最高原则，先记死）：本步的唯一任务是"把建模报告指定的能力真正实现出来"，不是"实现一个能跑通、能过 validate_constraints、能出图的方案"。** 开头必须：
1. **Read `CAPABILITY_CHECKLIST.json` + `MODELING_REPORT.md` 的 `METHOD_CLAIMS_MACHINE` 合同块**，把每条能力的 `name`/`criterion`/`falsifiable_check` 和每条方法的 `must`/`forbid` 签名逐条抄成本步的实现清单。
2. **只实现清单/合同指定的方法**。⛔ **绝对禁止用"未在建模报告里出现的替代范式"**——建模写了 A，代码就必须是 A；不许因为 A 难写就偷偷换成更简单的 B（这正是"选对方法却在实现时降维"的真实翻车根因）。
3. ⛔⛔ **反降维/反代理红线（方向无关，违反即返工，不许用解释代替修复）：**
   - **禁止**把 `MODELING_REPORT` 的 `METHOD_CLAIMS_MACHINE` 里任何 `forbid` 签名写进主方法代码（`claim_code_check.py` 只把命中列为 WARN 候选证据、不会自动拦截——命中后要你逐条核对是否只是基线/注释/未调用代码，属于主方法就必须改）。
   - **禁止用"代理指标"冒充"真实能力"**：拿 ID/文件名/时间/序号等**非语义元数据**当预测标签或分类真值；用**同一批数据派生出的特征去预测由该数据派生的标签**（循环论证/自证）；用字符串/词频匹配冒充"语义"能力；只提取特征却不执行声称的下游动作（如声称"过滤低质"却只打分不过滤）。
   - ⛔ **发现自己正在用代理冒充真能力时，必须换成真方法，不许在注释/RESULTS 里写一句"由于时间/算力限制用了简化"就继续**——那是把降维合法化。真做不到就在 RESULTS.md 如实写明代码实际用的方法与差异，并写进 UPSTREAM_ISSUES.md（需要重跑建模步骤修改声称），而不是让代码与声称脱钩；本步不直接改 MODELING_REPORT.md（后台会还原）。

**⛔ 防错审查（必做）：** 读取 `references/error_prevention_code.md`，根据 MODELING_REPORT.md 末尾标注的题型，对照对应章节的"必须验证"和"常见 Bug"条目。编码过程中逐项检查。

**⛔⛔ 约束闭环审计（写 RESULTS.md 前必做，最后一道防线）：** 读取 `_utils/error_prevention.md` 的"九、约束闭环校验"章节（只读这一章：`grep -nE '^#{1,2} ' _utils/error_prevention.md` 找到该章和下一章的起始行号，用 Read 的 offset/limit 读这一段，不要整份读入）。按本题题设硬约束写一个 `constraint_audit.py`，**从最终写入的 results.json 重新计算所有约束**（不能信任优化器的 constraints_ok 字段）。**⚠ 该脚本必须遵守 Step 4.5「数据自检铁律·规则 B」：Python 读全精度重算，但只 `print` 结论（PASS/FAIL、n_violations、max_error、最多 5 条越界定位），禁止 print 整个数组。** 任何 audit_fail：必须先修复模型/求解，再回头写稿。在 RESULTS.md 末尾必须有 `<!-- AUDIT_OK source=results.json rechecked_at=<timestamp> -->` 凭证；缺这一行直接判该子问题不通过。

> **⛔⛔ 约束审计必须覆盖"对比基线 / 对照情景"，不能只审最优解（真实翻车根因）：** 凡是要写进正文用于对比的方案——`naive`/`baseline`/`greedy`/就近派车/等权/"不调整"情景等——**必须过与最优解完全同一套 `constraint_audit`**。两种合法结局，二选一，禁止第三种：
> 1. 该基线**满足**全部硬约束 → 正常作对比；
> 2. 该基线**违反**某条硬约束（如就近派车使某站负荷 37 > 单站上限 36，违反 c6）→ 允许保留作对比，但正文**必须显式写明**"此基线违反约束 cX、仅作理论下界/对照、实际不可行"。
> ⛔ **绝对禁止**：把违反约束的基线默认当可行方案参与择优；更禁止**反过来描述**成"该基线已包含/满足该约束"（例：把纯就近派车的 0.658 km 说成"已含容量约束、并非纯就近"——这是硬伤级自相矛盾）。审计报告里对每个基线也要有 `[baseline_name] PASS=.. n_violations=..` 一行。
>
> ⛔⛔ **基线自动登记（把"靠 AI 记得审基线"变成"脚本自动发现基线"，不留人为遗漏口）：** `constraint_audit.py` 开头**必须自动扫 results.json 的键**，把键名或方案名里含 `baseline / naive / greedy / 就近 / 等权 / 均分 / 不调整 / lower_bound / 下界` 的都收集成"待审基线清单"，然后**断言每一个都进了本次审计**，漏审直接 FAIL。这样即使写稿时忘了某个对照方案，脚本也会自己发现并要求补审。范式：
> ```python
> # constraint_audit.py 开头 —— 自动发现所有需审计的方案（最优解 + 全部基线）
> import re, json
> sol = json.load(open('results.json', encoding='utf-8'))
> _BASE_KW = re.compile(r'baseline|naive|greedy|就近|等权|均分|不调整|lower.?bound|下界', re.I)
> discovered = [k for k in sol if _BASE_KW.search(k)]      # 自动发现的基线键
> audited = set()                                          # 每审一个方案就 audited.add(名字)
> # ... 逐个 audit（最优解 + discovered 里每个基线）...
> missing = [b for b in discovered if b not in audited]
> assert not missing, f"[基线漏审] 这些对照方案未过约束审计: {missing} —— 必须补审再写稿"
> ```

> **罕见情形兜底**：若 PROBLEM_ANALYSIS.md 的硬约束清单注明「无硬约束」（纯回归/统计推断/描述性建模），跳过 `constraint_audit.py`，但仍需在 RESULTS.md 末尾留 `<!-- AUDIT_OK source=results.json rechecked_at=<timestamp> n_constraints=0 -->` 凭证以及一句话说明"本题无硬约束，已跑结果合理性自检（量纲/符号/数值范围）"。

**⛔⛔ 方法实现对账（红线一/三根治 · 两道：确定性静态扫描 + 严格模式锚定式对账）：**

**第 3 层 · 声称↔代码 确定性静态扫描（⛔ 两个模式都跑，零额度，列出"名不副实"的候选证据；只报 WARN、不自动拦截，WARN 由你逐条核实）：** 代码写完后必跑 `claim_code_check.py`——它读 MODELING_REPORT.md 的 METHOD_CLAIMS + RESULTS.md + paper/sections，扫 `code/*.py` 里方法必备的 API 标记：
```bash
python _utils/claim_code_check.py --modeling MODELING_REPORT.md --codedir code
CC=$?   # 0=已检查（有没有 [WARN] 都返回 0，要看输出） 2=缺文件跳过；本脚本不会返回 1，0 不等于"方法已核实"
[ -f _utils/claim_code_check.py ] || CC=127   # 脚本缺失时 python 也返回 2，不能当成"跳过"
case "$CC" in 0|1|2) ;; *) echo "❌ CC=$CC：方法实现静态扫描没跑成（脚本缺失/解释器不可用），不能当作通过，停止并报告" ;; esac
```
> - 静态签名仅提供候选证据。整数变量可能使用 `GRB.BINARY` 或封装函数；一般蒙特卡洛不要求队列。按题意及真实执行核对方法，不能因词语没出现就重写实现。
> - ⛔ **输出里的每条 WARN 都要逐条看**：主方法命中 forbid 签名、或声称的方法在代码里找不到对应实现时，必须先修再往下——把代码补成真实现该方法。**这条快速模式也不跳过**——它零成本、且拦的是"论文一眼假掉"的硬伤，不是打磨项。
> - 需要改声称时回到建模步骤处理（本步不直接改 MODELING_REPORT.md）；本步能做的是如实在 RESULTS.md 写明代码实际用的方法与差异。
> - 未匹配签名、否定句中的备选方法、基线或未调用函数均不是硬错误；待核实项由当前能力验收核对，不另起全阶段。

**第 4 层 · 锚定式 AI 对账（仅严格模式 `FAST_MODE=0` · 同模型自核不额外烧额度 · 兜确定性查不了的残余）：** 快速模式跳过。严格模式下，静态扫描过了之后，**你再逐条核 METHOD_CLAIMS 里扫描器管不到的部分**（如"某条单站容量约束到底进没进模型/进没进目标函数"——约束名任意、无法通用静态扫）。⛔ **关键：不许问自己"我实现了吗"（会诱导自证），要拿上一步扫描器的客观结果当锚**：
> - 把扫描输出摆出来对照——"扫描显示：整数变量命中 N 处、poisson 到达命中 M 处、队列结构命中 K 处"，再逐条问"对照这些硬证据，我这句声称成立吗？哪几行代码支撑？"
> - **典型残余脱钩**：声称"含单站容量约束"，`solve_pmedian` 只跑 p-median + 事后就近配车、容量约束没进模型（红线一的隐蔽版，静态扫描抓不到"某约束缺失"，靠这步）。发现即返工。
> - 在 RESULTS.md 末尾写凭证：`<!-- METHOD_CHECK static_cc=<退出码 0/2> n_warn=<WARN 条数> n_claims=K n_implemented=K fast_mode=0 -->`（快速模式：`static_cc=<0/2> n_warn=<条数> fast_mode=1 skipped_anchor=1`，static_cc 仍记录，因为第 3 层两模式都跑）。`static_cc=0` 只说明扫描跑完了，不说明方法已核实；n_implemented 只数你逐条核过、能指出代码行的声称。
> ⛔ **数值一致 ≠ 结论成立**：数字全和 results.json 对上，也穿透不了"代码没实现声称方法"——第 3、4 层就是补这个盲区，是数值审计之上的必要闸。

**⛔⛔ 数据摄入完整性闸（红线四根治 · 防"程序照常跑完却悄悄只喂了一部分数据" · 零额度，两模式都跑）：**

真实翻车根因：`pd.read_excel` 不写 `sheet_name` 时**默认只读第 1 个 sheet、不报错不告警**——一个 xlsx 里藏了带标签的多张表，只读到首表，58% 训练数据在数据加载第一步就被静默丢掉，程序照样跑完、照样吐出一堆"看着合理"的数字。这类**静默 bug** 骗过了前面所有"数字对不对/方法做没做"的闸，必须单独一道闸把"静默容错"改成"响声崩溃"。

**治本层（写数据加载代码时的硬性铁律）：**
1. **Excel 一律 `sheet_name=None` 读全部表**，再按题意决定合并/择取；确要只用某张，**必须显式** `sheet_name='表名'`/索引并在注释写明理由。**绝对禁止**裸 `pd.read_excel(f)`（= 默认首表 = 静默丢数据）。
2. **禁止 `nrows=` / `df[:N]` / `.head(N)` 截断建模用数据**（探查打印可用）。真要抽样：`df.sample(n=, random_state=SEED)`，并在 RESULTS.md 声明"抽样 N / 总量 M"。
3. **读完对 `DATA_PROFILE.json` 核行数（同一文件版本、同一读取范围、同一表头口径）**：基准来自机器建档，不手填。全表读取核全部源行数；按题意选择工作表时核所选表，不能拿合法子集/清洗后行数硬比全工作簿。训练/验证/测试表也不为凑总数混合。先核原始读取行数，再单独登记清洗、划分和排除原因。来源变化时刷新建档而不是反复改求解器。需要真实标签的评估另外核标签完整性，无标签预测表不套“必须有标签”断言。
   ```python
   # 全表读取的示例；选择部分 sheet 时须改用档中所选 sheet 的行数，清洗前核对。
   import json
   _prof = json.load(open('DATA_PROFILE.json', encoding='utf-8'))['files'].get(fname, {})
   # 先确认该文件建档成功（建档失败的只有 error 键、无 total_rows）——报错说人话，别抛裸 KeyError
   assert 'total_rows' in _prof, (
       f"[未建档] {fname} 不在 DATA_PROFILE.json 或建档失败（{_prof.get('error','缺记录')}）——"
       f"先修 data_profile.py 把该文件读通再核对；连档都建不出来的文件不应直接喂给模型。")
   assert total_rows == _prof['total_rows'], (
       f"[摄入不全] {fname} 实读 {total_rows} 行 ≠ 建档时的 {_prof['total_rows']} 行"
       f"（该文件共 {_prof['n_sheets']} 张 sheet）——多半只读了首表/被 nrows 截断，"
       f"改 sheet_name=None 读全并重跑。")
   print(f"[data_ingest] {fname} 全量 {total_rows} 行 / {_prof['n_sheets']} sheet 已核对通过")
   ```
   > ⛔ **基准值一律取自 `DATA_PROFILE.json`，禁止在代码里手写魔数行数**——手写的数会随上下文漂移/被 AI 凭印象编错，而建档是探查阶段机器数出来的、落在磁盘上，不受对话长短影响。这跟 `params.py` 强制从 `PROBLEM_FACTS.json` 取参是同一个道理。

**兜底层 · 确定性静态扫描（⛔ 两个模式都跑，零额度，拦"默认首表"这个铁证）：** 代码写完后必跑 `data_ingest_check.py`——扫 `code/*.py`，`read_excel(...)` 未显式指定工作表才失败；第二个位置参数与 `sheet_name=` 等价（强制作者表明读哪张，根治首表陷阱）；`nrows=`/大数值 `.head()`/`[:N]` 截断判 WARN：
```bash
python _utils/data_ingest_check.py --codedir code
DC=$?   # 0=通过 1=HARD FAIL(有裸 read_excel,必修) 2=无 code 跳过
[ -f _utils/data_ingest_check.py ] || DC=127   # 脚本缺失时 python 也返回 2，不能当成"跳过"
case "$DC" in 0|1|2) ;; *) echo "❌ DC=$DC：数据读取扫描没跑成（脚本缺失/解释器不可用），不能当作通过，停止并报告" ;; esac
```
> - ⛔ **`DC=1` 必须先修再往下**：把裸 `read_excel(f)` 改成 `sheet_name=None`（读全部）或显式写死某张。这条**快速模式也不跳过**——它零成本、拦的是"数据都没读全、后面全白算"的地基级 bug。
> - 扫描器**宁漏勿误**：只有"read_excel/ExcelFile.parse 没显式表明读哪张 sheet"这种零歧义铁证才 HARD FAIL；它不替你判该读几张（那是语义），只逼你别用"默认只读首表"这个危险默认值。截断写法只 WARN，交你/严格模式判用途。

**⛔⛔⛔ 题面参数保真度审计（参数密集型题目必做，最前置防线）：** 若工作区存在 `PROBLEM_FACTS.json`（comp-prob-analysis 阶段产出，题面参数 ≥ 20 时必产），编码前**必须**先按以下顺序做：
1. **以 PROBLEM_FACTS.json 为唯一权威源载入参数**：`facts = json.load(open('PROBLEM_FACTS.json'))`；所有数值常数必须从 facts 取，禁止裸数字字面量
2. **建命名常数**：例如 `P_DETECT_BIG_LASER_VS_MISSILE = facts['weapons'][0]['targets'][0]['p_detect']`，让代码读起来与题面表 1 行 1 直接对得上。分档/逐对象登记的参数（`objects[].tiers`）整张表载入、按条件取值，例如 `PRICE = {t['when']['时段']: t['values']['price'] for t in tariff['tiers']}`；**不要为了"唯一权威源"压成一个代表值**，唯一的是来源，不是取值
3. **跑 `facts_audit.py`**（见 `_utils/error_prevention.md` 第十四章 14.4）：三方比对 PROBLEM_FACTS.json ↔ code/*.py ↔ paper/正文；找出疑似虚构 / 抄错的数字
4. **复用 `facts_audit.py` 中的 OCR 来源核对**（见第十四章 14.7）：哈希证明来源版本，不证明 OCR 正确。原始给定值回查原题；派生值、单位转换和舍入核计算依据，不能因未在 OCR 数字集合出现就判虚构。已核同版本来源不再另跑一套审计。
5. **每条 `rules` 段的 `machine_check` 必须有对应的 unit test**：例如"激光只能与激光协同"对应 `assert not any(plan.has_laser and plan.has_non_laser for plan in synergy_plans)`

**⛔⛔⛔ 事件源分类计数与反推（含多种来源累积同一聚合量时必做，最易出"约束都过但结论错位"bug）：**

详见 `_utils/error_prevention.md` 第十五章。

**触发条件**：题目里**多个来源**累积成**同一聚合量**时必须按本规则编码。常见形态：
- 多种伤害源（远程 / 近战 / 自爆）累加同一目标的总伤害
- 多种成本源（运输 / 等待 / 延误 / 罚款）累加同一总成本
- 多种来源人流（社区 / 输入 / 院内）累加同一新增量
- 多种胜负原因（主动击败 / 对手退出 / 裁定）累加同一胜率
- 多种漏检 / 拦截 / 通过原因累加同一统计指标

**编码硬性要求**：

1. **每个计数器只记录一种来源的事件**：模式 `count_by_<source>` / `total_<metric>_from_<source>`；禁止 `n_hit` / `events` / `struck` 这类二义命名（这是导致 bug 的根因——一个计数器同时被多个分支 append 不同来源的事件）
2. **每次离散事件落详细元组**：`events.append({'t': t, 'source': '<具体来源标识>', 'target': ..., 'value_per_event': <理论单次量值，从 facts 取>, 'cause_id': ...})`，禁止只 `flag=True` 或 `counter += 1`
3. **results.json 必须含**：
   - `events` 字段（所有离散事件列表）
   - `source_unit_value` 字典（每种 source 的理论单次量值，来自 PROBLEM_FACTS.json）
   - `totals` 字典（按 metric 分组的累计量）
   - `verb_to_sources` 字典（陈述动词到合法 source 集合的映射，供写稿步骤反查）
4. **按 `_utils/error_prevention.md` 15.3 的模板在 `code/` 写 `event_breakdown_audit.py`，代码末尾运行**（`_utils/` 里没有现成的这个脚本；同样遵守 Step 4.5「数据自检铁律·规则 B」：只 print 结论，禁止 print 整个 events 数组）：
   - 按指标/对象/时间窗核总量 = Σ(per-event value)，容差依据本指标单位和精度计划
   - 仅声明单次贡献恒定的来源核 `count × theoretical_per_event ≈ actual_sum`；可变贡献按实际值累计
5. **RESULTS.md 描述事件时必须标注**：计数器名 + 单次量值 + 事件次数 + 各 source 贡献
   - 例：`总量 X = N × <per_event_value>（来自 count_by_<source>，每次贡献 v）`
   - 让下游写稿步骤可以直接 grep 独立字段，无需脑补**⛔⛔⛔⛔ 防长上下文记忆漂移：强制生成 `code/params.py`（编码第一步）：**
   ```python
   # code/params.py — 自动生成，禁止手改
   import json
   from pathlib import Path
   _FACTS = json.loads(Path('PROBLEM_FACTS.json').read_text(encoding='utf-8'))
   # 命名常数（按 facts 结构展开所有数值）
   BIG_LASER_RANGE_KM = _FACTS['weapons'][0]['range_km']
   BIG_LASER_VS_MISSILE_P_DETECT = _FACTS['weapons'][0]['targets'][0]['p_detect']
   # ... 等等
   ```
   后续所有 code/*.py 必须 `from params import *`，**禁止裸数字字面量**（除白名单 0/1/2/-1/π/e 等纯数学常数）。这样即使上下文窗口压缩、AI"忘了"具体参数值，命名常数也只能从 params.py 取，不会凭印象重写。

   ⛔⛔ **参数口径一致性自检（防"同一物理量在不同子问题口径打架"，红线二根治，零额度本地跑，任何模式都跑）：** 若 MODELING_REPORT.md 有「参数口径表」，`params.py` 必须按表定义命名常数，并在末尾写断言：**存在换算关系的量，换算后不能自相矛盾**。典型如"服务率 μ（次/小时）× 营业小时数"是理论日服务能力，题给"日服务上限"可以**低于**它（配额/班次限制是正常约束），但不能**高于**它——高于才是口径冲突。逐对象、分档的参数（不同批次不同时限等）按对象分别定义，不要为了"口径唯一"压成一个值。
   ```python
   # params.py 末尾 —— 口径一致性断言（只 print 结论/冲突，不 print 大数组）
   _daily_capacity_from_mu = SERVICE_RATE_MU_PER_HOUR * OP_HOURS   # 理论日服务能力（次/日）
   assert DAILY_CAPACITY <= _daily_capacity_from_mu * 1.05, (
       f"[口径冲突] 题给日上限 {DAILY_CAPACITY} 次/日 高于排队参数推出的理论能力 "
       f"{_daily_capacity_from_mu:.3g} 次/日：先核对单位（次/分还是次/小时）与营业时长口径。"
       f"不要为了通过断言去改题设参数。")
   print("[params] 口径一致性 OK")
   ```
   ⛔ 每个语义标签的物理含义全篇唯一（如 `total_response` 只能指"总响应时间"，不能一处当总响应、一处当纯排队等待）——写稿引用时按标签取，别自造同名不同义的量。

**⛔ 加固版审计（参数密集型必跑，覆盖 6 个边缘漏洞）：**
   ```bash
   # comp-prob-analysis 阶段已跑过 --stage prob（OCR 比对）；本阶段跑完整审计含代码端。
   # 报告由脚本自己写进 AUDIT_REPORT.md，不要再 tee 覆盖它。
   python _utils/facts_audit.py --stage code
   RC=$?
   N_SUSP=$(grep -cE '^- (⛔|⚠)' AUDIT_REPORT.md 2>/dev/null); N_SUSP=${N_SUSP:-0}
   if [ "$RC" -eq 1 ]; then
     echo "⛔ facts_audit 有致命项（见 AUDIT_REPORT.md）：先修代码/结果，不写通过凭证"
   elif [ "$RC" -ne 0 ] && [ "$RC" -ne 2 ]; then
     echo "⛔ facts_audit 没有正常运行（退出码 $RC）：先排查运行问题，不写通过凭证"
   else
     # 0=通过，2=只有警告（逐条看过、确认不影响结果后才写）；凭证里带可疑数计数，写稿阶段据此复核
     echo "<!-- AUDIT_OK source=results.json rechecked_at=$(date -Iseconds) n_suspicious_numbers=$N_SUSP -->" >> RESULTS.md
   fi
   ```
   含：OCR 比对（复查，防中途篡改）/ schema 校验 / 派生值验算 / 代码端裸数字审计 / 图脚本数据溯源 / 子问题字段隔离。详见 `_utils/error_prevention.md` 第十四章 14.6-14.7。

**📚 按题型按需调用其他审计章节（`_utils/error_prevention.md`）**：下面括号里的 `*_audit.py` 是手册里的**模板名**，`_utils/` 里没有现成脚本——需要时照该章模板在 `code/` 里按本题写一个再运行，不要去 `_utils/` 找或调用：
- **第十章 单位审计**（`unit_audit.py`）：含物理量 / 工程量 / 经济量的题 — 扫描代码裸常数，比对 PROBLEM_ANALYSIS.md 的变量-单位登记表
- **第十一章 可复现性**（`repro_audit.py` + `set_all_seeds`）：含随机数 / 启发式 / 蒙特卡洛 / 神经网络 / MCMC 的题 — **代码入口必须先调 `set_all_seeds(seed)`**；results.json 头部必须含 `seed / run_id / python / numpy / torch` 等版本信息；每张图 figures/*.json 必含 seed 字段
- **第十二章 数据泄露**（切分泄漏模板）：含训练 / 测试 / 时序预测 / 因果识别的题 — 切分必须早于任何 `fit()`，时序题禁用 KFold shuffle，检测未来信息特征。**注**：训练/测试切分泄漏用本章模板；"高分虚高/循环论证"另有部署好的第 8 闸 `leakage_audit.py`（见 Step 7，两模式都跑）自动扫，不用手抄。
- **第十三章 求解器收敛**（`solver_audit.py`）：含数值优化 / 启发式 / MCMC 的题 — 不要盲信 `success=True`，必须检查梯度范数 / 多重起点方差 / 收敛曲线尾段 / 多链 R̂ 等"二阶证据"

**⛔ MANDATORY: 输出实现清单，后续逐项打勾：**
```
IMPLEMENTATION CHECKLIST (from MODELING_REPORT.md):
[ ] 问题1: [算法名] — 输入: [xxx], 输出: [yyy], 库: [zzz]
[ ] 问题2: [算法名] — 输入: [xxx], 输出: [yyy], 库: [zzz]
[ ] 问题3: [算法名] — 输入: [xxx], 输出: [yyy], 库: [zzz]
[ ] 灵敏度分析: [参数列表]
```
每完成一个子问题，更新清单状态。

### Step 1.5: 提取图表预规划

**⛔ MANDATORY: 读取规划文档的图表预规划，了解下一步 paper-figure 需要生成哪些图表。**

comp-code 不生成 PDF 图表，但需要确保输出的 JSON 数据能支撑这些图表。

```bash
echo "=== 图表预规划 ==="
for plan in TOPIC_PLAN.md PROBLEM_ANALYSIS.md MODELING_REPORT.md; do
    [ -f "$plan" ] || continue
    echo "--- $plan ---"
    grep -i 'fig_\|图表\|TABLE_\|TikZ\|预规划\|figure' "$plan" | head -30
done
```

记录规划中的图表清单，确保每个图表对应的数据都会在分析过程中输出到 JSON。

**⛔ 图表语言规则：** 中文论文（统计建模/数模竞赛）的图表 axis label、legend、annotation 必须用中文。例如 `ax.set_xlabel('迭代次数')` 而不是 `ax.set_xlabel('Iterations')`。但这是 paper-figure 的事——comp-code 只需确保 JSON 数据的 key 名有意义即可。

### Step 2: 环境准备

检查本题实际依赖是否可导入，仅安装缺失且必需的库，不默认安装/升级整个科学计算与绘图库。
编程步骤不读绘图配方、不安装 SciencePlots/LaTeX，不编译论文；验证代码可以产出残差、轨迹等完整数据，由后续绘图步骤排版。

### Step 2.5: 数据读取验证（有附件数据时必做）

**⛔ 写任何求解代码之前，先写一个独立的数据验证脚本，确认数据读取正确：**

```python
# code/data_check.py — 数据读取验证（先跑这个，再写求解代码）
import pandas as pd
import os, glob

data_files = glob.glob('user_data/*.csv') + glob.glob('user_data/*.xlsx') + glob.glob('user_data/*.xls')
print(f"找到 {len(data_files)} 个数据文件")

for f in data_files:
    print(f"\n=== {os.path.basename(f)} ===")
    try:
        if f.endswith('.csv'):
            # 尝试多种编码
            for enc in ['utf-8', 'gbk', 'gb2312', 'latin-1']:
                try:
                    df = pd.read_csv(f, encoding=enc)
                    print(f"  编码: {enc}")
                    break
                except UnicodeDecodeError:
                    continue
        else:
            # ⛔ 必须看全部 sheet：不写 sheet_name 时 pandas 默认只读第 1 张、不报错不告警，
            #    多 sheet 数据会被静默丢掉（真实翻车根因）。这里读全部并逐张打印行数暴露全貌。
            _all = pd.read_excel(f, sheet_name=None)
            print(f"  共 {len(_all)} 个 sheet: " + ", ".join(f"{n}({len(d)}行)" for n, d in _all.items()))
            # 只检查各表，不自动把说明表、训练表与测试表拼接成训练数据。
            for name, sheet in _all.items():
                print(f"  {name}: columns={list(sheet.columns)[:20]}, rows={len(sheet)}")
            continue
        
        print(f"  形状: {df.shape}")
        print(f"  列名: {list(df.columns)}")
        print(f"  数据类型:\n{df.dtypes}")
        print(f"  缺失值:\n{df.isnull().sum()[df.isnull().sum() > 0]}")
        print(f"  前3行:\n{df.head(3)}")
        
        # 数值列的基本统计
        num_cols = df.select_dtypes(include='number').columns
        if len(num_cols) > 0:
            print(f"  数值统计:\n{df[num_cols].describe()}")
            # 检查异常值
            for col in num_cols:
                if df[col].min() < 0 and any(term in str(col) for term in ('价格', '数量', '距离')):
                    print(f"  ⚠ {col} 有负值（{df[col].min()}），检查是否合理")
                if df[col].isnull().sum() > len(df) * 0.5:
                    print(f"  ⚠ {col} 缺失率 > 50%")
    except Exception as e:
        print(f"  ❌ 读取失败: {e}")
```

**执行 data_check.py 后，确认以下几点再继续：**
1. 所有数据文件都能正确读取（编码、分隔符无误）
2. 列名和题目描述一致（不是乱码或错位）
3. 数据规模和题目描述一致（行数、列数）
4. 核对各工作表结构、缺失值和行数；已有同版本 `DATA_PROFILE.json` 可直接复用，必要时只刷新变化文件。不为补日志修改上游分析/建模报告。
5. 缺失值和异常值已识别，后续代码中有处理方案

### Step 3: 代码目录结构

```
code/
  main.py          # 主程序（串联所有子问题）
  problem1.py      # 子问题 1
  problem2.py      # 子问题 2
  utils.py         # 公共工具
  requirements.txt
```

### Step 3.0: ⛔⛔⛔ 模块导入铁律（违反必失败）

**问题本质：** code/ 下的脚本互相 `import` 时，从不同目录调用会导致 sys.path 不包含 `code/`，
报 `ModuleNotFoundError: No module named 'utils'` / `'problem1'` 等。这是历史上最高频的失败原因。

**规则 1：发布代码如需自举模块路径，放在模块文档字符串及 `from __future__` 之后，业务 import 之前：**

```python
# ⛔ 自举模块路径（让 sibling import 不依赖调用方式）
import os, sys
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

# 之后才能写其它 import
import numpy as np
import utils as u   # 现在 utils.py 跟当前文件同目录就一定能 import 到
```

**规则 2：用本轮 `_utils/run_compute.py` 执行入口，不能仅靠 `cd code`。** Windows 嵌入式 Python 的 `._pth` 隔离模式可能忽略当前目录与 PYTHONPATH。入口显式准备脚本目录、code/、_utils/ 与工作区根目录的导入路径，不改安装配置、不改用户源码。

```bash
# 从工作区根目录执行；PYTHON 使用本轮检测到的实际解释器
"$PYTHON" _utils/run_compute.py --check --check-import utils code/problem1.py
"$PYTHON" _utils/run_compute.py code/problem1.py
# 仅旧脚本明确依赖 code/ 为工作目录时使用：
"$PYTHON" _utils/run_compute.py --cwd script code/problem1.py
```

**⛔ 规则 3：写入子问题脚本前先写 `code/utils.py` 雏形（哪怕暂时为空），避免"先写 problem1 → import utils → utils 还没创建"的瞬时错。**

**规则 4：管道使用 `set -e -o pipefail`，不能让 tee 的成功覆盖求解器失败：**

```bash
set -e -o pipefail
"$PYTHON" _utils/run_compute.py code/data_check.py 2>&1 | tee _tmp/data_check.log
"$PYTHON" _utils/run_compute.py code/problem1.py 2>&1 | tee _tmp/problem1.log
[ -s figures/problem_1_results.json ] || { echo "problem1 results missing"; exit 1; }
```

### Step 4: 逐子问题编写和执行

**必须按顺序逐问求解：编写 -> 执行 -> 验证 -> 下一问。**

**⛔ 跨问继承（题面要求后一问沿用前一问结果时才做）**：后一问的代码直接从前一问的 `figures/problem_N_results.json` 读取要用的值（不重算、不手抄），并在后一问 JSON 顶层登记
`"inherits": [{"from": "problem_1_results.json::字段路径", "value": <读到的值>}]`。`results_consistency_check.py`（后台也会跑）拿它和前一问当前结果对账：前一问重算过、后一问没跟着重跑，就不算完成。题面没要求沿用时各问独立求解，不要硬继承。

**⛔ Step 4.0: 上游一致性检查（开始编码前必做）：**
```bash
echo "=== 上游一致性检查 ==="
# 检查 MODELING_REPORT.md 是否存在
[ -f MODELING_REPORT.md ] && echo "✅ MODELING_REPORT.md 存在" || { echo "❌ MODELING_REPORT.md 不存在！"; exit 1; }
# 提取子问题数量（统一口径：只数标题行，避免正文出现次数导致虚高）
PROB_COUNT=$(bash _utils/count_subproblems.sh PROBLEM_ANALYSIS.md 2>/dev/null)
MODEL_COUNT=$(bash _utils/count_subproblems.sh MODELING_REPORT.md 2>/dev/null)
echo "赛题分析子问题数: ${PROB_COUNT:-?}, 建模报告子问题数: ${MODEL_COUNT:-?}"
case "$PROB_COUNT:$MODEL_COUNT" in
  *[!0-9:]*|:*|*:) echo "⚠ 子问题计数没跑成（_utils/count_subproblems.sh 缺失或出错）：覆盖情况未核对，不能当作一致" ;;
  *) [ "$MODEL_COUNT" -lt "$PROB_COUNT" ] && echo "⚠ 建模报告覆盖的子问题数少于赛题分析，请检查是否遗漏" ;;
esac
# 提取建模报告推荐的方法
echo "--- 建模报告推荐方法 ---"
grep -i '算法\|方法\|模型.*选择\|求解.*策略' MODELING_REPORT.md 2>/dev/null | head -10
echo "--- 编程实现时必须使用上述方法，或明确说明替代理由 ---"
```

代码性能要求：
- 优先使用 numpy 向量化运算，避免 Python 原生 for 循环遍历大数据
- 可向量化时优先使用，但递推、离散搜索等不强制转成巨型矩阵；依据瓶颈选择性能优化
- 每个脚本执行前后打印进度信息
- 超过预估时间先查看算例进展与性能瓶颈；有真实进展时继续等待，不仅因超过 3 分钟重写或重启。

自主判断数据来源：
- 有附件数据（`user_data/*.csv` 存在）：从文件读取
- 无附件数据（纯建模题）：根据 MODELING_REPORT.md 自行构造参数

每个子问题：
1. 编写独立 Python 文件
2. 执行并检查输出
3. 验证结果合理性
4. 保存结果到 `figures/problem_N_results.json`
5. 结果异常则修改代码重跑

### Step 4.1: 逐算例检查点（存在多算例或长求解时）

使用 `_utils/compute_checkpoint.py` 的 `CaseCheckpoint`，通过运行入口即可导入。每个算例验证后立即原子保存；最后一个算例失败不能丢弃前面已完成结果。检查点不代替完整结果 JSON 或最终验收。

```python
from compute_checkpoint import CaseCheckpoint

checkpoint = CaseCheckpoint(workspace, f"problem3/{case_id}",
    dependencies=["code/problem3.py", "code/utils.py", "code/params.py", input_file],
    parameters={"case_id": case_id, "seed": seed, "settings": settings,
                "validator_version": "v1", "library_versions": library_versions})
result = checkpoint.load(validate_saved_case)  # 重算可行性等便宜检查，不重复求解
if result is None:
    result = solve_case(case_id)
    checkpoint.save(result, validate_saved_case)
```

`validate_saved_case` 必须检查存储结果的题设硬约束、有限数值与来源并显式返回 True；不能是空壳。dependencies 要包含本算例真正依赖的数据、求解器、验证器及公共代码，不使用示例中的文件名凑清单。种子、容差、求解设置和库版本也要纳入；任何依赖变化均失效。失败/损坏/旧版本缓存不得当成功结果。不要只通过抄写“validated”字段绕过验证。

---

### Step 4.5: ⛔⛔⛔ 每问跑完后的自检流程（核心，每个子问题都必须做）

**这是本步骤防失败的关键。每完成一问的代码 + JSON 后，必须按下面流程做自检，
满足要求才能进入下一问。** 不要写完所有问题再统一自检 — 那样发现问题要回头改, 浪费 turn 预算。

#### ⛔⛔⛔ 数据自检铁律（读到这里先记死，贯穿全部自检环节）

**核心原则：全精度数据一个字节不删，但你（AI）永远不许把整个 `results.json` 读进上下文。** 所有对结果数据的核对，一律由 Python 脚本读文件重算，只把「结论」打印给你看。原因：`problem_*_results.json` 常含 301 步 × 数百部件的全精度时序数组（可达 10+ MB / 数十万行），一旦你 `Read` / `cat` / `Grep` 全文，会瞬间撑爆上下文——本地大模型直接失败，经中转的 GPT 会因协议翻译超长而反复 `api_retry` 卡死。**这与精度无关：数据照样全精度写盘，只是不进你的 token 窗口。**

**⛔ 规则 A — 禁止整读结果 JSON。** 对 `figures/*_results.json`、`figures/all_results.json` 这类结果文件，**禁止** `Read` 整个文件、禁止 `cat`、禁止 `Grep` 全文捞数值。要看内容，只能跑下面的 `summarize` 脚本拿 KB 级摘要（字段 → 长度 / 数值范围 / 前 3 个样本）：

⛔ 先用 **Write** 工具把下面的内容原样存成文件，再运行后面的命令；不要改回 heredoc（`<< 'EOF'`）——本机 Bash 会把成对的反斜杠 `\\` 吃成一个（加引号也一样），正则、LaTeX 换行会被悄悄改坏。

（1）用 **Write** 把下面的脚本存成 `_tmp/comp-code-1.py`：
```python
import json, os, glob
# ⛔ 摘要可以截短数组，但不能悄悄丢字段：旧版每层只显示前 6 个键且不提示，
#    后面的 violations / 机型分布这类关键字段看不到，RESULTS.md 就只能照残缺摘要写。
#    标量字段全部显示；嵌套太深或字段太多时明确列出被折叠的键名，需要时按路径单独取值。
def summarize(v, depth=0):
    if isinstance(v, bool) or v is None: return repr(v)
    if isinstance(v, (int, float)): return repr(v)
    if isinstance(v, list):
        n=len(v); nums=[x for x in v if isinstance(x,(int,float)) and not isinstance(x,bool)]
        if nums: return f'list[{n}] range=[{min(nums):.6g},{max(nums):.6g}] sample={v[:3]}'
        if v and isinstance(v[0], (list,dict)): return f'list[{n}] of {type(v[0]).__name__}, first={summarize(v[0], depth+1) if depth<2 else "…"}'
        return f'list[{n}] sample={str(v[:3])[:80]}'
    if isinstance(v, dict):
        items=list(v.items())
        if depth>=3: return f'dict[{len(items)} 个键: {", ".join(map(str, list(v)[:20]))}{" …" if len(items)>20 else ""}]'
        scalars=[(k,x) for k,x in items if not isinstance(x,(list,dict))]
        nested=[(k,x) for k,x in items if isinstance(x,(list,dict))]
        parts=[f'{k}: {summarize(x,depth+1)}' for k,x in scalars[:60]]
        if len(scalars)>60: parts.append(f'…另有 {len(scalars)-60} 个标量字段: {", ".join(str(k) for k,_ in scalars[60:100])}（按路径单独取值）')
        parts+=[f'{k}: {summarize(x,depth+1)}' for k,x in nested[:12]]
        if len(nested)>12: parts.append(f'…另有 {len(nested)-12} 个嵌套字段: {", ".join(str(k) for k,_ in nested[12:40])}（按路径单独取值）')
        return 'dict{'+', '.join(parts)+'}'
    return f'{type(v).__name__}={str(v)[:60]}'
for f in sorted(glob.glob('figures/*_results.json')):
    sz=os.path.getsize(f)
    d=json.load(open(f,encoding='utf-8'))
    print(f'\n=== {os.path.basename(f)} ({sz//1024}KB) ===')
    if isinstance(d, dict):
        for k,v in d.items(): print(f'  {k}: {summarize(v)}')
    else: print(f'  {summarize(d)}')
```

然后运行：
```bash
python _tmp/comp-code-1.py
```

**⛔ 规则 B — 自检 / 审计脚本只准输出结论，禁止 print 整个数组。** `constraint_audit.py`、`event_breakdown_audit.py`、`validate_constraints()` 等所有自检脚本：用 Python **读全精度文件、重算每一条约束**（算得比你肉眼准，精度全在），但**只准 `print` 结论**——`PASS` / `FAIL`、`n_violations=N`、每条约束的 `max_error`，以及**最多 5 条**越界样本的定位（如 `t=137 gap=-0.0047 超限`）。**禁止 `print` 整段数组 / 整个 dict / 整个 DataFrame。** 你只读这份 KB 级审计报告来决定「过 / 回去改」，自检链条完整、且比 grep 猜数更可靠。

```python
# constraint_audit.py 输出范式（✅ 对 / ❌ 错）
# ✅ 只吐结论：
print(f"[Q1] PASS={ok}  n_violations={nv}  max_gap_error={maxe:.3e}")
for s in violations[:5]:               # 最多 5 条定位
    print(f"    VIOLATION t={s['t']} gap={s['gap']:.4g}")
# ❌ 绝对禁止（会把全精度大数组灌进 AI 上下文）：
# print(results)          /  print(json.dumps(data))  /  print(df.to_string())
```

**规则 C — 终端编码与计算分开处理。** 优先使用运行入口的 UTF-8 输出，运算符用 ASCII 保证兼容。若仅末尾日志编码失败，修日志后从同版本检查点重验已落盘结果、补齐汇总；不要因此重复长求解。仍缺进程结束证据或必要结果时保持未完成，不能忽略异常宣称成功。

> 说明：约束闭环审计（第 97 行）、事件源审计（第 128 行）都遵循本规则——脚本重算用全精度、给 AI 的只有结论。全量数据仍完整写盘供下游 paper-figure 使用，精度零损失。

首次按以下顺序读取适用规则；后续问题复用当前版本规则，但各自执行适用的结果检查：

**第 1 步：必读（所有题型）**

```
Read references/checks/_index.md         # 自检总索引（仅第 1 问读, 后续可跳过）
Read references/checks/consistency.md    # 建模-代码契约 + 物理参数引用 + 自动化约束验证代码
Read references/checks/sanity_check.md   # 自动数值审查 + 9 问背景审查 + 编程 Bug 排查
```

**第 2 步：根据本问的题型选读 1 个分类自检文件**

| 本问类型 | Read 哪个 |
|---|---|
| 优化类（调度/选址/路径/分配/规划/求最优值）| `references/checks/optimization.md`（可行性、最优性证据与有界验证）|
| 预测类（时间序列/回归/分类）| `references/checks/prediction.md` |
| 评价类（TOPSIS/AHP/熵权法/排名打分）| `references/checks/evaluation.md` |
| 物理/几何（碰撞检测/动力学/ODE/SAT 检测）| `references/checks/physical.md` |
| 统计/实证/图论 | `references/checks/sanity_check.md` 通用检查与本题能力清单；按实际模型补检，不寻找不存在的 S/G 区段 |

**第 3 步：把自检结论写到 `_tmp/problem_N_check.md`，每条 ✅/⚠️/❌**

**⛔⛔ 第 3.5 步：任务对齐硬断言 `validate_capability()`（核心升级——自检从"数值合法"到"能力真做到"，方向无关）**

`validate_constraints()` / `constraint_audit.py` 只查"数值合法"（∈[0,1]、sum=1、约束不越界）——但**数值全合法 ≠ 这段代码真解决了那个能力**（逻辑回归的输出也 ∈[0,1]、sum=1）。所以本问代码末尾**必须再写一个 `validate_capability()`**，把该子问题在 `CAPABILITY_CHECKLIST.json` 里每条能力的 **`falsifiable_check`** 逐条翻译成**可证伪的运行时断言**：**断言不过就 `raise`、中断本问，而不是记个注释继续出图。**

```python
# code/problem_N.py 末尾 —— 任务对齐硬断言（断言内容来自能力清单的 falsifiable_check，方向无关）
def validate_capability():
    # 逐条把本问能力的 falsifiable_check 变成断言。下面按不同方向举例，你按本题实际写：
    # 【真伪/需外部真值类】禁代理标签 + 去泄漏后指标显著优于随机 + 金标准来源已声明
    assert LABEL_SOURCE not in ("file_id", "filename_prefix", "row_index"), \
        "[能力不成立] 标签来自非语义元数据(ID/文件名)，是代理冒充真伪判别"
    # 仅当能力清单有题设依据的最低性能要求时验证该要求；
    # AUC 接近/低于 0.5 本身不能证明循环论证，也不凭空设置 MARGIN。
    assert GOLD_STANDARD_SOURCE, "[能力不成立] 真伪判别未声明金标准来源(人工标注/外部核查)"
    # 【抽取类】结果带 span 位置 + 抽取器非纯词典
    # assert all("span" in r and r["span"] for r in extracted), "[能力未交付] 本题要求的抽取位置缺失"
    # 【优化类】声称的硬约束真进了求解器(非事后配平)
    # assert constraint_in_solver_model, "[能力不成立] 约束未进模型，是事后配平"
    # 【CV分割类】输出逐像素 mask 而非仅分类标签
    # assert output_mask.shape == expected_mask_shape, "[能力未交付] mask 形状不符合题设"
    print(f"[Q{N}] validate_capability PASS")

validate_capability()   # ⛔ 不过即 raise 中断，禁止 try/except 吞掉后继续
```

> - **断言内容不由本 SKILL 预置**（那会锁死方向）——一律**从该问能力清单的 `falsifiable_check` 字段来**，写清"什么情况判不成立"。NLP/优化/CV/时序/RL 各写各的，机制通用。
> - ⛔ **禁止把 `validate_capability` 写成永远为真的空壳**（如 `assert True`）或 `try/except` 吞掉——那等于没有。断言必须真能在"代码降维/用代理"时炸出来。
> - 在 `_tmp/problem_N_check.md` 记录：`validate_capability: PASS/FAIL + 各条断言`。FAIL 按第 4 步处理（修代码到真做到，不是删断言）。

**第 4 步：处理 ❌**

- 任何 ❌（含 `validate_capability` raise） → 修代码 → 重跑 → 重新自检
- ⛔ **`validate_capability` 不过，只能"把能力真做出来"，绝不许删断言/改成空壳/降低阈值蒙混**
- 同一问最多修 3 轮，且共用引擎预算；仍失败则保存检查点与真实失败原因，仅无依赖的其他问题可以继续，整步骤不得假报成功或自动改上游模型

**第 5 步：全部 ✅ 或最多 ⚠️ → 把本问的方法 + 关键结果写到 RESULTS.md 对应章节，立即下一问**

⛔ **关键纪律**：
- 规则首次/版本变化/上下文丢失时读取；当前版本已在上下文时不反复读同一文件
- 每问都要验证新结果；共用验证函数与本轮已执行的同版本证据，不为多个报告名重复求解或重复调用外部模型

### Step 5: 编写主程序

`code/main.py` 串联所有子问题，汇总结果到 `figures/all_results.json`。

主程序需支持复用依赖指纹一致且验证通过的逐算例检查点，不能在逐问全部跑完后又无条件全量运行一次。
复现入口仍须能够从空缓存完整运行；本轮有当前真实执行证据时，不强制清缓存再证明一次复现。

### Step 5.5: 模型检验（根据题型自主判断）

根据题目类型，选择合适的模型检验方式。不是所有题都需要灵敏度分析 — 自己判断：

- **优化类**（调度/选址/路径）→ 按题目/建模报告需要检查关键参数影响；不是所有优化题都默认加 ±20% 扫描
- **预测类**（时间序列/回归）→ 交叉验证 + 残差分析 + 多模型对比
- **评价类**（TOPSIS/AHP/熵权法）→ 权重稳定性分析：微调权重看排名是否变化
- **图论/网络类** → 参数灵敏度（边权/容量变化对最优解的影响）
- **统计/实证类** → 稳健性检验（替换变量、子样本、工具变量）

如果判断需要灵敏度分析，执行以下步骤：

Read MODELING_REPORT.md for the sensitivity analysis plan. For each key parameter identified:

1. Write `code/sensitivity_analysis.py` using the justified parameter range and experiment budget from the modeling plan; ±20% / 10 steps are examples, not mandatory defaults
2. Reuse already validated runs with identical dependencies and settings; solve only genuinely new parameter cases and record their feasibility/status as well as objective values
3. Save results to `figures/sensitivity_results.json`:
```json
{
  "parameter_name": {"values": [...], "objective": [...]},
  "parameter_name2": {"values": [...], "objective": [...]}
}
```
4. Execute the script and verify results are reasonable

When this analysis is required, preserve its real data for later figures/writing. Do not invent an extra experiment solely because a figure template has a sensitivity slot; do not omit an analysis that the task actually requires.

### Step 6: 结果验证 + 实现清单对照

**逻辑检查接入现有逐问验收，不新开一轮求解：** 本问有
`LOGIC_CONTRACT_MACHINE` 或适用的数据事实时，使用 `_utils/logic_audit.py`
核现有结果；已执行且合同、输入、代码、结果、检查器版本均未变时复用证据。
完整阶段可运行 `python _utils/logic_audit.py --stage code`。
局部任务只核授权问题的合同和结果；需使用 `--contract`、`--facts`、`--figdir`、
`--codedir` 指定本问材料时，先准备并核对这些路径，不拿全局默认合同替代缺失的局部合同。
不同问题复用同名量时用 `problem_1_results.json::cost` 这类文件限定键；
近零比较同时明确有依据的 `abs_tol`，不随意改容差迎合结果。
退出码 0 仅表示已有可检查证据未见矛盾，1 表示具体违规，2 表示没有可查的合同/登记。
对 2 先核对应文件、字段与适用性：确实没登记就不阻塞、不算失败，但报告里写"未检查（原因）"，
不能冒充通过，也不自动触发全问重算（与 references/checks/sanity_check.md 同一口径）；
对 1 定位真实矛盾并只修受影响项，继续共用原返修预算。
跨问一致性终检用 `python _utils/cross_problem_check.py`（读建模阶段的跨问登记，
先把各问实际求出的结果回填到登记的 observed 再跑；退出码含义同上）。
⛔ 跑任何 `_utils/` 检查前先确认脚本文件存在：Python 找不到脚本时同样返回 2，
和"缺登记、软跳过"分不出来；脚本缺失要停下报告，不能当作跳过。
真实硬约束和能力要求仍必须验证，逻辑检查不能替代这些验证。

- 数值范围：概率在[0,1]、非负数、非 NaN/Inf
- 一致性：子问题间不矛盾
- 收敛性：优化器是否收敛
- 统计检验：p 值在 [0,1]；测试集 R² 可以为负（差于均值预测），需要解释与改进，不得裁成 0 或当作程序错误无限重算

**⛔ MANDATORY: 对照 Step 1 的实现清单，逐项验证：**
```bash
echo "=== 实现清单对照 ==="
echo "检查每个子问题的结果文件是否存在且非空："
for f in figures/problem_*_results.json figures/all_results.json; do
    if [ -f "$f" ] && [ -s "$f" ]; then
        echo "  ✅ $f ($(wc -c < "$f") bytes)"
    else
        echo "  ❌ $f — MISSING or EMPTY"
    fi
done
# 灵敏度数据按题目与建模报告的实际要求验收，关键词匹配只是提示
if [ -f figures/sensitivity_results.json ]; then
    echo "  ✅ figures/sensitivity_results.json (灵敏度分析数据)"
elif [ -f MODELING_REPORT.md ] && grep -qE '灵敏度|sensitivity' MODELING_REPORT.md; then
    echo "  ⚠ 核对建模报告中的灵敏度要求及已有数据路径，不仅凭关键词重开计算"
fi
echo ""
echo "检查代码文件是否存在："
for f in code/*.py; do
    [ -f "$f" ] && echo "  ✅ $(basename $f)" || echo "  ❌ $(basename $f)"
done
```

**如果有 ❌，必须回去补完再继续。** 特别注意：
- `figures/all_results.json` 必须存在（paper-figure 依赖它画图）
- 每个子问题的 `figures/problem_N_results.json` 必须存在
- 灵敏度数据仅在题目/建模报告确实要求时必须；可复用已登记的其他结果路径，不因示例文件名不同重复求解

### Step 7: 结果汇总

保存到 `RESULTS.md`：每个子问题的方法、关键结果、数据文件路径、代码文件清单。

**⛔⛔ 关键结果数字必须从 JSON 取、并登记对账（零额度，两模式都跑）：** RESULTS.md 里写的每个关键结果数字（目标值、架次/台数/个数、分类计数、指标、违约数、对比基线等），先用脚本从 JSON 取真实值，把输出的 `RESULTS_KEYS` 块原样贴进 RESULTS.md，正文只引用块里的数：
```bash
# 列出本问要引用的字段（字段是 dict 时自动展开到每个子项）；输出是一段 <!-- RESULTS_KEYS ... --> 注释块
python _utils/results_consistency_check.py --emit problem_1_results.json::summary problem_1_results.json::type_counts
# 写完 RESULTS.md 和 all_results.json 后对账：汇总↔分问、RESULTS_KEYS↔当前 JSON
python _utils/results_consistency_check.py
RCC=$?   # 0=已对账字段一致 1=同一字段两处数值不同(必修) 2=没有可对账内容(说明还没登记 RESULTS_KEYS)
[ -f _utils/results_consistency_check.py ] || RCC=127   # 脚本缺失时 python 也返回 2，不能当成"跳过"
case "$RCC" in 0|1|2) ;; *) echo "❌ RCC=$RCC：结果数字对账没跑成（脚本缺失/解释器不可用），不能当作通过，停止并报告" ;; esac
```
> - ⛔ 不要凭记忆或 stdout 印象手写数字（实测出现过"代码没打印过机型分布，RESULTS.md 却写了一套机型分布"）。stdout 没打印、摘要里没看到的数，先按路径取值再写。
> - `RCC=1` 以当前分问 JSON 为准修 RESULTS.md / 重新生成 all_results.json；只有确认分问结果本身算错时才改代码重跑该问。**后台在本步完成时会自己再跑一遍这项对账，不一致不会算完成。**
> - 分问结果重算过（任何原因），RESULTS_KEYS 块和汇总都要重新生成。

**⛔⛔ 同时产出 `DELIVERABLES.json`（机器可读的交付清单，第 7 道闸的对账基准）：** 把"本次真正产出了哪些交付物"逐条列清，供 `delivery_audit.py` 核对"声称的都真产出了"。这是防"声称与产物不符"（声称有测试集预测/五元组结果，产物里却没有）的地基。格式：
```json
{"deliverables": [
  {"path": "figures/problem_1_results.json", "desc": "任务一：事件五元组抽取结果"},
  {"path": "output/predictions_test.csv",    "desc": "测试集预测产物"}
]}
```
> ⛔ 只列**真已产出**的文件；不要把"计划要做但没做"的写进去（那会被对账闸抓成"声称与产物不符"）。反过来，题目/建模报告要求的产物若没产出，别靠删清单蒙混——回去补做。

**⛔⛔ 交付真实性闸（红线四延伸 · 防"交付偷工/声称不符/暗中抽样冒充全量" · 零额度，两模式都跑）：** 结果汇总后必跑 `delivery_audit.py`：
```bash
python _utils/delivery_audit.py --codedir code --deliverables DELIVERABLES.json --results RESULTS.md
DA=$?   # 0=通过 1=HARD FAIL(声称产物缺失/为空,或代码抽样却没在RESULTS声明) 2=缺清单跳过
[ -f _utils/delivery_audit.py ] || DA=127   # 脚本缺失时 python 也返回 2，不能当成"跳过"
case "$DA" in 0|1|2) ;; *) echo "❌ DA=$DA：交付真实性闸没跑成（脚本缺失/解释器不可用），不能当作通过，停止并报告" ;; esac
```
> - **交付对账**：`DELIVERABLES.json` 里每个声称产物必须真实存在且非空——声称有、实际无/空 → HARD FAIL。要么真产出，要么别声称。
> - **抽样透明**：实际用于训练/计算的数据若截断且未说明范围，需补核对与如实声明。`print(df.head())` 只作预览，`train_test_split` 是数据集划分，均不等于暗中舍弃数据；不要因此强迫改成全量训练或取消独立测试。
> - ⛔ **`DA=1` 必须先修再往下**，快速模式也不跳过——它零成本，拦的是"论文声称的东西根本没做/数据缩水没交代"这类交付级硬伤。

**⛔⛔ 标签泄漏/循环论证闸（红线四延伸 · 防"虚高指标冒充真本事" · 零额度，两模式都跑）：** 含机器学习/分类/判别/评分（有 AUC/准确率/F1 等**分类性能**指标）的题，结果汇总后必跑 `leakage_audit.py`。**⚠ 注意：本闸只认分类/判别性能指标，故意不认 R²/拟合优度**——数模曲线拟合/插值题 R²=0.999 是正常拟合优度、无泄漏概念，不会被本闸触发或误伤：
```bash
python _utils/leakage_audit.py --codedir code --results RESULTS.md
LK=$?   # 0=静态无待补项 1=需补评估说明(不证明泄漏) 2=无内容可查
[ -f _utils/leakage_audit.py ] || LK=127   # 脚本缺失时 python 也返回 2，不能当成"跳过"
case "$LK" in 0|1|2) ;; *) echo "❌ LK=$LK：标签泄漏闸没跑成（脚本缺失/解释器不可用），不能当作通过，停止并报告" ;; esac
```
> - **高分举证**：对提示字段先确认是否是分类指标，再在本轮已有逐问验收中核对标签来源、数据划分和预处理拟合范围。已有独立评估可直接复用并补说明；只有证实污染或缺必要评估才重算受影响项。高分和关键词都不是“泄漏/无泄漏”的证明，禁止用写入 holdout 一词代替验证。
> - **弱标签回流**：出现弱标签/伪标签生成却无"标签源特征未进评估"声明 → WARN（静态难判准，严格模式重点核）。
> - `LK=1` 必须先补核对，快速模式不跳过；使用现有返修预算，不另开训练或外部评审循环。回归也可能泄漏，必须保留真实划分与特征可用时间检查，不能因脚本不匹配 R² 就免检。

### Step 7.5: 数据输出完整性检查（⛔ 必须通过）

确保所有分析结果都保存为 JSON/CSV，供下一步 paper-figure 读取画图：

```bash
echo "=== 数据输出完整性检查 ==="
echo ""
echo "JSON 数据文件（paper-figure 的输入）："
ls -la figures/*.json 2>/dev/null || echo "  (无)"
echo ""
echo "TABLE 文件："
ls -la figures/TABLE_*.tex 2>/dev/null || echo "  (无)"
```

**⛔ MANDATORY：**
```bash
MISSING=0
# all_results.json 必须存在
if [ -f figures/all_results.json ] && [ -s figures/all_results.json ]; then
    echo "  ✅ figures/all_results.json"
else
    echo "  ❌ figures/all_results.json — MISSING or EMPTY"
    MISSING=$((MISSING+1))
fi
# 灵敏度分析数据（仅按本题已确认的分析计划要求）
if [ -f figures/sensitivity_results.json ]; then
    echo "  ✅ figures/sensitivity_results.json"
else
    echo "  INFO: 未发现默认灵敏度数据路径；按本题要求及已登记文件核对"
fi
echo "Missing: $MISSING"
```

**如果 ❌，必须回去补完再继续。**

**⛔ 不要在这一步生成 PDF 图表或 latex_includes.tex——那是 paper-figure 的职责。**

### Step 7.6: ⛔⛔ 能力清单最终验收（题型无关的"语义达标"闸，所有闸之后的总关）

前面的闸（数据摄入/交付/泄漏/约束）各管一段，这一步拿 comp-prob-analysis 产出的 `CAPABILITY_CHECKLIST.json` 做**逐项总验收**——确认"题目要求的每项能力都真做到了"，而不是只看图够页够文件在。这是防"任务降维"（要 NER/五元组却做成分类、要按事件簇却按行预警）的总关。

```bash
FAST_MODE=0; grep -q 'MH_FAST_MODE=1' CLAUDE.md 2>/dev/null && FAST_MODE=1
python _utils/capability_audit.py --checklist CAPABILITY_CHECKLIST.json --verdict CAPABILITY_VERDICT.json --fast $FAST_MODE
CAPA=$?   # 0=全达标 1=有未达标/缺结论(阻断) 2=无清单跳过
[ -f _utils/capability_audit.py ] || CAPA=127   # 脚本缺失时 python 也返回 2，不能当成"跳过"
case "$CAPA" in 0|1|2) ;; *) echo "❌ CAPA=$CAPA：能力清单验收没跑成（脚本缺失/解释器不可用），不能当作通过，停止并报告" ;; esac
```
> - **machine 项**（judge=machine）：脚本按凭证自动核（如 delivery 项核 required_output 存在非空）。
> - **semantic 项 + 缺凭证的 machine 项**：脚本列进 `SEMANTIC_REVIEW_TODO.md`。**严格模式下你（考官角色）必须逐条判**——拿客观证据当锚（指出哪几行代码/哪个产物支撑该能力），对照 `criterion` 给 `verdict(PASS/FAIL)+evidence+note`，写进 `CAPABILITY_VERDICT.json`，再重跑本闸。⛔ 不许问自己"我做了吗"（会自证），要拿代码/产物硬证据核。
> - **`CAPA=1` 必须先修再往下**：能力项判 FAIL（如"按新闻行预警、未按事件簇"）说明题目要求的能力没做到或做降维了——回去补做，不是改结论。
> - **快速模式**：semantic 项缺结论降级为提示（不阻断），但 machine 项自动核与已判 FAIL 仍阻断。
> - ⛔ **天花板（诚实认知）**：本闸核不出"清单里根本没列的能力"——清单完备性取决于 comp-prob-analysis 阶段拆得全不全；semantic 判定靠考官 AI，与答题同源、有共同盲区。它**显著降低降维/漏做的漏网率，但不是万无一失**。清单尽量拆全、严格模式认真判，是它有效的前提。

## 关键规则

- **comp-code 只负责数据采集、统计分析、输出结果数据（JSON/CSV）。不画图。**
- **不在本步骤排版论文 PDF 图表。** 不调用会阻塞无人值守进程的 `plt.show()`；必要数值诊断保存数据/统计，视觉验证交给图表步骤。不能为避免绘图而省略真实残差或可行性验证。
- **图表 PDF 全部由下一步 paper-figure 生成。** paper-figure 会读取 comp-code 输出的 JSON 数据，按 recipe 系统生成高质量 PDF。
- **⛔ 求解器/优化器超时设置：** 不要设太短的超时（如 120 秒）。竞赛数据量可能很大，求解器需要足够时间。推荐设置：
  - 小规模问题（变量 <100）：`timeout=300`（5 分钟）
  - 中规模问题（变量 100-1000）：`timeout=600`（10 分钟）
  - 大规模问题（变量 >1000）：`timeout=1800`（30 分钟）
  - 超大/难解问题（变量 >5000 或强对称 MILP）：`timeout=3600`（1 小时，硬上限）
  - ⛔ **求解器 timeout 最多设到 3600（1 小时），不要更长**：引擎对整个步骤有 5400 秒（1.5 小时）"无输出超时"保护，求解器上限压在 1 小时以内可留足缓冲——即使求解器全程不打印，也是它自己先优雅超时退出（能拿到已有可行解），而不会被引擎当"卡死"粗暴杀掉丢结果。
  - 所有求解器都必须打印进度（每 30 秒输出一次当前最优解），防止无输出超时被系统杀掉
- **⛔ 求解器卡死（不是慢）怎么认、怎么办：** CPU 用量不再增长、日志停在半行不动、连自己设的时间上限都停不下来，就是卡死了，不是在算。PuLP 自带的 CBC 2.10.3 在 Windows 上会这样卡在割平面那一步（日志最后一行停在 `Cut generator … (TwoMirCuts)` 之类）。**不要反复重跑同一条命令等它自己好，也不要一个个去杀进程**：①关掉日志最后停住的那类割平面再解（PuLP 写 `PULP_CBC_CMD(options=["twoMirCuts off"])`，直接调 cbc 写 `-twoMirCuts off`）；②还不行就换 HiGHS（`pulp.HiGHS(timeLimit=...)` 或 `scipy.optimize.milp`，运行环境里都有）。在 RESULTS.md 写明换了什么、为什么。执行器发现后台命令长时间没有任何进展会结束它。
- **⛔ 绝不按进程名结束进程。** `taskkill` 的映像名参数（`/IM`、`/FI "IMAGENAME eq ..."`）、`pkill`/`killall`、`Stop-Process -Name`、`Get-Process ... | Stop-Process`、`wmic process ... call terminate` 一律禁止：**Modex 后端跑的就是你算题用的那个 python.exe**，按名字杀会把后端连同本步骤的全部结果一起带走（现象是软件突然弹「后端异常退出」）。这类命令会被守卫直接拒绝。
  - 脚本跑飞了怎么办：①**前台执行并设合理超时**（见上面的求解器超时表），等它自己超时退出，能拿到已有可行解；②确实要中断**只结束你自己启动的那一个进程**——起进程时就把 PID 记下来，不要事后按名字找：
    - bash 里后台起的（`python code/solve.py & MY_PID=$!`）：用 `kill $MY_PID`，不退再 `kill -9 $MY_PID`。⛔ **不要把 `$!` 交给 `taskkill //PID`**：Git Bash 的 `$!`（以及 `pgrep`、`ps` 第一列）是 MSYS 自己的编号，不是 Windows 进程号（同一个进程 `$!`=96348 而 Windows PID=9708），拿去 taskkill 会 `/F` 掉另一个不相干的进程。bash 的 `kill` 认得 `$!`，对 python.exe 同样有效。
    - Python 里起的（`p = subprocess.Popen(...)`）：`p.terminate()` / `p.kill()`，或 `taskkill /PID <p.pid> /F`——`Popen.pid` 和 `tasklist` 里看到的才是真正的 Windows 进程号。
  - ⛔ 不要「清理残留 python/node 进程」。那些进程里有后端、有 Claude CLI，不是你的残留。
- 主输出文件：`RESULTS.md` + `figures/*.json`
- **⛔ 禁止整读结果 JSON（见 Step 4.5「数据自检铁律」）：** `figures/*_results.json` 常含全精度时序大数组，**绝不 `Read`/`cat`/`Grep` 全文**——只用 summarize 脚本拿摘要、用审计脚本拿结论。全精度数据照常写盘供 paper-figure 用，但不进 AI 上下文。
- 临时文件放 `_tmp/` 目录
- 代码必须能运行：写完必须执行验证
- 结果必须保存为 JSON/CSV 文件（供 paper-figure 读取画图）

<data_quality>
### Data generation quality (when generating/simulating data without user uploads)

When no user data is available and you need to generate or simulate data:

1. **Realistic ranges**: values must match the problem domain — e.g., temperature in °C not arbitrary 0-1, population in millions not random integers
2. **Meaningful patterns**: data should show the trends/relationships the model is designed to capture — e.g., if modeling seasonal demand, the data should have seasonal patterns
3. **Truthful simulation**: derive outputs by executing the declared mechanism. Never prescribe which method wins, alter differences for visual appeal, or remove real outliers to make charts prettier. Choose sample size by numerical/statistical accuracy, not a fixed plotting quota; preserve full-precision results. Simulated data must be identified as simulated, not passed off as observations.
4. **Consistent with problem statement**: all generated numbers must be traceable to the problem description — if the problem says "30 provinces", generate 30 data points, not 10
5. **Reproducible**: set random seeds (`np.random.seed(42)`) so results are deterministic
</data_quality>

- 代码要有注释（附录评审加分项）
- 数据路径用相对路径
- 基本异常处理，一个子问题失败不能全崩
- requirements.txt 必须生成
- 大文件：先用 Write 写骨架（各节标题 + 文末一行唯一占位），再用 Edit 逐节把占位替换成正文（每次 ≤150 行）；⛔ 不要用 Bash heredoc（`cat << 'EOF'`）写文件——本机会把成对的 `\\` 吃成一个，加引号也一样

## 详细参考（按需 Read，不要一次全读）

主流程已在 Step 0–7.5。以下是按主题搬到 `references/checks/` 的深度参考，按 Step 4.5 的指引在每问跑完时打开：

| 触发场景 | Read 哪个文件 |
|---|---|
| 第 1 问开始前（仅 1 次）| `references/checks/_index.md` |
| 任何子问题跑完 | `references/checks/consistency.md` |
| 任何子问题跑完 | `references/checks/sanity_check.md` |
| 优化类子问题 | `references/checks/optimization.md`（可行性、最优性证据与有界验证）|
| 预测类子问题 | `references/checks/prediction.md` |
| 评价类子问题 | `references/checks/evaluation.md` |
| 物理/几何题 | `references/checks/physical.md` |
| 写代码遇到具体 bug | `references/error_prevention_code.md`（按题型查防错条目）|

⛔ **每问的自检流程见 Step 4.5，不能跳过、不能合并、不能等到所有问跑完才统一自检。**

## 检查证据与返修范围

检查与返修遵循 `_utils/quality_gate_contract.md`。数据推导值不一定逐字出现在原始 JSON 中，必须先核对计算、单位与舍入；禁止为迎合检查删掉真实结果。静态特征匹配不能替代能力项与实际运行证据。通过标记只能在真实核对之后写入；缺少标记是待核对状态，不是模型错误。不要自行追加固定公式数量、隐藏安全裕度或无限重复检查。
