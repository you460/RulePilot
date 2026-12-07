"""Universal field-line, value, occlusion, and matrix annotation resolver across all 61 rules."""
from datetime import date
import re
import unicodedata

from app.rules.b001_normalization import normalize_text, parse_date, valid_material_number


# Canonical field names appearing across B001 and R001-R060.
KNOWN_FIELDS = (
    "材料编号", "产品名称", "Product Name", "覆盖型号", "有效起始日", "有效截止日",
    "兼容型号", "主型号", "旧型号", "组件型号", "支持地址", "生产日期", "可调高度范围",
    "可调高度区间", "可调高度", "包装容量", "标称容量", "联系方名称", "联系方",
    "型号", "批次号", "序列号", "启用日", "截止日", "生产日", "签发日", "撤回日",
    "件数", "版本", "规格", "容量", "净重", "总重", "重量", "内含物",
)

DATE_FIELDS = {"有效起始日", "有效截止日", "启用日", "截止日", "生产日期", "生产日", "签发日", "撤回日"}
KNOWN_WARNINGS = (
    "仅供练习使用", "仅供实习使用", "仅供室内使用", "适合室外长期放置",
    "充电前阅读说明", "请勿倒置", "请倒置", "保持干燥", "Keep dry", "keep dry",
    "使用时不可拆卸", "收纳时可拆卸", "生产后30天内用于练习",
    "1 连接底座", "2 固定主体", "3 检查连接", "未作废", "已作废", "作废",
)
STRIPED_MASK_MIN_STD = 12


def parse_target_instruction(target_text: str) -> dict:
    """Parse free-text annotation target instruction into field candidates and mode."""
    text = normalize_text(target_text or "")
    include_key = not any(
        phrase in text for phrase in ("不含字段名", "不包含字段名", "仅提取值", "仅输出值", "只输出值", "不含键名")
    )
    is_matrix = "矩阵" in text and any(w in text for w in ("单元", "格", "图例", "行", "列"))
    candidates = []

    # 1. Explicit quoted field names e.g. 「型号」 or “有效截止日” (skip standalone warning phrases)
    warning_flat = {re.sub(r"\s+", "", normalize_text(w)).casefold() for w in KNOWN_WARNINGS}
    for quoted in re.findall(r"[「“\"《]([^」”\"》]{1,24})[」”\"》]", text):
        q = quoted.strip()
        if (q and q not in candidates and q not in ("value", "null", "unreadable", "invalid_value")
                and re.sub(r"\s+", "", normalize_text(q)).casefold() not in warning_flat):
            candidates.append(q)

    # 2. Pattern: 中的<FIELD>(?:完整|文本|字段|行)
    compact = re.sub(r"\s+", "", text)
    for m in re.finditer(r"中(?:的)?([\u4e00-\u9fffA-Za-z][A-Za-z0-9\u4e00-\u9fff ]{0,18}?)(?:的)?(?:完整文本行|完整行|文本行|字段行|字段值|字段)", compact):
        f = m.group(1).strip()
        if f and f not in candidates:
            candidates.append(f)

    # 3. Known official field names ordered longest-first to avoid "型号" eclipsing "覆盖型号"/"主型号"
    for field in sorted(KNOWN_FIELDS, key=len, reverse=True):
        if field in text and field not in candidates:
            candidates.append(field)

    # Sort candidates so longer specific matches (e.g. 覆盖型号) win over substrings (型号)
    dedup = []
    for c in sorted(candidates, key=len, reverse=True):
        if c not in dedup:
            dedup.append(c)
    return {
        "raw": text,
        "include_key": include_key,
        "is_matrix": is_matrix,
        "fields": dedup,
    }


def _reconstruct_line_text(ocr: dict, entry_bbox_norm: list[float], field_name: str) -> str:
    """Reconstruct natural line text from OCR word boxes without spurious spaces inside CJK keys."""
    w_img, h_img = ocr["width"], ocr["height"]
    x0 = entry_bbox_norm[0] * w_img
    y0 = entry_bbox_norm[1] * h_img
    x1 = entry_bbox_norm[2] * w_img
    y1 = entry_bbox_norm[3] * h_img
    words = []
    for line in ocr.get("lines", []):
        for word in line.get("words", []):
            wx, wy, ww, wh = word["rect"]
            cx, cy = wx + ww / 2.0, wy + wh / 2.0
            if x0 - 2 <= cx <= x1 + 2 and y0 - 2 <= cy <= y1 + 2:
                words.append((wx, wx + ww, wh, word["text"]))
    if not words:
        return ""
    words.sort(key=lambda item: item[0])
    avg_h = max(4.0, sum(item[2] for item in words) / len(words))
    out = []
    prev_end = None
    prev_text = ""
    for wx, wend, _wh, txt in words:
        if prev_end is not None:
            gap = wx - prev_end
            both_cjk = bool(re.search(r"[\u4e00-\u9fff]$", prev_text)) and bool(re.match(r"^[\u4e00-\u9fff:：]", txt))
            after_colon = prev_text.endswith((":", "："))
            if not both_cjk and not after_colon and gap > avg_h * 0.30:
                out.append(" ")
        out.append(txt)
        prev_end = wend
        prev_text = txt
    raw = "".join(out).strip()
    # Normalize internal spaces inside the matched CJK field key only.
    if re.search(r"[\u4e00-\u9fff]", field_name):
        key_pat = r"^" + r"\s*".join(re.escape(ch) for ch in field_name) + r"(\s*[:：]\s*)(.*)$"
        m = re.match(key_pat, raw)
        if m:
            sep = m.group(1).strip()
            val = m.group(2).strip()
            return f"{field_name}{sep}{val}"
    return raw


def _detect_occlusion_after_key(rows, key_px: list[int], width: int, height: int) -> list[int] | None:
    """Detect either solid opaque rectangle or hatched/striped occluder immediately right of key."""
    if not rows:
        return None
    from .annotation_lines import masked_region
    solid = masked_region(rows, key_px, [0, 0, width, height])
    if solid:
        return solid
    left, top, right, bottom = key_px
    h = max(4, bottom - top)
    y_lo = max(0, top - h // 4)
    y_hi = min(height, bottom + h // 4)
    x_start = min(width - 1, max(0, right))
    x_search_end = min(width, right + int(h * 2.5))
    # Scan columns for dense dark/medium non-white block (hatched tape or gray sticker).
    dark_cols = []
    for x in range(x_start, min(width, right + int(h * 14))):
        col_vals = [rows[y][x] for y in range(y_lo, y_hi)]
        if not col_vals:
            continue
        non_white = sum(1 for v in col_vals if v < 215)
        if non_white / len(col_vals) >= 0.45:
            dark_cols.append(x)
        elif dark_cols and x - dark_cols[-1] > max(4, h // 2):
            break
        elif not dark_cols and x > x_search_end:
            break
    if len(dark_cols) >= max(h, 12):
        mx0, mx1 = dark_cols[0], dark_cols[-1] + 1
        # Confirm vertical coverage spans most of the line height.
        covered_rows = 0
        for y in range(y_lo, y_hi):
            band = rows[y][mx0:mx1]
            if band and sum(1 for v in band if v < 215) / len(band) >= 0.35:
                covered_rows += 1
        if covered_rows >= 0.6 * (y_hi - y_lo):
            return [mx0, y_lo, mx1, y_hi]
    return None


def classify_field_status(field_name: str, value_only: str, rule_id: str) -> str:
    """Determine 'value' vs 'invalid_value' based strictly on THIS field's explicit format."""
    v = normalize_text(value_only)
    if not v:
        return "unreadable"
    if field_name == "材料编号":
        return "value" if valid_material_number(v) else "invalid_value"
    if field_name in DATE_FIELDS:
        try:
            parse_date(v)
            return "value"
        except ValueError:
            return "invalid_value"
    if field_name == "批次号":
        if rule_id == "R014":
            m = re.fullmatch(r"([0-9]{4})([0-9]{2})([0-9]{2})-([0-9]{3})", v)
            if not m:
                return "invalid_value"
            try:
                date(int(m[1]), int(m[2]), int(m[3]))
                return "value"
            except ValueError:
                return "invalid_value"
        return "value"
    if field_name == "件数":
        return "value" if re.fullmatch(r"[1-9][0-9]*件", v) else "invalid_value"
    if field_name == "支持地址":
        return "value" if re.fullmatch(r"https://[^\s/]+(?:/\S*)?", v) else "invalid_value"
    if field_name == "覆盖型号":
        if any(bad in v for bad in ("*", "？", "?", "系列", "全部型号")):
            return "invalid_value"
        return "value"
    return "value"


def resolve_matrix_flexible(target: dict, record: dict, observed: dict):
    """Flexible R050 matrix cell resolver supporting varied natural-language phrasings."""
    text = normalize_text(target["target"])
    label_pat = r"[A-Za-z0-9][A-Za-z0-9_-]*"
    row_m = re.search(rf"行(?:标签|标|名)?(?:为|是)?\s*[=:：]?\s*[「“\"']?({label_pat})[」”\"']?", text)
    col_m = re.search(rf"列(?:标签|标|名)?(?:为|是)?\s*[=:：]?\s*[「“\"']?({label_pat})[」”\"']?", text)
    if not row_m or not col_m:
        return None
    row_label, col_label = row_m.group(1), col_m.group(1)
    source = (target["material_id"], target["page_index"])
    facts = record.get("facts")
    if not isinstance(facts, list):
        return None
    tables = [
        t for t in facts
        if isinstance(t, dict)
        and isinstance(t.get("source"), dict)
        and (t["source"].get("material_id"), t["source"].get("page_index")) == source
        and "cells" in t
    ]
    if len(tables) != 1 or not tables[0].get("identified"):
        return None
    cells = tables[0]["cells"]
    matches = [c for c in cells if c.get("component") == row_label and c.get("model") == col_label]
    if len(matches) != 1:
        return None
    cell = matches[0]
    box = cell["cell"]["bbox"]
    legend = observed.get("matrix_legend") or []
    dots = {item["wording"] for item in legend if item.get("symbol") in {"黑点", "实心点"}}
    blanks = {item["wording"] for item in legend if item.get("symbol") == "空白"}
    if not dots or not blanks:
        return None
    if cell.get("marked") is None:
        if [cell["row"], cell["column"]] in observed.get("covered_matrix_cells", []):
            return dict(status="unreadable", value=None, bbox=box)
        return None
    return dict(status="value", value=next(iter(dots if cell["marked"] else blanks)), bbox=box)


def resolve_universal_field(target: dict, task: dict, observed: dict, data_root=None) -> dict | None:
    """Resolve any field-line or value annotation target across all 61 rules via OCR + pixel ink."""
    from .b001_extract import lines_by_row, normalize, pixel_rows, pixels, recognize
    from .annotation_lines import printed_ink_box, shaded_line_box
    from .media_loader import prepare_material_image

    parsed = parse_target_instruction(target["target"])
    ocr = observed.get("ocr")
    if ocr is None and data_root is not None:
        mat = observed["material"]
        raw = (data_root / mat["relative_path"]).read_bytes()
        img_bytes, _ = prepare_material_image(raw, mat)
        ocr = recognize(img_bytes, mat)
        observed["ocr"] = ocr
    if not ocr or not ocr.get("width") or not ocr.get("height"):
        return None

    w, h = ocr["width"], ocr["height"]
    rows = None
    if ocr.get("raster"):
        try:
            rows = pixel_rows(dict(ocr))
        except Exception:
            rows = None

    all_lines = list(lines_by_row(ocr))
    raw_ocr_lines = []
    for line in ocr.get("lines", []):
        rects = [wd["rect"] for wd in line.get("words", [])]
        if rects:
            lx0 = min(r[0] for r in rects)
            ly0 = min(r[1] for r in rects)
            lx1 = max(r[0] + r[2] for r in rects)
            ly1 = max(r[1] + r[3] for r in rects)
            raw_ocr_lines.append((line.get("text", ""), normalize([lx0, ly0, lx1, ly1], w, h)))
    for field_name in parsed["fields"]:
        # Match key with optional OCR-garbled colon (:, ：, 。, ., ·) or whitespace
        key_pat = r"^\s*" + r"\s*".join(re.escape(ch) for ch in field_name) + r"(?:\s*([:：。.·．])\s*|\s+|$)(.*)$"
        matches = []
        for raw_line, bbox in all_lines:
            m = re.match(key_pat, raw_line)
            if m:
                matches.append((raw_line, bbox, m.group(1) or "：", m.group(2).strip()))
        # Fallback to unmerged raw OCR lines when same-Y side-by-side columns were merged by lines_by_row
        if not matches and raw_ocr_lines:
            for raw_line, bbox in raw_ocr_lines:
                m = re.match(key_pat, raw_line)
                if m:
                    matches.append((raw_line, bbox, m.group(1) or "：", m.group(2).strip()))
        if len(matches) != 1:
            continue
        raw_line, bbox_norm, sep, val_part = matches[0]
        box_px = pixels(bbox_norm, w, h)
        if rows:
            box_px = printed_ink_box(rows, box_px, [0, 0, w, h])

        # Perform a 2x upscaled crop reread around the located line to fix Windows OCR colon/hyphen noise.
        crop_line_text = None
        if data_root is not None:
            try:
                mat = observed["material"]
                raw_bytes = (data_root / mat["relative_path"]).read_bytes()
                img_bytes, _ = prepare_material_image(raw_bytes, mat)
                lh = max(8, box_px[3] - box_px[1])
                pad = max(6, lh // 2)
                crop_rect = [max(0, box_px[0] - pad), max(0, box_px[1] - pad),
                             min(w, box_px[2] + pad), min(h, box_px[3] + pad)]
                detail_ocr = recognize(img_bytes, mat, crop_rect)
                detail_lines = list(lines_by_row(detail_ocr))
                if len(detail_lines) == 1:
                    crop_line_text = _reconstruct_line_text(detail_ocr, detail_lines[0][1], field_name)
            except Exception:
                crop_line_text = None

        # Check explicit placeholder or visual occlusion when value is empty or unreadable
        val_clean = normalize_text(val_part)
        if not val_clean or val_clean in {"{MASK}", "MASK", "???", "***"}:
            mask_px = _detect_occlusion_after_key(rows, box_px, w, h) if rows else None
            if mask_px:
                union_px = [
                    min(box_px[0], mask_px[0]), min(box_px[1], mask_px[1]),
                    max(box_px[2], mask_px[2]), max(box_px[3], mask_px[3]),
                ]
                return {
                    "status": "unreadable",
                    "value": None,
                    "bbox": normalize(union_px, w, h),
                    "basis": "universal_field_key_with_occlusion",
                }
            if val_clean in {"{MASK}", "MASK"}:
                return {
                    "status": "unreadable",
                    "value": None,
                    "bbox": normalize(box_px, w, h),
                    "basis": "universal_field_mask_token",
                }
            # Two-line key + value layout (e.g., "可调高度" on line 1, "330–470 mm" below it)
            lh = max(8, box_px[3] - box_px[1])
            below = []
            for cand_raw, cand_bbox in all_lines:
                cpx = pixels(cand_bbox, w, h)
                dy = cpx[1] - box_px[3]
                if 0 <= dy <= 3.2 * lh and abs(cpx[0] - box_px[0]) <= max(40, int(0.18 * w)):
                    below.append((dy, cand_raw, cpx))
            if below:
                below.sort(key=lambda item: item[0])
                _, next_raw, next_px = below[0]
                next_clean = normalize_text(next_raw)
                # Ensure next line is not another field heading
                if next_clean and not any(next_clean.startswith(kf) for kf in KNOWN_FIELDS):
                    if rows:
                        next_px = printed_ink_box(rows, next_px, [0, 0, w, h])
                    val_text = re.sub(r"(\d)\s*[一–—]\s*(\d)", r"\1-\2", next_clean)
                    val_text = re.sub(r"\s+(mm|cm|mL|ml|kg|g)\b", r" \1", val_text)
                    val_text = re.sub(r"(?<=m)\s+(?=m\b)", "", val_text)
                    clean_sep = "：" if re.search(r"[\u4e00-\u9fff]", field_name) else ": "
                    status = classify_field_status(field_name, val_text, task["rule_id"])
                    final_value = f"{field_name}{clean_sep}{val_text}" if parsed["include_key"] else val_text
                    union_px = [
                        min(box_px[0], next_px[0]), min(box_px[1], next_px[1]),
                        max(box_px[2], next_px[2]), max(box_px[3], next_px[3]),
                    ] if parsed["include_key"] else next_px
                    return {
                        "status": status,
                        "value": None if status == "unreadable" else final_value,
                        "bbox": normalize(union_px, w, h),
                        "basis": "universal_ocr_two_line_field",
                    }
            continue

        reconstructed = crop_line_text or _reconstruct_line_text(ocr, bbox_norm, field_name) or f"{field_name}{sep}{val_part}"
        # Normalize OCR-corrupted Chinese colon (。/．/·/missing) between CJK field key and value to '：'
        sep_m = re.match(r"^\s*" + r"\s*".join(re.escape(ch) for ch in field_name) + r"\s*([:：。.·．])?\s*(.*)$", reconstructed)
        if sep_m:
            raw_sep = sep_m.group(1)
            val_text = sep_m.group(2).strip()
            clean_sep = raw_sep if raw_sep in (":", "：") else ("：" if re.search(r"[\u4e00-\u9fff]", field_name) else ": ")
        else:
            val_text = val_part
            clean_sep = "：" if re.search(r"[\u4e00-\u9fff]", field_name) else ": "
        # Repair Windows OCR reading ASCII hyphen '-' between numeric date/batch/code parts as '．'/'一'/'·'
        if field_name in DATE_FIELDS:
            val_text = re.sub(r"([0-9]{4})\s*[．.·一\-]\s*([0-9]{2})\s*[．.·一\-]\s*([0-9]{2})", r"\1-\2-\3", val_text)
        elif field_name == "批次号":
            val_text = re.sub(r"([0-9]{8})\s*[．.·一\-]\s*([0-9]{3})", r"\1-\2", val_text)
        elif field_name == "材料编号":
            val_text = re.sub(r"(QLAB)\s*[．.·一\-]\s*([0-9]+)", r"\1-\2", val_text)
        reconstructed = f"{field_name}{clean_sep}{val_text}"
        status = classify_field_status(field_name, val_text, task["rule_id"])
        final_value = reconstructed if parsed["include_key"] else val_text
        if rows:
            strip = shaded_line_box(rows, box_px, [0, 0, w, h])
            if strip:
                box_px = strip
        return {
            "status": status,
            "value": None if status == "unreadable" else final_value,
            "bbox": normalize(box_px, w, h),
            "basis": "universal_ocr_field_line",
        }
    # Keyless pure-value fallback for uniquely formatted identifiers (e.g., QLAB-358621 without key prefix)
    if "材料编号" in parsed["fields"]:
        code_hits = []
        for raw_line, bbox_norm in all_lines:
            cleaned = re.sub(r"\s+", "", normalize_text(raw_line))
            m = re.fullmatch(r"(QLAB)[．.·一\-]?([0-9]{4,10})", cleaned)
            if m:
                code_hits.append((f"{m.group(1)}-{m.group(2)}", bbox_norm))
        if len(code_hits) == 1:
            code_val, bbox_norm = code_hits[0]
            box_px = pixels(bbox_norm, w, h)
            if rows:
                box_px = printed_ink_box(rows, box_px, [0, 0, w, h])
            status = classify_field_status("材料编号", code_val, task["rule_id"])
            return {
                "status": status,
                "value": code_val,
                "bbox": normalize(box_px, w, h),
                "basis": "universal_ocr_keyless_code",
            }
    # Phrase / warning / status / step line fallback across all 61 rules.
    target_raw = parsed["raw"]
    phrase_targets = []
    for quoted in re.findall(r"[「“\"《]([^」”\"》]{2,32})[」”\"》]", target_raw):
        q = quoted.strip()
        if q and q not in phrase_targets:
            phrase_targets.append(q)
    if any(k in target_raw for k in ("警示", "提示", "标记", "作废", "步骤", "条件", "短语", "文案")):
        for phrase in KNOWN_WARNINGS:
            if phrase not in phrase_targets:
                phrase_targets.append(phrase)
    for phrase in phrase_targets:
        p_flat = re.sub(r"\s+", "", normalize_text(phrase))
        case_sens = bool(re.search(r"[A-Za-z]", phrase))
        hits = []
        for raw_line, bbox_norm in all_lines:
            l_flat = re.sub(r"\s+", "", normalize_text(raw_line))
            ok = (p_flat in l_flat) if case_sens else (p_flat.casefold() in l_flat.casefold())
            if ok:
                hits.append((raw_line, bbox_norm))
        if len(hits) == 1:
            raw_line, bbox_norm = hits[0]
            box_px = pixels(bbox_norm, w, h)
            if rows:
                box_px = printed_ink_box(rows, box_px, [0, 0, w, h])
            clean_val = normalize_text(raw_line)
            if re.search(r"[\u4e00-\u9fff]", clean_val):
                clean_val = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", clean_val)
            return {
                "status": "value",
                "value": clean_val,
                "bbox": normalize(box_px, w, h),
                "basis": "universal_ocr_phrase_line",
            }
    return None
