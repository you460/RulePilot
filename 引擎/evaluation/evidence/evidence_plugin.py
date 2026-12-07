"""Check explicit printed numeric fields against OCR of the cited page and region."""
import base64
import hashlib
import json
import math
import os
from pathlib import Path
import re
import struct
import subprocess

from contracts import bbox_ok, input_errors, nonempty

MANIFEST = json.loads(Path(__file__).with_name("manifest.json").read_bytes())
SCRIPT = Path(__file__).resolve().parents[2] / "backend/app/cli/windows_ocr.ps1"
FIELD = re.compile(r"\s*(编\s*号|批\s*号|CODE|LOT)\s*[:：]\s*([0-9]{4,12})\s*")


def field(text):
    match = FIELD.fullmatch(text) if isinstance(text,str) else None
    return ("".join(match[1].split()),match[2]) if match else None


def observe(data, box):
    x,y,r,b = box
    exe = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run([str(exe),"-NoProfile","-NonInteractive","-File",str(SCRIPT),
                             *map(str,(x,y,r-x,b-y))],input=data,capture_output=True,check=True,timeout=25)
    ocr = json.loads(result.stdout.decode("utf-8"))
    if (ocr["width"],ocr["height"]) != (2*(r-x),2*(b-y)):
        raise ValueError("unexpected crop scale")
    lines = []
    for line in ocr["lines"]:
        rects = [word["rect"] for word in line["words"]]
        if rects:
            # The common OCR helper scales both axes by two on every crop.
            bounds = [x+min(t[0] for t in rects)/2,y+min(t[1] for t in rects)/2,
                      x+max(t[0]+t[2] for t in rects)/2,y+max(t[1]+t[3] for t in rects)/2]
            lines.append({"text":line["text"],"page_xyxy":bounds})
    return lines


# R010 emits a Python-style list of readings. Only a single full model is verified.
MODEL = r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*"
R010_FACT = re.compile(r"(主型号|兼容型号)栏，value，可确认读数 \['("+MODEL+r")'\]。")
R010_LINE = re.compile(r"\s*(主\s*型\s*号|兼\s*容\s*型\s*号)\s*[:：]\s*("+MODEL+r")\s*")


def model_line(text):
    match = R010_LINE.fullmatch(text)
    return ("".join(match[1].split()),match[2]) if match else None


def read_model_row(lines):
    if len(lines) == 1:
        return model_line(lines[0]["text"])
    if len(lines) != 2:
        return None
    left,right = sorted(lines,key=lambda line:line["page_xyxy"][0])
    if not left["text"].rstrip().endswith((":", "：")) or not re.fullmatch(MODEL,right["text"]):
        return None
    a,b = left["page_xyxy"],right["page_xyxy"]
    height = min(a[3]-a[1],b[3]-b[1])
    overlap = min(a[3],b[3])-max(a[1],b[1])
    if height<=0 or overlap < .7*height or not 0 <= b[0]-a[2] <= 2*height:
        return None
    return model_line(left["text"]+" "+right["text"])


def padded_lines(data, box):
    x,y,r,b = box
    w,h = r-x,b-y
    margin = min(64,max(12,h//2))
    exe = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    script = Path(__file__).with_name("pad_crop.ps1")
    png = subprocess.run([str(exe),"-NoProfile","-NonInteractive","-File",str(script),
                          *map(str,(x,y,w,h,margin))],input=data,capture_output=True,check=True,timeout=25).stdout
    lines = observe(png,(0,0,w+2*margin,h+2*margin))
    for line in lines:
        a,b,c,d = line["page_xyxy"]
        line["page_xyxy"] = [a+x-margin,b+y-margin,c+x-margin,d+y-margin]
    return lines


def check_content(row, material, pages, cache):
    if row["bbox"] is None:
        return "unverified","no_region"
    if material["media_type"] != "image/png":
        return "unverified","unsupported_media"
    page = pages.get(material["relative_path"],{})
    if "png" not in page:
        row["page_status"] = page.get("error","page_not_supplied")
        if "detail" in page:
            row["detail"] = page["detail"]
        return "unknown","page_unavailable"
    data = base64.b64decode(page["png"],validate=True)
    fingerprint = hashlib.sha256(data).hexdigest()
    row.update(page_sha256=fingerprint,page_status="bytes_available")
    if len(data)<24:
        return "unknown","invalid_png"
    w,h = struct.unpack(">II",data[16:24])
    row["page_size"] = [w,h]
    claim = field(row["fact"])
    model = (R010_FACT.fullmatch(row["fact"]) if
             (row["rule_id"],row["rule_version"]) == ("R010","3.0") else None)
    if model:
        claim = model.groups()
    if not claim:
        return "unverified","unsupported_fact_type"
    if min(w,h)<1 or w*h>8_000_000:
        return "unknown","invalid_or_oversize_dimensions"
    a,b,c,d = row["bbox"]
    box = math.floor(a*w),math.floor(b*h),math.ceil(c*w),math.ceil(d*h)
    row["crop_xyxy"] = list(box)
    def read(region):
        key = (fingerprint,region)
        if key not in cache:
            cache[key] = observe(data,region)
        return cache[key]
    try:
        full = read((0,0,w,h))
        if model:
            key = (fingerprint,box,"white_margin")
            if key not in cache:
                cache[key] = padded_lines(data,box)
            cropped = cache[key]
            row["crop_method"] = "cited_pixels_with_white_margin"
        else:
            cropped = read(box)
    except (ValueError,OSError,subprocess.SubprocessError,KeyError) as exc:
        row["reader_error"] = type(exc).__name__
        return "unknown","image_decode_or_ocr_failed"
    row["page_status"] = "decoded"
    x1,y1,x2,y2 = box if model else (a*w,b*h,c*w,d*h)
    in_box = [line for line in full if
              x1<=line["page_xyxy"][0]<line["page_xyxy"][2]<=x2 and
              y1<=line["page_xyxy"][1]<line["page_xyxy"][3]<=y2]
    row.update(page_lines_in_region=in_box,crop_lines=cropped,reader="Windows.Media.Ocr/zh-Hans-CN")
    if model:
        actual = read_model_row(cropped)
        whole = read_model_row(in_box)
    else:
        if len(in_box)!=1 or len(cropped)!=1:
            return "unknown","single_complete_line_not_confirmed"
        actual = field(cropped[0]["text"])
        whole = field(in_box[0]["text"])
    if actual is None or actual != whole:
        return "unknown","field_readings_inconclusive"
    if model:
        row["observed_field"], row["observed_value"] = actual
        if actual[0] != claim[0]:
            return "contradicted","different_model_field_in_region"
    if actual[0] != claim[0]:
        return "unknown","different_field_in_region"
    return ("supported","matching_field_value") if actual==claim else ("contradicted","different_field_value")


def evaluate(inputs, outputs, references, context):
    report = {k:MANIFEST[k] for k in ("plugin_id","plugin_version","input_schema_version")}
    rows = []
    report.update(metrics={},diagnostics=rows,errors=[])
    if (not isinstance(context,dict) or context.get("schema_version")!="1.3.1"
            or not isinstance(context.get("material_pages"),dict)):
        report["errors"].append({"code":"missing_or_invalid_evidence_context"})
        return report
    tasks = {}
    for t in inputs:
        if input_errors(t) or t["audit_unit_id"] in tasks:
            report["errors"].append({"code":"invalid_or_duplicate_task"})
            return report
        tasks[t["audit_unit_id"]]=t
    counts=dict(evidence_count=0,valid_references=0,invalid_references=0,supported=0,contradicted=0,
                unknown=0,unverified=0)
    cache={}
    for p in outputs:
        if not isinstance(p,dict) or not isinstance(p.get("evidence"),list):
            report["errors"].append({"code":"invalid_evidence_array"})
            return report
        uid=p.get("audit_unit_id")
        task=tasks.get(uid) if isinstance(uid,str) else None
        seen=set()
        for index,ref in enumerate(p["evidence"]):
            counts["evidence_count"]+=1
            ref = ref if isinstance(ref,dict) else {}
            mid,page,box=ref.get("material_id"),ref.get("page_index"),ref.get("bbox")
            row=dict(audit_unit_id=uid,rule_id=p.get("rule_id"),rule_version=p.get("rule_version"),
                     evidence_index=index,material_id=mid,page_index=page,bbox=box,fact=ref.get("fact"),
                     grounded=None,page_status="not_checked",issues=[])
            rows.append(row)
            issues=row["issues"]
            encoded=json.dumps(ref,sort_keys=True)
            if encoded in seen:
                issues.append("duplicate_evidence")
            seen.add(encoded)
            if set(ref)-{"material_id","page_index","bbox","fact","rule_quote"}:
                issues.append("invalid_evidence_fields")
            if "rule_quote" in ref and not nonempty(ref["rule_quote"]):
                issues.append("blank_rule_quote")
            material=None
            if not task or any(task[k]!=p.get(k) for k in ("rule_id","rule_version")):
                issues.append("unit_rule_or_version_mismatch")
            else:
                material=next((m for m in task["materials"] if m["material_id"]==mid),None)
                if not material:
                    issues.append("material_not_in_task")
                elif type(page) is not int or material["page_index"]!=page:
                    issues.append("wrong_source_page")
                else:
                    row["relative_path"]=material["relative_path"]
            if "bbox" in ref and not bbox_ok(box):
                issues.append("invalid_bbox")
            if not nonempty(ref.get("fact")):
                issues.append("missing_fact")
            row["reference_status"]="invalid" if issues else "valid"
            if issues:
                counts["invalid_references"]+=1
                counts["unverified"]+=1
                row["content_status"]="unverified"
                continue
            counts["valid_references"]+=1
            status,why=check_content(row,material,context["material_pages"],cache)
            row.update(content_status=status,reason=why,grounded={"supported":True,"contradicted":False}.get(status))
            counts[status]+=1
    report["metrics"]=counts
    return report
