import numpy as np
import pytest
from mathagent_kit import laboratory as lab

loss = lab.function('comparison.field_loss')


def score(a,b,*,spacing=2,**kw):
    m,n=np.shape(a)
    return loss(np.asarray(a),np.asarray(b),domain=np.ones_like(b,dtype=bool),
                x_edges=list(range(0,(n+1)*spacing,spacing)),y_edges=list(range(m+1)),
                length_unit="m",value_unit="K",threshold=1,**kw)


@pytest.mark.parametrize("shape,k",[((7,13),3),((12,16),8),((10,13),1)])
def test_peak_on_even_or_odd_grid(shape,k):
    b=np.broadcast_to(np.cos(2*np.pi*k*np.arange(shape[1])/shape[1]),shape)
    r=score(b+2,b*2+2,dynamic_range=10)
    assert r["spectrum"]["fraction"]==pytest.approx(1)
    assert r["spectrum"]["wavelength"]==pytest.approx(2*shape[1]/k)
    assert r["spectrum"]["distinct_maxima"]==1
    assert r["psnr_db"]==pytest.approx(10*np.log10(100/np.mean(b*b)))


def test_incomplete_domain_and_area_weight():
    data=lab.examples()["field_accuracy"]
    r=loss(**data)
    assert r["coverage"]==1 and r["paired_area"]==5
    assert r["mae"]==.6 and r["spectrum"]["status"]=="incomplete_rectangle"
    data["estimate"][1][0]=None
    r=loss(**data)
    assert not r["complete"] and r["coverage"]==.4 and r["missing_estimate"]==1
    data["estimate"][1][1]=0
    with pytest.raises(ValueError):
        loss(**data)


def test_bias_can_cancel_and_false_decisions_are_local():
    r=score([[0,2,0],[2,0,2]],[[2,0,2],[0,2,0]],uncertainty=.5)
    assert r["bias"]==0 and r["rmse"]==2
    assert r["false_high"]["count"]==3
    assert r["missed_high"]["largest"]["area"]==2
    assert r["false_high"]["robust_area"]==6
    assert r["spectrum"]["status"]=="diagnostic"


def test_do_not_interpret_roundoff_or_uncertain_structure():
    x=np.ones((3,4))
    for amplitude,bound in [(1.e-15,0),(.01,.01)]:
        y=x.copy()
        y[:,0]-=amplitude
        z=score(x,y,uncertainty=bound)
        assert z["spectrum"]["status"]=="unresolved"
    assert score(x,y,uncertainty=.01)["missed_high"]["robust_area"]==0
    assert score(x,x,dynamic_range=2)["psnr_db"] is None
