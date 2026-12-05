import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/"backend"), str(ROOT/"evaluation/vision_pilot")]
import crop_retry

def line(text,x,y,w):
    return {"text":text,"words":[{"text":text,"rect":[x,y,w,28]}]}

@pytest.mark.parametrize("mode,expected",[
    ("valid","confirmed_crop_pair"),
    ("wrong_role","material_role_mismatch"),
    ("duplicate","full_value_not_unique"),
    ("wrong_value","crop_pair_unconfirmed"),
    ("vertical","crop_alignment_unconfirmed"),
    ("size","crop_geometry_unconfirmed"),
    ("conflict","ocr_value_conflict"),
])
def test_crop_binding(monkeypatch,mode,expected):
    ev=dict(field="model",value="AX-3",bbox=[.375,.4,.7,.6])
    page=dict(width=200,height=200,lines=[line("AX-3",90,80,30)])
    if mode=="duplicate":
        page["lines"]*=2
    def observe(raw,material,region):
        l,t,r,b=region
        return dict(width=2*(r-l)+(mode=="size"),height=2*(b-t),
                    lines=[line("型号：",40,32,45),line("AX-2" if mode=="wrong_value" else "AX-3",95,74 if mode=="vertical" else 35,55)])
    monkeypatch.setattr(crop_retry,"recognize",observe)
    m={"role":"product_photos" if mode=="wrong_role" else "package_photos"}
    new,why=crop_retry.crop_retry(ev,page,m,b"","ocr_value_conflict" if mode=="conflict" else "no_labelled_row")
    assert why==expected
    if mode=="valid":
        assert new["bbox"]==pytest.approx([.225,.41,.5,.4875])
    else:
        assert new==ev
