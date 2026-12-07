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
import unicodedata

from contracts import bbox_ok, input_errors, nonempty

MANIFEST = json.loads(Path(__file__).with_name("manifest.json").read_bytes())
SCRIPT = Path(__file__).resolve().parents[2] / "backend/app/cli/windows_ocr.ps1"
FIELD = re.compile(r"\s*(编\s*号|批\s*号|CODE|LOT)\s*[:：]\s*([0-9]{4,12})\s*")
GENERIC_FIELD_NAMES = (
    "材料编号", "产品名称", "Product Name", "覆盖型号", "有效起始日", "有效截止日",
    "兼容型号", "主型号", "旧型号", "支持地址", "生产日期", "可调高度", "包装容量",
    "标称重量", "记录状态", "证书状态", "文件状态", "证明状态", "作废状态", "文件版本",
    "型号", "批次号", "序列号", "启用日", "截止日", "件数", "版本", "规格", "容量", "净重", "总重",
)
GENERIC_FIELD = re.compile(
    r"^\s*(" + "|".join(r"\s*".join(re.escape(c) for c in k) for k in sorted(GENERIC_FIELD_NAMES, key=len, reverse=True))
    + r")\s*[:：]\s*(.+?)\s*$"
)
KNOWN_PHRASES = (
    "仅供练习使用", "仅供实习使用", "仅供室内使用", "适合室外长期放置",
    "充电前阅读说明", "请勿倒置", "请倒置", "保持干燥", "Keep dry", "keep dry",
    "使用时不可拆卸", "收纳时可拆卸", "生产后30天内用于练习",
    "1 连接底座", "2 固定主体", "3 检查连接", "未作废", "已作废", "作废",
)
PHRASE_QUOTED = re.compile(r"[“\"「]([^”\"」]{2,32})[”\"」]")
STRUCTURED_FACT = re.compile(r"^Supplied (?:record|material observation):\s*(\{.*\})\s*$", re.DOTALL)


def _norm_text(s):
    return unicodedata.normalize("NFKC", s).strip()


def _norm_key(k):
    return "".join(_norm_text(k).split()) if re.search(r"[\u4e00-\u9fff]", k) else _norm_text(k)


def generic_field(text):
    if not isinstance(text, str):
        return None
    m = GENERIC_FIELD.fullmatch(_norm_text(text))
    if not m:
        return None
    return (_norm_key(m[1]), _norm_text(m[2]))


def field(text):
    match = FIELD.fullmatch(text) if isinstance(text,str) else None
    return ("".join(match[1].split()),match[2]) if match else None


def observe(data, box):
    x,y,r,b = box
    if os.name == "nt" and os.environ.get("SystemRoot"):
        exe = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        if exe.is_file() and SCRIPT.is_file():
            result = subprocess.run([str(exe),"-NoProfile","-NonInteractive","-File",str(SCRIPT),
                                     *map(str,(x,y,r-x,b-y))],input=data,capture_output=True,check=True,timeout=25)
            ocr = json.loads(result.stdout.decode("utf-8"))
            if (ocr["width"],ocr["height"]) != (2*(r-x),2*(b-y)):
                raise ValueError("unexpected crop scale")
            lines = []
            for line in ocr["lines"]:
                rects = [word["rect"] for word in line["words"]]
                if rects:
                    bounds = [x+min(t[0] for t in rects)/2,y+min(t[1] for t in rects)/2,
                              x+max(t[0]+t[2] for t in rects)/2,y+max(t[1]+t[3] for t in rects)/2]
                    lines.append({"text":line["text"],"page_xyxy":bounds})
            return lines
    from app.cli.media_loader import portable_ocr
    ocr = portable_ocr(data, region=(x, y, r, b), scale=2)
    lines = []
    for line in ocr["lines"]:
        rects = [word["rect"] for word in line["words"]]
        if rects:
            bounds = [x+min(t[0] for t in rects)/2, y+min(t[1] for t in rects)/2,
                      x+max(t[0]+t[2] for t in rects)/2, y+max(t[1]+t[3] for t in rects)/2]
            lines.append({"text": line["text"], "page_xyxy": bounds})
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


def phrase_claim(text):
    if not isinstance(text, str):
        return None
    norm = _norm_text(text)
    compact = "".join(norm.split())
    for phrase in KNOWN_PHRASES:
        p_compact = "".join(phrase.split())
        if compact == p_compact or norm == phrase:
            return phrase
    m = re.match(r"^(?:警示语?|包装警示|文案|步骤|条件|状态|标记)\s*[:：]\s*(.+?)[。.]?$", norm)
    if m and 2 <= len(m[1].strip()) <= 36:
        return m[1].strip()
    for quoted in PHRASE_QUOTED.findall(norm):
        q_compact = "".join(_norm_text(quoted).split())
        if any(q_compact == "".join(p.split()) for p in KNOWN_PHRASES):
            return _norm_text(quoted)
    return None


def structured_claim(text):
    if not isinstance(text, str):
        return None
    stripped = text.strip()
    m = STRUCTURED_FACT.fullmatch(stripped)
    if m:
        try:
            obj = json.loads(m[1])
        except ValueError:
            return None
        if not isinstance(obj, dict):
            return None
        pairs = []
        field_map = {
            "model": "型号",
            "material_number": "材料编号",
            "effective_start": "有效起始日",
            "effective_end": "有效截止日",
            "start_date": "有效起始日",
            "end_date": "有效截止日",
        }
        for k, label in field_map.items():
            raw = obj.get(k)
            val = raw.get("value") if isinstance(raw, dict) and raw.get("status") == "value" else raw
            if isinstance(val, str) and val.strip():
                pairs.append((label, val.strip()))
        covered = obj.get("covered_models")
        if isinstance(covered, list) and covered and all(isinstance(v, str) and v.strip() for v in covered):
            pairs.append(("覆盖型号", covered[0].strip()))
        return pairs or None
    # Explicit printed field reading facts from advanced rules (R060, R005, R014)
    m_read = re.match(r"^(型号|材料编号|批次号|序列号)字段读数[:：]\s*([A-Za-z0-9_-]{3,40})[。.]?$", stripped)
    if m_read:
        return [(m_read.group(1), m_read.group(2))]
    m_loc = re.search(r"定位“([^”]+)”字段。读数为\s*([A-Za-z0-9_-]{3,40})[。.]?", stripped)
    if m_loc:
        return [(m_loc.group(1), m_loc.group(2))]
    m_full = re.search(r"完整读数\s*'([0-9]{6,10}-[0-9]{2,6})'[。.]?", stripped)
    if m_full:
        return [("批次号", m_full.group(1))]
    return None


def padded_lines(data, box):
    x,y,r,b = box
    w,h = r-x,b-y
    margin = min(64,max(12,h//2))
    try:
        import io
        from PIL import Image
        im = Image.open(io.BytesIO(data)).convert("RGB")
        crop = im.crop((max(0, x), max(0, y), min(im.width, r), min(im.height, b)))
        canvas = Image.new("RGB", (crop.width + 2 * margin, crop.height + 2 * margin), (255, 255, 255))
        canvas.paste(crop, (margin, margin))
        buf = io.BytesIO()
        canvas.save(buf, format="PNG")
        png = buf.getvalue()
        cw, ch = canvas.size
    except Exception:
        exe = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        script = Path(__file__).with_name("pad_crop.ps1")
        png = subprocess.run([str(exe),"-NoProfile","-NonInteractive","-File",str(script),
                              *map(str,(x,y,w,h,margin))],input=data,capture_output=True,check=True,timeout=25).stdout
        cw, ch = w + 2 * margin, h + 2 * margin
    lines = observe(png,(0,0,cw,ch))
    for line in lines:
        a,b,c,d = line["page_xyxy"]
        line["page_xyxy"] = [a+x-margin,b+y-margin,c+x-margin,d+y-margin]
    return lines


def check_content(row, material, pages, cache):
    if row["bbox"] is None:
        return "unverified","no_region"
    if material["media_type"] not in ("image/png", "image/jpeg", "application/pdf"):
        return "unverified","unsupported_media"
    page_key = f"{material['relative_path']}#p{material['page_index']}" if material["media_type"] == "application/pdf" else material["relative_path"]
    page = pages.get(page_key) or pages.get(material["relative_path"]) or {}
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
    mode = "numeric"
    model = (R010_FACT.fullmatch(row["fact"]) if
             (row["rule_id"],row["rule_version"]) == ("R010","3.0") else None)
    if model:
        claim = model.groups()
        mode = "r010"
    elif not claim:
        gclaim = generic_field(row["fact"])
        if gclaim:
            claim = gclaim
            mode = "generic"
        else:
            pclaim = phrase_claim(row["fact"])
            if pclaim:
                claim = pclaim
                mode = "phrase"
            else:
                sclaim = structured_claim(row["fact"])
                if sclaim:
                    claim = sclaim
                    mode = "structured"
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
        if mode in ("r010", "generic", "phrase", "structured"):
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
    x1,y1,x2,y2 = box if mode == "r010" else (a*w,b*h,c*w,d*h)
    in_box = [line for line in full if
              x1 - 4 <= line["page_xyxy"][0] < line["page_xyxy"][2] <= x2 + 4 and
              y1 - 4 <= line["page_xyxy"][1] < line["page_xyxy"][3] <= y2 + 4]
    row.update(page_lines_in_region=in_box,crop_lines=cropped,reader="Windows.Media.Ocr/zh-Hans-CN" if os.name == "nt" else "portable_ocr")
    if mode == "r010":
        actual = read_model_row(cropped)
        whole = read_model_row(in_box)
    elif mode == "generic":
        def parse_generic(lines):
            if not lines:
                return None
            joined = " ".join(l["text"] for l in sorted(lines, key=lambda item: (item["page_xyxy"][1], item["page_xyxy"][0])))
            return generic_field(joined)
        actual = parse_generic(cropped)
        whole = parse_generic(in_box)
        if actual is None and whole is not None:
            actual = whole
        if whole is None and actual is not None:
            whole = actual
    elif mode == "phrase":
        joined_crop = _norm_text(" ".join(l["text"] for l in sorted(cropped, key=lambda item: (item["page_xyxy"][1], item["page_xyxy"][0]))))
        joined_box = _norm_text(" ".join(l["text"] for l in sorted(in_box, key=lambda item: (item["page_xyxy"][1], item["page_xyxy"][0]))))
        observed_text = joined_crop or joined_box
        if not observed_text:
            return "unknown", "phrase_region_unreadable"
        row["observed_text"] = observed_text
        case_sensitive = bool(re.search(r"[A-Za-z]", claim))
        def _flat(s):
            t = re.sub(r"[\s:：.。·,，]+", "", _norm_text(s))
            return t if case_sensitive else t.casefold()
        target_flat = _flat(claim)
        crop_flat = _flat(joined_crop)
        box_flat = _flat(joined_box)
        if target_flat and (target_flat in crop_flat or target_flat in box_flat):
            # Guard against substring false positive: "未作废" vs "作废" and "请勿倒置" vs "倒置"
            if claim == "作废" and ("未作废" in crop_flat or "未作废" in box_flat):
                return "contradicted", "negated_phrase_in_region"
            if claim == "请倒置" and ("请勿倒置" in crop_flat or "请勿倒置" in box_flat):
                return "contradicted", "negated_phrase_in_region"
            return "supported", "matching_quoted_phrase"
        if joined_crop and joined_box and crop_flat == box_flat:
            return "contradicted", "different_phrase_in_region"
        if joined_crop and len(crop_flat) >= max(2, len(target_flat) // 2):
            return "contradicted", "different_phrase_in_region"
        return "unknown", "phrase_readings_inconclusive"
    elif mode == "structured":
        joined = _norm_text(" ".join(l["text"] for l in sorted(cropped or in_box, key=lambda item: (item["page_xyxy"][1], item["page_xyxy"][0]))))
        if not joined:
            return "unknown", "structured_region_unreadable"
        row["observed_text"] = joined
        flat = re.sub(r"[\s]+", "", joined).replace("一", "-").replace("．", ".").casefold()
        flat_hyphen = re.sub(r"(?<=[a-z0-9])[.·](?=[a-z0-9])", "-", flat)
        matched_any = False
        for key_label, val in claim:
            val_flat = re.sub(r"[\s]+", "", _norm_text(val)).casefold()
            if val_flat and (val_flat in flat or ("-" in val_flat and val_flat in flat_hyphen)):
                matched_any = True
            elif key_label in joined and val_flat:
                # Same key appears in the cited region, but the claimed value does not.
                return "contradicted", f"structured_{key_label}_mismatch"
        if matched_any:
            return "supported", "matching_structured_record"
        return "unknown", "structured_fields_not_found_in_region"
    else:
        if len(in_box)!=1 or len(cropped)!=1:
            return "unknown","single_complete_line_not_confirmed"
        actual = field(cropped[0]["text"])
        whole = field(in_box[0]["text"])
    if actual is None or actual != whole:
        return "unknown","field_readings_inconclusive"
    row["observed_field"], row["observed_value"] = actual
    if mode == "r010" and actual[0] != claim[0]:
        return "contradicted","different_model_field_in_region"
    if actual[0] != claim[0]:
        return "unknown","different_field_in_region"
    if mode == "generic":
        def norm_cmp(k, v):
            nv = _norm_text(v)
            if k in ("型号", "主型号", "兼容型号", "旧型号", "覆盖型号"):
                return nv.replace(" ", "").replace("-", "").casefold()
            return nv.replace(" ", "")
        return ("supported","matching_field_value") if norm_cmp(*actual) == norm_cmp(*claim) else ("contradicted","different_field_value")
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
