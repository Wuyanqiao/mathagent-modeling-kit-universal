# -*- coding: utf-8 -*-
"""方法实现的静态检索辅助，不把代码关键词当作语义证明。

METHOD_CLAIMS_MACHINE 的 must/forbid 帮助定位候选函数；缺少签名、
备选方法、基线和别名均需结合实际调用与能力验收证据核对。
内置规则覆盖整数规划、队列模拟和一般蒙特卡洛，不混淆它们的适用条件。
退出码：0=检索完成（可能仍有待核实项），1=严格模式存在待核实项，2=材料不足。
"""
from __future__ import annotations
import sys
import io
import tokenize
import re
import argparse
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from paper_source_scope import active_sources, strip_comments


try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def _read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _code_only(source: str) -> str:
    """Keep solver keyword literals, but never count prose, examples or comments as API calls."""
    tokens = []
    previous = []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        kind, value = token.type, token.string
        if kind == tokenize.COMMENT:
            continue
        if kind == tokenize.STRING:
            keep = previous in (["cat", "="], ["vtype", "="]) and re.fullmatch(
                r"""['"](?:Integer|Binary|I|B)['"]""", value, re.I)
            if not keep:
                token = token._replace(string='""')
        if kind not in (tokenize.NL, tokenize.INDENT, tokenize.DEDENT):
            previous = [*previous[-1:], value]
        tokens.append(token)
    return tokenize.untokenize(tokens)


def _load_code(codedir: Path) -> str:
    buf = []
    for f in sorted(codedir.rglob("*.py")):
        try:
            buf.append(_code_only(_read(f)))
        except (tokenize.TokenError, SyntaxError) as exc:
            print(f"  [WARN] {f}: 无法解析代码，未将其计为实现证据 ({exc})")
    return "\n".join(buf)


# ---- 规则库：每条 = (声称触发词, 该方法必备的 API 标记集, 反证标记, 人话说明) ----
# claim_kw: 在声称文本里出现任一即触发该规则
# need_any: 代码里必须至少命中一个（铁证）；全 0 → HARD FAIL
# 只收录"命中即铁证、缺失即铁证"的强规则，模糊的不进这里（留给第 4 层）。
RULES = [
    {
        "name": "整数规划(整数决策变量)",
        "claim_kw": [r"整数规划", r"混合整数", r"(?a:\bMILP\b)", r"(?a:\bMIP\b)", r"integer program"],
        "need_any": [r"LpInteger", r"cat\s*=\s*['\"]Integer['\"]", r"GRB\.INTEGER",
                     r"GRB\.BINARY", r"vtype\s*=\s*['\"]?[IB]", r"integrality\s*=", r"cp_model", r"NewIntVar",
                     r"Bool(ean)?Var", r"LpBinary", r"cat\s*=\s*['\"]Binary['\"]"],
        "hint": "声称整数规划，但代码里找不到任何整数/0-1 变量标记"
                "（LpInteger/cat=Integer/GRB.INTEGER/integrality=/NewIntVar 等）。"
                "若实际用 scipy.optimize.linprog 且变量全连续 → 名不副实，改代码或改声称。",
    },
    {
        "name": "到达过程/排队仿真",
        # ⛔ 裸词 排队/泊松/Poisson 会被论文背景+文献综述误命中（"交通排队现象""数据服从泊松分布"）
        #   → 方法明明是确定性优化却被判"声称随机仿真但没实现" HARD FAIL。收紧成带方法意图的词组，
        #   强信号词（蒙特卡洛/M/M//离散事件/随机仿真/到达过程）保留（背景里罕见）。宁漏勿误。
        "claim_kw": [r"\bM/M/", r"离散事件", r"到达过程",
                     r"泊松到达", r"泊松过程", r"[Pp]oisson\s*(?:arrival|process|到达|过程)",
                     r"排队(?:仿真|模型|系统|网络|论)"],
        # ⛔ 铁证只认"到达过程 + 队列/事件结构"，故意不收 exponential/expovariate——
        #   因为"给固定值加一点指数噪声"也用 exponential，收了它就会把红线三放过去。
        #   真排队/离散事件仿真必然有：泊松到达采样 或 队列/事件堆 或 到达时刻推进。
        "need_any": [r"\.poisson\s*\(", r"rng\.poisson", r"np\.random\.poisson",
                     r"\bqueue\b", r"heapq", r"simpy", r"interarrival",
                     r"到达时刻", r"到达间隔", r"arrival_time", r"event_list", r"SimTime"],
        "hint": "声称到达过程/排队仿真，但代码里尚未识别到到达采样或队列/事件结构"
                "（poisson 到达 / queue / heapq / 到达时刻推进）。"
                "若只是给固定响应时间加一点指数噪声（如 base + exponential(0.3)）→ 不是仿真，"
                "需要核对真实调用与结果，不能仅凭关键词缺失要求改模型。",
    },
    {
        "name": "蒙特卡洛/随机扰动",
        "claim_kw": [r"蒙特卡洛", r"Monte\s*Carlo", r"随机仿真"],
        "need_any": [r"\.(?:normal|uniform|random|standard_normal|choice|exponential|poisson|rvs|sample)\s*\(", r"qmc\.", r"Sobol", r"LatinHypercube"],
        "hint": "尚未识别随机或准蒙特卡洛采样证据；请核对实际采样路径，不要求排队结构。",
    },
]

# 反误判：need_any 里 exponential/queue 等词太常见，需配合"确实声称了随机仿真"才判。
# 已由 claim_kw 门控（先声称才检查），此处不再额外放宽。


def _hit_any(patterns, text) -> int:
    return sum(1 for p in patterns if re.search(p, text, re.IGNORECASE))


_NEGATION = re.compile(
    r"(?:并非|并不|并未|没有|不再|未曾|不|未|无须|无需|不必|不需)(?:再|直接|实际|显式|额外|需要|会|使用)*"
    r"(?:采用|选用|使用|考虑|引入|建立|构建|进行|包含|涉及|需要|依赖|设置|求解|实施|实现|运行|套用|做|用)"
    r"|避免|绕开|排除|放弃|否决|拒绝|舍弃|而非|而不是|无需|无须|不必|并非"
    r"|\b(?:avoid(?:s|ed|ing)?|without|instead\s+of|rather\s+than|reject(?:ed|s)?|"
    r"(?:do(?:es)?|did)n['’]t\s+(?:use|adopt|choose|include|require)|"
    r"not\s+(?:us(?:e|ing|ed)|adopt(?:ed)?|cho(?:ose|sen)|include[sd]?|require[sd]?|select(?:ed)?))\b",
    re.I,
)
_REJECTED_SUFFIX = re.compile(
    r"(?:未被(?:采用|选择|使用)|被(?:排除|否决|放弃)|不适用|不予采用|[未不](?:采用|使用)\s*$)"
    r"|\b(?:was|is|were|are)\s+(?:not\s+(?:used|adopted|selected)|rejected|avoided)\b", re.I,
)


def _active_claim_text(text: str) -> str:
    """Drop rejected alternatives while retaining affirmative clauses on either side."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    active = []
    for clause in re.split(r"[。；;，\n！？!?]|,(?!\d{3}\b)|\.(?=\s|$)|但(?:是)?|然而|改用|改为|转而|而采用|而使用|"
                           r"\b(?:but|however)\b", text, flags=re.I):
        if _REJECTED_SUFFIX.search(clause):
            continue
        active.append(_NEGATION.split(clause, maxsplit=1)[0])
    return "\n".join(active)


def _safe_search(pat: str, text: str) -> bool:
    """按正则搜；正则非法则退化为字面量搜（防建模者写的模式编译报错拖垮整闸）。"""
    try:
        return re.search(pat, text, re.IGNORECASE) is not None
    except re.error:
        return re.search(re.escape(pat), text, re.IGNORECASE) is not None


def _parse_contract(claim_text: str):
    """解析 MODELING_REPORT 里的机器可核合同块（方向无关，执行建模者自己写的签名）。

    格式（写在 MODELING_REPORT.md 任意处）：
      <!-- METHOD_CLAIMS_MACHINE
      M1 | must: LpInteger, GRB.INTEGER | forbid: 就近配车, p_median
      M2 | must: from_pretrained | forbid: LogisticRegression
      -->
    语义：must/forbid 都提供待核对的实现位置，不独立证明实现或降级。
    返回 [{id, must:[...], forbid:[...]}]；无合同块返回 []。
    """
    m = re.search(r"<!--\s*METHOD_CLAIMS_MACHINE\s*(.*?)-->", claim_text, re.DOTALL | re.IGNORECASE)
    if not m:
        return []
    rows = []
    for line in m.group(1).splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        cid = parts[0] if parts else "?"
        must, forbid = [], []
        for seg in parts[1:]:
            low = seg.lower()
            if low.startswith("must:"):
                must = [x.strip() for x in seg[5:].split(",") if x.strip()]
            elif low.startswith("forbid:"):
                forbid = [x.strip() for x in seg[7:].split(",") if x.strip()]
        if must or forbid:
            rows.append({"id": cid, "must": must, "forbid": forbid})
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--modeling", default="MODELING_REPORT.md")
    ap.add_argument("--codedir", default="code")
    ap.add_argument("--strict", action="store_true", help="Exit 1 when high-precision claim/contract mismatches are detected")
    args = ap.parse_args()

    modeling = Path(args.modeling)
    codedir = Path(args.codedir)

    claim_text = _read(modeling)
    # 声称来源：优先 MODELING_REPORT.md；再并入 RESULTS.md / paper/sections 里的方法声称
    for extra in ["RESULTS.md"]:
        claim_text += "\n" + _read(Path(extra))
    for f in active_sources(Path("paper")):
        claim_text += "\n" + strip_comments(_read(f))

    code_text = _load_code(codedir)

    if not claim_text.strip() or not code_text.strip():
        print("[claim_code_check] 缺 MODELING_REPORT/RESULTS 或 code/*.py，跳过（不阻断）")
        return 2

    # 关键词命中/缺失都不是语义证明（基线、对照、封装函数都会造成两类误判），
    # 普通模式仅提示，严格模式要求复核。实际实现由能力验收的运行证据判定。
    warns, checked = [], 0
    active_claims = _active_claim_text(claim_text)
    for rule in RULES:
        claimed = _hit_any(rule["claim_kw"], active_claims)
        if not claimed:
            continue                      # 没声称这类方法 → 不检查（宁漏勿误的第一道门）
        checked += 1
        evidence = _hit_any(rule["need_any"], code_text)
        if evidence == 0:
            warns.append((rule["name"], rule["hint"]))
        else:
            # 有铁证，但仍打一行信息（供第 4 层 AI 参考证据强度）
            print(f"  [INFO] {rule['name']}: 代码命中 {evidence} 处候选签名，仍需核对实际调用与结果")

    print(f"[claim_code_check] 内置安全网检查了 {checked} 类方法声称")

    # ---- 通用合同核对（方向无关，执行建模阶段自己写的 must/forbid 签名）----
    contract = _parse_contract(claim_text)
    for c in contract:
        # must：至少命中一个（宁漏勿误，与内置 need_any 同语义）
        if c["must"] and not any(_safe_search(p, code_text) for p in c["must"]):
            warns.append((c["id"], f"需核实方法证据，未识别必备签名：{c['must']}；缺签名不等于未实现"))
        # forbid：命中任一 = 用了建模明令禁止的降级范式（铁证）
        hit_forbid = [p for p in c["forbid"] if _safe_search(p, code_text)]
        if hit_forbid:
            warns.append((c["id"], f"需核实调用范围：{hit_forbid}；对照方法、旧脚本及未调用函数不能当成当前模型降级"))
    if contract:
        print(f"[claim_code_check] 通用合同核对了 {len(contract)} 条 METHOD_CLAIMS 签名")
    else:
        print("  （MODELING_REPORT 无 METHOD_CLAIMS_MACHINE 合同块 —— 仅内置安全网生效，"
              "建议建模阶段补机器可核签名以覆盖本题特有方法）")

    for name, hint in warns:
        print(f"  [WARN] {name}: {hint}")
    if checked == 0 and not contract:
        print("  （未触发内置强规则、也无合同签名，本闸未拦截）")
    elif not warns:
        print("INFO: 静态签名未发现待核实项；完整方法一致性以能力项与运行证据为准")
    if warns:
        print("⚠ 方法实现存在待核实项；本静态检查不宣称语义验证通过，请使用能力验收的代码/运行证据核对。")
        if args.strict:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

