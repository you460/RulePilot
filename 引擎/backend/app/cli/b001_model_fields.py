"""Optional, offline B001 package-field corroboration for whole-order decisions."""
import copy
import re
import unicodedata
from pathlib import Path
from app.protocol.io import loads
from .b001_extract import compact, encloses, enclosing_frame, lines_by_row, normalize, pixels, read_fields
from .model_annotate import MODEL, PROMPT_SHA256, DIGEST, area, intersection, model_row, raster_for, response_for
from .runtime import BuildError, read_bytes, safe_path, sha

HEADER=re.compile(r'(?:外包装(?:商品标签)?|外箱标识|包装资料|包装标签)')
ACTIVE=re.compile(r'记录状态[:.。·．]?有效')
def field_value(line,title):
    return unicodedata.normalize('NFKC',line).strip()[len(title):].lstrip().removeprefix(':').strip()

def supported_page(source,directory,observation,answer):
    material=observation['material']
    ocr=observation['ocr']
    lines=[(compact(t),box) for t,box in lines_by_row(ocr)]
    heads=[box for s,box in lines if HEADER.fullmatch(s)]
    status=[box for s,box in lines if ACTIVE.fullmatch(s)]
    if len(heads)!=1 or len(status)!=1 or any('作废' in s or '说明卡' in s or '附件' in s for s,_ in lines):
        return None,'no_unique_active_package'
    obs_fields=read_fields(ocr)
    target=dict(annotation_id='audit',audit_unit_id='audit',material_id=material['material_id'],page_index=material['page_index'])
    selected={}
    field_boxes=[]
    for name,title in [('model','型号'),('material_number','材料编号')]:
        if answer.get(name,{}).get('state')!='visible':
            return None,'model_not_fully_located'
        row=model_row(target,'ambiguous',name,title,answer)
        box=row['bbox']
        if box[0]>=box[2] or box[1]>=box[3]:return None,'invalid_field_box'
        locals_=obs_fields.get(name,[])
        if len(locals_)!=1:return None,'nonunique_local_field'
        observed=locals_[0]
        share=intersection(box,observed['bbox'])/min(area(box),area(observed['bbox']))
        if share<.55:return None,'field_region_disagrees'
        # Raw characters must agree, including case, punctuation, and internal spaces.
        value=field_value(row['value'],title)
        if unicodedata.normalize('NFKC',observed['text']).strip()==value:
            selected[name]=(value,observed['bbox'])
        field_boxes.extend((box,observed['bbox']))
    if not selected:return None,'no_verbatim_field'
    frame=observation['record_inspection'].get('frame_bbox')
    if not frame:
        raster=raster_for(source,directory,observation)
        found=enclosing_frame(raster,[pixels(box,ocr['width'],ocr['height']) for box in [*field_boxes,*status]]) if raster else None
        frame=normalize(found,ocr['width'],ocr['height']) if found else None
    if not frame or heads[0][3]>frame[1] or not all(encloses(frame,b) for b in [*field_boxes,*status]):
        return None,'no_single_enclosing_label'
    if len(lines)!=4:return None,'other_page_text'
    return (selected,frame,status[0]),'source_confirmed'


def verified_receipt(receipt_file, expected, input_hash):
    raw = read_bytes(safe_path(receipt_file))
    if sha(raw) != expected:
        raise BuildError("model_receipt_digest_mismatch")
    receipt = loads(raw)
    if not isinstance(receipt, dict) or (receipt.get("format"), receipt.get("model"), receipt.get("prompt_sha256")) != (
            "rulepilot-b001-audit-replay-v1", MODEL, PROMPT_SHA256):
        raise BuildError("model_or_prompt_mismatch")
    if receipt.get("input_sha256") != input_hash or not isinstance(receipt.get("page_sha256"), dict):
        raise BuildError("model_receipt_input_mismatch")
    hashes = receipt.get("response_sha256")
    if not isinstance(hashes, dict) or not all(isinstance(x, str) and DIGEST.fullmatch(x)
            for pair in hashes.items() for x in pair):
        raise BuildError("invalid_response_hashes")
    return receipt


def review_package(task, facts, observations, local, job, memo, versions):
    from .infer import evaluate
    config = job["package_replay"]
    receipt = config["receipt"]
    uid = task["audit_unit_id"]
    pages = receipt["page_sha256"].get(uid)
    if not isinstance(pages, dict):
        raise BuildError("missing_material_receipt")
    observed_pages = {}
    for obs in observations:
        m = obs["material"]
        observed_pages.setdefault(m["material_id"], {})[str(m["page_index"])] = obs["sha256"]
    if observed_pages != pages:
        raise BuildError("model_receipt_page_mismatch")

    change = None
    before = local.prediction
    eligible = (before["execution_status"] == "completed" and before["applicability"] == "applicable"
                and before["label"] == "ambiguous"
                and any(m["role"] == "certificate_pages" for m in task["materials"]))
    events = []
    for obs in observations:
        m = obs["material"]
        if m["role"] != "package_photos":
            continue
        ref = dict(material_id=m["material_id"], page_index=m["page_index"])
        material = next(f for f in facts["materials"] if f["source"] == ref)
        labels = [r for r in facts["labels"] if r["record_id"] == m["material_id"]
                  and any((s["material_id"], s["page_index"]) == (m["material_id"], m["page_index"]) for s in r["sources"])]
        permitted = (eligible and material["source_type"] == "photo" and len(labels) == 1
                     and labels[0]["voided"] == "unknown" and not labels[0].get("model_occluded"))
        h = obs["sha256"]
        event = dict(**ref, image_sha256=h, requested=False, reused=False)
        events.append(event)
        if not permitted and config["mode"] == "demand":
            event["basis"] = "local_result_or_scope_sufficient"
            continue
        event["requested"] = True
        if h not in receipt["response_sha256"]:
            event["basis"] = "no_registered_answer"
            continue
        if h not in memo:
            memo[h] = response_for(Path(config["answers"]), receipt["response_sha256"], h)
        else:
            event["reused"] = True
        answer, request_id = memo[h]
        event.update(request_id=request_id, response_sha256=receipt["response_sha256"][h])
        if not permitted:
            event["basis"] = "retained_local_result"
            continue
        if any(not isinstance(answer.get(name), dict) for name in ("model", "material_number")):
            raise BuildError("invalid_model_schema")
        reading, event["basis"] = supported_page(Path(job["input"]), Path(job["output_root"]), obs, answer)
        if reading is None:
            continue
        selected, frame, status_box = reading
        if change is None:
            change = copy.deepcopy(facts)
        label = next(r for r in change["labels"] if r["record_id"] == labels[0]["record_id"])
        page = next(f for f in change["materials"] if f["source"] == ref)
        label.update(voided="no", scope_complete=False, sources=[dict(ref, bbox=frame)])
        label["field_sources"]["voided"] = [dict(ref, bbox=status_box)]
        page["content_kind"] = "package"
        for name in ("model", "material_number"):
            label[name] = dict(value=None, status="unknown")
            label["field_sources"].pop(name, None)
        for name, (value, box) in selected.items():
            label[name] = dict(value=value, status="value")
            label["field_sources"][name] = [dict(ref, bbox=box)]
        event["submitted_fields"] = selected

    if change is not None:
        report = evaluate(task, change, versions, before["trace_id"])
        supported = {"label_model_mismatch", "label_number_format", "cross_material_number_mismatch"}
        if (report.prediction["execution_status"] == "completed" and report.prediction["label"] == "reject"
                and any(f.outcome == "reject" and f.code in supported for f in report.findings)):
            return report, change, events
    return local, facts, events
