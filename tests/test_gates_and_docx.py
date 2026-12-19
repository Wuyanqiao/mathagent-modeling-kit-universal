"""Tests for hard-blocking deterministic quality gates and real Word (.docx) native OMML export."""

from __future__ import annotations

import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
KIT_ROOT = TESTS_DIR.parent
for _p in (str(KIT_ROOT / "src"), str(TESTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from kit_test_support import init_confirmed_workspace  # noqa: E402
from mathagent_kit import gates, runtime  # noqa: E402


def _make_sample_png(dest: Path) -> None:
    from PIL import Image, ImageDraw
    dest.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", (320, 200), (255, 255, 255))
    draw = ImageDraw.Draw(im)
    draw.rectangle([20, 20, 300, 180], outline=(30, 80, 160), width=4)
    im.save(dest)


def test_code_gate_hard_blocks_bare_read_excel(tmp_path: Path):
    ws = tmp_path / "gate_code_ws"
    # Exercise the original rc2 comparison contract independently of adaptive registration.
    init_confirmed_workspace(ws, preset="cumcm", copy_utils=False,
        extra_intake={"baseline_strategy":"strict_arena","validation_plan":"cv_and_diagnostics"})
    (ws / "code" / "solve_q1.py").write_text(
        "import pandas as pd\ndf = pd.read_excel('data/a.xlsx')\n",
        encoding="utf-8",
    )
    res = gates.run_gate("code", ws)
    assert res["passed"] is False
    chk = next(c for c in res["checks"] if c["name"] == "data_ingest_check")
    assert chk["status"] == "fail"

    # Fix by adding explicit sheet_name=None -> gate passes
    (ws / "code" / "solve_q1.py").write_text(
        "import pandas as pd\ndf = pd.read_excel('data/a.xlsx', sheet_name=None)\n",
        encoding="utf-8",
    )
    res2 = gates.run_gate("code", ws)
    chk2 = next(c for c in res2["checks"] if c["name"] == "data_ingest_check")
    assert chk2["status"] == "pass"
    assert res2["passed"] is True


def test_docx_export_with_math_table_image_and_compile_gate(tmp_path: Path):
    ws = tmp_path / "docx_ws"
    # Exercise the original rc2 comparison contract independently of adaptive registration.
    init_confirmed_workspace(ws, preset="cumcm-docx", title="测试论文", copy_utils=False,
        extra_intake={"baseline_strategy":"strict_arena","validation_plan":"cv_and_diagnostics"})
    # The DOCX image must have an actual numerical source in a new workspace.
    import runpy
    from mathagent_kit import figure_research
    (ws/"data/cost.csv").write_text("qty,cost\n"+"".join(f"{i},{12.5*i+0.25*(i-8)**2*10}\n"
                                          for i in range(1,13)),encoding="utf8")
    script=ws/"code/plot.py"
    script.write_text("""from pathlib import Path
import csv
from matplotlib.figure import Figure
root=Path(__file__).resolve().parents[1]
with (root/'data/cost.csv').open() as f:
    data=list(csv.DictReader(f))
fig=Figure(figsize=(5,3),layout="constrained")
ax=fig.subplots()
ax.plot([int(r['qty']) for r in data],[float(r['cost']) for r in data],marker='o')
ax.set(xlabel='Quantity',ylabel='Risk-adjusted cost')
previous_canvas=fig.canvas
fig.savefig(root/'figures/fig_demo.png',dpi=300)
assert fig.canvas is previous_canvas
""",encoding="utf8")
    runpy.run_path(str(script))
    assert figure_research.check_workspace(ws)["status"]=="fail"
    from mathagent_kit import studio
    sample = studio.run("proof", ws, {"figure":"fig_demo","width_mm":127})
    assert sample["ok"], sample
    accepted = studio.run("accept",ws,dict(figure="fig_demo",receipt=sample["receipt"],
        proof_id=sample["proof_id"],observations=[dict(
            readout="曲线先下降，在五、六件附近最低，再回升",grayscale="单条曲线有实心点，灰度不依靠色差",
            value="展示同一目标函数在整数点上的曲率",limits="仅示给定成本参数下的十二个点")]))
    assert accepted["ok"], accepted
    figure_research.record_review(ws,"fig_demo",data="data/cost.csv",code="code/plot.py",
        profile={"kind":"sensitivity"},chart="折线图",columns=["qty","cost"],
        units="数量为件，成本为元",purpose="检查二次风险项如何改变总成本的最低点",
        insight="数量为五或六时成本并列最低，偏离后成本上升",
        alternative="仅列最优数值无法判断附近成本的曲率",readability="整数点标记，横纵轴标注成本和数量")

    md = """# 基于多目标优化的调度模型研究

## 摘要

本文针对调度问题建立了整数规划模型，目标函数为 $Z = \\sum_{i=1}^{n} c_i x_i$，并在算例上验证了有效性。

**关键词**：数学建模, 整数规划, 灵敏度分析

## 一、问题重述与模型建立

系统总成本满足以下目标函数：

$$
\\min Z = \\sum_{i=1}^{n} c_i x_i + \\lambda \\cdot \\sigma^2 \\tag{1}
$$

表 1 给出了主要参数对照：

| 参数 | 含义 | 数值 |
|---|---|---|
| $c_i$ | 单位成本 | 12.5 |
| $\\lambda$ | 风险权重 | 0.25 |

图 1 展示了算例可视化结果：

![图 1 算例可视化结果](figures/fig_demo.png)

## 参考文献

[1] Boyd S, Vandenberghe L. Convex Optimization. Cambridge University Press, 2004.
"""
    (ws / "paper" / "main.md").write_text(md, encoding="utf-8")

    # Writing gate checks precheck + formula wrap + ai_tell + modeling_tex_policy (markdown)
    wres = gates.run_gate("writing", ws)
    assert wres["passed"] is True, wres
    check_names = {c["name"] for c in wres["checks"]}
    assert {"docx_precheck", "md_formula_wrap_check", "ai_tell_check", "modeling_tex_policy"}.issubset(check_names)

    # Export real .docx via Node + Temml OMML engine
    exp = runtime.export_docx_paper(ws, source="paper/main.md", output="paper/main.docx")
    assert exp["ok"] is True, exp
    assert (ws / "paper" / "main.docx").is_file()

    # Compile gate validates docx ZIP integrity, native OMML equations, and embedded images
    cres = gates.run_gate("compile", ws)
    assert cres["passed"] is True, cres
    integ = next(c for c in cres["checks"] if c["name"] == "docx_integrity_check")
    assert integ["status"] == "pass"
    assert integ["omml_equations"] >= 1
    assert integ["drawings"] >= 1


def test_latex_writing_gate_passes_proper_args(tmp_path: Path):
    ws = tmp_path / "tex_ws"
    # Exercise the original rc2 comparison contract independently of adaptive registration.
    init_confirmed_workspace(ws, preset="cumcm", copy_utils=False,
        extra_intake={"baseline_strategy":"strict_arena","validation_plan":"cv_and_diagnostics"})
    res = gates.run_gate("writing", ws)
    # modeling_tex_policy must NOT crash with argparse usage error (returncode 2 from argparse)
    mtp = next(c for c in res["checks"] if c["name"] == "modeling_tex_policy")
    assert "usage:" not in (mtp.get("stderr") or "").lower()


def test_node_fallback_discovers_playwright_node_when_path_empty(monkeypatch):
    # Ensure runtime.find_binary("node") still succeeds even if PATH is cleared
    monkeypatch.setenv("PATH", "")
    node_bin = runtime.find_binary("node")
    assert node_bin is not None
    assert Path(node_bin).is_file()
