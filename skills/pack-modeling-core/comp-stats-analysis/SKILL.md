---
name: comp-stats-analysis
description: "统计建模大赛数据采集与统计分析。按 TOPIC_PLAN.md 取得用户/公开/模拟数据，逐研究问题建模，输出结果文件、数据来源登记与画图数据。Use when user says \"统计分析\", \"数据采集\", \"stats analysis\"."
argument-hint: [topic-plan-notes]
---

# 统计建模大赛：数据采集与统计分析

> **Cross-Agent Compatibility Note (MathAgent Modeling Kit)**: Ensure the workspace was initialized via `mma init <dir> --preset <preset>` (or MCP `init_workspace`), which creates `data/`, populates `_utils/` & `_templates/`, and writes `.mh/writing_spec.json` (single source of truth for `fast_mode`, `bigdata`, `stats_mode`, `problem_scope`, `preset`, mirrored into `AGENTS.md`/`CLAUDE.md`). **Always run Python scripts via `mma python <script.py>`** (uses the bundled 254+ pkg scientific runtime); treat `data/` and `user_data/` interchangeably (prefer `data/` when populated). Ignore any legacy desktop-backend/Modex wording below (`TaskOutput`, `后台自动还原`); invoke kit commands via `mma <subcommand>` or the `mathagent-modeling` MCP tools.

按选题规划采集数据并完成统计分析：**$ARGUMENTS**

## 本步定位（先读这段）

- 统计建模大赛**不追求"算得对"，追求"自圆其说"**：数据从哪来、怎么处理、用什么方法、得到什么结果、能说明什么，前后对得上、如实报告。
- 本步只做五件事：取得数据 → 清洗与描述统计 → 逐研究问题建模 → 诊断与稳健性 → 写结果文件。**不画论文图、不写论文、不改 `TOPIC_PLAN.md`**（规划有问题写进 `UPSTREAM_ISSUES.md`）。
- 三条底线：① 流程跑通，每个研究问题都有结果文件；② 没做的检查写"不适用/未检查"，绝不写"通过"；③ 数据可以是模拟的，但必须如实标注"模拟数据"，**绝不编造真实机构来源**。
- 数模那套"算对类"检查（约束闭环、题面参数保真、方法声称扫描、能力清单、逻辑合同、跨问一致、单位审计、物理合理性）对本步**不适用**：不跑、不写通过、不写 AUDIT_OK 凭证（清单见 Step 6）。

## ⚡ 模式检测（第一步先跑）

```bash
STATS_MODE=0; grep -q 'MH_STATS_MODE=1' CLAUDE.md 2>/dev/null && STATS_MODE=1
FAST_MODE=0;  grep -q 'MH_FAST_MODE=1' CLAUDE.md 2>/dev/null && FAST_MODE=1
FLOW_PER_Q=0; grep -q 'MH_FLOW_PER_PROBLEM=1' CLAUDE.md 2>/dev/null && FLOW_PER_Q=1
echo "STATS_MODE=$STATS_MODE FAST_MODE=$FAST_MODE FLOW_PER_PROBLEM=$FLOW_PER_Q"
[ "$STATS_MODE" = 1 ] || echo "⚠ CLAUDE.md 没有 MH_STATS_MODE=1 标记：本技能只服务统计建模，按 TOPIC_PLAN.md 继续，最终说明里提一句"
```

- `FAST_MODE=1`（速度优先）：仍必须取得数据、每个研究问题跑出真实结果、写齐下文"完成铁律"的全部文件并通过产出验证；**只跳过**规划之外的额外稳健性/异质性分析、反复调参打磨和重复重跑。
- `FAST_MODE=0`（默认）：按规划做完诊断与稳健性。

## 输入

1. `TOPIC_PLAN.md` — 题目（第一行 `# 题目`）、`### 研究问题N：短标题`、数据获取计划、变量定义、研究假设、图表预规划（**只读**）
2. `user_data/` — 用户上传的数据（**只读**，清洗结果另存 `data/processed/`）
3. `CLAUDE.md` 的标记；`checkpoint_feedback.md`（若有，先看标题针对哪一步：针对上一步的意见只作偏好参考）

## ⛔⛔⛔ 完成铁律（最高优先级）

| 必须产出 | 内容 |
|---|---|
| `DATA_SOURCES.json` | 每个数据集的来源登记（格式见 Step 1.4） |
| `data/raw/`、`data/processed/` | 公开下载或模拟生成的原始数据；清洗后的分析数据 |
| `code/main.py`、`code/data_prep.py`、`code/problem{N}.py` | 入口、数据准备、每个研究问题一份（N 从 1 起） |
| `figures/problem_{N}_results.json` | 每个研究问题一份，与 TOPIC_PLAN.md 的研究问题一一对应 |
| `figures/all_results.json` | 汇总，键 `problem_1`、`problem_2`… |
| `figures/descriptive_stats.json` | 描述统计（写作步骤据此生成描述统计表） |
| `RESULTS.md` | `## 数据说明`、每个研究问题一节、`## 图表数据对照`、末尾 RESULTS_KEYS 块 |
| `DELIVERABLES.json` | 真实产出的交付清单 |

⛔ `end_turn` 前自问：研究问题几个、是不是每个都有 `code/problemN.py` 和非空结果 JSON？`DATA_SOURCES.json` 登记的文件都在吗？用了模拟数据，RESULTS.md 写明"模拟"了吗？下面的验证跑过且退出码为 0 吗？任何一项为"否"就不得声称完成；预算耗尽时保留进展、如实报告缺什么，不编造结果。

⛔ **结束前必跑产出验证**（通过时退出码 0，不通过时 1）：
```bash
PASS=true
for f in TOPIC_PLAN.md DATA_SOURCES.json code/main.py code/data_prep.py figures/all_results.json figures/descriptive_stats.json DELIVERABLES.json; do
  [ -s "$f" ] && echo "✅ $f" || { echo "❌ 缺 $f 或为空"; PASS=false; }
done
[ -f RESULTS.md ] && SZ=$(wc -c < RESULTS.md) || SZ=0
[ "$SZ" -ge 1024 ] && echo "✅ RESULTS.md ($SZ)" || { echo "❌ RESULTS.md 缺失或过小 ($SZ)"; PASS=false; }
grep -q '^## 数据说明' RESULTS.md 2>/dev/null || { echo "❌ RESULTS.md 缺 '## 数据说明' 一节"; PASS=false; }
grep -q '<!-- *RESULTS_KEYS' RESULTS.md 2>/dev/null || { echo "❌ RESULTS.md 缺 RESULTS_KEYS 块（用 --emit 生成，见 Step 5.3）"; PASS=false; }
K=$(bash _utils/count_subproblems.sh TOPIC_PLAN.md 2>/dev/null)
case "$K" in ''|*[!0-9]*) echo "⛔ 研究问题计数没跑成（_utils/count_subproblems.sh 缺失或出错）：本项未核对"; PASS=false; K=0 ;; esac
if [ "$K" -ge 1 ]; then
  n=1
  while [ "$n" -le "$K" ]; do
    [ -s "figures/problem_${n}_results.json" ] || { echo "❌ 研究问题 $n 缺 figures/problem_${n}_results.json"; PASS=false; }
    [ -f "code/problem${n}.py" ] || { echo "❌ 研究问题 $n 缺 code/problem${n}.py"; PASS=false; }
    n=$((n+1))
  done
  echo "研究问题 $K 个，逐个核对完毕"
else
  echo "⚠ TOPIC_PLAN.md 数不出 '### 研究问题N：…' 标题，覆盖情况无法按规划核对"
  ls figures/problem_*_results.json >/dev/null 2>&1 || { echo "❌ 一个研究问题的结果都没有"; PASS=false; }
  grep -q 'TOPIC_PLAN' UPSTREAM_ISSUES.md 2>/dev/null || { echo "❌ 未在 UPSTREAM_ISSUES.md 记录'规划缺研究问题标题'"; PASS=false; }
fi
python _utils/results_consistency_check.py >/dev/null 2>&1; RCC=$?
[ -f _utils/results_consistency_check.py ] || RCC=127
case "$RCC" in 0) echo "✅ 结果数字对账一致" ;; 1) echo "❌ 结果数字前后不一致（重跑该脚本看明细）"; PASS=false ;; 2) echo "❌ 没有可对账内容"; PASS=false ;; *) echo "⛔ 结果对账没跑成（$RCC）"; PASS=false ;; esac
python _utils/stats_coherence_check.py --stage analysis >/dev/null 2>&1; SC=$?
[ -f _utils/stats_coherence_check.py ] || SC=127
case "$SC" in 0) echo "✅ 规划/数据/结果前后一致" ;; 1) echo "❌ 有自相矛盾（重跑 stats_coherence_check 看 FAIL 行）"; PASS=false ;; *) echo "⛔ stats_coherence_check 没跑成或判为不适用（$SC）：停止并报告"; PASS=false ;; esac
if [ "$PASS" != true ]; then
  echo "⛔ 产出验证未通过：修对应项后重跑本块；预算耗尽就保留进展并如实报告未完成"
  exit 1
fi
echo "✅ 产出验证通过"
```

### 计算执行与进程纪律

- 前台执行计算并设足够的超时；**禁止**把计算放后台再 `end_turn` 等唤醒（回合一结束后台就被回收）。工具自动转后台时用 TaskOutput 等同一任务的最终退出状态。
- 崩溃当场在本轮诊断修复；同一问题最多换 3 种有区别的修法，仍不行就按 Step 3 的"方法变更"处理。
- ⛔ **绝不按进程名结束进程**（`taskkill /IM`、`pkill`、`Stop-Process -Name` 等一律禁止）：宿主 Agent/预览台也可能运行同名 python.exe，按名字杀会误伤宿主进程。要中断只结束自己启动时记下 PID 的那一个；不要"清理残留 python/node 进程"。

## 工作流程

### Step 0: 读规划 + 恢复检查

```bash
[ -f TOPIC_PLAN.md ] || { echo "❌ 缺 TOPIC_PLAN.md：上一步（选题与数据规划）没有产出，停止并报告"; exit 1; }
head -1 TOPIC_PLAN.md
K=$(bash _utils/count_subproblems.sh TOPIC_PLAN.md 2>/dev/null)
case "$K" in ''|*[!0-9]*) echo "⛔ 研究问题计数没跑成（_utils/count_subproblems.sh 缺失或出错）：停止并报告"; exit 1 ;; esac
echo "研究问题数 K=$K"
grep -nE '^### *研究问题' TOPIC_PLAN.md
echo "=== 已有产物（断点续跑时核对） ==="
ls -la DATA_SOURCES.json RESULTS.md DELIVERABLES.json code/*.py figures/*.json 2>/dev/null
ls data/raw data/processed 2>/dev/null || echo "（data/ 下还没有数据文件）"
```

用 Read 读完整个 `TOPIC_PLAN.md`，先输出实现清单，后续逐项打勾：
```
ANALYSIS CHECKLIST（来自 TOPIC_PLAN.md）：
[ ] 数据：<数据集名> — 计划获取方式（用户上传/公开下载/模拟）— 关键字段 — 时间/地区范围
[ ] 研究问题一：<短标题> — 类型（因果/回归/预测/分类聚类/综合评价）— 方法 — 因变量/核心解释变量 — 要报告的统计量
[ ] 研究问题二：…
[ ] 规划数据图：fig_xxx — 需要哪份数据/哪个字段（见 Step 5.5）
```
- 研究问题的编号、顺序、短标题以 `TOPIC_PLAN.md` 的 `### 研究问题N：短标题` 为准；第 N 个研究问题对应 `code/problemN.py` 与 `figures/problem_N_results.json`。K=0（规划缺这类标题）时按规划正文的研究问题顺序编号执行，并在 `UPSTREAM_ISSUES.md` 写明"TOPIC_PLAN.md 缺研究问题标题"。
- 断点续跑：已有结果先只读核对（数据文件、代码、种子是否没变），只补缺失或失效的部分；文件大小不能证明完整。

### Step 1: 取得数据

#### 1.1 用户数据建档（先跑）

```bash
mma python _utils/data_profile.py --out DATA_PROFILE.json
DP=$?
[ -f _utils/data_profile.py ] || DP=127
case "$DP" in 0) ;; 1) echo "⚠ user_data 中的数据文件全部读取失败：先解决编码/格式问题" ;; *) echo "⛔ data_profile 没跑成（$DP）：停止并报告" ;; esac
python -c "import json;m=json.load(open('DATA_PROFILE.json',encoding='utf-8'))['_meta'];print('user_data 已建档数据文件:',m.get('n_files',0),'| 未建档疑似数据:',m.get('unprofiled',[])[:8])" 2>/dev/null
grep -n -A14 '^## 数据获取计划' TOPIC_PLAN.md | head -30
```

- 有可用的用户数据：以它为主，按规划取字段；`user_data/` 只读。用户数据缺规划需要的字段时，缺的部分走 1.2/1.3 补，并分别登记。
- 没有用户数据，或用户数据与规划对不上：按 1.2 → 1.3 的顺序。

#### 1.2 公开数据（限时尝试）

只在 WebSearch/WebFetch 可用时做，**全部数据集合计约 15 分钟、每个数据集最多试 3 个来源**，超时就转 1.3：
- 按"数据获取计划"的机构与指标检索；只下载可直接读取的文件（csv/xlsx/json，或网页上的完整数据表），用 Python `urllib.request` 或 `curl -L` 存到 `data/raw/<英文短名>.<后缀>`，记下网址与获取日期。
- 下载后马上用 pandas 打开核对字段、时间范围与样本量是否对得上规划；对不上就换来源或转模拟。
- 需要登录、付费、验证码或人工交互查询的站点（含大部分数据库终端）不绕过，直接放弃该来源。
- ⛔ 数值只能来自真实取回的文件/网页内容；**不得凭记忆补数、不得把自己编的数说成某机构发布**。从网页表格整理的数据要在 notes 写"整理自 <网址>"。

#### 1.3 模拟数据（拿不到真实数据时）

用户已同意：没有可用数据时用模拟数据完成分析，但必须如实标注。写 `code/simulate_data.py`：
- **固定随机种子**（如 `SEED = 2026`，写进代码、DATA_SOURCES.json 和结果 JSON）。
- **口径贴近规划里的真实指标**：个体与时间结构（如 31 个省份 × 2013–2022 年 = 310 行）、变量名、单位、量级与合理取值范围都按"变量定义"来；可按真实数据常见情况加少量缺失/异常值，供清洗步骤处理。
- **数据生成过程写清楚**：用显式公式与参数生成（如 `y = 1.2 + 0.35·x + 个体效应 + 时间效应 + ε, ε~N(0, 0.5²)`），把公式、参数、噪声、样本量、种子写进 `DATA_SOURCES.json` 的 notes 和 RESULTS.md 的数据说明。分析结果可以和设定值对照，用来说明估计程序能还原设定值，但要写成"在模拟设定下"，不能写成现实结论。
- 文件名带 `sim_`：`data/raw/sim_<短名>.csv`。⛔ 文件名、字段注释和登记里都不得出现真实机构名冒充来源。
- 部分变量真实、部分模拟时：分成不同数据集分别登记，合并后的数据在 notes 写明哪些变量是模拟的。

#### 1.4 登记 `DATA_SOURCES.json`（必需）

```json
{"datasets": [
  {"name": "省级面板数据（模拟）", "origin": "simulated", "source": "模拟生成", "url": "",
   "files": ["data/raw/sim_panel.csv"], "rows": 310, "columns": 12, "period": "2013-2022",
   "notes": "未能在限时内获取公开数据；按 y=…+ε 生成，ε~N(0,0.5²)，种子 2026；含 2% 随机缺失"},
  {"name": "居民消费数据", "origin": "user", "source": "用户上传（用户注明来源：…）", "url": "",
   "files": ["user_data/consumption.xlsx"], "rows": 120, "columns": 8, "period": "2015-2022",
   "notes": "读取 Sheet1 全部行；剔除 3 行空记录"}
]}
```
- `origin` 只能是 `user` / `public` / `simulated`；`origin=simulated` 时 `source` 必须写 `模拟生成`，`url` 留空；`origin=public` 时写机构名与真实网址；`origin=user` 时写"用户上传"及用户自己注明的来源（没注明就写"用户上传，来源未注明"）。
- `files` 列原始文件（`user_data/…` 或 `data/raw/…`），清洗后的文件另列 `"processed_files": ["data/processed/…"]`；代码读到的每个数据文件都要能在这两处找到。
- `rows`/`columns` 按实际读取结果填（脚本算，不手写）。

```bash
python - <<'PY'
import json, os, sys
try:
    d = json.load(open('DATA_SOURCES.json', encoding='utf-8'))
except Exception as e:
    print('❌ DATA_SOURCES.json 缺失或不是合法 JSON:', e); sys.exit(1)
bad = 0
for ds in d.get('datasets', []):
    name, origin, source = ds.get('name'), ds.get('origin'), ds.get('source', '')
    if origin not in ('user', 'public', 'simulated'):
        print('❌ origin 非法:', name, origin); bad += 1
    if origin == 'simulated' and source != '模拟生成':
        print('❌ 模拟数据的 source 必须写"模拟生成":', name, source); bad += 1
    for f in ds.get('files', []) + ds.get('processed_files', []):
        if not os.path.isfile(f):
            print('❌ 登记的文件不存在:', f); bad += 1
print('DATA_SOURCES 自查：', '有问题' if bad else '无问题', '（%d 个数据集）' % len(d.get('datasets', [])))
sys.exit(1 if bad else 0)
PY
```
公开下载或模拟生成的数据也建档，作为行数核对基准：`python _utils/data_profile.py --datadir data/raw --out data/DATA_PROFILE_raw.json`。

### Step 2: 清洗与描述统计（`code/data_prep.py`）

- **读全数据**：Excel 一律 `sheet_name=None` 读全部表或显式写明读哪张（裸 `pd.read_excel(f)` 只读首表、不报错）；不用 `nrows=`、`.head(N)`、`df[:N]` 截断分析数据；读完用 `DATA_PROFILE.json`（或 `data/DATA_PROFILE_raw.json`）里的行数核对，基准取自建档文件，不在代码里手写行数。写完 `data_prep.py` 先跑一次 `python _utils/data_ingest_check.py --codedir code`，退出码 1（有裸 `read_excel`）当场改掉再往下。
- **清洗留痕**：缺失值、异常值、单位换算、合并与筛选，每一步记录"处理前行数 → 处理后行数 + 原因"，结果写进 `figures/descriptive_stats.json` 的 `cleaning` 字段，并在 RESULTS.md 数据说明里写清。清洗后数据存 `data/processed/`。
- **描述统计**：对规划里的核心变量算样本量、均值、标准差、最小值、四分位数、中位数、最大值、缺失率；变量多时同时算相关系数矩阵（供相关性热力图与写作）。

```json
{"data_file": "data/processed/panel.csv", "n_rows": 310,
 "variables": {"ln_consumption": {"label": "农村居民人均消费支出（对数）", "unit": "—", "n": 310,
   "mean": 9.12, "sd": 0.41, "min": 8.05, "p25": 8.83, "median": 9.10, "p75": 9.40, "max": 10.21, "missing_rate": 0.0}},
 "correlation": {"columns": ["ln_consumption", "dfi"], "matrix": [[1.0, 0.62], [0.62, 1.0]]},
 "cleaning": [{"step": "删除因变量缺失的行", "before": 316, "after": 310, "reason": "因变量缺失无法估计"}]}
```

### Step 3: 逐研究问题建模（`code/problem{N}.py`）

按顺序逐问做：编写 → 执行 → 看摘要核对 → 写结果 JSON → 下一问。用运行入口执行（自动准备 `code/`、`_utils/` 的导入路径）：

```bash
PYTHON="${MH_PYTHON:-$(command -v python 2>/dev/null || command -v python3 2>/dev/null)}"
set -e -o pipefail
mkdir -p _tmp figures
# 用了模拟数据时先跑：  "$PYTHON" _utils/run_compute.py code/simulate_data.py 2>&1 | tee _tmp/simulate.log
"$PYTHON" _utils/run_compute.py code/data_prep.py 2>&1 | tee _tmp/data_prep.log
"$PYTHON" _utils/run_compute.py code/problem1.py 2>&1 | tee _tmp/problem1.log
[ -s figures/problem_1_results.json ] || { echo "problem1 结果缺失"; exit 1; }
```
`code/` 下脚本互相 import 时，在业务 import 之前加 `sys.path` 自举（`_HERE = os.path.dirname(os.path.abspath(__file__))` 插到 `sys.path` 首位）；先写 `code/utils.py` 雏形再写各问脚本。

**按研究问题类型选方法、报规范统计量**（统计量写进 JSON，供写作步骤生成表格）：

| 类型 | 常用方法 | 必须报告 |
|---|---|---|
| 因果推断/回归 | OLS（异方差稳健标准误）、面板双向固定效应（聚类标准误）、DID/事件研究、IV-2SLS、门槛回归、中介/调节效应 | 系数、标准误、t/z 值、p 值、95% 置信区间、样本量、拟合优度（面板报组内 R²）、F 检验；固定效应与聚类口径；DID 报平行趋势/事件研究系数；IV 报第一阶段 F；门槛报门槛值与 Bootstrap p 值；中介报间接效应 Bootstrap 置信区间 |
| 预测 | 朴素/ARIMA 等基准 + 2 个以上候选模型（按样本量选，小样本不硬上深度学习） | 训练/测试划分方式与各自样本量（时间序列按时间切分、不打乱）、测试集 MAE/RMSE/MAPE/R²、最优模型、可得时给预测区间 |
| 分类/聚类 | Logit、随机森林、XGBoost；K-means、层次聚类、高斯混合 | 分类：分层划分、Accuracy/Precision/Recall/F1/AUC、混淆矩阵；聚类：K 的选择依据（肘部/轮廓）、轮廓系数、各类样本量与类别画像 |
| 综合评价 | 熵权法、AHP（报一致性比率 CR）、CRITIC、组合赋权；TOPSIS、灰色关联、DEA | 指标正负向与标准化方式、权重、得分与排名、权重扰动下的排名变化 |

实现约定：
- 优先 statsmodels / scipy / scikit-learn；先 import 检查，只安装缺失且必需的库；装不上就用等价写法（如双向固定效应用 statsmodels 加个体与年份虚拟变量 + 聚类标准误），并在 RESULTS.md 写明。
- **方法变更如实写**：规划的方法跑不通（不收敛、矩阵奇异、样本不足、工具变量太弱）时，换一个能说清的替代方法，JSON 写 `"method_change": "原计划…，因…改为…"`，RESULTS.md 同步说明；不要假装用了原方法。确实一个结果都得不到，才写 `"status": "failed"` 和原因（后台不会把它算作完成）。
- 后一问要用前一问的结果时，从前一问 JSON 读取（不手抄），并在本问 JSON 顶层登记 `"inherits": [{"from": "problem_1_results.json::key_results.xxx", "value": <读到的值>}]`。

**结果 JSON 约定**（顶层字段名固定，示例为回归类）：
```json
{"research_question": "研究问题一：数字普惠金融对农村居民消费的影响",
 "status": "ok", "task_type": "causal",
 "method": "双向固定效应模型（省份、年份固定效应，省份聚类稳健标准误）",
 "n_obs": 310, "data_files": ["data/processed/panel.csv"], "simulated_data": true, "seed": 2026,
 "dependent": "ln_consumption",
 "coefficients": {"dfi": {"coef": 0.042, "se": 0.011, "t": 3.82, "p_value": 0.0003, "ci_low": 0.020, "ci_high": 0.064}},
 "fit": {"r2_within": 0.61, "f_stat": 25.3, "f_p_value": 1.2e-08},
 "key_results": {"dfi_coef": 0.042, "dfi_p_value": 0.0003, "n_obs": 310},
 "diagnostics": {"vif_max": 3.1, "hausman_p_value": 0.004},
 "robustness": {"winsorize_1pct": {"coef": 0.039, "p_value": 0.001, "n_obs": 310}},
 "plot_data": {"event_study": {"period": [-3, -2, 0, 1, 2], "coef": [0.01, 0.0, 0.03, 0.04, 0.05],
                               "ci_low": [-0.02, -0.03, 0.01, 0.02, 0.02], "ci_high": [0.04, 0.03, 0.05, 0.06, 0.08]}},
 "notes": "核心解释变量取对数；样本期 2013–2022"}
```
- `research_question` 与 TOPIC_PLAN.md 的标题一字不差；`task_type` 取 `causal` / `regression` / `prediction` / `classification` / `clustering` / `evaluation` / `descriptive`。
- `coefficients` 用"变量名 → 统计量"的字典（不要用列表），`key_results` 放正文与摘要会引用的标量；p 值统一用 `p_value`，置信区间用 `ci_low` / `ci_high`。预测类写 `metrics`（模型 → 指标）与 `split`，聚类写 `k`、`silhouette`、`cluster_sizes`，评价类写 `weights`、`scores`、`ranking`。
- 画图要用的序列/矩阵放 `plot_data`（见 Step 5.5）；数值一律保留全精度，不为好看取整。

**看结果只用摘要，不整读结果 JSON**（结果文件可能含长数组，整读会撑爆上下文）：
```bash
python - <<'PY'
import json, glob, os
def s(v, d=0):
    if isinstance(v, (bool, int, float)) or v is None: return repr(v)
    if isinstance(v, str): return repr(v[:60])
    if isinstance(v, list):
        nums = [x for x in v if isinstance(x, (int, float)) and not isinstance(x, bool)]
        return f'list[{len(v)}]' + (f' range=[{min(nums):.4g},{max(nums):.4g}]' if nums else '')
    if d >= 3: return f'dict[{len(v)} 键: {", ".join(map(str, list(v)[:12]))}]'
    return '{' + ', '.join(f'{k}: {s(x, d + 1)}' for k, x in list(v.items())[:40]) + '}'
for f in sorted(glob.glob('figures/*.json')):
    print(f'\n=== {os.path.basename(f)} ({os.path.getsize(f) // 1024}KB) ===')
    print(s(json.load(open(f, encoding='utf-8'))))
PY
```
自检脚本同理：用 Python 读全精度文件重算，只打印结论（是否通过、问题条数、最多 5 条定位），不打印整个数组或 DataFrame。

### Step 4: 诊断与稳健性

按方法做常规诊断，**做了就如实报告，不判对错、不为显著去改数据**：
- 回归类：多重共线性（VIF）、异方差（BP/White，有则用稳健标准误）、面板模型选择（F 检验/Hausman）、残差自相关（时间序列 Ljung-Box/DW）。
- 稳健性与异质性（**规划写明的全做**；回归/因果类稳健性不少于 3 项、异质性不少于 2 种分组，规划少写了就按这个下限补；`FAST_MODE=1` 只做规划写明的）：替换变量口径、缩尾/剔除异常值、子样本、增加控制变量、更换模型；预测类做滚动/交叉验证与多模型对比；评价类做权重扰动与另一种方法对照；聚类做不同 K 或初值的稳定性。论文按“数字进表”写：TOPIC_PLAN.md 表格清单里的每张表、数据图清单里的每张图，都要能从结果 JSON 直接排出来。
- 纪律：不删样本凑显著、不换口径挑结果、不只报显著的那一个；不显著就写不显著并讨论可能原因；看过结果后改了设定，两个都报。模拟数据上的显著性来自设定，表述为"在模拟设定下"。
- 诊断、稳健性、异质性结果写进该问 JSON 的 `diagnostics` / `robustness` / `heterogeneity`，每项都写全统计量（系数、标准误、p 值、置信区间、样本量，或精度指标），够直接排成一张表；RESULTS.md 用一两句交代"做了什么、结果如何"。

### Step 5: 结果文件

#### 5.1 `code/main.py` 与汇总

⛔ `code/`、`data/`、`DATA_SOURCES.json` 会原样打进交给大赛的"数据及其他材料"压缩包（由编译步骤打包；RESULTS.md 不打包）。程序注释、数据说明和登记里的文字都用研究者口吻，不写平台内部用语（工作流、第几步、技能、Modex、自圆其说、按约定等；说明为何用模拟数据时写"未获取到可用的真实数据，使用模拟数据"）。生成 RESULTS.md、调用 `_utils/` 检查脚本的命令直接在终端执行，不要写进 `code/` 下的程序。

`code/main.py` 依次运行 `simulate_data.py`（如有）→ `data_prep.py` → `problem1.py`…`problemK.py`，最后**读取**各问 JSON 写 `figures/all_results.json`（`{"problem_1": …, "problem_2": …}`，可另加 `"data_summary"`），不要重新计算一遍，否则汇总与分问会对不上。分问结果重算过，汇总和 RESULTS_KEYS 都要重新生成。另写 `code/requirements.txt`。

#### 5.2 `RESULTS.md` 结构

```markdown
# 统计分析结果：<论文题目>

## 数据说明
<每个数据集：名称、获取方式（用户上传/公开下载/模拟生成）、来源（机构与网址/用户提供/模拟生成）、时间范围、地区与单位、样本量、主要处理（处理前后行数与原因）>
<有模拟数据时必须写明：哪些数据是模拟数据、为什么模拟、生成方式（公式、参数、噪声、样本量、种子），以及"结论只在模拟设定下成立">

## 研究问题一：<短标题，与 TOPIC_PLAN.md 一致>
- 方法：<实际使用的模型与估计方式；有方法变更写明原计划与原因>
- 样本：<n_obs、时间与范围>
- 主要结果：<只引用 RESULTS_KEYS 块里登记的数>
- 诊断与稳健性：<做了什么、结果如何，含不显著/未通过的>
- 本问结论：<一两句，限定在本数据（或模拟设定）下>
- 步骤链：<读数据→构造变量→模型→检验→输出；供逐问流程图使用>

## 研究问题二：…

## 图表数据对照
| 规划图表 | 数据来源（文件::字段） | 说明 |
|---|---|---|
| fig_coef_forest | problem_1_results.json::coefficients | 核心系数与 95% 置信区间 |
| 表：描述统计 | descriptive_stats.json::variables | 写作步骤据此生成描述统计表 |

## 代码与复现
<运行方式、随机种子、主要库版本>

<!-- RESULTS_KEYS … -->
```
- 正文里的数字只从 RESULTS_KEYS 块里取，不凭记忆或终端印象手写。
- RESULTS.md 末尾**不写** `AUDIT_OK`、`METHOD_CHECK` 之类的数模审计凭证（对统计建模不适用）。

#### 5.3 RESULTS_KEYS（数字登记，零额度）

```bash
# 每个研究问题列出正文/摘要会引用的字段（字段是字典时自动展开到每个子项），把输出原样贴到 RESULTS.md 末尾
# 按各问实际字段选：回归类 key_results + coefficients，预测类 key_results + metrics，评价类 key_results + weights …
python _utils/results_consistency_check.py --emit problem_1_results.json::key_results problem_1_results.json::coefficients
python _utils/results_consistency_check.py --emit problem_2_results.json::key_results problem_2_results.json::metrics
# 写完 RESULTS.md 和 all_results.json 后对账：0=一致 1=两处数值不同(必修) 2=没有可对账内容
python _utils/results_consistency_check.py; RCC=$?
[ -f _utils/results_consistency_check.py ] || RCC=127
case "$RCC" in 0|1|2) ;; *) echo "❌ RCC=$RCC：结果数字对账没跑成（脚本缺失/解释器不可用），不能当作通过，停止并报告" ;; esac
```
`RCC=1` 以当前分问 JSON 为准，重新生成 all_results.json / RESULTS_KEYS；只有确认分问结果本身算错时才改代码重跑该问。

#### 5.4 `DELIVERABLES.json`

```json
{"deliverables": [
  {"path": "DATA_SOURCES.json", "desc": "数据来源登记"},
  {"path": "data/processed/panel.csv", "desc": "清洗后的分析数据"},
  {"path": "figures/problem_1_results.json", "desc": "研究问题一：双向固定效应估计结果"},
  {"path": "figures/all_results.json", "desc": "全部研究问题结果汇总"}
]}
```
只列真实产出的文件；计划了没做的不要写进去，要求的产物没产出就回去补，不靠删清单蒙混。用了抽样或 Bootstrap 重抽样，RESULTS.md 写明"抽样 N / 总量 M"或"Bootstrap 重抽样 B 次"。

#### 5.5 画图数据（沿用 comp-code"数据输出"约定）

下一步 paper-figure 只读本步的 JSON/CSV 画图，所以**规划的每张数据图都要有现成数据**：
```bash
echo "=== 规划的数据图（paper-figure 负责画） ==="
python _utils/figure_manifest.py; echo "manifest 退出码=$?（2=没找到清单，按 TOPIC_PLAN.md 图表预规划逐项核对）"
echo "=== 已有数据文件 ==="
ls -la figures/*.json figures/*.csv 2>/dev/null
[ -s figures/all_results.json ] && echo "✅ figures/all_results.json" || echo "❌ figures/all_results.json 缺失或为空（paper-figure 依赖它）"
```
- 每张规划的数据图在 RESULTS.md"图表数据对照"里写明来源"文件::字段"；描述统计/相关性图用 `descriptive_stats.json`，结果图用各问 `plot_data` 或结果字段。数据缺了就在本步补算并写入 JSON，不留给画图步骤猜。
- 规划的表格（描述统计表、回归结果表、模型对比表、权重表等）由后续图表/写作步骤从这些 JSON 排成三线表，本步只保证字段齐全；不写 `figures/TABLE_*`。
- ⛔ 本步不生成 `figures/*.pdf`、`figures/*.png`、`latex_includes.tex`、`gen_fig_*.py`、`_plot_data.json`（那是画图步骤的文件），也不调用会阻塞的 `plt.show()`。

### Step 6: 轻检查（只查"前后对得上"，零额度）

```bash
GATE_FAIL=0; GATE_BROKEN=0
python _utils/data_ingest_check.py --codedir code; DC=$?
[ -f _utils/data_ingest_check.py ] || DC=127
case "$DC" in 0|2) ;; 1) echo "❌ 数据读取有'静默只读一部分'的写法（必修）"; GATE_FAIL=$((GATE_FAIL+1)) ;; *) echo "⛔ data_ingest_check 没跑成（$DC）"; GATE_BROKEN=$((GATE_BROKEN+1)) ;; esac

python _utils/delivery_audit.py --codedir code --deliverables DELIVERABLES.json --results RESULTS.md; DA=$?
[ -f _utils/delivery_audit.py ] || DA=127
case "$DA" in 0) ;; 1|2) echo "❌ 交付清单与产物不符、抽样未声明或缺清单（必修）"; GATE_FAIL=$((GATE_FAIL+1)) ;; *) echo "⛔ delivery_audit 没跑成（$DA）"; GATE_BROKEN=$((GATE_BROKEN+1)) ;; esac

if grep -lqE '"task_type": *"(prediction|classification)"' figures/problem_*_results.json 2>/dev/null; then
  python _utils/leakage_audit.py --codedir code --results RESULTS.md; LK=$?
  [ -f _utils/leakage_audit.py ] || LK=127
  case "$LK" in 0|2) ;; 1) echo "❌ 高分指标缺评估设计说明：在 RESULTS.md 写清划分方式与独立测试集（必修）"; GATE_FAIL=$((GATE_FAIL+1)) ;; *) echo "⛔ leakage_audit 没跑成（$LK）"; GATE_BROKEN=$((GATE_BROKEN+1)) ;; esac
else
  echo "（没有预测/分类类研究问题：标签泄漏扫描不适用）"
fi

python _utils/results_consistency_check.py; RCC=$?
[ -f _utils/results_consistency_check.py ] || RCC=127
case "$RCC" in 0) ;; 1|2) echo "❌ 结果数字前后不一致或还没登记 RESULTS_KEYS（必修）"; GATE_FAIL=$((GATE_FAIL+1)) ;; *) echo "⛔ results_consistency_check 没跑成（$RCC）"; GATE_BROKEN=$((GATE_BROKEN+1)) ;; esac

python _utils/stats_coherence_check.py --stage analysis; SC=$?
[ -f _utils/stats_coherence_check.py ] || SC=127
case "$SC" in 0) ;; 1) echo "❌ 规划/数据登记/结果自相矛盾（必修，见上方 FAIL 行）"; GATE_FAIL=$((GATE_FAIL+1)) ;; 2) echo "⛔ 检查器判定这不是统计建模工作区：停止并报告"; GATE_BROKEN=$((GATE_BROKEN+1)) ;; *) echo "⛔ stats_coherence_check 没跑成（$SC）"; GATE_BROKEN=$((GATE_BROKEN+1)) ;; esac
echo "轻检查：必修 $GATE_FAIL 项；没跑成 $GATE_BROKEN 项（没跑成≠通过，停止并报告）"

cat <<'EOF'
=== 以下检查对统计建模不适用（不跑；报告与 RESULTS.md 里写"不适用（统计建模）"，不写通过、不写 AUDIT_OK）===
- 约束闭环审计（constraint_audit）：统计建模没有题设硬约束
- 题面参数保真（PROBLEM_FACTS / facts_audit）：没有赛题参数表
- 方法声称扫描（claim_code_check）与能力清单（capability_check / capability_audit）：没有建模报告和能力清单
- 逻辑合同与跨问一致（logic_audit / cross_problem_check）：没有逻辑合同与跨问登记
- 单位审计、物理合理性：不追求机理正确，只要求数据口径与结果前后一致
EOF
```
- 必修项先修再结束；p 值、置信区间、样本量缺失等统计规范提示（WARN）尽量补齐，但不阻断。
- 检查器"没跑成"不是论文内容的问题：停止并报告具体脚本与退出码，不要改写无关内容或自己重写检查器。
- 最后跑"完成铁律"的产出验证，退出码为 0 才算完成。最终说明列出：数据来源（用户/公开/模拟及原因）、各研究问题的方法与核心结果、轻检查结果、上面的不适用清单、与规划的偏离。

## 关键规则

- 本步主产物：`RESULTS.md` + `figures/*.json` + `DATA_SOURCES.json`；临时文件放 `_tmp/`。
- `TOPIC_PLAN.md`、`user_data/` 只读；规划需要调整写 `UPSTREAM_ISSUES.md`（问题、证据、影响哪个研究问题）。
- 数据真实性：真实数据如实注明来源；模拟数据标"模拟生成"、写清生成方式；**任何情况下都不得把模拟或自编数字说成某机构发布**。
- 代码要有注释（附录评审加分项）、用相对路径、固定随机种子；一个研究问题失败不能让全部崩溃。
- 统计规范（p 值、置信区间、样本量、诊断）尽量报全；不显著、未通过的检验同样如实报告。
- 大文件用 Bash heredoc（`<< 'EOF'` 带引号）分块写入。
