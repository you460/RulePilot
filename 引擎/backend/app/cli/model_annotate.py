"""Offline B001 model-field candidate. The standard annotate command remains independent."""
import argparse
import io
import re
from pathlib import Path
from time import perf_counter
import unicodedata
from uuid import uuid4

from app.protocol.errors import ProtocolError
from app.protocol.io import dumps, loads, write_jsonl
from app.protocol.validation import validate_semantics
from app.security.path_policy import PathPolicy, authorize_input, open_input
from .annotate import KEYS, resolve_target, validate_row
from .annotation_lines import printed_ink_box, text_parts
from .b001_extract import ExtractionFailure, normalize, pixel_rows, pixels, read_fields, recognize
from .infer import verified_batch, write_result
from .runtime import ARTIFACT_KEYS, BuildError, MAX_BYTES, read_bytes, safe_path, sha


MODEL = "qwen3.6-plus"
PROMPT_SHA256 = "2c7765ea93e518d96dd80517c5c0b0a38e9cd695da10f75d7a80f35905520051"
FORMAT = "rulepilot-b001-field-replay-v1"
DIGEST = re.compile(r"[a-f0-9]{64}")


def receipt_for(path, digest, input_file, targets_file):
    data = read_bytes(safe_path(path))
    if sha(data) != digest:
        raise BuildError("model_receipt_digest_mismatch")
    receipt = loads(data)
    if not isinstance(receipt, dict) or (receipt.get("format"), receipt.get("model"), receipt.get("prompt_sha256")) != (FORMAT, MODEL, PROMPT_SHA256):
        raise BuildError("model_or_prompt_mismatch")
    if (receipt.get("input_sha256"), receipt.get("targets_sha256")) != (sha(read_bytes(safe_path(input_file))), sha(read_bytes(safe_path(targets_file)))):
        raise BuildError("model_receipt_input_mismatch")
    if not isinstance(receipt.get("page_sha256"), dict):
        raise BuildError("missing_material_receipt")
    hashes = receipt.get("response_sha256")
    if not isinstance(hashes, dict) or not all(
        isinstance(k, str) and isinstance(v, str) and DIGEST.fullmatch(k) and DIGEST.fullmatch(v)
        for k,v in hashes.items()
    ):
        raise BuildError("invalid_response_hashes")
    return receipt


def response_for(folder, hashes, image_hash):
    if image_hash not in hashes:
        raise BuildError("model_response_unavailable")
    try:
        data = read_bytes(folder / (image_hash + ".json"))
    except FileNotFoundError as exc:
        raise BuildError("model_response_unavailable") from exc
    if sha(data) != hashes[image_hash]:
        raise BuildError("response_digest_mismatch")
    raw = loads(data)
    if not isinstance(raw, dict) or raw.get("sha256") != image_hash:
        raise BuildError("response_image_mismatch")
    reply = raw.get("answer")
    if not isinstance(reply, dict):
        raise BuildError("model_response_unavailable")
    if reply.get("model") != MODEL:
        raise BuildError("response_model_mismatch")
    try:
        choice, = reply["choices"]
        if choice["finish_reason"] != "stop" or not isinstance(reply["id"], str) or not reply["id"]:
            raise ValueError("incomplete response")
        answer = loads(choice["message"]["content"].encode("utf8"))
        if not isinstance(answer, dict):
            raise ValueError("answer is not an object")
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise BuildError("model_response_unreadable") from exc
    return answer, reply["id"]


def field_name(target):
    text = re.sub(r"\s+", "", target["target"])
    names = re.findall(r"(材料编号|型号)(?:的)?完整(?:文本)?行", text)
    if len(names) != 1 or "不含字段名" in text or "不包含字段名" in text:
        raise BuildError("unsupported_annotation_target")
    return ("model" if names[0] == "型号" else "material_number"), names[0]


def model_row(target, label, field, title, answer):
    item = answer.get(field)
    if not isinstance(item, dict) or item.get("state") not in ("visible", "occluded"):
        raise BuildError("model_field_unlocated")
    box = item.get("box")
    if not isinstance(box, list) or len(box) != 4 or not all(type(n) in (float, int) and 0 <= n <= 1000 for n in box):
        raise BuildError("invalid_model_field_box")
    value = item.get("line")
    if item["state"] == "occluded":
        if value is not None:
            raise BuildError("occluded_field_contains_value")
        status = "unreadable"
    else:
        if not isinstance(value, str) or "\n" in value or "\r" in value:
            raise BuildError("model_field_value_invalid")
        line = unicodedata.normalize("NFKC", value).strip()
        if not line.startswith(title):
            raise BuildError("model_field_title_mismatch")
        suffix = line[len(title):].lstrip().removeprefix(":").strip()
        if not suffix:
            raise BuildError("model_field_empty")
        status = "invalid_value" if field == "material_number" and not re.fullmatch(r"QLAB-[0-9]{6}", suffix) else "value"
    return dict(**{k:target[k] for k in KEYS}, label=label, value=value, status=status, bbox=[n / 1000 for n in box])


def area(box):
    return (box[2] - box[0]) * (box[3] - box[1])


def intersection(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


def nearby(model_box, local_box):
    left, top, right, bottom = model_box
    cx, cy = (local_box[0] + local_box[2]) / 2, (local_box[1] + local_box[3]) / 2
    return (left < cx < right and top < cy < bottom
            and intersection(model_box, local_box) >= .5 * min(area(model_box), area(local_box)))


def refine(row, observation, field, title, raster):
    """A local reading can change only the selected field's coordinates."""
    if row["value"] is None:
        return
    def same(value):
        return isinstance(value, str) and unicodedata.normalize("NFKC", value).strip() == unicodedata.normalize("NFKC", row["value"]).strip()
    boxes = []
    line = observation.get("annotation_lines", {}).get(field, {})
    if same(line.get("value")) and nearby(row["bbox"], line["bbox"]):
        boxes.append(line["bbox"])
    ocr = observation.get("ocr")
    if ocr:
        width, height = ocr["width"], ocr["height"]
        for entry in read_fields(ocr).get(field, []):
            if not nearby(row["bbox"], entry["bbox"]):
                continue
            parts = text_parts(ocr, entry, title)
            if parts and same("".join(parts)):
                bitmap = raster()
                if bitmap is None:
                    continue
                box = printed_ink_box(bitmap, pixels(entry["bbox"],width,height), [0,0,width,height])
                boxes.append(normalize(box,width,height))
    if boxes:
        first = boxes[0]
        for other in boxes[1:]:
            overlap = intersection(first, other)
            if overlap < .5 * (area(first) + area(other) - overlap):
                return
        row["bbox"] = first


def raster_for(source, output_dir, observed):
    material = observed["material"]
    name = material["relative_path"]
    with PathPolicy(source.parent, output_dir, [name], MAX_BYTES, MAX_BYTES) as policy:
        with authorize_input(policy, name) as token, open_input(token) as stream:
            data = stream.read()
    if sha(data) != observed["sha256"]:
        raise BuildError("image_changed_during_calibration")
    try:
        decoded = recognize(data, material)
    except ExtractionFailure:
        return None
    ocr = observed["ocr"]
    if (decoded["width"], decoded["height"]) != (ocr["width"],ocr["height"]):
        raise BuildError("raster_dimensions_changed")
    return pixel_rows(decoded)


def generic_package_field(target):
    # A request for an attachment or another source on the same page is a different task.
    text = re.sub(r"\s+", "", target["target"])
    return bool(re.fullmatch(
        r"提取(?:指定材料中的)?(?:型号|材料编号)(?:的)?完整(?:文本)?行[，,]包含字段名[。.]?"
        r"(?:不可读时value=null[，,]框选该行或其遮挡区域[。.]?)?", text
    ))


def annotate(args, *, allow_local=False):
    started = perf_counter()
    folder = safe_path(args.answers)
    receipt = receipt_for(args.receipt, args.receipt_sha256, args.input, args.targets)
    output_dir = safe_path(Path(args.out).absolute().parent)
    if not folder.is_dir() or output_dir.is_relative_to(folder) or folder.is_relative_to(output_dir):
        raise BuildError("answers_and_output_must_be_independent")
    source, directory, output, tasks, targets, predictions, trace = verified_batch(args.input, args.artifacts, args.out, args.targets)
    if (trace["input_sha256"], trace["targets_sha256"]) != (receipt["input_sha256"], receipt["targets_sha256"]):
        raise BuildError("model_receipt_input_mismatch")
    tasks = {t["audit_unit_id"]:t for t in tasks}
    records = {t["audit_unit_id"]:t for t in trace["records"]}
    audits = {p["audit_unit_id"]:p for p in predictions}
    for uid, audit in audits.items():
        task = tasks[uid]
        key = ARTIFACT_KEYS[task["rule_id"],task["rule_version"]]
        validate_semantics("output",audit,task=task,expected_artifact_version=trace["artifact_versions"][key])
        records[uid]["prediction"] = audit
    rows, failures, used, fallbacks = [], [], [], []
    cache = {}
    for target in targets:
        uid = target["audit_unit_id"]
        task = tasks.get(uid)
        audit = audits.get(uid)
        try:
            if allow_local and not generic_package_field(target):
                raise BuildError("unsupported_annotation_target")
            if not task or task["rule_id"] != "B001":
                raise BuildError("unsupported_annotation_target")
            audit = audits.get(uid)
            if not audit or audit["execution_status"] != "completed" or audit["label"] is None:
                raise BuildError("audit_not_completed")
            field, title = field_name(target)
            mats = [m for m in task["materials"] if (m["material_id"],m["page_index"]) == (target["material_id"],target["page_index"])]
            if len(mats) != 1 or mats[0]["role"] != "package_photos":
                raise BuildError("target_package_page_not_found")
            seen = [obs for obs in records[uid]["observations"] if obs.get("material") == mats[0]]
            if len(seen) != 1 or not DIGEST.fullmatch(seen[0].get("sha256","")):
                raise BuildError("target_observation_not_unique")
            obs = seen[0]
            digest = obs["sha256"]
            unit_pages = receipt["page_sha256"].get(uid)
            pages = unit_pages.get(target["material_id"]) if isinstance(unit_pages, dict) else None
            if not isinstance(pages,dict) or pages.get(str(target["page_index"])) != digest:
                raise BuildError("material_page_digest_mismatch")
            if digest not in cache:
                cache[digest] = response_for(folder, receipt["response_sha256"], digest)
            answer, request_id = cache[digest]
            row = model_row(target,audit["label"],field,title,answer)
            validate_row(row,task,target)
            raw_box = row["bbox"]
            if not getattr(args,"raw_boxes",False):
                refine(row,obs,field,title,lambda: raster_for(source,directory,obs))
                validate_row(row,task,target)
            used.append(dict(annotation_id=target["annotation_id"],image_sha256=digest,response_sha256=receipt["response_sha256"][digest],
                             request_id=request_id,model_bbox=raw_box,output_bbox=row["bbox"]))
            rows.append(row)
        except (BuildError, ProtocolError) as exc:
            code = getattr(exc, "code", "invalid_model_field_output")
            if not allow_local:
                failures.append(dict(**{k:target[k] for k in KEYS},error=code))
                continue
            # A supplied file with the wrong bytes, model or page must stop the batch.
            # A genuinely absent file or absent field supplies no evidence for that target.
            missing = (code == "model_response_unavailable" and (
                digest not in receipt["response_sha256"] or isinstance(exc.__cause__, FileNotFoundError)))
            if not missing and code not in {"unsupported_annotation_target", "target_package_page_not_found",
                                            "audit_not_completed", "model_field_unlocated"}:
                raise
            fallback = dict(annotation_id=target["annotation_id"], model_reason=code)
            try:
                row = resolve_target(target,task,records.get(uid,{}),audit)
                validate_row(row,task,target)
            except (BuildError, ProtocolError) as local_error:
                local_code = getattr(local_error, "code", "invalid_local_output")
                failures.append(dict(**{k:target[k] for k in KEYS},error=local_code))
                fallback["result"] = local_code
            else:
                rows.append(row)
                fallback["result"] = "local_row"
            fallbacks.append(fallback)
    trace["target_failures"] = failures
    trace["model_annotations"] = dict(format=FORMAT,model=MODEL,prompt_sha256=PROMPT_SHA256,
        receipt_sha256=args.receipt_sha256,code_sha256=sha(read_bytes(Path(__file__))),live_calls=0,
        calibrated=not getattr(args,"raw_boxes",False),fallbacks=fallbacks,elapsed_seconds=perf_counter()-started,targets=used)
    trace_name = output.name + "." + uuid4().hex + ".trace.json"
    stream = io.BytesIO()
    write_jsonl(stream,rows,check=lambda row,line: None)
    with PathPolicy(source.parent,directory,(),MAX_BYTES,MAX_BYTES) as policy:
        write_result(policy,trace_name,dumps(trace))
        write_result(policy,output.name,stream.getvalue())
    return dict(annotations=len(rows),errors=len(failures),trace=str(directory/trace_name))


def main():
    parser = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    for option in ("input","targets","artifacts","answers","receipt","receipt-sha256","out"):
        parser.add_argument("--"+option,required=True)
    parser.add_argument("--raw-boxes",action="store_true",help="Use the original model coordinates for comparison")
    args = parser.parse_args()
    try:
        result = annotate(args)
    except (BuildError,ValueError,OSError) as exc:
        print(dumps(dict(error=getattr(exc,"code","invalid_replay_input"))).decode("utf8"))
        return 1
    print(dumps(result).decode("utf8"))
    return int(bool(result["errors"]))


if __name__ == "__main__":
    raise SystemExit(main())
