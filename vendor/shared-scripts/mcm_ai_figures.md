# 美赛（MCM/ICM）论文图规程：总览图 + 流程/原理图 + 机制示意图 + 背景图

> 仅当 CLAUDE.md 有精确一行 `- template: comp_mcm` 时调用，其他赛项不读本文件。两步各读各的节：
> - **流程图步骤 paper-figure-html 的 Step 0.5（最先做，画任何 HTML 之前）**：0 节、1 节、2 节、3.1 节、4 节——GPT Image 出的图全在这一步。
> - **数据图步骤 paper-figure 的 Step 1.5**：0 节、1.2 节的 token 块、3 节（机制示意图，程序画）。流程图引擎选了 DrawIO 时（DrawIO 步骤不做 AI 图），3.1 节的背景图也在这一步做。
>
> 目标：图要像 O 奖论文和顶刊里人画的图——不像 AI 插画，也不像同一个模板刻出来的。
> 原则：每张图按自己方法的逻辑选版式（第 2 节版式库）；造型由本篇"版式风格"统一，同一篇一致、不同论文各不相同；
> 文字和关系都核对过才采用，不过关才退回，由流程图步骤接着画 HTML 版。
> ⛔ **美赛的总览图、流程图、原理图一律先用 GPT Image 画**。时间紧、步骤多、觉得"可选"都不是跳过或退回的理由；退回只能写 0 节表里的原因代码，`_mcm_ai/status.py` 不收别的原因。每张候选图都必须登记（采用或退回 + 原因），流程图步骤的质量门和后台完成检查都按登记核对，缺登记这一步不算完成。

| 图 | 怎么画 | 不合格或不可用时 |
|---|---|---|
| `fig_roadmap`（Introduction 里的 Our Work 总览图） | 写图规格 → GPT Image 按本篇版式风格生成 → 核对 → 通过才采用 | 登记退回，figures/ 里不留 AI 文件，流程图步骤接着画 HTML 路线图 |
| 流程图、原理图：清单"HTML 流程/架构图"一节里除 `fig_roadmap` 外的每一张（`fig_flow_q*`、`fig_arch_*`、`fig_framework_*`、`fig_pipeline*` 等；数据图一节里的图不算，哪怕名字像流程图） | 按第 2 节版式库选版式、写图规格 → GPT Image → 文字与关系核对 → 通过才采用 | 同上：登记退回，接着画 HTML 版 |
| `fig_scene_*`（0–2 张机制示意图，只画规划里列出的；数据图步骤画） | matplotlib 画准几何与标签，直接作终稿（矢量 PDF） | 不需要退回 |
| `fig_scene_context`（清单标 `[AI]` 的背景图） | GPT Image 画扁平论文风示意 | matplotlib 画简化示意 |
| 数据结果图 | 照旧走 paper-figure Step 2 起的 matplotlib 流程 | — |

⛔ 中间文件（图规格、候选图、版式风格、线框脚本、核对报告、账本）一律放 `_mcm_ai/`，**绝不放进 `figures/`**：figures/ 下的每个 PDF 都必须进论文，质检也会递归扫描整个 figures/。
⛔ 一次只调一张图（网关有并发限制），不要并行；生图请求不自动重发。
⛔ 示意图里不许出现数值、坐标刻度、结论性文字；结果只出现在数据图、表格和正文里。

## 0. 每个 bash 块开头先贴这几行（各块之间 shell 状态不保留）

```bash
PYTHON=""; for _c in "$MH_PYTHON" python python3; do [ -z "$_c" ] && continue; "$_c" -c "import sys" >/dev/null 2>&1 && { PYTHON="$_c"; break; }; done; [ -z "$PYTHON" ] && PYTHON=python
GI=_utils/gpt_image.py
DFV=""; for _p in _utils/data_fig_vision_check.py "$MH_TOOLS_DIR/data_fig_vision_check.py"; do [ -n "$_p" ] && [ -f "$_p" ] && { DFV="$_p"; break; }; done
MODE=$(grep -q "Word（.docx）\|输出格式：Word\|docx mode" CLAUDE.md 2>/dev/null && echo docx || echo pdf)
mkdir -p _mcm_ai figures
```

第一次进入时建一个状态记录小脚本，后面每张图都用它登记来源（`ai`/`program`/`fallback`）和原因；`--verify` 按规划清单核对每张候选图都已合规登记，`--candidates` 列出候选图（总览图 + 清单"HTML 流程/架构图"一节里的每张图 + 标 `[AI]` 的背景图；清单没有分节标题时按图名前缀认流程/原理图），`--method-figs` 供 2.1 节列出还要画的流程/原理图：

```bash
cat > _mcm_ai/status.py <<'PY'
"""登记每张图的来源和原因；--verify 按规划清单核对每张候选图都已合规登记；--candidates 列出候选图。"""
import json, pathlib, re, sys, time
CODES = {
    "NO_KEY": "没有配置生图（GPT_IMAGE_API_KEY 为空）",
    "DRAWIO": "用户选了 DrawIO 引擎",
    "LIMIT": "已达尝试上限（STOP_AI）",
    "GEN_FAIL": "生图请求失败（GEN_EXIT 不是 0 也不是 4）",
    "CHECK_FAIL": "两次生成都没过文字/关系核对，或亲眼核对确认有错",
    "NO_VISION": "看图核对不可用，亲眼看也拿不准",
}
METHOD = ("fig_flow", "fig_arch", "fig_framework", "fig_pipeline", "fig_index", "fig_hierarchy",
          "fig_model_decision", "fig_decision", "fig_network", "fig_system", "fig_module", "fig_overview",
          "fig_dataflow", "fig_state", "fig_topology", "fig_multiagent")
p = pathlib.Path("_mcm_ai/STATUS.json")


def load():
    try:
        data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except ValueError:
        print("❌ _mcm_ai/STATUS.json 不是合法 JSON：修好或删掉后重新登记")
        sys.exit(1)
    return data if isinstance(data, dict) else {}


def candidates():
    plan = pathlib.Path("PROBLEM_ANALYSIS.md")
    text = plan.read_text(encoding="utf-8", errors="replace") if plan.exists() else ""
    block = re.search(r"BEGIN FIGURE_MANIFEST(.*?)END FIGURE_MANIFEST", text, re.S)
    names, section = ["fig_roadmap"], None   # section 为 None：还没遇到粗体分节标题，按图名前缀认
    for line in (block.group(1) if block else "").splitlines():
        s = line.strip()
        if s.startswith("**"):
            low = s.lower()
            total = "总数" in s or "total" in low or "all=" in low.replace(" ", "")
            section = "diagram" if ("html" in low or "drawio" in low) and not total else "other"
            continue
        hit = re.match(r"[-*]\s+`?(fig_[A-Za-z0-9_]+)", s)
        if not hit or hit.group(1) in names:
            continue
        n = hit.group(1)
        if n.startswith("fig_scene"):
            wanted = "[AI]" in s
        elif section:
            wanted = section == "diagram"   # 数据图一节里碰巧叫 fig_flow_* 的图不算
        else:
            wanted = n.startswith(METHOD)
        if wanted:
            names.append(n)
    return names


def problem(name, source, reason):
    if source not in ("ai", "fallback", "program"):
        return "来源只能是 ai / fallback / program"
    if source == "ai" and not pathlib.Path(f"_mcm_ai/adopted/{name}").exists():
        return "还没采用：先跑采用块（放进 figures/、建 _mcm_ai/adopted/<图名>）再登记 ai"
    if source == "program" and not name.startswith("fig_scene"):
        return "只有机制示意图 fig_scene_* 能登记 program"
    if source == "fallback" and (reason.split() or [""])[0] not in CODES:
        return ("退回原因必须以这些代码开头：" + " / ".join(CODES)
                + "；时间紧、步骤多、觉得可选都不是退回理由，先用 GPT Image 画")
    return ""


if sys.argv[1:2] == ["--candidates"]:
    print(" ".join(candidates()))
elif sys.argv[1:2] == ["--method-figs"]:
    data = load()
    names = [n for n in candidates() if n != "fig_roadmap" and not n.startswith("fig_scene")]
    decided = [n for n in names if n in data or pathlib.Path(f"_mcm_ai/adopted/{n}").exists()]
    legacy = [n for n in names if n not in decided and any(pathlib.Path(f"figures/{n}.{e}").exists() for e in ("pdf", "png"))]
    print("METHOD_FIGS=" + " ".join(n for n in names if n not in decided))
    print("ALREADY_DECIDED=" + " ".join(decided))
    print("REDO_LEGACY=" + " ".join(legacy))
elif sys.argv[1:2] == ["--verify"]:
    data, bad = load(), []
    for name in candidates():
        rec = data.get(name)
        if not isinstance(rec, dict):
            why = "没有登记"
        elif rec.get("source") == "program":
            why = "候选图要先试 GPT Image：采用登记 ai，画不了按原因代码登记 fallback"
        else:
            why = problem(name, rec.get("source"), str(rec.get("reason") or ""))
        if not why and rec["source"] == "ai" and not any(
                pathlib.Path(f"figures/{name}.{ext}").exists() for ext in ("pdf", "png")):
            why = "登记为 ai，但 figures/ 里没有这张图"
        if why:
            bad.append(f"{name}: {why}")
    for line in bad:
        print("❌", line)
    print("MCM_AI_STATUS_OK" if not bad else f"MCM_AI_STATUS_MISSING {len(bad)}")
    sys.exit(1 if bad else 0)
else:
    name, source, reason = sys.argv[1], sys.argv[2], " ".join(sys.argv[3:])
    why = problem(name, source, reason)
    if why:
        print(f"STATUS_REJECTED {name} {source}: {why}")
        sys.exit(2)
    data = load()
    data[name] = {"source": source, "reason": reason, "time": time.strftime("%Y-%m-%d %H:%M")}
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print("STATUS", name, source, reason)
PY
```

**退回原因代码**（`$PYTHON _mcm_ai/status.py <图名> fallback <代码> <一句说明>`，代码写在最前面；只有这几种情况能退回）：

| 代码 | 什么时候用 |
|---|---|
| `NO_KEY` | 闸打印 `NO_IMAGE: 未配置生图`（没有 GPT_IMAGE_API_KEY） |
| `DRAWIO` | 闸打印 `NO_IMAGE: 用户选了 DrawIO 引擎` |
| `LIMIT` | 闸打印 `STOP_AI`（已达尝试上限） |
| `GEN_FAIL` | 生图失败：`GEN_EXIT` 不是 0 也不是 4 |
| `CHECK_FAIL` | 两次生成都没过文字/关系核对，或亲眼看确认有错 |
| `NO_VISION` | 看图核对不可用（`CHECK_EXIT=2` 或 `DFV` 为空），亲眼看也拿不准 |

⛔ 时间紧、步骤多、觉得"可选"都**不是**退回理由，`status.py` 会拒收（打印 `STATUS_REJECTED`、退出码 2）。美赛的总览图、流程/原理图先用 GPT Image 画，这件事排在本步其他活前面。

## 1. 总览图 `fig_roadmap`

### 1.1 先判断要不要试 AI

```bash
# (头部 0 节那几行)
if [ -f _mcm_ai/adopted/fig_roadmap ] || "$PYTHON" -c "import json,sys; sys.exit(0 if 'fig_roadmap' in json.load(open('_mcm_ai/STATUS.json', encoding='utf-8')) else 1)" 2>/dev/null; then
  echo "SKIP: fig_roadmap 已登记或已采用（断线重跑），不再生成"
elif [ -f figures/fig_roadmap.pdf ]; then
  echo "REDO_LEGACY: figures/fig_roadmap.pdf 是没登记过的旧图（以前流程画的 HTML 版），照常先试 AI；采用时覆盖它、删掉同名 .html"
fi
[ -z "$GPT_IMAGE_API_KEY" ] && echo "NO_IMAGE: 未配置生图 → 走退回（原因代码 NO_KEY）"
grep -q '流程图/架构图引擎 = HTML' CLAUDE.md 2>/dev/null || echo "NO_IMAGE: 用户选了 DrawIO 引擎，总览图交给 DrawIO 步骤（不试 AI；原因代码 DRAWIO）"
"$PYTHON" - <<'PY'
import json, os
ok = fail = 0
p = '_mcm_ai/AI_IMAGE_LEDGER.jsonl'
if os.path.exists(p):
    for line in open(p, encoding='utf-8'):
        try: r = json.loads(line)
        except Exception: continue
        if r.get('spec_id') != 'fig_roadmap': continue
        if r.get('ok'): ok += 1
        elif r.get('endpoint') == '/v1/images/generations': fail += 1
acct = 'MODEX_ACCOUNT_DIRECT' in os.environ
print(f"ROADMAP_OK={ok} ROADMAP_FAIL={fail} ACCOUNT_MODE={int(acct)}")
if (acct and fail >= 1) or ok + fail >= 2:
    print("STOP_AI: 已达尝试上限（账号模式失败过一次即停；总共最多 2 次），走退回（原因代码 LIMIT）")
PY
```

出现 `SKIP` 就跳过总览图的写规格、生成和采用。出现 `NO_IMAGE` 或 `STOP_AI` 就执行退回，原因写打印里给的代码：`$PYTHON _mcm_ai/status.py fig_roadmap fallback NO_KEY 未配置生图`（或 `DRAWIO …`、`LIMIT …`）。其余情况（包括 `REDO_LEGACY`）都往下走，先用 GPT Image 画。
⛔ 无论哪种情况，**1.2 节的 token 块都要跑一次**（它生成 `_mcm_ai/house_style.json`，第 2、3 节都要用），然后再去第 2 节。

### 1.2 本篇视觉 token 与版式风格，再写图规格 `_mcm_ai/spec_fig_roadmap.json`

先读最终版 `MODELING_REPORT.md`（模型名、关键公式）和 `PROBLEM_ANALYSIS.md`（题目的各个问题）。内容只能取自这两份文件，不能凭空添加。

再取本篇的视觉 token 并生成本篇版式风格。种子与 paper-figure-html Step 1 相同，所以同一篇和流程图一致，不同论文配色、骨架、造型各不相同。同一篇不管在哪一步、跑几次，结果都一样（种子和配色是固定的）：数据图步骤画机制图前跑一次，流程图步骤 Step 0.5 开头再跑一次，第 1、2、3 节都用它的结果：

```bash
# (头部 0 节那几行)
WFID=$(basename "$PWD"); SEED=$(printf '%s' "$WFID" | cksum | cut -d' ' -f1)
FAM=$(grep -oE 'MH_DIAGRAM_STYLE=[0-2R]' CLAUDE.md 2>/dev/null | head -1 | cut -d= -f2)
ACC=$("$PYTHON" _utils/plot_utils.py --paper-accent 2>/dev/null | tail -1); [ -n "$ACC" ] || ACC='{}'
case "${FAM:-2}" in
  0) PALETTE='["#A37043", "#F7F2ED"]'; FAMN="A 朴素暖棕" ;;
  1) PALETTE='["#435CA3", "#EDF0F7"]'; FAMN="B 现代靛蓝" ;;
  R) PALETTE=$(printf '%s' "$ACC" | "$PYTHON" -c "import json,sys; d=json.loads(sys.stdin.read()); print(json.dumps([d['accent'], d['tint']]) if d.get('accent') else '\"mono\"')" 2>/dev/null)
     [ -n "$PALETTE" ] || PALETTE='"mono"'; FAMN="随机·跟随本篇数据图主色" ;;
  *) PALETTE='"mono"'; FAMN="C 纯黑白" ;;
esac
TOPO=$(( (SEED / 73) % 5 ))
LOOK=$(grep -oE 'MH_AI_FIG_LOOK=(rich|clean)' CLAUDE.md 2>/dev/null | head -1 | cut -d= -f2)
echo "AI_FIG_TOKENS family=$FAMN palette=$PALETTE TOPO=$TOPO look=${LOOK:-rich}"
"$PYTHON" "$GI" --house-style-init _mcm_ai/house_style.json --seed "$SEED" --palette "$PALETTE" --accent "$ACC" --look "${LOOK:-rich}"
```

本篇已经用某份版式风格成功出过 AI 图时（账本里有记录），再跑这一块会保留原来那份、多打印一行 `HOUSE_STYLE_KEPT`，同一篇前后保持一套画法（软件中途升级也不混用新旧画法）；改了画法、黑白/彩色或配色族才换新。

- **配色**：规格里写 `"palette": <上面打印的 PALETTE，原样>`。
  - 它和本篇流程图是同一风格族：A 暖棕、B 靛蓝、C 黑白；色值就是 paper-figure-html 的 `--accent` / `--accent-bg`。
  - 随机模式（`MH_DIAGRAM_STYLE=R`，美赛默认）：强调色取本篇数据图主色的色相，再按同一公式归一化。不同论文颜色不同，同一篇和数据图同色系。
  - 副色（`HOUSE_STYLE` 行的 `secondary`）取自本篇数据图配色，只在图里有"对照的另一类"时用。
  - 丰满画法（`look=rich`）的配色结构取自画廊高分图和 PaperBanana 的 NeurIPS 2025 方法图风格指南（10-15 提取）：**很淡的多色分区底 + 中高饱和的功能色 + 高饱和只给结果**。生图工具在 PALETTE 的色相上把主色加深加饱和（三档按种子，和流程图同色相），副色、第三色同理；`HOUSE_STYLE` 行的 `highlight` 是点睛色，只给最终输出或关键结果；`zones` 是本篇分组底色（工具按分组依次上色，或按 `zone_style=dashed` 改成白底 + 彩色虚线框），description 里不用写分组底色。
  - description 里**不写任何颜色词和色值**（pale blue、orange 之类），只写"the accent colour""the secondary colour""the third colour""the highlight colour""gray"，具体颜色由版式风格控制。简洁画法（`look=clean`）和黑白配色（PALETTE 为 `"mono"`）也照这样写，工具会把这几个词换成对应的颜色或灰度。
- **版式风格**：`HOUSE_STYLE` 那一行就是本篇的造型（画法 look、面板标号写法、分隔、圆角、箭头、线宽、填充、字体、墨色、配色、版式偏好顺序）。`look` 是用户新建任务时选的画法：`rich` 丰满（默认），`clean` 简洁线稿；写规格时按它写（见 2.2 节③）。它由生图工具自动并进提示词，description 里**不要再写**圆角、阴影、字体、线宽这类造型词。
  - 只有一件事要你照做：`multi_panel` 构图的面板标题按 `panel_label` 的格式写进 strings（其余构图不带字母），例如 `"(a) {title}"` 就写 `"(a) Measured tread"`，`"A  {title}"` 就写 `"A  Measured tread"`。
- **布局**：按 `TOPO` 选（同 paper-figure-html《拓扑轴》）。内容不合适就按最后一列退回；实际用的布局写进规格的 `"layout"` 字段（如 `"TOPO=1 泳道"`、`"TOPO=3→2 无真实分支"`，工具不读它，只留档）。

| TOPO | 布局 | 内容不合适时 |
|---|---|---|
| 0 层带 | 3–4 条横向分层带自上而下（如数据/假设 → 模型 → 求解与验证 → 回答），带名写在每条带左端，带间向下箭头 | — |
| 1 泳道 | 每个问题一条横向泳道；左侧一列是各问共用的数据/假设；泳道内从左到右：输入 → 模型 → 输出 | 后一问要用前一问的结果（强依赖链）→ 改 0 |
| 2 分组框 | 3–5 个分组区块从左到右，块内纵向排框（见下面示例） | — |
| 3 树状递进 | 左侧题目/数据为根，向右分叉成各模型分支，每支末端是它回答的问题 | 找不到真实分支 → 改 2 |
| 4 中轴双侧 | 一条从左到右的阶段中轴（数据 → 模型 → 求解 → 验证），假设、参数、方法等支撑项挂在轴的上下两侧 | 内容是并列而不是前后链 → 改 1 |

示例（TOPO=2 分组框、B 族）：

```json
{
  "id": "fig_roadmap",
  "kind": "architecture",
  "target_aspect": "2:1",
  "palette": ["#435CA3", "#EDF0F7"],
  "layout": "TOPO=2 分组框",
  "description": "Overview of our approach for a mathematical modeling paper. Landscape layout with four grouped regions from left to right, joined by arrows labelled with what flows: \"<data>\" from Region 1 to Region 2, \"<estimates>\" from Region 2 to Region 3 and \"<results>\" from Region 3 to Region 4. Region 1 titled \"<Region 1>\", with three stacked boxes \"<item>\", \"<item>\", \"<item>\", each holding one small thing: a small flat illustration of a real object from the problem or a small structure glyph such as a grid of colour cells or a few offset stacked sheets. Region 2 titled \"Models\", with box \"Model I: <name>\" containing the formula \"<formula>\" and box \"Model II: <name>\" containing \"<formula>\"; an arrow goes from Model I down to Model II. Region 3 titled \"<Region 3>\" ... Region 4 titled \"Answers\", with boxes \"Q1  <task>: <symbol>\", \"Q2  <task>: <symbol>\" and \"Q3  <task>: <symbol>\", each holding one small thing: a small flat illustration of the object of that question, or a small structure glyph for its output such as a row of colour cells, a small table or a map outline; the last box is outlined in the highlight colour.",
  "strings": ["<Region 1>", "<item>", "Models", "Model I: <name>", "<formula>", "Model II: <name>", "<Region 3>", "Answers", "Q1  <task>: <symbol>", "Q2  <task>: <symbol>", "Q3  <task>: <symbol>", "<data>", "<estimates>", "<results>"]
}
```

写规格的硬规则：
- **布局**：照上表的 `TOPO` 和题目真实依赖写。description 要写清每个区块（带、泳道、分支）的标题、每个框里的原文、哪些框之间有箭头。
- **strings**：description 里出现的每一段图中文字都要列进来，反过来也一样。
  - 全英文，最多 40 条；每条不超过 6 个词（公式算一条）。
  - 区块标题不超过 3 个词。
  - 每个模型框写"Model I: 名称"，再加至多一条关键公式。公式从 MODELING_REPORT.md 抄，改写成纯文本 Unicode，例如 `ΔV = kFs / H`、`x ~ Σ w_j N(μ_j, σ_j²)`。
  - 回答区每问一个框：`Q1  <≤5 词任务>: <输出量符号>`；**每个框里放一样具体东西**：这一问对象的小插画，或表示输出形式的结构小图形（一行色块、一张小表、地图轮廓、一页备忘录），**不画带坐标轴的趋势小图**（示意图里的趋势没有结果依据，10-15 对比画廊发现几张总览图的答案框都被自动塞了上升/下降小图）。只写标题的答案框，生图模型要么在标题下留一大块空，要么自己塞没依据的分布曲线、区间条（10-15 第四轮 F、C 两张实测）。最终输出（最后一问或总答案）可以用 the highlight colour。
  - 下标只用一个字母或数字（`E_c`、`W_i`、`E_1`）。多字母下标（`E_STEM`）会被照字面画成带下划线的 "E_STEM"（10-15 第四轮实测），改成单字母下标或直接写成文字（`STEM exposure`）。流程/原理图同样适用。
- **禁止写进图**：任何求解数值、百分比、"best / significant / improved / validated" 这类结论词。图只画方法和依赖关系。
- **小插画与小图形**：每个框里最多一处（一组同类的算一处，例如两栋楼）：题目里真实存在的对象画成小插画（例如 contour map、rebound hammer、tennis court），或与模型对应的结构小图形（矩阵格、色块行、叠放薄片、地图轮廓）；不要通用装饰图标（齿轮、灯泡、放大镜）。答案框的要求见上面"回答区"一条。
- **箭头标注**：主线箭头尽量写上流过的量（符号或 ≤3 词，如 `x*`、`demand D(t)`），也进 strings。
- **可选图例条**：三种以上颜色或线型有含义时，description 里要求底边一行图例（如 `"■ data", "■ model", "■ output", "— main flow", "- - feedback"`），图例文字也进 strings。
- **可选关系断言** `"relations"`：写法见 2.2 节第 5 条；总览图一般写 2–4 条（例如哪个模型的输出喂给哪个模型）。

### 1.3 生成 → 核对 → 采用（最多生成 2 次）

```bash
# (头部 0 节那几行)
"$PYTHON" "$GI" --spec _mcm_ai/spec_fig_roadmap.json --house-style _mcm_ai/house_style.json \
  --output _mcm_ai/cand_fig_roadmap.png --quality high --ledger _mcm_ai/AI_IMAGE_LEDGER.jsonl; GEN=$?
echo "GEN_EXIT=$GEN"
if [ "$GEN" -eq 0 ] && [ -n "$DFV" ]; then
  "$PYTHON" "$DFV" _mcm_ai/cand_fig_roadmap.png --ai-figure-spec _mcm_ai/spec_fig_roadmap.json \
    --report _mcm_ai/check_fig_roadmap.json; echo "CHECK_EXIT=$?"
fi
```

| 结果 | 怎么办 |
|---|---|
| `GEN_EXIT≠0` | 生图失败。不重发，直接退回：`$PYTHON _mcm_ai/status.py fig_roadmap fallback GEN_FAIL 生图请求失败` |
| `CHECK_EXIT=0` | 采用（见下）。`WARN` 行照抄进状态原因。`WARN` 里有"关系两遍核对结论不同"或"形近字母两遍读法不同"时，先用 **Read** 亲自看图判这几处（形近字母用 PIL 裁出来放大）：确实不成立或写错就按下一行处理，没问题才采用 |
| `CHECK_EXIT=1` | 按 `ISSUE` 改图规格：缺字就缩短文字、拆框；多字就在 description 里强调 "no other text"；关系不成立（核对已把判不成立的关系单独复核过一次，两遍都不成立才列成 ISSUE）或双头箭头就把那条连接写得更具体（从哪个框到哪个框、只在终点有箭头），或改成相邻框之间的短箭头。**再生成一次**（1.1 的上限会拦住第 3 次）。第二次仍不通过就退回：`fallback CHECK_FAIL <没过的那几条>` |
| `CHECK_EXIT=2` 或 `DFV` 为空 | 看图模型不可用，改为亲眼核对：用 **Read** 打开 `_mcm_ai/cand_fig_roadmap.png`，**逐行照抄看到的全部文字**（错字照抄，不要替它改对），写进 `_mcm_ai/transcribe_fig_roadmap.json`，格式 `{"texts": [...], "garbled": [...], "data_axes": false, "rendering": [...], "double_headed": [...], "relations": [{"n": 1, "seen": "...", "holds": true}]}`（规格没写 relations 就给空列表；有就逐条先写看到了什么、再判 holds，拿不准写 false）；再跑 `"$PYTHON" "$DFV" _mcm_ai/cand_fig_roadmap.png --ai-figure-spec _mcm_ai/spec_fig_roadmap.json --transcription _mcm_ai/transcribe_fig_roadmap.json --report _mcm_ai/check_fig_roadmap.json`。看不到图片或拿不准，就退回：`fallback NO_VISION <说明>` |

采用：

```bash
# (头部 0 节那几行)
cp _mcm_ai/cand_fig_roadmap.png figures/fig_roadmap.png
cp _mcm_ai/cand_fig_roadmap.pdf figures/fig_roadmap.pdf
rm -f figures/fig_roadmap.html   # 旧版 HTML 源（REDO_LEGACY 时才有）：留着会被当成 HTML 图再审一遍
mkdir -p _mcm_ai/adopted && : > _mcm_ai/adopted/fig_roadmap
"$PYTHON" _mcm_ai/status.py fig_roadmap ai "文字核对通过"
if [ "$MODE" = "pdf" ] && ! grep -qF '\label{fig:roadmap}' _mcm_ai/includes.tex 2>/dev/null; then
  cat >> _mcm_ai/includes.tex <<'TEX'

% ---- fig_roadmap（Introduction：Our Work 总览）----
\begin{figure}[H]
  \centering
  \includegraphics[width=0.98\textwidth,height=0.8\textheight,keepaspectratio]{figures/fig_roadmap.pdf}
  \caption{Overview of our approach}
  \label{fig:roadmap}
\end{figure}
TEX
fi
```

## 2. 流程图与原理图（GPT Image 按版式库画）

清单"HTML 流程/架构图"一节里除 `fig_roadmap` 外的每一张都在这里试 AI：每问求解流程图、模型/算法原理图、框架图、流水线图等。**一次一张**：选版式 → 写规格 → 2.3 生成核对 → 2.4 采用或退回，做完一张再做下一张。

### 2.1 列出要画的图

```bash
# (头部 0 节那几行)
"$PYTHON" _mcm_ai/status.py --method-figs   # 清单"HTML 流程/架构图"一节里除总览图外的每一张（没分节时按图名前缀认）
grep -q '流程图/架构图引擎 = HTML' CLAUDE.md 2>/dev/null || echo "NO_IMAGE: 用户选了 DrawIO 引擎，流程/原理图交给 DrawIO 步骤（本节整节跳过）"
[ -f _mcm_ai/house_style.json ] || echo "⚠ 还没有 _mcm_ai/house_style.json：先跑 1.2 节的 token 块（整篇一次）"
```

- `METHOD_FIGS` 为空就整节跳过。出现 `NO_IMAGE: 用户选了 DrawIO 引擎` 时，`METHOD_FIGS` 里每张登记 `fallback DRAWIO 用户选了 DrawIO 引擎`，整节不再往下做。
- `ALREADY_DECIDED` 里的图已登记或已采用（断线重跑前做过），不再生成。
- `REDO_LEGACY` 里的图在 figures/ 里有、但从没登记过（以前流程画的 HTML 版）：它们照样在 `METHOD_FIGS` 里，先试 AI；采用时覆盖同名 PDF、删掉同名 .html（2.4 节的采用块会做）。
- ⛔ `METHOD_FIGS` 里的每一张都要走完 2.2–2.4（采用或按原因代码退回）才算这一节做完；不许因为时间、张数多而整节跳过。

### 2.2 选版式、写图规格 `_mcm_ai/spec_<图名>.json`

先读这张图在清单里那一行（画什么、放哪一章），再读 `MODELING_REPORT.md` 里对应的模型和求解步骤；图里画的定性关系（谁大谁小、谁先谁后、排名、哪个超载）要先去 `figures/*.json` 或 `code/` 下的结果文件核对，查不到就不画这层关系。

**① 先用一句话写清这张图要让评委看懂什么**，写进规格的 `"intent"`（只留档，不进图）。一张图只讲一件事。

**② 按内容从版式库选 `"grammar"`**。生图工具会把该版式的英文画法说明自动并进提示词。

| grammar | 构图族 | 适合什么内容 | 画法要点 |
|---|---|---|---|
| `decomposition` | 汇聚/发散 | 观测量 = 若干分量叠加（混合、叠加、分解、回归各项） | 观测对象 ≈ 一排等大的分量小图，用 ≈ / + 连起来 |
| `constraint_plane` | 示意坐标图 | 两类信息联合定参数、约束与可行域、可辨识性、权衡 | 一个坐标平面里画约束带/可行域，交处是估计或最优点 |
| `model_optimizer_tiers` | 上下分带 | 模拟—优化、双层规划、政策搜索、标定 | 上层模型、下层浅灰优化带，两根竖箭头上下往返 |
| `nested_scales` | 总图+放大/嵌套 | 多时间/空间尺度（日内套年度、微观套宏观） | 快过程在内层虚线区，慢过程在外层，一条反馈回到内层 |
| `forward_inverse` | 闭环 | 参数反演、数据同化、模型标定 | 正向实线：参数 → 预测；反演虚线强调色箭头回到参数 |
| `stage_strip` | 并列分栏 | 数据处理流水线、顺序算法 | 3–5 段左到右，每段画该段数据的真实小图，箭头上写运算 |
| `iteration_loop` | 闭环 | 迭代算法、不动点、进化算法、MCMC | 步骤排在一个闭环上，收敛判断在环上，出口一条 |
| `causal_loop` | 闭环 | 反馈系统、生态/经济/社会动力学 | 系统动力学记号：变量节点、带 +/− 的弯箭头、回路标记 |
| `side_by_side` | 对照 | 迁移到另一地点、方案对比、干预前后 | 两三个场景同构并排，变化处用强调色，共用部分居中 |
| `rank_slope` | 示意坐标图 | 不同条件下重要性/排名的变化 | 两三根竖轴，同一项连线，交叉即排名变化 |
| `network_map` | 示意地图 | 站点/区域/主体之间的分配、流动、均衡 | 示意地图式节点与连线，环表示容量、实心圆表示负荷 |
| `timeline` | 时间线 | 定年、调度、分阶段政策、生命周期 | 一条时间轴，事件是刻度，持续时间是括号 |
| `layered_stack` | 上下分带 | 整体架构（数据 → 模型 → 求解 → 回答） | 3–5 条横向层带，只在真有输入输出处画箭头 |
| `tree_branch` | 树/层级 | 问题分解、模型选择、决策树 | 左根右枝，每枝末端是它回答的输出 |
| `matrix_grid` | 网格 | 情景 × 指标、方法 × 准则的对比 | 行列网格，格里放小图形而不是文字 |
| `zoom_inset` | 总图+放大/嵌套 | 小尺度物理/空间机制 | 整体示意 + 一两个放大圈，机制画在放大圈里 |
| `pipeline_row` | 流水线 | 端到端求解链、数据处理链（一条主线） | 一整行从左到右 4–7 个模块，旁路输入从上下进 |
| `snake_flow` | 流水线 | 步骤多的长流程 | 上一行走到头拐下来接第二行，读起来是一条路 |
| `hub_spoke` | 中心辐射 | 一个核心模型服务多个子问题、数据源或用途 | 核心大块居中，周围一圈或左右两侧挂卫星，短箭头相连 |
| `hero_callouts` | 主插画 | 实物、场景很具体的题（台阶、桥梁、城市、生态系统） | 一大幅扁平插画占 1/3–1/2，引线指到周围的说明卡、小图和公式 |
| `fan_out_in` | 汇聚/发散 | 一份数据分几路处理再汇总、多模型集成、一个模型多场景 | 一个源头分成几路等大分支，再汇到结果 |
| `multi_panel` | 多面板拼版 | 一张图讲 2–4 件不同的事（示意 + 小图 + 地图） | 网格或 L 形拼版，**唯一**带 (a)(b) 面板字母的构图 |

- **先列候选，再由本篇顺序定**：把内容合适的构图全部写进 `"candidates"`（至少 3 个，尽量跨不同构图族）。`"grammar"` 必须是候选里按 `HOUSE_STYLE` 行 `grammar_order` 排第一、且本篇还没用过的那一族。生图工具会复算，不一致就输出 `COMPOSITION:`、退出码 4、不发请求，按提示改 grammar 重写 description 即可。这样同一道题、同一张图，不同用户按各自的种子会选出不同构图；写规格的模型也不会总挑顺手的那一两种。
- **同一篇里每张图的构图族（第二列）都不一样**。生图工具按本篇账本检查，重复就输出 `COMPOSITION:`、退出码 4，不发请求、不算次数。
- **只有 `multi_panel` 分 (a)(b) 字母面板**，全篇最多一张；其余构图都画成一整张连贯的图，分组可以有小标题，但不带字母。顶刊主图里带字母分栏的只占四分之一（画廊 216 张抽样普查），张张 (a)(b)(c) 一眼就像同一个模子。
- 候选要老实列：只列真能表达这张图逻辑的构图，不为凑数硬塞，也不故意少列来挑自己想要的。
- 不许为了换花样歪曲逻辑：迭代就要有环，分支就要有分叉，并列就不能画成串联。

**③ 写 `"description"`**（英文）：
- 先按选定的构图写整张图的布局：
  - 主体放哪；
  - 分几组，每组有没有不带字母的小标题；
  - 每组里画什么对象或小图，具体到形状和相对位置；
  - 每根箭头从哪到哪、什么意思：实线是主流程，虚线是反馈或拟合。
- **`look=rich`（丰满，默认）**——顶刊主图的做法（10-15 逐张看画廊 40 张高分图 + 量化 1633 张同类图：画廊图的文字标签约是我们以前的 2.5 倍、独立部件约多一倍，**丰满靠内容，不靠装饰**）：
  - 每个分组放 2–5 个带标签的子项（变量、步骤、子模块），不要一个大框配一句话。
  - 每个分组至少一样具体东西：题目里真实对象的小插画，或与模型对应的数据/结构小图形——矩阵格、一行小色块（状态向量、序列）、几张错开叠放的薄片（多个样本/情景/时间步）、圆柱（数据库、库存）、分布曲线、小网络、地图轮廓、热力图块。
  - 主线箭头写上流过的量（符号或 ≤3 词）；汇合处可以写运算符号（⊕、×、Σ）。
  - 核心机理放一个局部放大框（"宏观–微观"：大分组里引出一个小放大框，放核心公式和小图）。
  - 三种以上颜色或线型有含义时，底边加一行图例。
  - the highlight colour 只给最终输出或关键结果，全图一两处。
  - 描述里没要的小坐标图、图标、徽章一律不加（工具也会这样要求出图模型）。
  - 题目里真实存在的对象画成扁平小插画，两三种颜色、细描边，紧挨着它解释的元素，例如游轮、冰川、台阶、城市、车辆、作物。人物只在对象本身就是人群时画（游客、居民、行人）。
  - 小曲线、柱条这类带走势的小图要有结果依据；没有依据的只画结构（格子、色块、叠放薄片），不画走势。
  - 求解器、运算写成胶囊形标签；关键公式放进浅色框。
  - 不画通用图标：齿轮、文件、放大镜、灯泡、定位针、机器人。
  - 插画要小、像图标：每个只占一小块，不画成带森林、雪山、天空的风景画（10-10 实测风景画常被核对判"照片感 / 3D"而退回）。
  - 插画只写正面外形，不在 description 里写 "no waterfall" 这类"不要画成 X"：生图模型读到 X 反而可能画出来（10-10 第二次出图 6 张都写了 no waterfall，仍有 2 张把冰川画成瀑布）。容易混的对象写出一眼能认出的特征，例如冰川写 "a tongue of white ice with pale-blue crevasses that ends in a cliff at the water"；"不是 X" 只写进 relations 让核对去查。
- **`look=clean`（简洁）**：只画扁平线稿。白底细线，颜色只出现在主线和一个焦点上；只画题目里真实对象的简单轮廓，不画彩色插画、胶囊标签和大块浅色底；人物不画。
- 小图只画形状：坐标轴只写轴名，不写刻度和数值；曲线、柱子、圆的大小关系要和结果文件的定性结论一致。
- 颜色只按角色写：主线写 "the accent colour"，另外两类写 "the secondary colour" 和 "the third colour"，最终输出或关键结果写 "the highlight colour"（一两处），其余写 "gray"；分组底色不用写（工具按分组依次上淡彩底或虚线框）。同一种颜色在全图表示同一类东西，全图最多一个强调焦点。
- 少用跨分组的长连线（出图模型常把它画成两头箭头）：能用"同一颜色对应"或"相邻两组之间一根短箭头"表达的，就不要用长连线。

流程/原理图**不写** `target_aspect`：保持出图的原始横幅比例（实测多在 2:1–2.8:1，偶尔 1.5:1），出图工具会自动裁掉四周白边；补白成 2:1 会在上下留大片空白（写了也会被忽略）。

**④ 写 `"strings"`**：图里出现的全部文字，与 description 逐条一致。全英文，最多 35 条（`look=rich` 时一般 20–30 条：画廊高分图的文字量约是我们以前的 2.5 倍，丰满要靠标签和子项；但每多一条就多一处可能写错，超过 30 条宁可拆图或删次要标签，10-10 实测 29 条的图头一次全没过核对），每条不超过 8 个词；只有 `multi_panel` 的面板标题按 `panel_label` 格式带标号，其余构图的小标题不带字母；公式从 MODELING_REPORT.md 抄成纯文本 Unicode（不要加帽子、波浪等容易画错的修饰，非加不可的写在 strings 里原样保留）；下标只用一个字母或数字，规则同 1.2 节。

**⑤ 写 `"relations"`**：3–8 条看图能判断真假的英文断言，供核对用（不进生图提示词）。专挑最容易画错、错了会误导评委的。**一条只写一件事**（不要用 and / 分号把两件事拼成一条），不用 above / below 这类方位词去描述图标和标签的相对位置（10-10 实测这两种写法都让看图模型把画对的图判成不成立）。只写一眼看得出的事：箭头连哪两个框、朝哪边，先后次序，哪几条线交叉，几个标记里哪个最大或最小；不写小图标内部的大小比例（`each filled disc is smaller than its ring` 这类，10-10 实测画对的 3 张都被判不成立，改写成 `on the "before" map the glacier's disc is the largest of the five`）。箭头写 points to / points into，不写 ends at（箭头头部离框边差一点就会被判没到）。元素一律用图里写着的文字加引号称呼；没有标题的卡片用它里面的一条文字指代，如 `the card holding "I_k = (J* − J*_−k) / |J*|"`，不写 `the card holding the slope chart` 这类描述（10-10 实测看图模型把这张卡认成了 "Kendall τ_b" 框，画对的图被拦）。主线上表达数据流向或因果的箭头优先写（10-10 第二次出图有一张把 "visitor-days, revenue" 的方向画反了，规格里没有这一条，核对就放过了）：
- 箭头的起点、终点和方向：`an arrow from "spending shares α" points into "K capacity"`；
- 容易连错的地方，把该连的逐个列出来：`the arrows from the bar labelled "spending shares α" point into "K capacity", "E environment", "χ shore power", "A^alt attractions" and "S resident support"`。**不写"没有箭头指进某框"这类否定句**：看图模型常把从旁边经过的线、指进上一排的箭头看成指进了这个框（10-10 第三轮 3 张都画对了，却都被这一条误判，复核加了看图惯例也救不回）；多画出来的连线留给采用前亲自看图去查；
- 顺序、交叉、大小与结果一致：`the "fee" line and the "lodging tax" line cross; no other lines cross`；
- 跨分组的对应：`the fifth tread from the bottom and the fifth bar from the left are both in the warm colour`；
- 插画画的是什么（10-10 实测冰川多次被画成瀑布）：`the pictogram on the "g glacier view" tile shows a tongue of ice, not a waterfall`。
- 只有图里确实要双向箭头时才写 `"allow_two_way": true`。

示例（某问求解流程图，假设本篇顺序在这四个候选里先排到 `model_optimizer_tiers`；一整张连贯的图、不带面板字母；尖括号处换成真实内容）：

```json
{
  "id": "fig_flow_q1",
  "kind": "method",
  "grammar": "model_optimizer_tiers",
  "candidates": ["model_optimizer_tiers", "nested_scales", "iteration_loop", "hub_spoke"],
  "palette": ["#435CA3", "#EDF0F7"],
  "intent": "Q1 couples a <time-scale> simulator with a constrained policy search over <n> levers.",
  "description": "Method figure for Problem 1, drawn as one connected diagram in two tiers. Upper tier, a group titled \"<Simulator name>\": on the left a box \"<inner index range>\" holding a small flat illustration of <the real object, e.g. a cruise ship at a pier> and a small line glyph of <daily quantity> cut flat by a horizontal line in the accent colour labelled \"<cap symbol>\"; an arrow labelled \"<flow>\" leads right into a dashed box \"<outer index range>\" holding three small stock boxes \"<stock 1>\", \"<stock 2>\", \"<stock 3>\"; a curved dashed feedback arrow labelled \"<feedback>\" returns from \"<outer index range>\" into \"<inner index range>\". Lower tier, a full-width group titled \"Policy search\": at its left small slider glyphs above the decision vector \"<x = (...)>\", in its middle thin contour lines with a hatched region labelled \"infeasible\" and a few dots converging to a small star in the highlight colour labelled \"x*\", at its right the objective \"<max J = ...>\" in a small light callout box. One arrow labelled \"simulate x\" points up from \"Policy search\" into the upper tier and one arrow labelled \"<J, slack>\" points down into \"Policy search\". Along the bottom edge, a one-row legend strip: a short solid dark gray line followed by \"main flow\" and a short dashed line followed by \"feedback\".",
  "strings": ["<Simulator name>", "<inner index range>", "<cap symbol>", "<flow>", "<outer index range>", "<stock 1>", "<stock 2>", "<stock 3>", "<feedback>", "Policy search", "<x = (...)>", "infeasible", "x*", "<max J = ...>", "simulate x", "<J, slack>", "main flow", "feedback"],
  "relations": [
    "an arrow labelled \"simulate x\" points up from \"Policy search\" into the upper tier",
    "an arrow labelled \"<J, slack>\" points down from the upper tier into \"Policy search\"",
    "the curved arrow labelled \"<feedback>\" points into \"<inner index range>\"",
    "the illustration in the \"<inner index range>\" box shows <the real object>, not a generic icon"
  ]
}
```

### 2.3 生成 → 核对（每张图一次一张；同一张最多生成 2 次）

把下面块里的 `NAME=` 改成这张图的图名（如 `NAME=fig_flow_q1`）再运行；背景图（3.1 节）也用这一块。

```bash
# (头部 0 节那几行)
NAME=fig_scene_context          # ⛔ 改成这次要画的图名（流程/原理图写清单里的名字，如 fig_flow_q1）
GO=1
if [ -f "_mcm_ai/adopted/$NAME" ] || "$PYTHON" -c "import json,sys; sys.exit(0 if sys.argv[1] in json.load(open('_mcm_ai/STATUS.json', encoding='utf-8')) else 1)" "$NAME" 2>/dev/null; then
  echo "SKIP: $NAME 已登记或已采用（断线重跑），不再生成"; GO=0
elif [ -f "figures/$NAME.pdf" ]; then
  echo "REDO_LEGACY: figures/$NAME.pdf 是没登记过的旧图，照常先试 AI；采用时覆盖它、删掉同名 .html"
fi
[ "$GO" = 1 ] && [ -z "$GPT_IMAGE_API_KEY" ] && { echo "NO_IMAGE: 未配置生图 → 走退回（原因代码 NO_KEY）"; GO=0; }
case "$NAME" in fig_scene_*) ;; *) [ "$GO" = 1 ] && ! grep -q '流程图/架构图引擎 = HTML' CLAUDE.md 2>/dev/null \
  && { echo "NO_IMAGE: 用户选了 DrawIO 引擎 → 交给 DrawIO 步骤（原因代码 DRAWIO）"; GO=0; } ;; esac
if [ "$GO" = 1 ]; then
  "$PYTHON" - "$NAME" <<'PY' || GO=0
import json, os, sys
name, ok, fail, acct_fail = sys.argv[1], 0, 0, 0
p = '_mcm_ai/AI_IMAGE_LEDGER.jsonl'
if os.path.exists(p):
    for line in open(p, encoding='utf-8'):
        try: r = json.loads(line)
        except Exception: continue
        failed = not r.get('ok') and r.get('endpoint') == '/v1/images/generations'
        acct_fail += failed
        if r.get('spec_id') == name:
            ok += bool(r.get('ok')); fail += failed
acct = 'MODEX_ACCOUNT_DIRECT' in os.environ
print(f"{name}: OK={ok} FAIL={fail} ACCOUNT_MODE={int(acct)}")
if (acct and acct_fail >= 1) or ok + fail >= 2:
    print("STOP_AI: 已达尝试上限（账号模式本篇任何一张生图失败过即停；每张最多 2 次），走退回（原因代码 LIMIT）"); sys.exit(1)
PY
fi
if [ "$GO" = 1 ]; then
  HS=""; [ -f _mcm_ai/house_style.json ] && HS="--house-style _mcm_ai/house_style.json"
  "$PYTHON" "$GI" --spec "_mcm_ai/spec_$NAME.json" $HS --output "_mcm_ai/cand_$NAME.png" \
    --quality high --ledger _mcm_ai/AI_IMAGE_LEDGER.jsonl; GEN=$?
  echo "GEN_EXIT=$GEN"
  if [ "$GEN" -eq 0 ] && [ -n "$DFV" ]; then
    "$PYTHON" "$DFV" "_mcm_ai/cand_$NAME.png" --ai-figure-spec "_mcm_ai/spec_$NAME.json" \
      --report "_mcm_ai/check_$NAME.json"; echo "CHECK_EXIT=$?"
  fi
fi
```

- `SKIP` 就什么都不做。
- `GEN_EXIT=4`（输出以 `COMPOSITION:` 开头）：构图不合规，没有发请求、不算次数。按提示换另一个构图族的 grammar，或去掉面板字母，重写规格后再跑本块。
- 出图加核对一般 2–5 分钟（判不成立的关系还要单独复核一次），这一块的 Bash 调用把 timeout 设成 600000。
- `CHECK_EXIT=0`：先用 **Read** 看一眼候选图 `_mcm_ai/cand_<图名>.png`，确认没有核对抓不到的明显问题（多画的图形和连线、和结果矛盾的大小关系、主线箭头方向），再按 2.4 采用。
  - `WARN` 里有"关系两遍核对结论不同"：看图模型第一遍判不成立、复核判成立。亲自看这几条（必要时 PIL 裁出那一块再 Read）：确实不成立就按 `CHECK_EXIT=1` 处理，成立才采用，并把这条 WARN 和你的判断写进状态原因。
  - `WARN` 里有"数学式近似匹配""可能多出的文字"或"形近字母两遍读法不同"时，把那几处放大看（PIL 裁出来再 Read）；字母多了、少了、上下标写坏、希腊字母写成形近的拉丁字母（α 写成 a、ρ 写成 p），都按 `CHECK_EXIT=1` 处理。核对对只差形近字母的文字已遮住那几个字母单独再认过一次，两遍都读成拉丁字母才列成 ISSUE。
- `CHECK_EXIT=1`：按 `ISSUE` 改规格（处理办法同 1.3 节的表），再跑一次本块；第二次仍不过就退回（`CHECK_FAIL`）。
- `CHECK_EXIT=2` 或 `DFV` 为空：按 1.3 节的办法亲眼核对，转写文件叫 `_mcm_ai/transcribe_<图名>.json`，relations 要逐条判；拿不准就退回（`NO_VISION`）。
- `NO_IMAGE` / `STOP_AI` / 生图失败 / 两次都不过：按打印里的原因代码退回（2.4 节末尾）。

### 2.4 采用或退回

采用（同样先把 `NAME=` 改成图名；流程/原理图再把 `CAPTION` 改成一句话图注、`WIDTH` 改成 0.98）：

```bash
# (头部 0 节那几行)
NAME=fig_scene_context          # ⛔ 改成要采用的图名
CAPTION="Problem background illustration"   # 流程/原理图：≤14 个词，只说这张图是什么（如 "Solution flow for Problem 1"）
WIDTH=0.85                      # 流程/原理图用 0.98
cp "_mcm_ai/cand_$NAME.png" "figures/$NAME.png" && cp "_mcm_ai/cand_$NAME.pdf" "figures/$NAME.pdf"
rm -f "figures/$NAME.html"   # 旧版 HTML 源（REDO_LEGACY 时才有）
mkdir -p _mcm_ai/adopted && : > "_mcm_ai/adopted/$NAME"
"$PYTHON" _mcm_ai/status.py "$NAME" ai "文字与关系核对通过"
if [ "$MODE" = "pdf" ] && ! grep -qF "\label{fig:${NAME#fig_}}" _mcm_ai/includes.tex 2>/dev/null; then
  cat >> _mcm_ai/includes.tex <<TEX

% ---- $NAME ----
\begin{figure}[H]
  \centering
  \includegraphics[width=${WIDTH}\textwidth,height=0.6\textheight,keepaspectratio]{figures/$NAME.pdf}
  \caption{$CAPTION}
  \label{fig:${NAME#fig_}}
\end{figure}
TEX
fi
```

退回：`$PYTHON _mcm_ai/status.py <图名> fallback <原因代码> <一句说明>`（代码见 0 节表，打印 `STATUS_REJECTED` 就是原因不合规，回去按规程先试 AI），figures/ 里**不留这张图的 AI 文件**；流程图步骤做完 Step 0.5 后照常画它的 HTML 版。背景图的退回见 3.1 节。

## 3. 机制示意图 `fig_scene_*`（程序画）

数据图步骤 paper-figure 做。只画 FIGURE_MANIFEST 的 "GPT Image 场景图" 一节里列出的 `fig_scene_*`。清单为空就跳过本节。
- 标了 `[AI]` 的（一般是 `fig_scene_context` 题目背景示意图）按 3.1 节走：流程图引擎是 HTML（CLAUDE.md 有 `流程图/架构图引擎 = HTML`）时由流程图步骤 Step 0.5 做，**数据图步骤不碰它**；引擎是 DrawIO 时数据图步骤按 3.1 节做。
- 其余都在这里用程序画。
- 先跑 1.2 节的 token 块拿到本篇 `PALETTE`，机制图的强调色也用它。

每张写一个脚本 `_mcm_ai/wire_<图名>.py`，**不要**放进 figures/，也**不要**叫 `gen_*.py`（那样会被当成数据图）：

```python
import sys; sys.path.insert(0, '_utils')
from plot_utils import setup_style
setup_style()
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Rectangle, FancyArrowPatch
fig = plt.figure(figsize=(6.5, 2.6))              # 按印刷尺寸画：字号直接写 8–9 pt
ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 100); ax.set_ylim(0, 40); ax.axis('off')
# 对象画成干净的几何形状：浅灰面 #E6E6E6 + 深灰描边 #4A4A4A
# 强调色只用 1.2 节 token 的 PALETTE：第一个是强调色、第二个是浅底；PALETTE 为 "mono" 时只用黑灰
# 标签用细引线指到准确位置；多面板时左上角写粗体 a / b / c；公式用 $...$
# 不画坐标轴、不写模型里没有的数值
fig.savefig('figures/<图名>.pdf'); fig.savefig('figures/<图名>.png', dpi=300)
```

- **几何必须和模型一致**：标签指的部位、箭头方向、形状比例，都要能在 MODELING_REPORT.md 里找到依据。画完用 Read 看一遍 PNG，确认没有文字重叠、引线指错。
- **可选的 AI 重绘**（只在 `GPT_IMAGE_API_KEY` 不是以 `mxtp_` / `mxcp_` 开头时尝试）：
  1. 写 `_mcm_ai/spec_<图名>.json`（`"kind": "schematic"`，strings 与线框上的文字逐字一致）；
  2. 运行 `"$PYTHON" "$GI" --spec _mcm_ai/spec_<图名>.json --reference figures/<图名>.png --output _mcm_ai/cand_<图名>.png --quality high --ledger _mcm_ai/AI_IMAGE_LEDGER.jsonl`；
  3. 按 1.3 节核对；
  4. 核对通过：用候选图覆盖 `figures/<图名>.png` 和 `.pdf`，执行 `: > _mcm_ai/adopted/<图名>`；图注照常写，不注明 AI 生成。
  - 退出码 3（`EDITS_UNAVAILABLE`）表示当前通路不支持参考图重绘，**没有发请求**，直接用线框终稿。
- 登记：`$PYTHON _mcm_ai/status.py <图名> program "matplotlib 线框终稿"`（AI 采用时写 `ai`）。
- PDF 模式下往 `_mcm_ai/includes.tex` 追加 include 块，格式同 1.3 节（里面已有这张图的 `\label` 就不再追加）。宽度 `0.9\textwidth`，图注不超过 14 个词，只写这张图是什么。

### 3.1 题目背景示意图（清单里标 `[AI]` 的 `fig_scene_*`）

用来在 Introduction / Problem Background 交代题目里的对象或场景。由 GPT Image 画，最多 1 张。

先写 `_mcm_ai/spec_<图名>.json`：
- `"id"` 用图名，`"kind": "schematic"`，`"target_aspect": "2:1"`，`"palette"` 用 1.2 节 token。
- description 写题目里的对象或场景本身，画成扁平矢量示意，人物只用简化剪影。
  - 例：a side view of a worn stone staircase inside an old building, with a few simplified people walking up and down.
  - 不画数据、刻度、地图细节，不冒充照片或真实地图。
- strings 最多 10 个短标签，只用题目原文里出现的名词（如 "tread"、"riser"、"nosing"）；不写数值和结论。

然后用 2.3 节的块（`NAME=` 写这张背景图的图名）生成并核对，结果的处理同 2.3 节。通过后用 2.4 节的采用块（`CAPTION`、`WIDTH` 保持默认）。
`NO_IMAGE` / `STOP_AI` / 生图失败 / 两次都不过：按上面第 3 节用 matplotlib 画一张简化示意图作终稿（同样的对象和标签，写进 figures/ 并按第 3 节追加 include 块），登记 `$PYTHON _mcm_ai/status.py <图名> fallback <原因代码> <一句说明>`。

## 4. 收尾

```bash
# (头部 0 节那几行)
[ -f _mcm_ai/AI_IMAGE_LEDGER.jsonl ] && "$PYTHON" "$GI" --ledger-report _mcm_ai/AI_IMAGE_LEDGER.jsonl --output _mcm_ai/AI_USE_IMAGES.md
# 给 DrawIO 引擎看的旧状态文件：场景/机制图已由程序画好，不要用 DrawIO 替换（HTML 引擎不读它）
echo "ALL_SUCCESS" > figures/_gptimg_status.txt; : > figures/_gptimg_failed.txt
cat _mcm_ai/STATUS.json 2>/dev/null; echo
ls figures/ | grep -E '^(cand_|wire_|spec_|check_)' && echo "❌ 中间文件混进了 figures/，移到 _mcm_ai/" || echo "✅ figures/ 无中间文件"
"$PYTHON" _mcm_ai/status.py --verify
```

- ⛔ `--verify` 必须打印 `MCM_AI_STATUS_OK`：总览图、清单里的每张流程/原理图、标 `[AI]` 的背景图都要有合规登记（采用，或按原因代码退回）。打印 `❌ <图名>: 没有登记` 就回到 1 节或 2 节把这张图做完；流程图步骤的质量门和后台完成检查都按同一口径核对，缺登记这一步不算完成。
- 机制示意图 `fig_scene_*` 由数据图步骤登记 `program`（不在候选清单里，不参与核对）。
- **写 latex_includes.tex 时**，把 `_mcm_ai/includes.tex` 里 latex_includes.tex 还没有的块**原样**并进去（不改宽度、不改图注，按 `\label` 去重）：数据图步骤在它的 Step 6 并入机制示意图，流程图步骤在它的 Step 6 用合并块并入 AI 图。Word 模式不写 include，PNG 留在 figures/ 即可。
- 退回的图（`fig_roadmap` 或第 2 节的任何一张）在 figures/ 里不能有 AI 文件，流程图步骤做完 Step 0.5 后照常画它的 HTML 版。
- `_mcm_ai/AI_USE_IMAGES.md` 是生图调用的如实记录（模型、日期、提示词原文、是否用进论文），留给团队需要时自己写 AI 使用报告；软件不在论文里写 AI 使用报告。它只覆盖生图，不代表全部 AI 用途。
- 论文里不注明 AI 生成（用户 10-11 定）：图注只写这张图是什么，正文不说哪张图由生图模型画，参考文献不列生图模型。
