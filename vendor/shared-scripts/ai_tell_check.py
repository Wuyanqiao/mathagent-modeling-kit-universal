#!/usr/bin/env python3
"""论文正文「AI 痕迹措辞」审计闸。

用法:
  python ai_tell_check.py                 # 在工作区根目录跑，自动找 paper/
  python ai_tell_check.py paper/main.md   # 指定文件
  python ai_tell_check.py --strict        # 空话套话也计入失败（默认只警告）

退出码: 0=无阻断项（可有措辞建议）  1=流程状态残留/显式严格审计未过  2=没找到正文

⛔ 为什么需要这个闸：这类词是【内部工程/质检语汇】，从流水线提示词流进论文正文。
   实测 10 个真实工作区命中 442 次，「口径」单独 225 次——是所有 AI 痕迹里最密集的一类。
   人工通读会漏（单篇最高 96 次），必须机器扫。

⛔ 全标准库实现，与项目其它 tools 一致，不引第三方。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parent))
from paper_source_scope import active_sources

# ⛔ 强制 UTF-8 输出：Windows 控制台默认 GBK，重定向到文件后中文与 ❌ 变成 GBK 字节，
#    调用方用 grep 按 UTF-8 找就全落空（实测 writing_check.sh 因此只打印提示、丢了明细）。
#    在脚本内部解决，这样无论调用方有没有加 -X utf8 都正确。
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

# ===== 硬拦项：工程/质检语汇（词 → 学术替代）=====
BANNED = {
    "口径": "定义 / 取法 / 计算方式 / 统计范围",
    "闭环": "反馈校正 / 迭代修正 / 反馈回路",
    "台账": "汇总表 / 一览表",
    "自检": "校验 / 一致性检验 / 复核",
    "对账": "核对 / 一致性检验",
    "兜底": "缺省处理 / 默认取值",
    "回填": "补充取值 / 反向代入",
    "上游": "前序 / 前一阶段",
    "下游": "后续 / 后一阶段",
    "链路": "传递路径 / 因果链 / 作用路径",
    "复用": "沿用 / 采用",
    "落地": "实现 / 完成",
    "打通": "贯通 / 衔接",
    "拉齐": "统一 / 一致化",
    "颗粒度": "粒度 / 精细程度 / 分辨率",
    "抓手": "（删改为具体说法）",
    "赋能": "（删改为具体说法）",
    "维度上": "在……方面",
    "修正项": "修正量 / 校正项",
    "约束验证": "（删去验收式标题；把有意义的余量自然写入结果讨论）",
    "约束校验": "可行性分析 / 容量余量 / 误差范围",
    "代码内置": "（删去实现痕迹，直接陈述方法或观察到的结果）",
    "代码中内置": "（删去实现痕迹，直接陈述方法或观察到的结果）",
    "程序中内置": "（删去实现痕迹，直接陈述方法或观察到的结果）",
    "内置断言": "（删去实现痕迹，直接陈述参数变化规律）",
    "可证伪断言": "敏感性分析 / 参数变化规律",
    "可证伪的有效性保证": "误差分析 / 参数变化规律 / 适用范围",
    "铁证": "证据 / 结果表明（优先直接陈述具体事实）",
    "降维失败": "近似偏差 / 模型偏离题意",
    "质量门": "（正文删除；仅保留内部报告）",
    "能力审计": "（正文删除；仅保留内部报告）",
    "能力项": "（正文删除；直接陈述模型、方法或结果）",
    "验收项": "（正文删除；直接陈述模型、方法或结果）",
    "能力验收": "（正文删除；仅保留内部报告）",
    "运行时断言": "（正文删除；直接陈述数学关系或数值现象）",
    "健康阈值": "阈值 / 判定界限（仅在确有数学含义时保留）",
    "审计报告": "（正文删除；仅保留内部报告）",
    "审计状态": "（正文删除；仅保留内部报告）",
    "审计项": "（正文删除；直接陈述检查对象）",
    "任务返修": "（正文删除；修改过程不得写入论文）",
    "返修记录": "（正文删除；修改过程不得写入论文）",
    "自动返修": "（正文删除；修改过程不得写入论文）",
    "工作流": "研究过程 / 建模步骤（仅在确有学术含义时改写）",
    "流水线": "处理过程 / 计算流程（仅在确有学术含义时改写）",
    "零越界": "未超过容量上限，并给出最大利用率或余量",
    "全流程校验": "（删去验收流程，直接陈述误差、余量或适用范围）",
    "constraint validation passed": "report the concrete feasibility margin or residual",
    "all checks passed": "remove the log-style statement and discuss only informative results",
    "built-in assertion": "state the observed parameter trend without implementation details",
    "audit passed": "remove the internal audit status",
    "quality gate": "remove from the paper; keep only in the internal report",
}

# ===== 硬拦项：内部标记 =====
MARK_PATTERNS = [
    (r"[⛔✅❌⚠]", "内部标记符号"),
    (r"\b(?:RESULTS|PARAMS_RAW|MODELING_REPORT|PROBLEM_ANALYSIS|AUDIT_REPORT|"
     r"COMPILE_REPORT|PAPER_MODELING_QUALITY_REPORT|CAPABILITY_AUDIT)\.md\b",
     "内部文件名"),
    (r"\bCAPABILITY_CHECKLIST(?:\.json)?\b", "内部文件名"),
    (r"\bMETHOD_CLAIMS\b", "内部标记"),
    (r"\bHC-\d+", "内部质检编号"),
    (r"\bP\d+[-_]C\d+(?:[-_]\d+)?\b", "内部能力编号"),
    (r"\b(?:Agent|Skill)(?:s|\b)", "智能体内部术语"),
    (r"\b(?:validate(?:_|\\_)constraints|validate(?:_|\\_)storage|monotonicity(?:_|\\_)check)\b",
     "内部检查函数名"),
    (r"\bok\s*=\s*true\b", "内部通过状态"),
    # ⛔ "式(5)中的全部约束均成立/均满足"是正常的可行性结论，不能当流程泄漏拦下；
    #    只拦"检查/断言/代码……均通过""约束……全部通过"这种验收口吻。
    #    "经校验，全部约束均成立"是论文里正常的可行性检验表述，"检查/校验"只和"通过"连用时才拦。
    (r"(?:程序|代码|断言|自检|验收).{0,12}(?:全部|均)(?:通过|成立)|(?:检查|校验).{0,12}(?:全部|均)通过"
     r"|约束.{0,12}(?:全部|均)通过",
     "验收式通过结论"),
]

# Common disciplinary words (e.g. 统计口径 / 反馈闭环 / 修正项) and symbol/name
# matches do not establish process leakage. Keep actual generated audit-state
# declarations blocking, not a quota on writing style or the topic "Agent".
PROCESS_LEAK_TERMS = frozenset({
    "质量门", "能力审计", "能力验收", "审计状态", "任务返修", "返修记录", "自动返修",
    "constraint validation passed", "all checks passed", "audit passed", "quality gate",
})
PROCESS_LEAK_MARKS = frozenset({"内部通过状态", "验收式通过结论"})

# ===== 学术论文的领域术语豁免（论证逻辑与文理分型第 5 期，语言线 Y-11）=====
# 只在工作区有写作档案（.mh/writing_spec.json 的 profile 段）时生效；竞赛工作区没有写作档案，照旧全报。
# 这些搭配是各学科的正当术语（闭环控制、通信链路、频率复用、CPU 流水线、统计口径、上游河段、基因上游、
# 管理台账、设备自检、修正项、代码复用、Agent-based 模型），不是流水线语汇泄漏。与 writing_rules.md 的
#"领域术语保留"一致。
# tools/screenshot_capture.py 的 _DOMAIN_TERMS 抄了这里图里会用到的几项（流程图文字检查，不分工作区一律放行）：改词时两处都改。
DOMAIN_TERMS = {
    "闭环": r"闭环(?:控制|系统|反馈|传递|增益|极点|稳定|辨识|调节|响应|带宽)|开环[^，。；\n]{0,8}闭环|(?:反馈|控制)闭环",
    "链路": r"(?:通信|无线|有线|传输|光纤?|卫星|数据|上行|下行|物理|逻辑|网络|信号)链路|链路(?:预算|层|质量|容量|状态|损耗|增益|聚合|余量)",
    "复用": r"(?:频率|时分|频分|码分|波分|空分|正交频分|代码|软件|模块|资源|空间)复用|复用(?:器|率|技术|因子|距离|模式)",
    "流水线": r"(?:CPU|指令|处理器|超标量|装配|生产|数据|渲染|图形|并行)\s*流水线|流水线(?:级|并行|处理器|作业|冒险|停顿|技术)",
    "口径": r"(?:统计|核算|计算|测算|调查|指标|统一|不同|一致)口径|口径(?:一致|不一|调整|差异|统一)",
    "上游": r"上游(?:河段|河道|水库|来水|流域|地区|区域|企业|产业|行业|供应商|厂商|原料|基因|序列|启动子|调控|区段|站)|(?:产业链|供应链|河流|基因)上游|上下游",
    "下游": r"下游(?:河段|河道|水位|流域|地区|区域|企业|产业|行业|客户|需求|市场|基因|序列|靶标|任务|应用|站)|(?:产业链|供应链|河流|基因)下游|上下游",
    "台账": r"(?:管理|设备|资产|安全|环境|排污|物资)台账|台账(?:管理|制度|记录)",
    "自检": r"(?:设备|上电|开机|系统|硬件|内置|周期)自检|自检(?:电路|程序|功能|模块|测试)",
    "修正项": r"修正项",
    "颗粒度": r"颗粒度(?:分布|分析|测定|组成)|(?:土壤|粉体|颗粒)颗粒度",
    "工作流": r"(?:科学|业务|审批|医疗)工作流|工作流(?:管理|引擎|调度|建模|系统|挖掘|模型)",
}
DOMAIN_MARKS = r"\b(?:[Mm]ulti-?)?[Aa]gent-?[Bb]ased\b|\b[Mm]ulti-?[Aa]gents?\b|\b[Ii]ntelligent [Aa]gents?\b|多\s*Agent|Agent\s*(?:建模|模型|仿真)"


def academic_workspace(root: Path = Path(".")) -> bool:
    """工作区有写作档案（学术论文工作流）；竞赛、市调等没有。"""
    import json
    for spec in (root / ".mh" / "writing_spec.json", root.parent / ".mh" / "writing_spec.json"):
        try:
            data = json.loads(spec.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        profile = data.get("profile") if isinstance(data, dict) else None
        if isinstance(profile, dict) and profile.get("genre"):
            return True
    return False


# ===== 仅警告项：空话套话 =====
SOFT = ["值得注意的是", "综上所述", "不难发现", "显而易见", "需要指出的是",
        "由此可见", "换言之", "具有重要的理论意义", "创新性地", "深入探讨"]

# ⛔ 只扫论文正文；报告/审计/清单类文件本就该用工程语汇，扫它们是误报
EXCLUDE_NAME = re.compile(
    r"REPORT|AUDIT|CHECK|TODO|PROFILE|LEDGER|MANIFEST|CHECKLIST|VERDICT"
    r"|ANALYSIS|PARAMS|RESULTS|CLAUDE|README|_writing_context", re.I)


def find_targets(args_paths, source_format="auto"):
    """Accept individual files, a paper directory or a workspace root."""
    def sources(path):
        if path.is_file():
            if source_format == "auto" or path.suffix.lower() in (
                    (".md", ".markdown") if source_format == "markdown" else (".tex",)):
                yield path
            return
        if not path.is_dir():
            return
        paper = path / "paper" if (path / "paper").is_dir() else path
        if source_format == "latex" or (source_format == "auto" and (paper / "main.tex").is_file()):
            yield from active_sources(paper)
        elif (paper / "main.md").is_file():
            yield paper / "main.md"
        elif source_format == "auto":
            # Pre-assembly drafts only. Once a main exists, ignore old drafts.
            inside_paper = paper.resolve().name == "paper"
            for pat in ("*.md", "*.tex"):
                files = paper.rglob(pat) if inside_paper else paper.glob(pat)
                for f in sorted(files):
                    if not f.name.startswith("_") and (inside_paper or not EXCLUDE_NAME.search(f.name)):
                        yield f

    unique = {}
    for item in args_paths or ["."]:
        for source in sources(Path(item)):
            unique.setdefault(source.resolve(), source)
    return list(unique.values())


def strip_noscan(text: str, *, markdown: bool = False) -> str:
    """挖掉不该扫的区域，避免误报：
    ⛔ 代码块/lstlisting（附录贴的代码里出现 self_check 之类是正常的）
    ⛔ 注释（LaTeX % 与 Markdown <!-- -->）
    用等长空白替换，保持行号与列号不变。
    """
    def blank(m):
        return re.sub(r"[^\n]", " ", m.group(0))

    if markdown:
        # Only a line consisting of the same marker, at least as long, closes
        # a fence. Code may itself contain a string with three backticks.
        lines = text.splitlines(keepends=True)
        fence = ""
        for index, line in enumerate(lines):
            stripped = line.strip()
            if fence:
                if stripped.startswith(fence) and not stripped.strip(fence[0]):
                    fence = ""
            elif opener := re.match(r"^(?:\x60{3,}|~{3,})", stripped):
                fence = opener[0]
            elif re.fullmatch(r"\x60(?:python|py|r|matlab|cpp|c\+\+|java|julia|sql|bash|json)", stripped, re.I):
                # Same single-marker listing repaired by docx_export.
                fence = chr(96)
            else:
                continue
            lines[index] = re.sub(r"[^\n]", " ", line)
        text = "".join(lines)
    text = re.sub(
        r"\\begin\{(?P<env>lstlisting|verbatim\*?|minted|comment)\}.*?"
        r"\\end\{(?P=env)\}",
        blank,
        text,
        flags=re.S,
    )
    text = re.sub(
        r"\\verb\*?(?P<delim>[^A-Za-z0-9\s]).*?(?P=delim)",
        blank,
        text,
    )
    text = re.sub(r"<!--.*?-->", blank, text, flags=re.S)
    text = re.sub(r"`[^`\n]*`", blank, text)
    # LaTeX 行注释：% 前面不是 \（\% 是转义百分号）。Markdown 稿里 % 是百分号，不删
    if not markdown:
        text = re.sub(r"(?<!\\)%[^\n]*", blank, text)
    return text


def scan(path: Path, academic: bool = False):
    try:
        raw = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return [], [], []
    txt = strip_noscan(raw, markdown=path.suffix.lower() in (".md", ".markdown"))
    lines = txt.split("\n")
    hard, marks, soft = [], [], []
    for i, ln in enumerate(lines, 1):
        for w, alt in BANNED.items():
            # 学术论文：领域术语的搭配先去掉再数（只影响警告项；流程泄漏照旧）
            view = re.sub(DOMAIN_TERMS[w], "", ln) if academic and w in DOMAIN_TERMS else ln
            # ⛔ 同一行同一词出现多次时合并显示（×N），但计数按真实次数
            n = len(re.findall(re.escape(w), view, flags=re.IGNORECASE))
            if n:
                hard.append((i, w, alt, ln.strip()[:70], n))
        mark_view = re.sub(DOMAIN_MARKS, "", ln) if academic else ln
        for pat, kind in MARK_PATTERNS:
            found = re.findall(pat, mark_view if kind == "智能体内部术语" else ln)
            if found:
                marks.append((i, found[0], kind, ln.strip()[:70], len(found)))
        for w in SOFT:
            if w in ln:
                soft.append((i, w, ln.strip()[:70]))
    return hard, marks, soft


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="*", help="要扫的文件；缺省自动找 paper/")
    ap.add_argument("--strict", action="store_true", help="空话套话也计入失败")
    ap.add_argument("--max-show", type=int, default=8, help="每类最多列几条")
    ap.add_argument("--source-format", choices=("auto", "markdown", "latex"), default="auto")
    a = ap.parse_args()

    targets = find_targets(a.paths, a.source_format)
    if not targets:
        print("⚠ 未找到论文正文文件（paper/*.md 或 paper/sections/*.tex）— 跳过，不阻塞")
        sys.exit(2)

    tot_hard = tot_mark = tot_soft = 0
    blocking_count = 0
    wcount: dict[str, int] = {}
    print("=== AI 痕迹措辞审计 ===")
    print("扫描 %d 个正文文件（已排除代码块/注释/报告类文件）\n" % len(targets))

    for f in targets:
        parent = f.resolve().parent
        paper = next((p for p in (parent, *parent.parents) if p.name == "paper"), parent)
        hard, marks, soft = scan(f, academic_workspace(paper))
        if not (hard or marks or soft):
            continue
        # Bounded diagnostics must show the actionable defect before a long
        # list of advisory vocabulary, otherwise repair has no precise target.
        hard.sort(key=lambda item: item[1] not in PROCESS_LEAK_TERMS)
        marks.sort(key=lambda item: item[2] not in PROCESS_LEAK_MARKS)
        print("--- %s ---" % f)
        for i, w, alt, ctx, n in hard[:a.max_show]:
            xn = ("×%d" % n) if n > 1 else ""
            level = "FAIL" if a.strict or w in PROCESS_LEAK_TERMS else "WARN"
            print("  %s: 第%d行 「%s」%s → 建议：%s" % (level, i, w, xn, alt))
            print("       %s" % ctx)
        if len(hard) > a.max_show:
            print("  … 另有 %d 行含禁用语汇" % (len(hard) - a.max_show))
        for i, sym, kind, ctx, n in marks[:a.max_show]:
            xn = ("×%d" % n) if n > 1 else ""
            level = "FAIL" if a.strict or kind in PROCESS_LEAK_MARKS else "WARN"
            print("  %s: 第%d行 %s「%s」%s — 请核对正文用途" % (level, i, kind, sym, xn))
        if len(marks) > a.max_show:
            print("  … 另有 %d 行含内部标记" % (len(marks) - a.max_show))
        for i, w, ctx in soft[:3]:
            print("  ⚠ 第%d行 空话「%s」" % (i, w))
        print()
        tot_hard += sum(r[4] for r in hard)
        tot_mark += sum(r[4] for r in marks)
        tot_soft += len(soft)
        blocking_count += sum(r[4] for r in hard if r[1] in PROCESS_LEAK_TERMS)
        blocking_count += sum(r[4] for r in marks if r[2] in PROCESS_LEAK_MARKS)
        for r in hard:
            wcount[r[1]] = wcount.get(r[1], 0) + r[4]

    print("=== 汇总 ===")
    print("禁用语汇 %d 处 · 内部标记 %d 处 · 空话套话 %d 处（仅警告）"
          % (tot_hard, tot_mark, tot_soft))
    if wcount:
        top = sorted(wcount.items(), key=lambda kv: -kv[1])[:8]
        print("最多的词：" + "、".join("%s×%d" % (w, n) for w, n in top))

    fail = tot_hard + tot_mark + tot_soft if a.strict else blocking_count
    if fail == 0:
        print("OK: 未检出必须阻断的流程状态残留；其他措辞仅为建议，不代表全文无瑕疵")
        sys.exit(0)
    print("\n⛔ 共 %d 处必修 — 逐条按替代说法改写，改完重跑本脚本。" % fail)
    print("   替代表见《shared-scripts/writing_rules.md》De-AI Polish 一节。")
    sys.exit(1)


if __name__ == "__main__":
    main()
