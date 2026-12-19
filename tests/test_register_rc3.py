import json
from pathlib import Path

import pytest

from mathagent_kit import paper_audit, paths


@pytest.mark.parametrize("text",[
    "AHP层次分析法的一致性检验用于判断矩阵。",
    "使用 Kendall 一致性检验分析评分。",
    "在层次分析法中比较不同准则。\n一致性检验结果为 CR=0.05。",
    "闭环反馈控制、闭环物流和闭环供应链均涉及反馈。",
    "天线口径为3米，通信链路的传播损耗为 3 dB。",
    "土方回填量约为200立方米。用生产流水线调度估计工期。",
    "分布式账本保存支付回执率和设备台账。",
    "受到上游来水与下游水位共同影响。",
])
def test_keep_terms_in_competition(tmp_path, monkeypatch, text):
    monkeypatch.syspath_prepend(str(paths.VENDOR_SCRIPTS_DIR))
    import ai_tell_check
    path=tmp_path/"paper/main.md"
    path.parent.mkdir()
    path.write_text(text,encoding="utf8")
    assert not ai_tell_check.scan(path,False)[0]
    assert not [r for r in paper_audit.audit(tmp_path,compiled=False)["findings"] if r["code"]=="academic_register"]


def test_line_specific_advice_and_no_mutation(tmp_path,monkeypatch):
    monkeypatch.syspath_prepend(str(paths.VENDOR_SCRIPTS_DIR))
    import ai_tell_check
    path=tmp_path/"paper/main.tex"
    path.parent.mkdir()
    source="闭环控制用于温度调节，任务已闭环。\n数据统计口径。按回执复算并核验，进行一致性检验。% 回填\n"
    path.write_text(source,encoding="utf8")
    items=ai_tell_check.scan(path)[0]
    assert {r[1] for r in items} == {"闭环","口径","回执","复算","核验","一致性检验"}
    assert items[0][0]==1 and items[0][-1]==1
    findings=paper_audit.audit(tmp_path,compiled=False)["findings"]
    assert any(f["code"]=="academic_register" and f["line"]==2 for f in findings)
    assert path.read_text(encoding="utf8")==source
