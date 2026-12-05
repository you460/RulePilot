"""Offline adapters for validated, source-bound frozen vision evidence.

Import with the RulePilot backend on sys.path. The caller verifies source bytes,
response schema, status semantics and model provenance before calling decide().
'absent' attests that the entire relevant scope was inspected and the indicated
field has no value. Merely failing to read a value is 'uncertain' or 'obscured'.
A null bbox cites the supplied material and page. No coordinates are inferred.
'certificate_page' identifies a continuation of the certificate and binds the
field to the certificate as a whole. An annex's own revision is out of scope.
"""
from time import perf_counter

from app.cli.r007 import prediction
from app.rules.advanced_f02 import Observation
from app.rules.b001_facts import Source
from app.rules.b001_normalization import normalize_model, normalize_text
from app.rules.f08_fields import Entry, FieldsPage
from app.rules.r047 import QUOTE as VERSION_QUOTE


def _model_fact(record, source):
    correct_field = record["field"] == "model" and record["carrier"] == "outer_package"
    status, value = record["status"], record["value"]
    visibility, models = "unknown", []
    if correct_field:
        if status == "readable" and isinstance(value, str) and normalize_model(value):
            visibility, models = "complete", [value]
        elif status == "absent" and value in (None, ""):
            visibility = "complete"
        elif status == "obscured":
            visibility = "unreadable"
    return Observation(source=source, target="包装型号" if correct_field else "对象未确认",
                       visibility=visibility, models=models)


def _version_fact(record, source):
    carrier = record["carrier"]
    certificate = carrier in {"certificate_first_page", "certificate_page"}
    first = (carrier == "certificate_first_page") if certificate else None
    field = certificate and record["field"] == "document_version"
    status, value = record["status"], record["value"]
    complete, entries = False, []
    basis = "证件身份或版本字段的可见范围未确认。"
    if field and status == "readable" and isinstance(value, str) and normalize_text(value):
        entries = [Entry(source=source, name="版本", value=value)]
        basis = "证明文件上有可读的版本字段。"
    elif field and status == "absent" and value in (None, ""):
        complete = True
        basis = "所引证明文件完整可检查范围内未见版本值。"
    elif field and status == "obscured":
        entries = [Entry(source=source, name="版本", value=None)]
        basis = "证明文件版本字段存在遮挡，无法转录。"
    return FieldsPage(source=source, identified=certificate, first=first,
                      pagination=None, complete=complete, entries=entries, basis=basis)


def decide(task, evidence, artifact_version, trace_id):
    """Return the standard prediction. latency_ms covers offline adjudication."""
    start = perf_counter()
    rule = task["rule_id"]
    if rule not in {"R007", "R047"} or task["rule_version"] != "3.0":
        raise ValueError("bridge supports only R007 and R047 at version 3.0")
    by_page = {(e["material_id"], e["page_index"]): e for e in evidence}
    keys = [(m["material_id"], m["page_index"]) for m in task["materials"]]
    if len(by_page) != len(evidence) or len(keys) != len(by_page) or set(keys) != by_page.keys():
        raise ValueError("one frozen evidence record per task material/page is required")
    adapt = _model_fact if rule == "R007" else _version_fact
    facts = []
    for mid, page in keys:
        record = by_page[mid, page]
        source = Source(material_id=mid, page_index=page, bbox=record["bbox"])
        facts.append(adapt(record, source))
    result = prediction(task, facts, artifact_version, trace_id)
    if rule == "R047" and facts and not result["evidence"]:
        # The evaluator skips non-certificate roles. Keep its decision and cite
        # the inspected page that explains the lack of eligible visual evidence.
        material = task["materials"][0]
        result["evidence"].append(dict(material_id=material["material_id"],
            page_index=material["page_index"], rule_quote=VERSION_QUOTE,
            fact=f"此页材料角色为 {material['role']}，未提供可用于版本比较的证明文件页。"))
    result["latency_ms"] = (perf_counter() - start) * 1000
    return result


def _self_test():
    from app.protocol.validation import validate_semantics

    def check(rule, target, readings, expected, role=None):
        model = rule == "R007"
        carrier = "outer_package" if model else "certificate_first_page"
        field = "model" if model else "document_version"
        key = "declared_model" if model else "required_document_version"
        materials, records = [], []
        for idx, change in enumerate(readings, 1):
            mid = f"m{idx}"
            materials.append(dict(material_id=mid, page_index=idx,
                                  role=role or ("package_photos" if model else "certificate_pages"),
                                  media_type="image/png", relative_path=f"{idx}.png"))
            records.append(dict(material_id=mid, page_index=idx, sha256="2"*64,
                                bbox=[0.1,0.2,0.5,0.4], carrier=carrier, field=field,
                                status="readable", value=target) | change)
        task = dict(audit_unit_id="unit", sample_id="sample", rule_id=rule, rule_version="3.0",
                    review_date="2026-12-05", metadata={key:target} if target is not None else {},
                    materials=materials)
        result = decide(task, list(reversed(records)), "bridge-selftest", "trace-selftest")
        validate_semantics("output", result, task=task, expected_artifact_version="bridge-selftest")
        assert (result["label"],result["applicability"]) == (expected,"applicable"),result

    for rule in ("R007","R047"):
        check(rule,"R-7",[{}],"pass")
        check(rule,"R-7",[dict(status="absent", value=None, bbox=None)],"reject")
        check(rule,"R-7",[dict(status="obscured")],"ambiguous")
        check(rule,"R-7",[dict(status="uncertain")],"ambiguous")
        check(rule,"R-7",[dict(carrier="other")],"ambiguous")
        check(rule,None,[dict(value="Q-3")],"ambiguous")
        check(rule,"R-7",[dict(field="document_version" if rule=="R007" else "model")],"ambiguous")
        check(rule,"R-7",[dict(status="absent", value="unexpected")],"ambiguous")
        check(rule,"R-7",[dict(bbox=None)],"pass")
        check(rule,"R-7",[{},dict(value="R-8")],"reject")
    check("R007","a o-1",[dict(value="ＡＯ１")],"pass")
    check("R007","a o-1",[dict(value="A01")],"reject")
    check("R007","HI",[dict(value="H1")],"reject")
    check("R007","AX",[dict(value=" - ")],"ambiguous")
    check("R047","V-2",[dict(value="v-2")],"reject")
    check("R047","V 2",[dict(value="V2")],"reject")
    check("R047","V-2",[dict(value="V-3")],"reject")
    check("R047","V-2",[dict(value="  Ｖ-２  ")],"pass")
    check("R047","V-2",[{},dict(status="uncertain")],"ambiguous")
    check("R047","V-2",[{}],"ambiguous",role="package_photos")
    check("R047","V-2",[],"ambiguous")
    check("R007","AX",[],"ambiguous")
    continuation = dict(carrier="certificate_page")
    check("R047","V-2",[continuation],"pass")
    check("R047","V-2",[{},continuation | dict(value="V-3")],"reject")
    check("R047","V-2",[continuation | dict(status="obscured",value=None)],"ambiguous")
    check("R047","V-2",[continuation | dict(field="model")],"ambiguous")
    check("R047","V-2",[continuation],"ambiguous",role="product_photos")
    check("R047","V-2",[dict(carrier="other",value="V-3")],"ambiguous")
    check("R007","AX",[continuation],"ambiguous")
    for carrier, expected_first in (("certificate_first_page",True),("certificate_page",False),("other",None)):
        record = dict(carrier=carrier,field="document_version",status="readable",value="V-2")
        fact = _version_fact(record,Source(material_id="p",page_index=2))
        assert fact.first is expected_first and fact.identified == (expected_first is not None)
    print("39 synthetic output-schema and semantic checks plus 3 page-identity checks passed")


if __name__ == "__main__":
    _self_test()
