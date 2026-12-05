"""R007 single-field extraction for closed, visibly identified packaging faces."""
from pathlib import Path
import re

from app.protocol.validation import validate_semantics
from app.rules.advanced_f02 import Observation, evaluate
from app.rules.b001_normalization import normalize_model
from app.security.path_policy import PathPolicy, PathPolicyError, authorize_input, open_input
from .annotation_lines import masked_region, page_box
from .b001_extract import (ExtractionFailure, encloses, enclosing_frame, filled_package_face,
                           lines_by_row, normalize, pixel_rows, pixels, recognize)
from .runtime import MAX_BYTES, sha


FIELD = re.compile(r"^\s*型\s*号(?:\s*[:：]\s*|\s+|$)(.*)$")


def model_lines(ocr):
    return [(m[1].strip(), box) for raw, box in lines_by_row(ocr) if (m := FIELD.match(raw))]


def inspect_page(data, material, log):
    source = {k: material[k] for k in ("material_id", "page_index")}
    ocr = recognize(data, material)
    rows = pixel_rows(ocr)
    log["ocr"] = ocr
    w, h = ocr["width"], ocr["height"]

    def fact(basis, target="对象未确认", visibility="unknown", box=None, models=()):
        log["basis"] = basis
        ref = dict(source, bbox=normalize(box, w, h)) if box else source
        return Observation(source=ref, target=target, visibility=visibility, models=list(models))

    captions = [pixels(box, w, h) for raw, box in lines_by_row(ocr)
                if re.sub(r"\s+", "", raw).upper() in {"外包装", "OUTERPACKAGE"}]
    if len(captions) != 1:
        return fact("package_caption_unconfirmed")
    face, _ = filled_package_face(rows, captions[0])
    face = face or enclosing_frame(rows, captions)
    if not face:
        return fact("package_boundary_unconfirmed")
    log.update(package_px=face, caption_px=captions[0])
    matches = [(v, pixels(b, w, h)) for v, b in model_lines(ocr) if encloses(face, pixels(b, w, h))]
    if not matches and 4*w*h <= 8_000_000:
        enlarged = recognize(data, material, [0, 0, w, h])
        log["enlarged_ocr"] = enlarged
        matches = [(v, pixels(b, w, h)) for v, b in model_lines(enlarged) if encloses(face, pixels(b, w, h))]
    if len(matches) != 1:
        return fact("model_field_not_uniquely_located", box=face)
    value, box = matches[0]
    frame = enclosing_frame(rows, [box])
    if not frame or not encloses(face, frame) or frame == face:
        return fact("model_region_not_bounded", "包装型号", "partial", box)
    mask = masked_region(rows, box, frame)
    if mask:
        log["field_frame_px"] = frame
        return fact("opaque_patch_after_field", "包装型号", "unreadable", mask)
    left, top, right, bottom = frame
    crop_box = [max(0, left-4), max(0, top-4), min(w, right+4), min(h, bottom+4)]
    crop = recognize(data, material, crop_box)
    log.update(field_frame_px=frame, crop_px=crop_box, crop_ocr=crop)
    second = model_lines(crop)
    if len(second) != 1:
        return fact("crop_field_unconfirmed", "包装型号", "partial", frame)
    local_value, local_bbox = second[0]
    local = page_box(local_bbox, crop_box)
    if not value and not local_value:
        # The crop is a field-only transcription. Bind it to the page key by
        # verifying that every other interior pixel is clear on the original.
        x0, y0, x1, y1 = box
        band = rows[top+4:bottom-4]
        if (len(list(lines_by_row(crop))) == 1 and x1 < right-(y1-y0) and
                all(all(p >= 245 for p in (
                    row[left+4:right-4] if y < y0-2 or y >= y1+2
                    else row[left+4:max(left+4,x0-2)] + row[x1+2:right-4]))
                    for y, row in enumerate(band, top+4))):
            return fact("bounded_blank_value_after_key", "包装型号", "complete", frame)
        return fact("blank_region_unconfirmed", "包装型号", "partial", frame)
    if min(box[2], local[2]) <= max(box[0], local[0]) or min(box[3], local[3]) <= max(box[1], local[1]):
        return fact("field_locations_disagree", "包装型号", "partial", frame)
    if normalize_model(value) != normalize_model(local_value):
        return fact("field_reads_disagree", "包装型号", "unreadable", frame)
    mask = masked_region(rows, local, frame)
    if mask:
        return fact("opaque_patch_after_field", "包装型号", "unreadable", mask)
    # Only a clean, closed one-line value region supports absence. A missed
    # OCR row, unexplained ink, or a clipped right edge cannot certify it.
    x = max(box[2], local[2]) + 2
    band = rows[top+4:bottom-4]
    if not band or right-4-x < local[3]-local[1] or any(min(row[x:right-4]) < 245 for row in band):
        return fact("value_region_not_clear", "包装型号", "partial", frame)
    if not normalize_model(value):
        return fact("model_reading_unconfirmed", "包装型号", "unreadable", local)
    return fact("same_model_in_page_and_field_crop", "包装型号", "complete", local, [value])


def prediction(task, facts, artifact_version, trace_id):
    row = {k: task[k] for k in ("audit_unit_id", "rule_id", "rule_version")}
    evaluator = evaluate
    if task["rule_id"] == "R025":
        from app.rules.r025 import evaluate as evaluator
    if task["rule_id"] == "R027":
        from app.rules.r027 import evaluate as evaluator
    if task["rule_id"] == "R028":
        from app.rules.r028 import evaluate as evaluator
    if task["rule_id"] == "R029":
        from app.rules.r029 import evaluate as evaluator
    if task["rule_id"] == "R030":
        from app.rules.r030 import evaluate as evaluator
    if task["rule_id"] == "R019":
        from app.rules.r019 import evaluate as evaluator
    if task["rule_id"] == "R037":
        from app.rules.r037 import evaluate as evaluator
    if task["rule_id"] == "R038":
        from app.rules.r038 import evaluate as evaluator
    if task["rule_id"] == "R039":
        from app.rules.r039 import evaluate as evaluator
    if task["rule_id"] == "R040":
        from app.rules.r040 import evaluate as evaluator
    if task["rule_id"] == "R042":
        from app.rules.r042 import evaluate as evaluator
    if task["rule_id"] == "R043":
        from app.rules.r043 import evaluate as evaluator
    if task["rule_id"] == "R045":
        from app.rules.r045 import evaluate as evaluator
    if task["rule_id"] == "R047":
        from app.rules.r047 import evaluate as evaluator
    if task["rule_id"] == "R044":
        from app.rules.r044 import evaluate as evaluator
    if task["rule_id"] == "R046":
        from app.rules.r046 import evaluate as evaluator
    if task["rule_id"] == "R055":
        from app.rules.r055 import evaluate as evaluator
    if task["rule_id"] == "R056":
        from app.rules.r056 import evaluate as evaluator
    if task["rule_id"] == "R057":
        from app.rules.r057 import evaluate as evaluator
    if task["rule_id"] == "R058":
        from app.rules.r058 import evaluate as evaluator
    if task["rule_id"] == "R059":
        from app.rules.r059 import evaluate as evaluator
    if task["rule_id"] == "R049":
        from app.rules.r049 import evaluate as evaluator
    if task["rule_id"] == "R053":
        from app.rules.r053 import evaluate as evaluator
    if task["rule_id"] == "R054":
        from app.rules.r054 import evaluate as evaluator
    if task["rule_id"] == "R051":
        from app.rules.r051 import evaluate as evaluator
    if task["rule_id"] == "R052":
        from app.rules.r052 import evaluate as evaluator
    if task["rule_id"] == "R031":
        from app.rules.r031 import evaluate as evaluator
    if task["rule_id"] == "R032":
        from app.rules.r032 import evaluate as evaluator
    if task["rule_id"] == "R033":
        from app.rules.r033 import evaluate as evaluator
    if task["rule_id"] == "R034":
        from app.rules.r034 import evaluate as evaluator
    if task["rule_id"] == "R036":
        from app.rules.r036 import evaluate as evaluator
    if task["rule_id"] == "R020":
        from app.rules.r020 import evaluate as evaluator
    if task["rule_id"] == "R018":
        from app.rules.r018 import evaluate as evaluator
    if task["rule_id"] == "R017":
        from app.rules.r017 import evaluate as evaluator
    if task["rule_id"] == "R016":
        from app.rules.r016 import evaluate as evaluator
    if task["rule_id"] == "R009":
        from app.rules.r009 import evaluate as evaluator
    if task["rule_id"] == "R011":
        from app.rules.r011 import evaluate as evaluator
    if task["rule_id"] == "R012":
        from app.rules.r012 import evaluate as evaluator
    if task["rule_id"] == "R001":
        from app.rules.r001 import evaluate as evaluator
    if task["rule_id"] == "R004":
        from app.rules.r004 import evaluate as evaluator
    if task["rule_id"] == "R002":
        from app.rules.r002 import evaluate as evaluator
    if task["rule_id"] == "R006":
        from app.rules.r006 import evaluate as evaluator
    if task["rule_id"] == "R003":
        from app.rules.r003 import evaluate as evaluator
    if task["rule_id"] == "R010":
        from app.rules.r010 import evaluate as evaluator
    if task["rule_id"] == "R013":
        from app.rules.r013 import evaluate as evaluator
    if task["rule_id"] == "R015":
        from app.rules.r015 import evaluate as evaluator
    if task["rule_id"] == "R014":
        from app.rules.r014 import evaluate as evaluator
    if task["rule_id"] == "R022":
        from app.rules.r022 import evaluate as evaluator
    if task["rule_id"] == "R023":
        from app.rules.r023 import evaluate as evaluator
    if task["rule_id"] == "R024":
        from app.rules.r024 import evaluate as evaluator
    if task["rule_id"] == "R021":
        from app.rules.r021 import evaluate as evaluator
    if task["rule_id"] == "R060":
        from app.rules.r060 import evaluate as evaluator
    if task["rule_id"] == "R050":
        from app.rules.r050 import evaluate as evaluator
    if task["rule_id"] == "R048":
        from app.rules.r048 import evaluate as evaluator
    if task["rule_id"] == "R041":
        from app.rules.r041 import evaluate as evaluator
    if task["rule_id"] == "R035":
        from app.rules.r035 import evaluate as evaluator
    if task["rule_id"] == "R026":
        from app.rules.r026 import evaluate as evaluator
    if task["rule_id"] == "R005":
        from app.rules.r005 import evaluate as evaluator
    return dict(row, **evaluator(task, facts), execution_status="completed",
                artifact_version=artifact_version, trace_id=trace_id, cost_units=None)


def inspect_task(task, job, trace, artifact_version):
    reader = inspect_page
    if task["rule_id"] in {"R025", "R028"}:
        if task["rule_id"] == "R025":
            from app.rules.r025 import condition
        else:
            from app.rules.r028 import condition
        if condition(task["metadata"]) is not None:
            trace["facts"] = []
            return prediction(task, [], artifact_version, trace["trace_id"])
    if task["rule_id"] in {"R037", "R038", "R039"}:
        from .f07_units import inspect_page as reader
    if task["rule_id"] in {"R040", "R042"}:
        from .f07_parts import inspect_page as reader
    if task["rule_id"] in {"R043", "R045", "R047"}:
        from .f08_fields import inspect_page as reader
    if task["rule_id"] in {"R044", "R046"}:
        from .f08_status import inspect_page as reader
    if task["rule_id"] in {"R055", "R056", "R059"}:
        if task["rule_id"] == "R055":
            from app.rules.r055 import condition
        elif task["rule_id"] == "R056":
            from app.rules.r056 import condition
        else:
            from app.rules.r059 import condition
        if condition(task["metadata"]) is not None:
            trace["facts"] = []
            return prediction(task, [], artifact_version, trace["trace_id"])
    if task["rule_id"] in {"R055", "R056", "R058"}:
        from .f10_condition import inspect_page as reader
    if task["rule_id"] in {"R057", "R059"}:
        from .f10_boundary import inspect_page as reader
    if task["rule_id"] in {"R049", "R053", "R054"}:
        from .f09_identity import inspect_page as reader
    if task["rule_id"] in {"R051", "R052"}:
        from .f09_spec import inspect_page as reader
    if task["rule_id"] in {"R031", "R032", "R036"}:
        from .f06_warn import inspect_page as reader
    if task["rule_id"] in {"R033", "R034"}:
        if task["rule_id"] == "R034":
            from app.rules.r034 import condition
            if condition(task["metadata"]) is not None:
                trace["facts"] = []
                return prediction(task, [], artifact_version, trace["trace_id"])
        from .f06_steps import inspect_page as reader
    if task["rule_id"] in {"R025","R027","R029"}:
        from .f05_shapes import inspect_page as reader
    if task["rule_id"] in {"R028","R030"}:
        from .f05_measure import inspect_page as reader
    if task["rule_id"] in {"R019", "R020"}:
        from .f04_faces import inspect_page as reader
    if task["rule_id"] == "R018":
        from .r018 import inspect_page as reader
    if task["rule_id"] == "R017":
        from .r017 import inspect_page as reader
    if task["rule_id"] == "R016":
        from .r016 import inspect_page as reader
    if task["rule_id"] in {"R009","R011","R012"}:
        trace["identity_context"] = dict(task["metadata"])
        if task["rule_id"] == "R009":
            from app.rules.r009 import condition
            if condition(task["metadata"]):
                trace["facts"] = []
                return prediction(task, [], artifact_version, trace["trace_id"])
        from .f02_identity import inspect_page as reader
    if task["rule_id"] in {"R001","R004"}:
        trace["boundary_context"] = {k: task["metadata"].get(k) for k in ("scenario","material_context")}
        scenario = task["metadata"].get("scenario")
        flag = "has_outer_package" if task["rule_id"] == "R001" else "uses_tag"
        if not isinstance(scenario,dict) or scenario.get(flag) is not True:
            trace["facts"] = []
            return prediction(task, [], artifact_version, trace["trace_id"])
        if task["rule_id"] == "R001":
            from .f01_boundary import inspect_front as reader
        else:
            from .f01_boundary import inspect_tag as reader
    if task["rule_id"] in {"R002","R006"}:
        trace["view_context"] = {k: task["metadata"].get(k) for k in ("required_faces","material_context")}
        from .f01_views import inspect_page as reader
    if task["rule_id"] == "R003":
        trace["page_context"] = {k: task["metadata"].get(k) for k in ("expected_page_count", "material_context")}
        from .r003 import inspect_page as reader
    if task["rule_id"] == "R008":
        from .r008 import inspect_page as reader
    if task["rule_id"] == "R010":
        from .r010 import inspect_page as reader
    if task["rule_id"] == "R013":
        from .r013 import inspect_page as reader
    if task["rule_id"] == "R015":
        from .r015 import inspect_page as reader
    if task["rule_id"] == "R014":
        from .r014 import inspect_page as reader
    if task["rule_id"] == "R022":
        from .f04_geometry import inspect_carrier as reader
    if task["rule_id"] == "R023":
        from .r021 import inspect_page as reader
    if task["rule_id"] == "R024":
        from .f04_geometry import inspect_badge as reader
    if task["rule_id"] == "R021":
        from .r021 import inspect_page as reader
    if task["rule_id"] == "R060":
        scenario = task["metadata"].get("scenario")
        practice = scenario.get("is_practice_box") if isinstance(scenario,dict) else None
        trace["placement_context"] = {"scenario.is_practice_box": practice,
                                      "package_longest_edge_mm": task["metadata"].get("package_longest_edge_mm")}
        if practice is not True:
            trace["facts"] = []
            return prediction(task, [], artifact_version, trace["trace_id"])
        from .r060 import inspect_page as reader
    if task["rule_id"] == "R050":
        from .r050 import inspect_page as reader
    if task["rule_id"] == "R048":
        trace["date_context"] = {"review_date": task["review_date"],
                                 "metadata.withdrawal_date": task["metadata"].get("withdrawal_date")}
        from .r048 import inspect_page as reader
    if task["rule_id"] == "R041":
        from .r041 import inspect_page as reader
    if task["rule_id"] == "R035":
        from .r035 import inspect_page as reader
    if task["rule_id"] == "R026":
        from .r026 import inspect_page as reader
    if task["rule_id"] == "R005":
        from .r005 import inspect_page as reader
    if task["rule_id"] in {"R022","R023","R024"}:
        trace["geometry_context"] = dict(task["metadata"])
    facts = []
    for material in task["materials"]:
        log = {"material": material}
        trace["observations"].append(log)
        name = material["relative_path"]
        try:
            with PathPolicy(Path(job["input"]).parent, job["output_root"], [name], MAX_BYTES, MAX_BYTES) as policy:
                with authorize_input(policy, name) as token, open_input(token) as stream:
                    data = stream.read()
        except (OSError, PathPolicyError) as exc:
            raise ExtractionFailure("material_access_error", material) from exc
        log["sha256"] = sha(data)
        if material["media_type"] not in ("image/png", "image/jpeg"):
            raise ExtractionFailure("unsupported_material_format", material)
        facts.append(reader(data, material, log))
    trace["facts"] = [f.model_dump(exclude_none=True) for f in facts]
    return prediction(task, facts, artifact_version, trace["trace_id"])


def readiness(artifact_version, rule="R007"):
    material = dict(material_id="probe", page_index=1, role="package_photos",
                    relative_path="probe.png", media_type="image/png")
    task = dict(audit_unit_id="r007-probe", sample_id="probe", rule_id=rule, rule_version="3.0",
                review_date="2026-01-01", metadata={"declared_model": "A-O"}, materials=[material])
    target = "包装型号"
    if rule == "R008":
        target = "套装外包装组件型号列表"
        task["metadata"] = {"declared_component_models": ["A-O"]}
    for value, expected in (("ao", "pass"), ("A0", "reject")):
        obs = Observation(source=dict(material_id="probe", page_index=1), target=target,
                          visibility="complete", models=[value])
        row = prediction(task, [obs], artifact_version, "readiness")
        row["latency_ms"] = 0
        validate_semantics("output", row, task=task, expected_artifact_version=artifact_version)
        if row["label"] != expected:
            raise ValueError(f"{rule} executor readiness failed")
