"""Synthetic B001 facts only. No images, references, network or API credentials."""
import copy
import os
from pathlib import Path
import sys
from unittest.mock import patch
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.rules.b001 import evaluate_b001, B001InputError
from app.rules.b001_normalization import normalize_model, normalize_material_number, valid_material_number
from app.protocol.validation import validate_schema, validate_semantics
from app.protocol.io import dumps


def _configured_official_root():
    raw = os.environ.get("RULEPILOT_O2_ROOT")
    if not raw:
        return None
    root = Path(raw)
    if not (root / "01_规则包" / "基础规则B001_3.0.json").is_file():
        raise FileNotFoundError("official verification unavailable: configured root invalid")
    return root


@pytest.fixture(autouse=True)
def _optional_official_integration(request):
    if request.node.name.startswith("test_unit_"):
        return
    try:
        root = _configured_official_root()
    except FileNotFoundError as exc:
        pytest.skip(str(exc))
    if root is None:
        pytest.skip("official integration not executed: RULEPILOT_O2_ROOT not configured")


def value(text):
    return {"status": "value", "value": text}


def fixture(version="3.0", size=90):
    task = dict(audit_unit_id="unit-synthetic", sample_id="sample-synthetic", rule_id="B001",
                rule_version=version, review_date="2027-06-15",
                metadata=dict(market="Q", category="桌面灯", power_mode="可充电",
                              declared_model="ZX-OI-7", package_longest_edge_mm=size),
                materials=[dict(material_id=i, role=role, relative_path=i+".png",
                                media_type="image/png", page_index=1)
                           for i, role in (("pkg", "package_photos"), ("cert", "certificate_pages"))])
    src = lambda i: dict(material_id=i, page_index=1)
    facts = dict(materials=[
        dict(source=src(i), access="ok", content_kind=kind, source_type="photo", inspection="complete")
        for i, kind in (("pkg", "package"), ("cert", "certificate"))],
        labels=[dict(record_id="L1", sources=[src("pkg")], scope_complete=True, voided="no",
                     model=value("ZX-OI-7"), material_number=value("QLAB-123456"),
                     carrier="outer_package", printed_or_pasted=True,
                     attachment="unknown", connection_visible=None)],
        certificates=[dict(record_id="C1", sources=[src("cert")], scope_complete=True, voided="no",
                           material_number=value("QLAB-123456"), covered_models_status="value",
                           covered_models=["OTHER-1", "ZX-OI-7"],
                           start_date=value("2027-01-01"), end_date=value("2027-12-31"))])
    return task, facts


def audit(task, facts, label, applicability="applicable"):
    report = evaluate_b001(task, facts, artifact_version="synthetic-b001-v1", trace_id="test-trace")
    assert report.prediction["execution_status"] == "completed"
    assert report.prediction["label"] == label
    assert report.prediction["applicability"] == applicability
    validate_schema("output", report.prediction)
    validate_semantics("output", report.prediction, task=task,
                       expected_artifact_version="synthetic-b001-v1")
    return report


@pytest.mark.parametrize("version,size,expected", [
    ("3.0",79,"pass"),("3.1",79,"pass"),("3.0",80,"pass"),("3.1",80,"reject"),
    ("3.0",99,"pass"),("3.1",99,"reject"),("3.0",100,"reject"),("3.1",100,"reject")])
def test_attached_tag_version_boundaries(version, size, expected):
    task, facts = fixture(version, size)
    facts["labels"][0].update(carrier="fixed_tag", attachment="attached",
                             connection_visible=True, connection_source={"material_id":"pkg","page_index":1})
    report = audit(task, facts, expected)
    assert report.prediction["rule_version"] == version
    if expected == "reject":
        assert any(f.code == "tag_not_allowed_at_size" for f in report.findings)


@pytest.mark.parametrize("version", ["3.0","3.1"])
@pytest.mark.parametrize("size", [79,80,99,100])
def test_outer_package_satisfies_both_thresholds(version,size):
    audit(*fixture(version,size), "pass")


@pytest.mark.parametrize("text", ["zx-oi-7", "  ZX-OI-7 \t", "ＺＸ－ＯＩ－７", "Z X - O I - 7", "ZXOI7"])
def test_model_normalization_and_coverage(text):
    assert normalize_model(text) == normalize_model("ZX-OI-7")
    task, facts = fixture()
    facts["labels"][0]["model"] = value(text)
    facts["certificates"][0]["covered_models"] = [text]
    audit(task,facts,"pass")


@pytest.mark.parametrize("text", ["ZX-0I-7","ZX-O1-7","ZX-*","ZX","ZX–OI–7","ZX\tOI7"])
def test_no_fuzzy_model_equivalence(text):
    assert normalize_model(text) != normalize_model("ZX-OI-7")
    task, facts = fixture()
    facts["certificates"][0]["covered_models"] = [text]
    audit(task,facts,"reject")


@pytest.mark.parametrize("number,expected", [
    ("QLAB-123456","pass"),(" ＱＬＡＢ－１２３４５６ ","pass"),
    ("qlab-123456","reject"),("OTHER-123456","reject"),("QLAB-12345","reject"),
    ("QLAB-1234567","reject"),("QLAB-12345O","reject"),("QLAB-١٢٣٤٥٦","reject"),
    ("QLAB -123456","reject")])
def test_number_format_without_uppercase_repair(number,expected):
    assert valid_material_number(number) == (expected=="pass")
    assert normalize_material_number("qlab-123456") == "qlab-123456"
    task,facts=fixture()
    facts["labels"][0]["material_number"]=value(number)
    facts["certificates"][0]["material_number"]=value(number)
    audit(task,facts,expected)


@pytest.mark.parametrize("review,expected", [
    ("2027-06-15","pass"),("2027-01-01","pass"),("2027-12-31","pass"),
    ("2026-12-31","reject"),("2028-01-01","reject")])
def test_validity_closed_interval(review,expected):
    task,facts=fixture(); task["review_date"]=review
    report=audit(task,facts,expected)
    assert report.review_date==review


@pytest.mark.parametrize("start,end", [
    ("2027-02-29","2027-12-31"),("2027-01-01","2027-13-01"),
    ("2027-01-01","2027-04-31"),("2027-7-01","2027-12-31"),
    ("2027-12-31","2027-01-01")])
def test_invalid_certificate_dates_reject(start,end):
    task,facts=fixture()
    facts["certificates"][0].update(start_date=value(start),end_date=value(end))
    audit(task,facts,"reject")


def test_real_leap_day():
    task,facts=fixture(); task["review_date"]="2028-02-29"
    facts["certificates"][0].update(start_date=value("2028-02-29"),end_date=value("2028-02-29"))
    audit(task,facts,"pass")


@pytest.mark.parametrize("which,field", [("labels","model"),("labels","material_number"),
                                         ("certificates","start_date"),("certificates","end_date")])
@pytest.mark.parametrize("status,complete,expected", [
    ("absent",True,"reject"),("absent",False,"ambiguous"),("unreadable",True,"ambiguous"),
    ("unknown",True,"ambiguous")])
def test_absent_vs_unreadable(which,field,status,complete,expected):
    task,facts=fixture()
    facts[which][0][field]={"status":status,"value":None}
    facts[which][0]["scope_complete"]=complete
    audit(task,facts,expected)


def test_cross_material_number_mismatch():
    task,facts=fixture(); facts["certificates"][0]["material_number"]=value("QLAB-654321")
    audit(task,facts,"reject")


@pytest.mark.parametrize("voided,expected", [("no","ambiguous"),("yes","pass"),("unknown","ambiguous")])
def test_label_conflict_and_void_status(voided,expected):
    task,facts=fixture()
    other=copy.deepcopy(facts["labels"][0])
    other.update(record_id="L2",voided=voided,material_number=value("QLAB-654321"))
    facts["labels"].append(other)
    report=audit(task,facts,expected)
    assert len([e for e in report.prediction["evidence"] if '"record_id": "L' in e["fact"]])==2


@pytest.mark.parametrize("voided,expected", [("no","ambiguous"),("yes","pass"),("unknown","ambiguous")])
def test_same_number_certificate_conflict(voided,expected):
    task,facts=fixture()
    other=copy.deepcopy(facts["certificates"][0])
    other.update(record_id="C2",voided=voided,end_date=value("2029-01-01"))
    facts["certificates"].append(other)
    audit(task,facts,expected)


def test_conflict_precedes_known_rejection():
    task,facts=fixture()
    facts["labels"][0]["model"]=value("WRONG")
    other=copy.deepcopy(facts["labels"][0])
    other.update(record_id="L2",material_number=value("QLAB-654321"))
    facts["labels"].append(other)
    report=audit(task,facts,"ambiguous")
    assert report.findings[0].code=="label_number_conflict"


def test_duplicate_certificates_preserved():
    task,facts=fixture()
    other=copy.deepcopy(facts["certificates"][0]); other["record_id"]="C2"
    facts["certificates"].append(other)
    before=copy.deepcopy(facts)
    report=audit(task,facts,"pass")
    assert facts==before
    assert any('"record_id": "C2"' in e["fact"] for e in report.prediction["evidence"])


@pytest.mark.parametrize("which",["labels","certificates"])
def test_void_only_does_not_satisfy_requirements(which):
    task,facts=fixture(); facts[which][0]["voided"]="yes"
    audit(task,facts,"reject")


def test_same_label_not_assembled_from_two_labels():
    task,facts=fixture()
    other=copy.deepcopy(facts["labels"][0]); other["record_id"]="L2"
    facts["labels"][0]["material_number"]={"status":"absent","value":None}
    other["model"]={"status":"absent","value":None}
    facts["labels"].append(other)
    audit(task,facts,"reject")


@pytest.mark.parametrize("carrier,attachment,visible,expected", [
    ("other","unknown",None,"reject"),("unknown","unknown",None,"ambiguous"),
    ("fixed_tag","detached",True,"reject"),("fixed_tag","unknown",True,"ambiguous"),
    ("fixed_tag","attached",False,"ambiguous")])
def test_label_location_and_connection(carrier,attachment,visible,expected):
    task,facts=fixture()
    facts["labels"][0].update(carrier=carrier,attachment=attachment,connection_visible=visible,
                             connection_source={"material_id":"pkg","page_index":1})
    audit(task,facts,expected)


def test_tag_only_photo_cannot_prove_connection():
    task,facts=fixture()
    facts["materials"][0]["content_kind"]="tag"
    facts["labels"][0].update(carrier="fixed_tag",attachment="attached",connection_visible=True)
    # Missing mandatory package photo is a confirmed failure, not repaired by a tag assertion.
    audit(task,facts,"reject")


@pytest.mark.parametrize("field,value,app,label", [
    ("market","OTHER","not_applicable","pass"),("category","OTHER","not_applicable","pass"),
    ("power_mode","OTHER","not_applicable","pass"),("market",None,"unknown","ambiguous"),
    ("category",None,"unknown","ambiguous"),("power_mode",None,"unknown","ambiguous"),
    ("package_longest_edge_mm",None,"applicable","ambiguous"),
    ("declared_model",None,"applicable","ambiguous")])
def test_applicability_vs_required_information(field,value,app,label):
    task,facts=fixture(); task["metadata"][field]=value
    audit(task,facts,label,app)


def test_false_condition_dominates_other_unknown():
    task,facts=fixture(); task["metadata"].update(market="OTHER",category=None,power_mode=None)
    audit(task,facts,"pass","not_applicable")


def test_reject_dominates_unreadable_without_special_conflict():
    task,facts=fixture()
    facts["labels"][0]["model"]=value("WRONG")
    facts["certificates"][0]["start_date"]={"status":"unreadable","value":None}
    report=audit(task,facts,"reject")
    assert report.uncertainties


def test_no_materials_rejects_without_invented_evidence():
    task,facts=fixture(); task["materials"]=[]
    facts={"materials":[],"labels":[],"certificates":[]}
    assert audit(task,facts,"reject").prediction["evidence"]==[]


def test_missing_certificate_and_incomplete_scope():
    task,facts=fixture(); facts["certificates"]=[]
    audit(task,facts,"reject")
    facts["materials"][1]["inspection"]="incomplete"
    audit(task,facts,"ambiguous")


@pytest.mark.parametrize("mutation",["type","extra","source","page","bbox","duplicate","guessed","metadata","date","version"])
def test_invalid_facts_or_task_values_are_errors(mutation):
    task,facts=fixture()
    if mutation=="type": facts["labels"]="wrong"
    elif mutation=="extra": facts["label"]="pass"
    elif mutation=="source": facts["labels"][0]["sources"][0]["material_id"]="foreign"
    elif mutation=="page": facts["labels"][0]["sources"][0]["page_index"]=2
    elif mutation=="bbox": facts["labels"][0]["sources"][0]["bbox"]=[1,0,0,1]
    elif mutation=="duplicate": facts["labels"].append(copy.deepcopy(facts["labels"][0]))
    elif mutation=="guessed": facts["labels"][0]["model"]={"status":"unreadable","value":"GUESS"}
    elif mutation=="metadata": task["metadata"]["package_longest_edge_mm"]=True
    elif mutation=="date": task["review_date"]="2027-02-29"
    elif mutation=="version": task["rule_version"]="3.2"
    report=evaluate_b001(task,facts,artifact_version="test",trace_id="test")
    assert report.prediction["execution_status"]=="error"
    assert report.prediction["label"] is None
    assert report.errors==("input_validation_error",)
    validate_semantics("output",report.prediction,task=task)


def test_invalid_task_envelope_raises():
    task,facts=fixture(); del task["audit_unit_id"]
    with pytest.raises(B001InputError):
        evaluate_b001(task,facts,artifact_version="test",trace_id="test")


def test_material_failure_and_runtime_failure_are_not_ambiguous():
    task,facts=fixture(); facts["materials"][0]["access"]="error"
    report=evaluate_b001(task,facts,artifact_version="test",trace_id="test")
    assert report.prediction["error_code"]=="material_access_error"
    with patch("app.rules.b001._decide",side_effect=RuntimeError("synthetic")):
        report=evaluate_b001(task,facts,artifact_version="test",trace_id="test")
    assert report.prediction["label"] is None
    assert report.prediction["error_code"]=="rule_execution_error"


def test_json_input_and_evidence_protocol():
    task,facts=fixture()
    facts["labels"][0]["sources"][0]["bbox"]=[0.1,0.2,0.8,0.9]
    report=audit(task,dumps(facts),"pass")
    assert "review_date" not in report.prediction
    assert report.review_date==task["review_date"]
    assert report.prediction["rule_id"]=="B001"
    assert report.findings and report.prediction["evidence"]
    assert any(e.get("bbox")==[0.1,0.2,0.8,0.9] for e in report.prediction["evidence"])
    assert all((e["material_id"],e["page_index"]) in {("pkg",1),("cert",1)}
               for e in report.prediction["evidence"])
    report=evaluate_b001(task,b'{"labels":[],"labels":[]}',artifact_version="test",trace_id="test")
    assert report.prediction["execution_status"]=="error"


def test_health_in_process_without_network():
    from app.api.health import health
    assert health()=={"status":"ok","service":"RulePilot API","version":"0.1.0"}


@pytest.mark.parametrize("status,complete,expected", [
    ("absent",True,"reject"),("absent",False,"ambiguous"),("unreadable",True,"ambiguous")])
def test_coverage_missing_vs_unreadable(status,complete,expected):
    task,facts=fixture()
    facts["certificates"][0].update(covered_models_status=status,covered_models=None,scope_complete=complete)
    audit(task,facts,expected)


def test_missing_certificate_number():
    task,facts=fixture()
    facts["certificates"][0]["material_number"]={"status":"absent","value":None}
    audit(task,facts,"reject")


def test_certificate_conflict_precedes_other_rejection():
    task,facts=fixture()
    facts["labels"][0]["carrier"]="other"
    other=copy.deepcopy(facts["certificates"][0])
    other.update(record_id="C2",start_date=value("2026-01-01"))
    facts["certificates"].append(other)
    report=audit(task,facts,"ambiguous")
    assert report.findings[0].code=="certificate_period_conflict"


@pytest.mark.parametrize("kind,expected", [("design","reject"),("render","reject"),("unknown","ambiguous")])
def test_package_photo_source_type(kind,expected):
    task,facts=fixture()
    facts["materials"][0]["source_type"]=kind
    task["metadata"]["material_context"]={"pkg":{"source_type":kind}}
    audit(task,facts,expected)


def test_context_source_mismatch_is_invalid_fact_not_a_business_decision():
    task,facts=fixture()
    task["metadata"]["material_context"]={"pkg":{"source_type":"design"}}
    report=evaluate_b001(task,facts,artifact_version="test",trace_id="test")
    assert report.errors==("input_validation_error",)


def test_unknown_size_does_not_override_known_violation():
    task,facts=fixture(); task["metadata"]["package_longest_edge_mm"]=None
    facts["labels"][0]["model"]=value("WRONG")
    audit(task,facts,"reject")


def test_single_tag_assertion_requires_same_image_connection_source():
    task,facts=fixture()
    facts["labels"][0].update(carrier="fixed_tag",attachment="attached",connection_visible=True)
    audit(task,facts,"ambiguous")


def test_output_contract_failure_is_error():
    task,facts=fixture()
    facts["labels"][0]["model"]=value("X"*20000)
    report=evaluate_b001(task,facts,artifact_version="test",trace_id="test")
    assert report.prediction["execution_status"]=="error"
    assert report.prediction["label"] is None
    assert report.errors==("output_contract_error",)


def test_official_public_rule_versions_and_policy_are_pinned():
    import hashlib
    import json
    root=_configured_official_root()
    documents=[]
    for version,digest in [
        ("3.0","ec0e1cc96f396c13eae2e114114095e4549c5baf12e1162dc96d4afe64b5c8c4"),
        ("3.1","a6fefafe56d16b45e9df499b3082826fd8df35453f17142960dbbc34e35ec5ab")]:
        raw=(root/"01_规则包"/("基础规则B001_"+version+".json")).read_bytes()
        assert hashlib.sha256(raw).hexdigest()==digest
        documents.append(json.loads(raw))
    assert documents[0]["rule_text"].replace("100 毫米","80 毫米")==documents[1]["rule_text"]
    assert documents[0]["required_metadata"]==documents[1]["required_metadata"]


def test_known_unrelated_material_does_not_expand_required_scope():
    task,facts=fixture()
    task["materials"].append(dict(material_id="unrelated",role="other",relative_path="other.png",
                                  media_type="image/png",page_index=1))
    facts["materials"].append(dict(source=dict(material_id="unrelated",page_index=1),
                                   access="ok",content_kind="other",source_type="photo",inspection="incomplete"))
    audit(task,facts,"pass")

# Portable business tests call the real internal decision functions, not a mocked A1 validator.
from app.rules.b001_facts import B001Facts, Metadata, Record
from app.rules.b001 import _bind, _decide, _evidence, RuleClarificationRequired
from app.rules.b001_normalization import parse_date
from pydantic import ValidationError


def internal(task, raw):
    facts=B001Facts.model_validate(raw)
    _bind(task,facts)
    return _decide(task,Metadata.model_validate(task["metadata"]),facts,parse_date(task["review_date"]))


@pytest.mark.parametrize("version,size,expected", [
    ("3.0",79,"pass"),("3.1",79,"pass"),("3.0",80,"pass"),("3.1",80,"reject"),
    ("3.0",99,"pass"),("3.1",99,"reject"),("3.0",100,"reject"),("3.1",100,"reject")])
def test_unit_versions_without_official_access(version,size,expected):
    task,facts=fixture(version,size)
    facts["labels"][0].update(carrier="fixed_tag",attachment="attached",connection_visible=True,
                             connection_source=dict(material_id="pkg",page_index=1))
    with patch("app.protocol.official._read_original",side_effect=AssertionError("must not read official")):
        assert internal(task,facts)[0]==expected


def multipage():
    task,facts=fixture()
    task["materials"][1].update(material_id="pkg",page_index=2)
    facts["materials"][1]["source"].update(material_id="pkg",page_index=2)
    facts["certificates"][0]["sources"][0].update(material_id="pkg",page_index=2)
    return task,facts


def test_unit_same_id_pages_do_not_overwrite_or_merge():
    task,facts=multipage()
    facts["labels"][0]["model"]=value("WRONG")
    facts["certificates"][0]["end_date"]=value("2026-01-01")
    first=internal(task,facts)
    task["materials"].reverse();facts["materials"].reverse()
    second=internal(task,facts)
    assert first==second
    mismatch=next(f for f in first[2] if f.code=="label_model_mismatch")
    expiry=next(f for f in first[2] if f.code=="outside_validity")
    assert {(s.material_id,s.page_index) for s in mismatch.sources}=={("pkg",1)}
    assert {(s.material_id,s.page_index) for s in expiry.sources}=={("pkg",2)}
    assert first[0]=="reject"
    assert any(k=="metadata.declared_model" for k,v in mismatch.context)
    assert any(k=="review_date" for k,v in expiry.context)


def test_unit_connection_different_bbox_same_page():
    task,facts=fixture()
    label=facts["labels"][0]
    label["sources"][0]["bbox"]=[0.1,0.1,0.4,0.4]
    label.update(carrier="fixed_tag",attachment="attached",connection_visible=False,
                 connection_source=dict(material_id="pkg",page_index=1,bbox=[0.5,0.5,0.9,0.9]))
    decision=internal(task,facts)
    assert decision[0]=="ambiguous"
    finding=next(f for f in decision[2] if f.code=="tag_connection_unknown")
    assert {s.bbox for s in finding.sources}=={(0.1,0.1,0.4,0.4),(0.5,0.5,0.9,0.9)}
    label["connection_visible"]=True
    assert internal(task,facts)[0]=="pass"


@pytest.mark.parametrize("source",[dict(material_id="pkg",page_index=2),dict(material_id="cert",page_index=1)])
def test_unit_connection_cross_page_or_material_rejected(source):
    task,facts=multipage() if source["material_id"]=="pkg" else fixture()
    facts["labels"][0]["connection_source"]=source
    with pytest.raises(ValueError,match="connection"):
        internal(task,facts)


def test_unit_cross_number_finding_links_both_records():
    task,facts=fixture()
    facts["certificates"][0]["material_number"]=value("QLAB-654321")
    result=internal(task,facts)
    finding=next(f for f in result[2] if f.code=="cross_material_number_mismatch")
    assert set(finding.records)=={"L1","C1"}
    assert {(s.material_id,s.field) for s in finding.sources}=={("pkg","material_number"),("cert","material_number")}


def test_unit_field_specific_regions_and_quotes():
    task,facts=fixture()
    label=facts["labels"][0]
    label["model"]=value("WRONG")
    label["field_sources"]={"model":[dict(material_id="pkg",page_index=1,bbox=[0.1,0.2,0.3,0.4])]}
    decision=internal(task,facts)
    f=next(f for f in decision[2] if f.code=="label_model_mismatch")
    assert all(s.field=="model" and s.precision=="field" and s.bbox==(0.1,0.2,0.3,0.4) for s in f.sources)
    assert "申报型号一致" in f.rule_quote
    evidence=_evidence(B001Facts.model_validate(facts),decision[2])
    assert all("rule_quote" not in e for e in evidence if e["fact"].startswith("Supplied record:"))
    assert any(e.get("rule_quote")==f.rule_quote and e.get("bbox")==[0.1,0.2,0.3,0.4] for e in evidence)


@pytest.mark.parametrize("other",["2027-02-30","2027-13-01"])
@pytest.mark.parametrize("first",["2027-12-31","2027-02-29"])
def test_unit_invalid_date_conflict_is_explicitly_unresolved(first,other):
    task,facts=fixture()
    facts["certificates"][0]["end_date"]=value(first)
    extra=copy.deepcopy(facts["certificates"][0]);extra.update(record_id="C2",end_date=value(other))
    facts["certificates"].append(extra)
    with pytest.raises(RuleClarificationRequired):
        internal(task,facts)
    extra["voided"]="yes"
    assert internal(task,facts)[0] in ("pass","reject")  # no active same-number conflict


@pytest.mark.parametrize("different", [False,True])
def test_unit_valid_period_conflict_and_equal_periods(different):
    task,facts=fixture()
    extra=copy.deepcopy(facts["certificates"][0]);extra["record_id"]="C2"
    if different: extra["end_date"]=value("2028-01-01")
    facts["certificates"].append(extra)
    assert internal(task,facts)[0]==("ambiguous" if different else "pass")


def test_unit_more_than_four_sources_and_local_resource_guard():
    src=[dict(material_id="m",page_index=i) for i in range(1,6)]
    assert len(Record(record_id="r",sources=src,scope_complete=True,voided="no").sources)==5
    with pytest.raises(ValidationError):
        Record(record_id="r",sources=src*13,scope_complete=True,voided="no")


def test_unit_optional_root_missing_valid_invalid(monkeypatch):
    monkeypatch.delenv("RULEPILOT_O2_ROOT",raising=False)
    assert _configured_official_root() is None
    monkeypatch.setenv("RULEPILOT_O2_ROOT","synthetic-root")
    with patch.object(Path,"is_file",return_value=True):
        assert _configured_official_root()==Path("synthetic-root")
    with patch.object(Path,"is_file",return_value=False):
        with pytest.raises(FileNotFoundError,match="unavailable"):
            _configured_official_root()


def test_official_duplicate_material_id_still_rejected():
    task,facts=multipage()
    with pytest.raises(B001InputError):
        evaluate_b001(task,facts,artifact_version="test",trace_id="test")


def test_official_different_connection_regions_and_finding_schema():
    task,facts=fixture()
    label=facts["labels"][0]
    label["sources"][0]["bbox"]=[0.1,0.1,0.3,0.3]
    label.update(carrier="fixed_tag",attachment="attached",connection_visible=False,
                 connection_source=dict(material_id="pkg",page_index=1,bbox=[0.5,0.5,0.9,0.9]))
    report=audit(task,facts,"ambiguous")
    assert any(e.get("bbox")==[0.5,0.5,0.9,0.9] for e in report.prediction["evidence"])


def test_unit_identical_invalid_periods_do_not_assert_a_conflict():
    task,facts=fixture()
    facts["certificates"][0]["end_date"]=value("2027-02-30")
    extra=copy.deepcopy(facts["certificates"][0]);extra["record_id"]="C2"
    facts["certificates"].append(extra)
    label,_,findings=internal(task,facts)
    assert label=="reject"
    assert not any(f.outcome=="conflict" for f in findings)


def test_unit_field_source_cannot_borrow_another_page():
    task,facts=multipage()
    facts["labels"][0]["field_sources"]={"model":[dict(material_id="pkg",page_index=2)]}
    with pytest.raises(ValueError,match="field source"):
        internal(task,facts)


def test_unit_total_reference_budget():
    task,facts=fixture()
    label=facts["labels"][0]
    facts["labels"]=[dict(copy.deepcopy(label),record_id=str(i),sources=label["sources"]*9)
                     for i in range(90)]
    with pytest.raises(ValidationError,match="budget"):
        B001Facts.model_validate(facts)


def test_official_unresolved_boundary_reports_no_business_label():
    task,facts=fixture()
    extra=copy.deepcopy(facts["certificates"][0])
    extra.update(record_id="C2",end_date=value("2027-02-30"))
    facts["certificates"].append(extra)
    report=evaluate_b001(task,facts,artifact_version="test",trace_id="test")
    assert report.prediction["label"] is None
    assert report.errors==("rule_clarification_required",)
    validate_semantics("output",report.prediction,task=task)


def test_unit_confirmed_label_conflict_is_not_overridden_by_unresolved_dates():
    task,facts=fixture()
    label=copy.deepcopy(facts["labels"][0])
    label.update(record_id="L2",material_number=value("QLAB-654321"))
    facts["labels"].append(label)
    cert=copy.deepcopy(facts["certificates"][0])
    cert.update(record_id="C2",end_date=value("2027-02-30"))
    facts["certificates"].append(cert)
    assert internal(task,facts)[0]=="ambiguous"


# Source-budget tests use public validation and retain all per-field limits.
def source_budget_fixture():
    _, facts = fixture()
    material = facts["materials"][0]
    facts["materials"] = [
        dict(copy.deepcopy(material), source=dict(material_id=f"m{i}", page_index=1))
        for i in range(100)
    ]
    label, cert = facts["labels"][0], facts["certificates"][0]
    facts["labels"] = [
        dict(copy.deepcopy(label), record_id=f"L{i}", sources=label["sources"] * 35)
        for i in range(10)
    ]
    facts["certificates"] = [
        dict(copy.deepcopy(cert), record_id=f"C{i}", sources=cert["sources"] * 35)
        for i in range(10)
    ]
    return facts  # 100 material + 350 label + 350 certificate references.


def test_unit_source_budget_exactly_800_accepts():
    facts = B001Facts.model_validate(source_budget_fixture())
    assert len(facts.materials) == 100
    assert sum(len(r.sources) for r in [*facts.labels, *facts.certificates]) == 700


@pytest.mark.parametrize("extra", ["sources", "field_sources", "connection_source"])
def test_unit_source_budget_801_rejects_each_extra_reference(extra):
    facts = source_budget_fixture()
    src = dict(material_id="pkg", page_index=1)
    label = facts["labels"][0]
    if extra == "sources":
        label["sources"].append(src)
    elif extra == "field_sources":
        label["field_sources"] = {"model": [src]}
    else:
        label["connection_source"] = src
    with pytest.raises(ValidationError, match="local total source-reference budget exceeded"):
        B001Facts.model_validate(facts)


def test_unit_shared_source_counts_each_of_four_positions():
    from app.rules.b001_facts import Source

    shared = Source(material_id="shared", page_index=1)
    facts = source_budget_fixture()
    label = facts["labels"][0]
    facts["materials"][0]["source"] = shared
    label["sources"] = [shared] + label["sources"][3:]  # 698 record references.
    label["field_sources"] = {"model": [shared]}
    label["connection_source"] = shared
    parsed = B001Facts.model_validate(facts)  # 100 + 698 + 1 + 1 = 800.
    assert parsed.materials[0].source is shared
    assert parsed.labels[0].sources[0] is shared
    assert parsed.labels[0].field_sources["model"][0] is shared
    assert parsed.labels[0].connection_source is shared

    label["field_sources"]["model"].append(shared)  # 801, despite identical object.
    with pytest.raises(ValidationError, match="local total source-reference budget exceeded"):
        B001Facts.model_validate(facts)

    # Removing any one of the original four occurrences restores exactly 800.
    for position in ("material", "record", "field", "connection"):
        candidate = copy.deepcopy(facts)
        target = candidate["labels"][0]
        if position == "material":
            candidate["materials"].pop(0)
        elif position == "record":
            target["sources"].pop(0)
        elif position == "field":
            target["field_sources"]["model"].pop(0)
        else:
            target["connection_source"] = None
        assert B001Facts.model_validate(candidate)


@pytest.mark.parametrize("count", [100, 101])
def test_unit_material_count_limit_public_validation(count):
    facts = source_budget_fixture()
    facts["labels"] = []
    facts["certificates"] = []
    if count == 101:
        facts["materials"].append(copy.deepcopy(facts["materials"][0]))
        with pytest.raises(ValidationError) as exc:
            B001Facts.model_validate(facts)
        assert any(e["loc"] == ("materials",) and e["type"] == "too_long"
                   for e in exc.value.errors())
    else:
        assert len(B001Facts.model_validate(facts).materials) == 100


@pytest.mark.parametrize("precise", [False, True])
def test_unit_coverage_finding_only_relevant_field(precise):
    import json
    task, raw = fixture()
    cert = raw["certificates"][0]
    cert["covered_models"] = ["OTHER"]
    box = [0.1, 0.2, 0.4, 0.5]
    if precise:
        cert["field_sources"] = {"covered_models": [
            dict(material_id="cert", page_index=1, bbox=box)]}
    finding = next(f for f in internal(task, raw)[2] if f.code == "model_not_covered")
    assert finding.records == ("C1",)
    assert [(s.field, s.material_id, s.page_index, s.bbox, s.precision)
            for s in finding.sources] == [
        ("covered_models", "cert", 1, tuple(box) if precise else None,
         "field" if precise else "record")]
    assert {k: json.loads(v) for k, v in finding.context} == {
        "metadata.declared_model": task["metadata"]["declared_model"]}


@pytest.mark.parametrize("box", [None, [0.6, 0.6, 0.9, 0.9]])
def test_unit_detached_finding_connection_owns_location(box):
    task, raw = multipage()
    label = raw["labels"][0]
    label["sources"][0]["bbox"] = [0.1, 0.1, 0.3, 0.3]
    label.update(carrier="fixed_tag", attachment="detached", connection_visible=False,
                 connection_source=dict(material_id="pkg", page_index=1, bbox=box))
    result = internal(task, raw)
    assert result[0] == "reject"
    finding = next(f for f in result[2] if f.code == "tag_detached")
    assert {s.field for s in finding.sources} == {
        "attachment", "connection_visible", "connection_source"}
    for s in finding.sources:
        assert (s.material_id, s.page_index) == ("pkg", 1)
        if s.field == "attachment":
            assert (s.bbox, s.precision) == ((0.1, 0.1, 0.3, 0.3), "record")
        else:
            assert (s.bbox, s.precision) == (
                tuple(box) if box else None, "field" if box else "record")


def test_unit_detached_missing_source_not_invented():
    task, raw = fixture()
    raw["labels"][0].update(carrier="fixed_tag", attachment="detached",
                             connection_visible=False)
    f = next(f for f in internal(task, raw)[2] if f.code == "tag_detached")
    assert {s.field for s in f.sources} == {"attachment", "connection_visible"}
    assert all(s.precision == "record" for s in f.sources)


@pytest.mark.parametrize("source", [
    dict(material_id="pkg", page_index=2), dict(material_id="foreign", page_index=1)])
def test_unit_detached_binding_still_rejects_foreign_page(source):
    task, raw = multipage()
    raw["labels"][0].update(carrier="fixed_tag", attachment="detached",
                             connection_source=source)
    with pytest.raises(ValueError, match="connection"):
        internal(task, raw)


def test_unit_invalid_dates_context_distinguishes_certificates():
    import json
    task, raw = fixture()
    cert = raw["certificates"][0]
    cert["end_date"] = value("2027-02-30")
    other = copy.deepcopy(cert)
    other.update(record_id="C2", start_date=value("2027-02-29"))
    raw["certificates"].append(other)
    # Same visible intervals avoid the unresolved differing-period boundary.
    cert["start_date"] = value("2027-02-29")
    result = internal(task, raw)
    assert result[0] == "reject"
    findings = [f for f in result[2] if f.code == "invalid_calendar_date"]
    assert len(findings) == 4
    for f in findings:
        rid, = f.records
        expected = cert if rid == "C1" else other
        assert {k: json.loads(v) for k, v in f.context} == {
            "review_date": task["review_date"],
            f"facts.certificates.{rid}.start_date": expected["start_date"],
            f"facts.certificates.{rid}.end_date": expected["end_date"]}
        assert {s.record_id for s in f.sources} == {rid}
        assert {s.field for s in f.sources} == {"start_date", "end_date"}
    from app.rules.b001 import _finding
    combined = _finding(task, B001Facts.model_validate(raw), "B001.4", "reject",
                        "invalid_calendar_date", "synthetic", ("C1", "C2"))
    assert set(dict(combined.context)) == {"review_date"} | {
        f"facts.certificates.{rid}.{field}"
        for rid in ("C1", "C2") for field in ("start_date", "end_date")}


def test_official_targeted_findings_keep_output_contract():
    task, raw = fixture()
    raw["labels"][0].update(carrier="fixed_tag", attachment="detached",
                             connection_visible=False,
                             connection_source=dict(material_id="pkg", page_index=1))
    raw["certificates"][0].update(covered_models=["OTHER"],
                                   end_date=value("2027-02-30"))
    report = audit(task, raw, "reject")
    assert {"model_not_covered", "tag_detached", "invalid_calendar_date"} <= {
        f.code for f in report.findings}
