"""Synthetic word-box tests; the carrier adapter never sees a declaration."""
from copy import deepcopy
import importlib.util
from pathlib import Path
import sys

import pytest

ROOT=Path(__file__).resolve().parents[2]
SPEC=importlib.util.spec_from_file_location("pilot_carrier",ROOT/"evaluation/vision_pilot/carrier.py")
MODULE=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
resolve=MODULE.resolve


def line(text,x,y,w,h=22):
    return {"text":text,"words":[{"text":text,"rect":[x,y,w,h]}]}


def scene(title="产品本体铭牌",role="product_photos",value="AE-57"):
    mat=dict(material_id="left",page_index=1,role=role,relative_path="p.png",media_type="image/png")
    ev=dict(material_id="left",page_index=1,sha256="a"*64,carrier="outer_package",field="model",
            status="readable",value=value,bbox=[.13,.32,.72,.55])
    page=dict(width=600,height=400,lines=[line(title,92,95,126),line("型 号 ：",100,166,55),
                                        line(value,210,159,84)])
    return ev,mat,dict(material=mat.copy(),sha256=ev["sha256"],ocr=page)


@pytest.mark.parametrize("title,role",[("· 机 身 铭 牌","product_photos"),("质量证明文件","certificate_pages")])
def test_unique_title_field_and_source(title,role):
    e,m,o=scene(title,role)
    originals=deepcopy((e,m,o))
    out,reason=resolve(e,m,o)
    assert out=={**e,"carrier":"other"} and title in reason and e["value"] in reason
    assert (e,m,o)==originals


@pytest.mark.parametrize("extra",["外包装正面","包装盒上的标识","竞品对照","本体铭牌示意图","仅供参考",
                                 "产品合格证","型号：BF-61","AE-57"])
def test_competing_content(extra):
    e,m,o=scene()
    o["ocr"]["lines"].append(line(extra,390,260,140))
    assert resolve(e,m,o)[0] is e


@pytest.mark.parametrize("title,role",[("请核对机身铭牌","product_photos"),("机身铭牌","package_photos"),
                                      ("铭牌","product_photos"),("外包装正面","product_photos")])
def test_title_or_role_alone_is_insufficient(title,role):
    e,m,o=scene(title,role)
    assert resolve(e,m,o)[0] is e


@pytest.mark.parametrize("edit",[{"status":"obscured"},{"status":"uncertain"},{"field":"document_version"},
                                  {"value":"AE-75"},{"bbox":[0,0,.05,.05]},{"material_id":"different"},
                                  {"page_index":2},{"sha256":"c"*64},{"carrier":"other"}])
def test_preserve_evidence_when_unconfirmed(edit):
    e,m,o=scene()
    e.update(edit)
    assert resolve(e,m,o)[0] is e


def test_other_panel_and_intervening_scope():
    e,m,o=scene()
    o["ocr"]["lines"][0]=line("机身铭牌",402,98,112)
    assert resolve(e,m,o)[0] is e
    e,m,o=scene()
    o["ocr"]["lines"].append(line("其他产品",110,128,110))
    assert resolve(e,m,o)[0] is e


def test_digest_and_raw_ocr():
    e,m,o=scene()
    assert resolve(e,m,o["ocr"])[0] is e
    assert resolve(e,m,{**o,"sha256":"b"*64})[0] is e


def test_two_sources_cannot_select_the_declaration(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT/"backend"))
    monkeypatch.syspath_prepend(str(ROOT/"evaluation/vision_pilot"))
    from bridge import decide
    body,bmat,bo=scene(value="AW-14")
    package,pmat,po=scene("包装正面","package_photos","AW-18")
    for obj in (package,pmat,po["material"]):
        obj["material_id"]="right"
    po["sha256"]=package["sha256"]="d"*64
    records=[resolve(body,bmat,bo)[0],resolve(package,pmat,po)[0]]
    assert [e["carrier"] for e in records]==["other","outer_package"]
    for declared,expected in [("AW-14","reject"),("AW-18","pass"),("AW-22","reject")]:
        task=dict(audit_unit_id="t",rule_id="R007",rule_version="3.0",metadata=dict(declared_model=declared),
                  materials=[bmat,pmat])
        assert decide(task,records,"carrier-test","t")["label"]==expected
