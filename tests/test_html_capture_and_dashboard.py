"""Tests for Playwright HTML->Vector PDF capture (with offline Temml math) and upgraded Dashboard."""

from __future__ import annotations

import json
import sys
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parents[1]
if str(KIT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(KIT_ROOT / "src"))

from mathagent_kit import dashboard, paths, runtime, workspace  # noqa: E402


def test_screenshot_capture_playwright_pdf_with_math_and_geom(tmp_path: Path):
    sc = paths.VENDOR_TOOLS_DIR / "screenshot_capture.py"
    hchk = paths.SKILLS_DIR / "pack-modeling-figures" / "paper-figure-html" / "tools" / "html_pdf_check.py"

    # --check must pass via Playwright/Chromium
    p_chk = runtime.run_python_script(sc, ["--check"], capture=True, timeout=30)
    assert p_chk.returncode == 0, p_chk.stdout + p_chk.stderr

    # Render custom HTML diagram containing LaTeX math into 1-page vector PDF
    html_file = tmp_path / "fig_math_flow.html"
    pdf_file = tmp_path / "fig_math_flow.pdf"
    html_file.write_text(
        """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"/><style>
body { margin: 0; font-family: "Microsoft YaHei", sans-serif; background: #fff; }
.fig { width: 640px; padding: 20px; display: flex; gap: 18px; align-items: center; background: #fff; }
.box { flex: 1; border: 1.5px solid #1e3a5f; border-radius: 8px; padding: 14px; background: #f8fafc; color: #111; font-size: 14px; }
</style></head><body>
<div class="fig">
  <div class="box" data-mh-node="1">步骤一：建立约束 \\(A x \\le b\\)</div>
  <div class="box" data-mh-node="2">步骤二：目标函数 \\(\\min c^T x\\)</div>
</div></body></html>""",
        encoding="utf-8",
    )

    p_geom = runtime.run_python_script(sc, ["--geom-check", str(html_file), "--render-math"], capture=True, timeout=60)
    assert p_geom.returncode == 0, p_geom.stdout + p_geom.stderr

    p_pdf = runtime.run_python_script(
        sc,
        ["--file", str(html_file), "--out", str(pdf_file), "--format", "pdf", "--render-math"],
        capture=True,
        timeout=60,
    )
    assert p_pdf.returncode == 0, p_pdf.stdout + p_pdf.stderr
    assert pdf_file.is_file() and pdf_file.stat().st_size > 1000

    p_verify = runtime.run_python_script(hchk, [str(pdf_file)], capture=True, timeout=30)
    assert p_verify.returncode == 0, p_verify.stdout + p_verify.stderr


def test_dashboard_offline_temml_docx_media_and_shutdown(tmp_path: Path):
    ws = tmp_path / "dash_ws"
    workspace.init_workspace(ws, preset="cumcm-docx", title="仪表盘测试", copy_utils=False)
    (ws / "MODELING_REPORT.md").write_text(
        "# 建模报告\n\n行内公式 $x^2 + y^2 = 1$。\n\n$$\n\\min f(x) = \\sum_{i=1}^n x_i^2\n$$\n",
        encoding="utf-8",
    )

    # Verify Markdown renderer emits data-tex hooks for offline Temml
    rendered = dashboard._render_markdown_basic((ws / "MODELING_REPORT.md").read_text(encoding="utf-8"), ".")
    assert 'class=\'inline-math\' data-tex="x^2 + y^2 = 1"' in rendered
    assert "class='math-block' data-tex=" in rendered

    # Spin up local server in a daemon thread and verify endpoints + graceful shutdown
    port = dashboard._find_free_port(19400)
    server_ref = {}
    srv = ThreadingHTTPServer(("127.0.0.1", port), dashboard._make_handler(ws, server_ref))
    server_ref["server"] = srv
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        base = f"http://127.0.0.1:{port}"
        with urllib.request.urlopen(f"{base}/api/health", timeout=3) as r:
            health = json.loads(r.read().decode("utf-8"))
            assert health["ok"] is True

        with urllib.request.urlopen(f"{base}/api/temml/temml.min.js", timeout=3) as r:
            js = r.read()
            assert len(js) > 50_000

        with urllib.request.urlopen(f"{base}/api/state", timeout=3) as r:
            st1 = json.loads(r.read().decode("utf-8"))
            assert st1["spec"]["preset"] == "cumcm-docx"

        # Second call hits mtime cache without error
        with urllib.request.urlopen(f"{base}/api/state", timeout=3) as r:
            st2 = json.loads(r.read().decode("utf-8"))
            assert st2["updated_at"] == st1["updated_at"]

        with urllib.request.urlopen(f"{base}/api/file?path=MODELING_REPORT.md", timeout=3) as r:
            fres = json.loads(r.read().decode("utf-8"))
            assert "data-tex=" in fres["html"]

        # Graceful shutdown via /api/shutdown
        req = urllib.request.Request(f"{base}/api/shutdown", data=b"", method="POST")
        with urllib.request.urlopen(req, timeout=3) as r:
            sd = json.loads(r.read().decode("utf-8"))
            assert sd["ok"] is True
        th.join(timeout=3)
        assert not th.is_alive()
    finally:
        srv.server_close()
