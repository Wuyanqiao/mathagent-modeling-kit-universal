import pytest

from mathagent_kit import argument_map, arithmetic_display


def report(ws,expression):
    p=ws/"paper/main.tex"
    p.parent.mkdir()
    p.write_text("\\begin{document}\n\\["+expression+"\\]\n\\end{document}",encoding="utf8")
    return argument_map.audit(ws,{})


@pytest.mark.parametrize("s",[r"\frac{\left|-7\right|+\frac{1}{2}}{3}=2.5",
        r"0.1+0.2=0.3",r"-2\cdot(4-1)=-(1+5)=-6.",r"\frac{1}{-7}=-1/7"])
def test_recompute_constant_equality(tmp_path,s):
    assert arithmetic_display.verify(s)["ok"]
    r=report(tmp_path,s)
    assert r["ok"] and r["counts"]["exact_arithmetic"]==1


@pytest.mark.parametrize("s",[r"1+2=2",r"1/(3-3)=0",r"1/3=0.3333333333333333333333",
                              r"\frac{|2|+|-5|}{2}=3.6",r"1=2\label{eq:bad}"])
def test_false_equality_blocks_even_if_described(tmp_path,s):
    r=report(tmp_path,s)
    assert not r["ok"] and any(v["code"]=="arithmetic_display" for v in r["findings"])


@pytest.mark.parametrize("s",[r"2=2\label{eq:labelled}",r"x+x=2x",r"1\,\mathrm{m}=1",
                              r"\foo{private}=3","1 1=11",r"1=\sqrt{1}"])
def test_never_infer_model_role(tmp_path,s):
    r=report(tmp_path,s)
    assert not r["ok"] and any(v["code"]=="argument_register" for v in r["findings"])


def test_includes_keep_the_stricter_source_resolver(tmp_path):
    assert arithmetic_display.verify(r"\input{private}=3") is None
    with pytest.raises(ValueError,match="Missing or empty evidence"):
        report(tmp_path,r"\input{private}=3")


def test_symbolic_objective_exposes_obligations_but_never_grants_delivery(tmp_path):
    from mathagent_kit import evidence
    pending=report(tmp_path,r"\max P=\sum_{j=0}^{N} a_j t_j - \theta x^2")
    assert not pending["ok"]
    pre=argument_map.audit(tmp_path,{},stage="writing")
    assert pre["ok"] and "objective_dimensions_pending" in [r["code"] for r in pre["findings"]]
    book=argument_map.inventory(evidence._Files(tmp_path),{})["draft"]
    proposed=next(iter(book["equations"].values()))
    assert proposed["inference"]["terms"][0]["indices"]["j"]=={"start":0,"stop":"N"}
    assert not argument_map.audit(tmp_path,{},book)["ok"]
    proposed.pop("inference")
    proposed.update(inputs={"a_j":"m","t_j":"m","theta":"1","x":"m","N":"1"},
                    outputs={"P":"m2"},domain="N integer and nonnegative, fixed area budget")
    book["dimensions"]={"m":{"powers":{"m":1}},"m2":{"powers":{"m":2}}}
    assert argument_map.audit(tmp_path,{},book)["ok"]
    proposed["inputs"]["t_j"]="1"
    assert not argument_map.audit(tmp_path,{},book)["ok"]
    proposed["inputs"]["t_j"]="m"
    proposed["role"]="risk"
    assert not argument_map.audit(tmp_path,{},book)["ok"]
