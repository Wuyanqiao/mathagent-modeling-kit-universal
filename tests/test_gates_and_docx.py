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
    init_confirmed_workspace(ws, preset="cumcm", copy_utils=False)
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
    init_confirmed_workspace(ws, preset="cumcm-docx", title="测试论文", copy_utils=False)
    _make_sample_png(ws / "figures" / "fig_demo.png")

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
    init_confirmed_workspace(ws, preset="cumcm", copy_utils=False)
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
