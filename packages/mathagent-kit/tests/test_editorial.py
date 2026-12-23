import pytest
from mathagent_kit import decision_canvas, editorial

def test_editorial_preference_and_safety():
    prefs = editorial.preference({"genre":"memo","audience":"Operations team","stock":"Letter","formats":["pdf","docx","pptx"]})
    assert prefs["genre"] == "memo"
    with pytest.raises(ValueError):
        editorial.preference({"genre":"memo","audience":"C:\\secret","formats":["pdf"]})
    with pytest.raises(ValueError):
        editorial._plain("This is guaranteed to work", "claim")

def _design():
    return {"preference":{"genre":"memo","audience":"Operations team","stock":"Letter","formats":["pdf","docx","pptx"]},
      "content":{"title":"A cautious recommendation","opening":"Use the measured signal only inside the tested range.",
       "actions":[{"instruction":"Use the adjustment in the next trial.","condition":"Only when the latest observation is released.",
       "reason":"The replay lowered the error.","fallback":"Retain the current forecast when it is late."}],
       "limits":"The replay does not establish behavior outside the observed period.",
       "exhibit":{"type":"compare","label":"Mean absolute error","items":[{"label":"Baseline","fact":"a"},{"label":"Adjusted","fact":"b"}]}},
      "facts":{"a":{"value":2.0,"label":"2.00 ppm"},"b":{"value":1.0,"label":"1.00 ppm"}},"anchors":{},"scope":"test"}

def test_one_page_canvas_renders_editable_formats():
    design=_design()
    sheet=decision_canvas.compose(design)
    assert sheet.width == 612
    rendered=decision_canvas.render(design)
    assert set(rendered) >= {"decision.pdf","decision.docx","decision.pptx","proof.png","gray.png"}
    assert len(rendered["decision.pdf"]) > 1000

def test_geometry_rejects_non_positive_plan():
    design=_design()
    design["preference"]={"genre":"engineering","audience":"Design team","stock":"A4","formats":["pdf"]}
    design["content"]["exhibit"]={"type":"plan","label":"Plan dimensions","width":"w","depth":"d","bays":["b1","b2"]}
    design["facts"]={"w":{"value":10.0,"label":"10 m","unit":"m","subproblem":"q1"},
      "d":{"value":5.0,"label":"5 m","unit":"m","subproblem":"q1"},"b1":{"value":4.0,"label":"4 m","unit":"m","subproblem":"q1"},
      "b2":{"value":6.0,"label":"6 m","unit":"m","subproblem":"q1"}}
    assert len(decision_canvas.render(design)["decision.pdf"]) > 1000
    design["facts"]["b2"]["value"]=-1
    with pytest.raises(ValueError): decision_canvas.render(design)


def test_editorial_is_discoverable_in_evidence_help(tmp_path):
    from pathlib import Path
    from mathagent_kit import evidence
    result = evidence.run(Path(tmp_path), "help")
    assert "editorial" in result
    assert "synopsis" in result["editorial"]["operations"]
