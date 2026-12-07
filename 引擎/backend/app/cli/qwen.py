"""Extract source-bound visual facts using Qwen or a saved response."""
import hashlib
import json
from pathlib import Path

from .b001_extract import ExtractionFailure
from .runtime import read_bytes
from app.rules.advanced_f02 import Observation
from app.rules.b001_facts import Source
from app.rules.b001_normalization import normalize_model, normalize_text
from app.rules.f08_fields import Entry, FieldsPage

from .qwen_gateway import cache_name, prompt_for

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


def visual_fact(raw, rule, material, log, job):
    field = "model" if rule == "R007" else "document_version"
    digest = hashlib.sha256(raw).hexdigest()
    model = job["vision_model"]
    filename = cache_name(model, prompt_for(rule), digest)
    for mode, root in (("loopback" if job.get("qwen_local_port") else "live", job.get("qwen_spool")), ("replay", job.get("qwen_cache"))):
        if root and (Path(root) / filename).is_file():
            record = json.loads(read_bytes(Path(root) / filename))
            break
    else:
        raise ExtractionFailure("vision_response_unavailable", material)
    if record["image_sha256"] != digest or record["model"] != model:
        raise ExtractionFailure("vision_cache_mismatch", material)
    if "error" in record:
        log["gateway_failure"] = record["error"]
        raise ExtractionFailure("vision_gateway_failed", material)
    response = record["response"]
    choice = response["choices"][0]
    if choice["finish_reason"] != "stop":
        raise ValueError("Incomplete model answer")
    answer = json.loads(choice["message"]["content"])
    if isinstance(answer,list) and len(answer)==1:
        answer=answer[0]
    log["vision"] = dict(model=model, mode=mode, cache_key=filename[:-5], request_id=response.get("id"),
                         usage=response.get("usage"), answer=answer)
    if rule == "R039":
        from .height_review import confirmed_page
        return confirmed_page(raw, material, answer, response, model, log)
    if rule == "R055":
        from .qwen_warning import charging_page
        source = Source(material_id=material["material_id"], page_index=material["page_index"])
        return charging_page(answer, source, raw, material, log)
    if rule == "R031":
        from .qwen_warning import parse
        source = Source(material_id=material["material_id"], page_index=material["page_index"])
        return parse(answer, source)
    if rule == "R049":
        from .qwen_identity import parse, verify_number
        source = Source(material_id=material["material_id"], page_index=material["page_index"])
        return verify_number(parse(answer, source, digest), raw, material, log)
    if rule in ("R003", "R045"):
        from .qwen_document import parse
        source = Source(material_id=material["material_id"], page_index=material["page_index"])
        return parse(rule, answer, source)
    carrier,status,value,box = (answer[k] for k in ("carrier","status","value","box"))
    if carrier not in {"outer_package","certificate_first_page","certificate_page","other"} or status not in {"readable","absent","obscured","uncertain"}:
        raise ValueError("Invalid evidence category")
    if (status=="readable" and (not isinstance(value,str) or not value.strip())) or (status!="readable" and value is not None):
        raise ValueError("Invalid evidence value")
    if box is not None:
        if len(box)!=4 or not all(type(n) in (float,int) and 0<=n<=1000 for n in box) or not (box[0]<box[2] and box[1]<box[3]):
            raise ValueError("Invalid model coordinates")
        box=[n/1000 for n in box]
    source = Source(material_id=material["material_id"], page_index=material["page_index"], bbox=box)
    if rule == "R014":
        from app.rules.r014 import BatchField
        name = answer.get("field_name")
        readable = (isinstance(name, str) and name.strip(" ：:") == "批次号"
                    and status == "readable" and carrier == "outer_package")
        return BatchField(source=source, value=value if readable else None,
                          basis="外包装批次号字段可读。" if readable else "未确认可完整读取的外包装批次号。")
    fact = dict(field=field, carrier=carrier, status=status, value=value)
    return _model_fact(fact, source) if field == "model" else _version_fact(fact, source)
