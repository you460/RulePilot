from copy import deepcopy
import importlib.util
from pathlib import Path

import pytest

path = Path(__file__).resolve().parents[1] / "vision_pilot/localize.py"
spec = importlib.util.spec_from_file_location("vision_localize",path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
refine = module.refine


def line(tokens, y=20):
    words = [dict(text=text,rect=[x,y,w,h]) for text,x,w,h in tokens]
    return dict(text=" ".join(w["text"] for w in words),words=words)


def pair():
    key=line([("版",15,12,14),("本",29,12,14),("：",42,3,10)])
    value=line([("T3",68,18,15),("．",88,3,15),("4",93,8,15)])
    evidence=dict(material_id="mat-a",page_index=2,sha256="c"*64,status="readable",
                  carrier="certificate_page",field="document_version",value="T3.4",bbox=[0,0,1,1])
    ocr=dict(material=dict(material_id="mat-a",page_index=2),sha256="c"*64,
             ocr=dict(width=200,height=100,lines=[key,value]))
    return evidence,ocr


def test_unique_row_and_no_mutation():
    e,o=pair()
    originals=deepcopy((e,o))
    out,why=refine(e,o)
    assert why=="unique_ocr_field_row"
    assert out=={**e,"bbox":[15/200,20/100,101/200,35/100]}
    assert (e,o)==originals
    assert refine(e,{**o["material"],"sha256":o["sha256"],**o["ocr"]})==(out,why)


@pytest.mark.parametrize("changes",[{"status":"obscured"},{"status":"uncertain"},{"status":"absent"},
    {"field":"unknown"},{"field":"model","carrier":"outer_package"},{"value":"t3.4"},
    {"value":"T3·4"},{"value":"T3 .4"},{"bbox":[0,.7,1,.9]},{"bbox":None}])
def test_evidence_disagreement_preserves_original(changes):
    e,o=pair()
    e.update(changes)
    assert refine(e,o)[0] is e


@pytest.mark.parametrize("key,value",[("page_index",1),("page_index",True),("material_id","mat-b"),("sha256","d"*64)])
def test_binding(key,value):
    e,o=pair()
    (o if key=="sha256" else o["material"])[key]=value
    assert refine(e,o)==(e,"ocr_unbound")
    assert refine(e,o["ocr"])==(e,"ocr_unbound")


@pytest.mark.parametrize("second",["T3.4","T4.9",""])
def test_competitor_any_value(second):
    e,o=pair()
    o["ocr"]["lines"].append(line([("版本：",15,32,13),(second,58,28,13)] if second else [("版本：",15,32,13)],60))
    assert refine(e,o)==(e,"competing_fields")


def test_unlabelled_note_and_invalid_word():
    e,o=pair()
    o["ocr"]["lines"]=[line([("全文版本说明",12,60,14),("T3.4",80,32,14)])]
    assert refine(e,o)==(e,"no_labelled_row")
    e,o=pair()
    o["ocr"]["lines"][0]["words"][1]["rect"]=[199,12,3,18]
    assert refine(e,o)==(e,"invalid_ocr_geometry")


def test_same_row_competing_cells():
    e,o=pair()
    o["ocr"]["lines"].append(line([("版本：",119,31,14),("T3.4",156,28,14)]))
    assert refine(e,o)==(e,"competing_fields")


def test_model_requires_literal_reading():
    e,o=pair()
    e.update(carrier="outer_package",field="model",value="PI-O1")
    o["ocr"]["lines"]=[line([("型号：",14,37,13),("PI-O1",66,42,13)])]
    assert refine(e,o)[1]=="unique_ocr_field_row"
    for guess in ["PI-01","P1-O1","pi-o1","PIO1"]:
        e["value"]=guess
        assert refine(e,o)==(e,"ocr_value_conflict")


def test_localization_preserves_wrong_carrier_evidence():
    e,o=pair()
    e["carrier"]="other"
    out,why=refine(e,o)
    assert why=="unique_ocr_field_row" and out["carrier"]=="other"
