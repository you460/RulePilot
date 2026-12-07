"""Offline Windows OCR. Keep word boxes and raw text separate from accepted facts."""
import base64
import gzip
import hashlib
import struct
import json
import os
from pathlib import Path
import re
import subprocess

from app.security.path_policy import PathPolicy, PathPolicyError, authorize_input, open_input
from .runtime import MAX_BYTES


class ExtractionFailure(Exception):
    def __init__(self, code, material):
        self.code = code
        self.source = {k: material[k] for k in ("material_id", "page_index")}
        super().__init__(code)


def recognize(data, material, region=None, *, scale=2):
    if os.name == "nt" and os.environ.get("SystemRoot"):
        exe = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        script = Path(__file__).with_name("windows_ocr.ps1")
        if exe.is_file() and script.is_file():
            try:
                command = [str(exe), "-NoProfile", "-NonInteractive", "-File", str(script)]
                if region:
                    x, y, right, bottom = region
                    command += [str(n) for n in (x, y, right-x, bottom-y, scale)]
                result = subprocess.run(command,
                                        input=data, capture_output=True, check=True, timeout=30)
                return json.loads(result.stdout.decode("utf-8"))
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                try:
                    from .media_loader import portable_ocr
                    return portable_ocr(data, region=region, scale=scale)
                except Exception:
                    raise ExtractionFailure("image_decode_or_ocr_failed", material) from exc
    try:
        from .media_loader import portable_ocr
        return portable_ocr(data, region=region, scale=scale)
    except Exception as exc:
        raise ExtractionFailure("image_decode_or_ocr_failed", material) from exc


def lines_by_row(ocr):
    """Group OCR line fragments by vertical overlap, then read left to right."""
    rows = []
    for line in ocr["lines"]:
        boxes = [w["rect"] for w in line["words"]]
        if not boxes:
            continue
        bounds = [min(b[0] for b in boxes), min(b[1] for b in boxes),
                  max(b[0]+b[2] for b in boxes), max(b[1]+b[3] for b in boxes)]
        rows.append((bounds, line["text"]))
    groups = []
    for box, raw in sorted(rows, key=lambda item: item[0][1]):
        group = next((g for g in reversed(groups) if
                      min(g[0][0][3], box[3]) - max(g[0][0][1], box[1]) >
                      0.5 * min(g[0][0][3]-g[0][0][1], box[3]-box[1])), None)
        if group is None:
            group = []
            groups.append(group)
        group.append((box, raw))
    for group in groups:
        group.sort(key=lambda item: item[0][0])
        raw = " ".join(raw for _, raw in group)
        boxes = [b for b, _ in group]
        w, h = ocr["width"], ocr["height"]
        yield raw, [min(b[0] for b in boxes)/w, min(b[1] for b in boxes)/h,
                    max(b[2] for b in boxes)/w, max(b[3] for b in boxes)/h]


FIELDS = {"覆盖型号": "covered_models", "材料编号": "material_number", "型号": "model",
          "有效起始日": "start_date", "有效截止日": "end_date"}
PATTERNS = {"model": r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*",
            "covered_models": r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*",
            "material_number": r"QLAB-[0-9]{6}",
            "start_date": r"[0-9]{4}-[0-9]{2}-[0-9]{2}",
            "end_date": r"[0-9]{4}-[0-9]{2}-[0-9]{2}"}


def read_fields(ocr):
    fields = {}
    for raw, bbox in lines_by_row(ocr):
        # Remove spacing in the Chinese key only. Spaces/punctuation inside a value
        # can be meaningful; do not repair or complete identifiers from metadata.
        for title, name in FIELDS.items():
            prefix = r"^\s*" + r"\s*".join(title) + r"\s*[:：。]?\s*"
            match = re.match(prefix, raw)
            if match:
                candidate = raw[match.end():].strip()
                fields.setdefault(name, []).append(dict(raw=raw, text=candidate, bbox=bbox))
                break
    return fields


def page_facts(material, ocr, context, inspection=None):
    source = {k: material[k] for k in ("material_id", "page_index")}
    fields = read_fields(ocr)
    inspection = inspection or {}
    if inspection.get("complete") and inspection.get("coverage_reread"):
        fields["covered_models"] = [inspection["coverage_reread"]["field"]]
    kind = inspection.get("kind", "unknown")
    # Unclassified pages may carry field candidates, but are never active records.
    page = dict(source=source, access="ok", content_kind=kind,
                source_type=context.get("source_type", "unknown"), inspection="complete" if inspection.get("complete") else "incomplete")
    if any(len(readings) > 1 for readings in fields.values()):
        page["repeated_record_fields"] = True
    if inspection.get("single_package_only"):
        page["single_package_only"] = True
    record = dict(record_id=material["material_id"], sources=[source], field_sources={},
                  scope_complete=False, voided="unknown")
    if inspection.get("frame_bbox"):
        record["sources"] = [dict(source, bbox=inspection["frame_bbox"])]
    record["scope_complete"] = bool(inspection.get("complete"))
    record["voided"] = inspection.get("voided", "unknown")
    if inspection.get("status_bbox"):
        record["field_sources"]["voided"] = [dict(source, bbox=inspection["status_bbox"])]

    def field(name):
        matches = fields.get(name, [])
        if name == "model" and not matches and inspection.get("absent_model_bbox"):
            record["field_sources"][name] = [dict(source, bbox=inspection["absent_model_bbox"])]
            return dict(status="absent", value=None)
        if len(matches) != 1:
            return dict(status="unknown", value=None)
        entry = matches[0]
        record["field_sources"][name] = [dict(source, bbox=entry["bbox"])]
        verified = inspection.get("readings", {}).get(name, {}).get("value")
        if verified:
            return dict(status="value", value=verified)
        if name in ("material_number", "start_date", "end_date") and inspection:
            proof = inspection.get("readings", {}).get(name, {})
            value = proof.get("value")
            return dict(status="value", value=value) if value else dict(status="unreadable", value=None)
        value = entry["text"]
        if not re.fullmatch(PATTERNS[name], value):
            return dict(status="unreadable", value=None)
        return dict(status="value", value=value)

    group = None
    if kind == "package" or (kind == "unknown" and "model" in fields and "covered_models" not in fields):
        group = "labels"
        geometry = inspection.get("geometry", {})
        carrier = geometry.get("carrier", "unknown")
        basis = geometry.get("basis")
        state = {"continuous_stroke_touches_both_frames":"attached",
                 "anchored_tether_touches_tag_outline":"attached",
                 "two_terminated_free_ends_and_open_gap":"detached"}.get(basis,"unknown")
        relation = geometry.get("relation_bbox")
        connection = dict(source,bbox=relation) if relation else None
        record.update(model=field("model"), material_number=field("material_number"),
                      carrier=carrier, printed_or_pasted=True if carrier=="outer_package" else None,
                      attachment=state, connection_visible={"attached":True,"detached":False}.get(state),
                      connection_source=connection)
        regions = [dict(source,bbox=geometry[k]) for k in ("package_bbox","label_bbox","relation_bbox","caption_bbox","model_bbox","number_bbox") if k in geometry]
        if carrier=="outer_package":
            regions.append(dict(source,bbox=geometry["package_caption_bbox"]))
        if regions:
            record["field_sources"]["carrier"] = regions
        if carrier=="outer_package":
            record["field_sources"]["printed_or_pasted"] = regions
        if connection:
            record["field_sources"]["attachment"] = [connection]
    elif kind == "certificate" and fields.keys() & {"covered_models", "material_number", "start_date", "end_date"}:
        group = "certificates"
        coverage = field("covered_models")
        record.update(material_number=field("material_number"), covered_models_status=coverage["status"],
                      covered_models=[coverage["value"]] if coverage["value"] else None,
                      start_date=field("start_date"), end_date=field("end_date"))
    return page, group, record, fields


def simulated_front_label(material, context, ocr, inspection):
    """Interpret a single closed field label on a corroborated simulated package front."""
    geometry = inspection.get("geometry", {})
    if (material["role"] != "package_photos" or context.get("source_type") != "photo"
            or context.get("face_id") != "front" or context.get("is_standard_front_view") is not True
            or geometry.get("basis") != "no_separate_package_outline" or not inspection.get("complete")
            or inspection.get("voided") != "no"):
        return
    heading = inspection["heading_bbox"]
    if not any(b == heading and (re.match(r"^(?:包装资料|包装标签)/正面(?:档案|$)", compact(t))
               or inspection.get("framed_stock") and inspection.get("face_heading"))
               for t, b in lines_by_row(ocr)):
        return
    frame = inspection["frame_bbox"]
    lines = [(text, box) for text, box in lines_by_row(ocr) if encloses(frame, box)]
    fields = read_fields(ocr)
    if (len(lines) != 2 or set(fields) != {"model", "material_number"}
            or {tuple(box) for _, box in lines} != {tuple(v[0]["bbox"]) for v in fields.values()}):
        return
    # complete already requires corroborated page/crop values and explained page ink.
    geometry.update(carrier="outer_package", basis="single_field_label_on_simulated_package_front",
                    package_caption_bbox=heading, model_bbox=fields["model"][0]["bbox"],
                    number_bbox=fields["material_number"][0]["bbox"])


def corroborate_cover(data, material, ocr, rows, entry):
    """Only read the word after the printed delimiter inside the localized coverage row."""
    from .annotation_lines import printed_ink_box
    from .model_glyph import inspect
    from .r007_print import value_crop
    width, height = ocr["width"], ocr["height"]
    ink = printed_ink_box(rows, pixels(entry["bbox"],width,height), [0,0,width,height])
    detail = {"field_ink_px":ink, "reads":[]}
    rect = value_crop(None,rows,ink,detail)
    if not rect:
        return detail
    x,y,w,h = rect
    try:
        for scale in (1,2):
            crop = recognize(data,material,(x,y,x+w,y+h),scale=scale)
            lines = crop["lines"]
            words = lines[0]["words"] if len(lines)==1 else []
            detail["reads"].append(words[0]["text"] if len(words)==1 else None)
        a,b = detail["reads"]
        if not a or a != b or not re.fullmatch(PATTERNS["covered_models"],a):
            return detail
        line = dict(status="value", value="型号："+a, line_px=ink)
        inspect(line,rows)
    except (ExtractionFailure, OSError, subprocess.SubprocessError):
        return detail
    detail["scores"] = line.get("glyph_alternatives")
    if line.get("glyph_basis") == "native_word_ink":
        detail["value"] = line["value"][3:]
    return detail


def extract(task, input_root, output_root, observations, *, annotation_pages=(), review_evidence=False,
            ocr_cache=None, artifact_version=None):
    facts = dict(materials=[], labels=[], certificates=[])
    for material in task["materials"]:
        observation = dict(material=material)
        observations.append(observation)
        try:
            name = material["relative_path"]
            with PathPolicy(input_root, output_root, [name], MAX_BYTES, MAX_BYTES) as policy:
                with authorize_input(policy, name) as token, open_input(token) as stream:
                    data = stream.read()
        except (PathPolicyError, OSError) as exc:
            raise ExtractionFailure("material_access_error", material) from exc
        observation["sha256"] = hashlib.sha256(data).hexdigest()
        from .media_loader import prepare_material_image
        try:
            data, effective_media_type = prepare_material_image(data, material)
        except ValueError as exc:
            raise ExtractionFailure(str(exc), material) from exc
        if material["media_type"] == "application/pdf":
            observation["pdf_rendered_sha256"] = hashlib.sha256(data).hexdigest()
        if ocr_cache is None:
            ocr = recognize(data, material)
        else:
            if not artifact_version:
                raise ValueError("OCR reuse requires a verified artifact version")
            key = (artifact_version, observation.get("pdf_rendered_sha256", observation["sha256"]), effective_media_type)
            hit = key in ocr_cache
            if not hit:
                ocr = recognize(data, material)
                if len(ocr_cache) >= 8:
                    del ocr_cache[next(iter(ocr_cache))]
                # pixel_rows consumes the raster from the per-task OCR dictionary.
                ocr_cache[key] = ocr.copy()
            else:
                ocr = ocr_cache[key].copy()
            observation["ocr_cache"] = dict(artifact_version=artifact_version, image_sha256=key[1], hit=hit)
        observation["ocr"] = ocr
        contexts = task["metadata"].get("material_context", {})
        context = contexts.get(material["material_id"], {}) if isinstance(contexts, dict) else None
        if not isinstance(context, dict):
            raise ExtractionFailure("invalid_material_context", material)
        color_rows = [] if review_evidence and set(read_fields(ocr)) == {"material_number"} else None
        rows = pixel_rows(ocr, color_rows=color_rows)
        inspection = inspect_record(data, material, ocr, rows, review_evidence=review_evidence, color_rows=color_rows)
        if inspection.get("geometry",{}).get("surface_boundary"):
            aligned = reread_surface_coordinates(data,material,ocr,inspection)
            if aligned is not None:
                aligned_ocr = dict(ocr,lines=aligned)
                updated = inspect_record(data, material, aligned_ocr, rows, review_evidence=review_evidence, color_rows=color_rows)
                if updated.get("geometry",{}).get("surface_boundary")==inspection["geometry"]["surface_boundary"]:
                    observation["original_ocr_lines"] = ocr["lines"]
                    ocr = observation["ocr"] = aligned_ocr
                    inspection = updated
                    inspection["coordinate_basis"] = "page_reread_with_local_model_corroboration"
        simulated_front_label(material, context, ocr, inspection)
        if (material["material_id"], material["page_index"]) in annotation_pages:
            from .annotation_lines import read_annotation_lines
            observation["annotation_lines"] = read_annotation_lines(data, material, ocr, inspection, rows)
        if (material["role"] == "package_photos" and context.get("source_type") == "photo"
                and inspection.get("kind") == "unknown"):
            from .b001_surface import inspect as inspect_surface
            surface = inspect_surface(data,material,ocr,rows)
            if surface:
                observation["surface_observation"] = surface
        observation["record_inspection"] = inspection
        page, group, record, observation["fields"] = page_facts(material, ocr, context, inspection)
        if (group == "certificates" and record["voided"] == "no" and page["source_type"] == "photo"
                and record["covered_models_status"] == "unreadable"
                and inspection.get("scope_basis") == "closed_certificate_all_rows_located_twice"
                and sum(m["role"] == "certificate_pages" for m in task["materials"]) == 1):
            check = corroborate_cover(data, material, ocr, rows, observation["fields"]["covered_models"][0])
            observation["cover_glyph"] = check
            if check.get("value"):
                record.update(covered_models_status="value", covered_models=[check["value"]])
        if (group == "labels" and page["content_kind"] == "package" and page["source_type"] == "photo"
                and record["model"]["status"] in {"unknown", "unreadable"} and inspection.get("local_ocr")):
            # Reuse the page/crop key and pixel mask. Metadata and other materials cannot fill this field.
            from .annotation_lines import observe_lines
            readings = observation.get("annotation_lines")
            if readings is None:
                readings = observe_lines(ocr, inspection, rows)
            observed_model = readings.get("model", {})
            if observed_model.get("basis") == "field_key_next_to_opaque_rectangle":
                record["model"] = dict(status="unreadable", value=None)
                record["model_occluded"] = True
                record["field_sources"]["model"] = [dict(page["source"], bbox=observed_model["bbox"])]
                observation["model_occlusion"] = observed_model
        facts["materials"].append(page)
        if group:
            facts[group].append(record)
    return facts

# Pixel coordinates in this module use half-open rectangles on the original page.
def pixel_rows(ocr, *, color_rows=None):
    bmp = gzip.decompress(base64.b64decode(ocr.pop("raster")))
    w, h, planes, depth = struct.unpack_from("<iiHH", bmp, 18)
    if (w, h, planes, depth) != (ocr["width"], ocr["height"], 1, 24):
        raise ValueError("unexpected OCR raster")
    start = struct.unpack_from("<I", bmp, 10)[0]
    stride = (3 * w + 3) & ~3
    rows = []
    for y in range(h - 1, -1, -1):
        line = bmp[start+y*stride:start+y*stride+w*3]
        if color_rows is not None:
            color_rows.append(line)
        rows.append(bytes(map(min, line[0::3], line[1::3], line[2::3])))
    return rows


def pixels(box, w, h):
    return [max(0, round(box[0]*w)), max(0, round(box[1]*h)),
            min(w, round(box[2]*w)), min(h, round(box[3]*h))]


def normalize(box, w, h):
    return [box[0]/w, box[1]/h, box[2]/w, box[3]/h]


def encloses(outer, inner):
    return outer[0] <= inner[0] and outer[1] <= inner[1] and outer[2] >= inner[2] and outer[3] >= inner[3]


def enclosing_frame(rows, boxes):
    """Find two horizontal rulings with matching ends and both continuous sides."""
    left, right = min(b[0] for b in boxes), max(b[2] for b in boxes)
    top, bottom = min(b[1] for b in boxes), max(b[3] for b in boxes)
    dark = re.compile(rb"[\x00-\xa8]{%d,}" % max(40, right-left))
    tops = {}
    for y, row in enumerate(rows):
        if top <= y < bottom:
            continue
        for match in dark.finditer(row):
            x, end = match.span()
            if x >= left or end <= right:
                continue
            if y < top:
                tops[x, end] = y
            elif (x, end) in tops:
                first = tops[x, end]
                if all(r[x+1] <= 168 and r[end-2] <= 168 for r in rows[first:y+1]):
                    return [x, first, end, y+1]
    return None


def number_reading(name, primary, local, rows, w, h):
    """Two matching text reads plus the physical glyph at each separator position."""
    proof = dict(first=primary["text"], second=local["text"], field_bbox=primary["bbox"])
    pattern = (r"([A-Za-z]{4})[.．。·一\-]?([0-9]+)" if name == "material_number"
               else r"([0-9]{4})[.．。·一\-]([0-9]{2})[.．。·一\-]([0-9]{2})")
    if name in ("model", "covered_models"):
        pattern = r"([A-Za-z0-9]+)[一\-]([A-Za-z0-9]+)"
    reads = [re.fullmatch(pattern, re.sub(r"\s+", "", v)) for v in (proof["first"], proof["second"])]
    if not all(reads) or reads[0].groups() != reads[1].groups():
        proof["issue"] = "text_passes_uncertain"
        return proof
    parts = reads[0].groups()
    x, y, right, bottom = pixels(primary["bbox"], w, h)
    strip = rows[y:bottom]
    occupied = bytes(any(r[col] < 135 for r in strip) for col in range(x, right))
    spans = [m.span() for m in re.finditer(b"\x01+", occupied)]
    count = sum(map(len, parts)) + len(parts)-1
    if len(spans) < count:
        proof["issue"] = "glyphs_not_separable"
        return proof
    spans = spans[-count:]
    # An actual blank inside a printed identifier cannot be discarded as OCR spacing.
    gaps = [b[0]-a[1] for a,b in zip(spans,spans[1:])]
    typical = sorted(gaps)[len(gaps)//2]
    glyphs = "|".join(parts)
    digit_widths = sorted(b-a for (a,b),c in zip(spans,glyphs) if c.isdigit() and c!="1")
    digit_width = digit_widths[len(digit_widths)//2] if digit_widths else 0
    # A narrow numeral 1 has extra side bearings inside the same advance width.
    bearings = [max(0,digit_width-(b-a))/2 if c=="1" else 0
                for (a,b),c in zip(spans,glyphs)]
    excess = [gap-bearings[i]-bearings[i+1] for i,gap in enumerate(gaps)]
    if max(excess) > max(typical*2 + 1, (bottom-y)*.21):
        proof["issue"] = "wide_printed_gap"
        return proof
    separators = []
    index = -1
    for part in parts[:-1]:
        index += len(part) + 1
        a, b = spans[index]
        ink = [i for i, r in enumerate(strip) if min(r[x+a:x+b]) < 135]
        # Compare to neighbouring letter/digit baselines, independent of key font.
        neighbours = [spans[index-1], spans[index+1]]
        body = [i for i, r in enumerate(strip) if any(min(r[x+c:x+d]) < 135 for c,d in neighbours)]
        height = max(body)-min(body)+1
        position = ((min(ink)+max(ink))/2-min(body))/height
        ratio = (b-a)/(max(ink)-min(ink)+1)
        glyph = None
        if ratio >= 1.8 and .30 <= position <= .72 and 3 <= b-a <= height*.7:
            glyph = "-"
        elif .55 <= ratio <= 1.7 and position >= .73 and max(ink)-min(ink)+1 < height*.36:
            glyph = "."
        separators.append(dict(glyph=glyph, aspect=ratio, relative_height=position,
                               pixel_box=[x+a, y+min(ink), x+b, y+max(ink)+1]))
    proof["separators"] = separators
    if all(s["glyph"] for s in separators):
        proof["value"] = parts[0] + "".join(s["glyph"]+part for s,part in zip(separators, parts[1:]))
    else:
        proof["issue"] = "separator_shape_unresolved"
    return proof


def compact(raw):
    return re.sub(r"\s+", "", raw).replace("：", ":")


PRINTED = {"外包装印制标签", "LABELPRINTEDONOUTERPACKAGE"}
STATUS = {"作废": "yes", "已作废": "yes", "有效": "no", "未作废": "no"}
HEADINGS = {"包装资料": "package", "包装标签": "package", "证明文件": "certificate"}
ADMIN = re.compile(r"(?:档案[0-9]+|运输记录[0-9]+(?:批次备注[A-Za-z0-9]+)?|批次备注[A-Za-z0-9]+|练习资料[·.]?请以指定规则和申报条件核验)")
PLACEMENT = {"外包装粘贴标签", "LABELAFFIXEDTOOUTERPACKAGE"}


def status_mark(s):
    value = re.sub(r"^(?:记录)?状态[:。]?", "", s)
    return STATUS.get(value)



def connection_profile(rows, start, end, top, bottom, tag_caption):
    """Trace a single left-to-right stroke in the common vertical span of the two objects."""
    if end-start < 12 or bottom-top < 20:
        return None, []
    bands = []
    for x in range(start, end):
        ys = [y for y in range(top,bottom) if rows[y][x] <= 168]
        if ys and ys[-1]-ys[0]+1 != len(ys):
            return None, []
        bands.append((ys[0],ys[-1]+1) if ys else None)
    if not bands[0] or not bands[-1]:
        return None, []
    sizes = sorted(b-a for band in bands if band for a,b in [band])
    stroke = sizes[len(sizes)//2]
    if not 2 <= stroke <= min(12,(bottom-top)/8):
        return None, []
    heights = [b[1]-b[0] if b else 0 for b in bands]
    centers = [(b[0]+b[1])/2 if b else None for b in bands]
    if any(abs(a-b)>2 for a,b in zip(centers, centers[1:]) if a is not None and b is not None):
        # A rectangular cover can shift the midline abruptly at its two ends.
        if max(heights)<4*stroke:
            return None, []
    thin = lambda h: 0<h<=stroke+1
    state = None
    details = {}
    if all(map(thin,heights)):
        state = "continuous_stroke_touches_both_frames"
    elif all(heights):
        wide = [i for i,h in enumerate(heights) if h>=4*stroke]
        if wide and wide == list(range(wide[0],wide[-1]+1)):
            a,b = wide[0],wide[-1]+1
            if min(a,len(bands)-b,b-a)>=2*stroke and all(map(thin,heights[:a]+heights[b:])):
                y0,y1 = bands[a]
                colour = rows[y0][start+a]
                uniform = all(band==(y0,y1) for band in bands[a:b]) and all(
                    row[start+a:start+b] == bytes([colour])*(b-a) for row in rows[y0:y1])
                if uniform and tag_caption and colour > max(rows[bands[0][0]][start],rows[bands[-1][0]][end-1])+30:
                    state = "opaque_patch_between_visible_stubs"
                    details["occlusion_px"] = [start+a,y0,start+b,y1]
    else:
        a = heights.index(0)
        b = len(heights)-heights[::-1].index(0)
        def capped(segment):
            # The free end must have a distinct enlarged terminal, narrowing to its tip.
            if len(segment)<5*stroke:
                return False
            peak = max(segment)
            index = segment.index(peak)
            return (2*stroke<=peak<=5*stroke and peak>segment[-1]+1 and
                    index>=len(segment)-2*peak and all(map(thin,segment[:max(1,len(segment)-2*peak)])))
        background = rows[top][start+a:start+b]
        clear_gap = b>a and len(set(background))==1 and background[0]>=220 and all(
            row[start+a:start+b]==background for row in rows[top:bottom])
        if not clear_gap and b > a:
            # Allow bounded JPEG ringing in an otherwise clean bright open gap.
            gap_min = min(min(row[start+a:start+b]) for row in rows[top:bottom])
            gap_max = max(max(row[start+a:start+b]) for row in rows[top:bottom])
            clear_gap = gap_min >= 235 and (gap_max - gap_min) <= 20
        if (tag_caption and clear_gap and b-a>=2*stroke and not any(heights[a:b])
                and capped(heights[:a]) and capped(heights[b:][::-1])
                and abs(centers[a-1]-centers[b]) < 2*stroke):
            state = "two_terminated_free_ends_and_open_gap"
            details["gap_px"] = [start+a,min(bands[a-1][0],bands[b][0]),start+b,max(bands[a-1][1],bands[b][1])]
    if state is None:
        return None, []
    ink = [(start+i,band[0],band[1]) for i,band in enumerate(bands) if band]
    # Follow the same ink a short distance across each outline to its visible end.
    # Stop at a colour/width change or a discontinuity; don't erase a neighbourhood.
    for x,step,band in ((start,-1,bands[0]), (end-1,1,bands[-1])):
        lo,hi = band
        shade = rows[(lo+hi)//2][x]
        for _ in range(2*stroke):
            x += step
            if not 0 <= x < len(rows[0]):
                break
            ys = [y for y in range(max(top,lo-2),min(bottom,hi+2)) if rows[y][x]==shade]
            if not ys or len(ys)>stroke+1 or ys[-1]-ys[0]+1!=len(ys) or not (ys[0]<hi and lo<=ys[-1]):
                break
            lo,hi = ys[0],ys[-1]+1
            ink.append((x,lo,hi))
    extent = [min(x for x,_,_ in ink),min(y for _,y,_ in ink),max(x for x,_,_ in ink)+1,max(y for _,_,y in ink)]
    return dict(basis=state, relation_px=extent, **details), ink


def reread_surface_coordinates(data, material, ocr, inspection):
    """Re-locate lines at a second scale; retain every observed line."""
    width,height = ocr["width"],ocr["height"]
    if 4*width*height > 8_000_000:
        return None
    try:
        second = recognize(data,material,[0,0,width,height])
    except ExtractionFailure:
        return None
    original = ocr["lines"]
    enlarged = second["lines"]
    if (second["width"], second["height"]) != (2*width,2*height) or len(original)!=len(enlarged):
        return None
    # Windows can vary line order across scales. Repeated text is ambiguous.
    by_text = {line["text"]:line for line in enlarged}
    if len(by_text)!=len(enlarged) or len({line["text"] for line in original})!=len(original):
        return None
    crop_texts = {line["text"] for line in inspection["local_ocr"]["lines"]}
    aligned = []
    for line in original:
        match = by_text.pop(line["text"],None)
        corroborated_model = False
        if match is None and compact(line["text"]).startswith("型号"):
            # A skewed full-page token can split an X into a multiplication sign.
            # Require two other actual image reads of the complete same model line.
            matches = [v for t,v in by_text.items() if compact(t).startswith("型号") and t in crop_texts]
            if len(matches)==1:
                pattern = r"型号[:：]([0-9A-Za-z×-]+)"
                first = re.fullmatch(pattern,compact(line["text"]))
                other = re.fullmatch(pattern,compact(matches[0]["text"]))
                if (first and other and len(first[1])==len(other[1])
                        and sum(a!=b for a,b in zip(first[1],other[1]))==1):
                    match = by_text.pop(matches[0]["text"])
                    corroborated_model = True
        if match is None:
            return None
        words = [dict(text=w["text"],rect=[v/2 for v in w["rect"]]) for w in match["words"]]
        old = line["words"]
        if not old or not words:
            return None
        h = max(w["rect"][3] for w in old)
        if corroborated_model:
            def extent(tokens):
                boxes = [w["rect"] for w in tokens]
                return (min(x for x,y,w,h in boxes), min(y for x,y,w,h in boxes),
                        max(x+w for x,y,w,h in boxes), max(y+h for x,y,w,h in boxes))
            if any(abs(a-b)>h for a,b in zip(extent(old),extent(words))):
                return None
        elif ([w["text"] for w in old]!=[w["text"] for w in words] or
              any(abs(a["rect"][i]-b["rect"][i])>h for a,b in zip(old,words) for i in (0,1))):
            return None
        aligned.append(dict(text=match["text"],words=words))
    return aligned


def filled_package_face(rows, caption, *, minimum_shade=192):
    """Locate a closed, flat face around the observed package caption.

    Each side must have the same visible contrast to the surrounding stock.
    A clipped face, a broken edge or a page flood has no such perimeter.
    """
    x0,y0,x1,y1 = caption
    width,height = len(rows[0]),len(rows)
    candidates = {}
    for y in (y0-1,y1):
        if not 0 < y < height-1:
            continue
        row = rows[y]
        shade = row[x0]
        if shade < minimum_shade:
            continue
        swatch = bytes([shade])
        left = len(row[:x0+1].rstrip(swatch))
        right = width-len(row[x0:].lstrip(swatch))
        if left==0 or right>=width or right<=x1:
            continue
        stock = row[left-1]
        if row[right]!=stock or abs(shade-stock)<12:
            continue

        def visible_sides(line):
            return line[left-1]==line[right]==stock and line[left]==line[right-1]==shade

        top,bottom = y,y+1
        while top>0 and visible_sides(rows[top-1]):
            top-=1
        while bottom<height and visible_sides(rows[bottom]):
            bottom+=1
        if not (0<top<y0 and y1<bottom<height):
            continue
        inside = bytes([shade])*(right-left)
        outside = bytes([stock])*(right-left)
        if (rows[top][left:right]!=inside or rows[bottom-1][left:right]!=inside
                or rows[top-1][left:right]!=outside or rows[bottom][left:right]!=outside):
            continue
        box = (left,top,right,bottom)
        candidates[box] = dict(pixel_box=list(box),face_shade=shade,surround_shade=stock,
                               edge_contrast=abs(shade-stock))
    if len(candidates)==1:
        box, evidence = next(iter(candidates.items()))
        return list(box), evidence
    return None, None


def carrier_geometry(rows, ocr, frame, seen, header, secondary):
    w,h = ocr["width"],ocr["height"]
    tag_box = normalize(frame,w,h)
    proof = dict(carrier="unknown", basis="no_separate_package_outline", label_bbox=tag_box)
    captions = [b for t,b in seen if t in {"外包装","OUTERPACKAGE"} and not encloses(tag_box,b)]
    if len(captions)!=1:
        return proof, []
    caption_px = pixels(captions[0],w,h)
    header_px = pixels(header,w,h)
    package = enclosing_frame(rows,[caption_px])
    if not package or package==frame or encloses(package,header_px):
        package, boundary = filled_package_face(rows,caption_px)
        if not package or encloses(package,header_px):
            return proof, []
        proof["surface_boundary"] = boundary
    proof.update(package_bbox=normalize(package,w,h), package_caption_bbox=captions[0])
    inside = {t for t,b in seen if encloses(tag_box,b)}
    if encloses(package,frame):
        proof["basis"] = "label_inside_package_outline"
        confirmed = (PLACEMENT | PRINTED).intersection(inside,secondary)
        if len(confirmed)==1:
            caption = next(iter(confirmed))
            basis = ("printed_caption_and_label_within_package_surface" if caption in PRINTED
                     else "affixation_caption_and_label_within_package_surface")
            proof.update(carrier="outer_package",basis=basis,
                         caption_bbox=next(b for t,b in seen if t==caption and encloses(tag_box,b)))
        return proof, []
    proof["basis"] = "no_confirmed_attachment"
    if "surface_boundary" in proof:
        return proof, []  # Only the original outlined-object path adjudicates hangtags.
    left,right = sorted([package,frame], key=lambda b:b[0])
    connection, ink = connection_profile(rows,left[2],right[0],max(left[1],right[1])+6,
                                         min(left[3],right[3])-6, bool({"附签","HANGTAG"}.intersection(inside,secondary)))
    if connection:
        proof.update(carrier="fixed_tag", **connection)
        proof["relation_bbox"] = normalize(connection["relation_px"],w,h)
    return proof, ink


def unaccounted_ink(rows, ocr, frame, second, geometry, joint_ink, *, classified_spans=(), stock=None):
    """Conservative negative-evidence gate for flat, ruled, high-contrast documents.
    Account for OCR word regions and long straight rules. Other ink blocks clearance.
    Called only after all recognized rows have been independently classified.
    """
    w, h = ocr["width"], ocr["height"]
    # Derive light flat stock colours only from wide, uninterrupted background bands.
    colours = {255}
    for row in rows[::max(1,h//80)]:
        for m in re.finditer(rb"([\xdc-\xff])\1{%d,}" % (w//2), row):
            colours.add(m.group(1)[0])
    table = bytes(0 if n in colours else 1 for n in range(256))
    mask = [bytearray(r.translate(table)) for r in rows]
    if stock:
        # The stock is bounded by four verified edges. Only its exposed surface
        # around the field card is background; markings inside the card remain.
        x0,y0,x1,y1 = stock["pixel_box"]
        l,t,r,b = frame
        shade = stock["face_shade"]
        clear = bytes(0 if n == shade else table[n] for n in range(256))
        for y in range(y0,y1):
            if t <= y < b:
                mask[y][x0:l] = rows[y][x0:l].translate(clear)
                mask[y][r:x1] = rows[y][r:x1].translate(clear)
            else:
                mask[y][x0:x1] = rows[y][x0:x1].translate(clear)
    word_boxes = [word["rect"] for line in ocr["lines"] for word in line["words"]]
    for line in second["lines"]:
        for word in line["words"]:
            x,y,ww,hh = word["rect"]
            word_boxes.append([frame[0]+x/2, frame[1]+y/2, ww/2, hh/2])
    word_boxes.extend([x, y, right-x, bottom-y] for x,y,right,bottom in classified_spans)
    for x,y,ww,hh in word_boxes:
        a,b = max(0,int(x)-2), min(w,round(x+ww)+3)
        for row in mask[max(0,int(y)-2):min(h,round(y+hh)+3)]:
            row[a:b] = bytes(b-a)
    # Only remove the verified card perimeter and an enclosing page outline.
    # A free-standing strike or annotation is never erased as a generic ruling.
    left,top,right,bottom = frame
    def clear_outline(x0,y0,x1,y1, open_top=False):
        for y in range(max(0,y0-5),min(h,y1+5)):
            raw = rows[y]
            if (not open_top and abs(y-y0)<=5 or abs(y-y1)<=5) and max(raw[x0:x1])<=168:
                mask[y][x0:x1] = bytes(x1-x0)
            for edge, step in ((x0,1),(x1-1,-1)):
                for k in range(6):
                    x = edge+step*k
                    if raw[x]>168:
                        break
                    mask[y][x]=0
    clear_outline(left,top,right,bottom)
    if stock:
        clear_outline(*stock["outline_px"])
    if geometry.get("package_bbox") and "surface_boundary" not in geometry:
        clear_outline(*pixels(geometry["package_bbox"],w,h))
    for x, y, end in joint_ink:
        for row in mask[y:end]:
            row[x] = 0
    outline = re.compile(rb"[\x00-\xa8]{%d,}" % max(40,right-left))
    for y in range(bottom+5,h):
        for m in outline.finditer(rows[y]):
            x0,x1=m.span()
            if x0>=left or x1<=right:
                continue
            first=y
            while first and rows[first-1][x0]<=168 and rows[first-1][x1-1]<=168:
                first-=1
            if first<top:
                clear_outline(x0,first,x1,y,open_top=True)
                break
        else:
            continue
        break
    remaining = sum(row.count(1) for row in mask)
    ys = [y for y,row in enumerate(mask) if 1 in row]
    bbox = ([min(mask[y].index(1) for y in ys), ys[0],
             max(mask[y].rindex(1) for y in ys)+1, ys[-1]+1] if ys else None)
    return remaining, bbox


def blank_around_number(color_rows, frame, number_box):
    """Inspect the visible card interior outside its independently read number line."""
    left, top, right, bottom = frame
    x0, y0, x1, y1 = number_box
    # Reserve the printed outline and antialiasing margin. Require whitespace
    # around the line and enough room to inspect at least one more text line.
    left, top, right, bottom = left + 5, top + 5, right - 5, bottom - 5
    if not (left < x0 - 3 < x1 + 3 < right and top < y0 - 3 < y1 + 3 < bottom):
        return False
    if max(y0 - top, bottom - y1) < y1 - y0:
        return False
    if color_rows is None:
        return False
    # Compare complete BGR pixels. Two different pastel surfaces can have the same minimum channel.
    pixel = color_rows[top][3*left:3*(left+1)]
    if min(pixel) < 224:
        return False
    for y in range(top, bottom):
        spans = ((left,right),) if y < y0-3 or y >= y1+3 else ((left,x0-3),(x1+3,right))
        if any(color_rows[y][3*a:3*b] != pixel*(b-a) for a,b in spans):
            return False
    return True


def reread_coverage_row(data, material, rows, frame, primary, secondary, neighbours):
    """Read the same unclassified row at two scales within its own certificate."""
    from .r035 import opaque_patch
    width, height = len(rows[0]), len(rows)
    x,y,right,bottom = pixels(primary, width, height)
    row_height = bottom-y
    if row_height <= 0:
        return None
    fx,fy,fr,fb = frame
    mapped = [fx + secondary[0]*(fr-fx), fy + secondary[1]*(fb-fy),
              fx + secondary[2]*(fr-fx), fy + secondary[3]*(fb-fy)]
    if any(abs(a-b) > row_height/3 for a,b in zip((x,y,right,bottom), mapped)):
        return None
    margin = round(row_height * 0.625)
    crop = [max(fx+4,x-margin),max(fy+4,y-margin),min(fr-4,right+margin),min(fb-4,bottom+margin)]
    if not encloses(crop, (x,y,right,bottom)) or opaque_patch(rows,crop):
        return None
    if any(crop[1] < pixels(box,width,height)[3] and pixels(box,width,height)[1] < crop[3]
           for box in neighbours):
        return None
    reads = []
    word_boxes = []
    for scale in (1,2):
        try:
            view = recognize(data,material,crop,scale=scale)
        except ExtractionFailure:
            return None
        lines = list(lines_by_row(view))
        fields = read_fields(view)
        if len(lines)!=1 or set(fields)!={"covered_models"} or not compact(lines[0][0]).startswith("覆盖型号:"):
            return None
        entry = fields["covered_models"][0]
        left,top,r,b = pixels(entry["bbox"],view["width"],view["height"])
        observed = (crop[0]+left/scale,crop[1]+top/scale,crop[0]+r/scale,crop[1]+b/scale)
        if any(abs(a-b) > row_height/3 for a,b in zip((x,y,right,bottom),observed)):
            return None
        reads.append(dict(entry,bbox=normalize(observed,width,height)))
        for line in view["lines"]:
            for word in line["words"]:
                wx,wy,ww,wh = word["rect"]
                word_boxes.append([round(crop[0]+wx/scale),round(crop[1]+wy/scale),
                                   round(crop[0]+(wx+ww)/scale),round(crop[1]+(wy+wh)/scale)])
    if compact(reads[0]["raw"]) != compact(reads[1]["raw"]):
        return None
    proof = number_reading("covered_models",reads[0],reads[1],rows,width,height)
    if not proof.get("value"):
        if not (reads[0]["text"]==reads[1]["text"] and re.fullmatch(r"[A-Za-z0-9]+",reads[0]["text"])):
            return None
        proof = dict(first=reads[0]["text"],second=reads[1]["text"],value=reads[0]["text"],
                     field_bbox=reads[0]["bbox"])
    return dict(crop_px=crop,field=reads[0],raw_reads=[r["raw"] for r in reads],proof=proof,
                word_boxes_px=word_boxes)


def inspect_record(data, material, ocr, rows=None, *, review_evidence=False, color_rows=None):
    if rows is None:
        color_rows = [] if review_evidence and set(read_fields(ocr)) == {"material_number"} else None
        rows = pixel_rows(ocr, color_rows=color_rows)
    w,h = ocr["width"], ocr["height"]
    fields = read_fields(ocr)
    seen = [(compact(raw), box) for raw,box in lines_by_row(ocr)]
    headings = [(HEADINGS[m[1]], box) for t,box in seen
                if (m := re.fullmatch(r"(包装资料|包装标签|证明文件)(?:/正面)?(?:档案[0-9]+)?", t))]
    result = dict(kind="unknown", voided="unknown", complete=False, readings={}, basis="unresolved_record")
    if not headings and material["role"]=="package_photos":
        from .f06_warn import TITLE
        # A heading on its own cannot establish label placement or active status.
        # Keep mixed descriptions, document titles and status marks out of headings.
        headings = [("package", box) for text,box in seen
                    if TITLE.fullmatch(text.upper()) and re.fullmatch(r"[A-Za-z\u4e00-\u9fff]+(?:[/／]正面)?", text)]
        if len(headings)==1:
            result["face_heading"] = True
    if not fields or len(headings)!=1 or any(len(entries)!=1 for entries in fields.values()):
        return result
    kind, header = headings[0]
    result.update(kind=kind, heading_bbox=header)
    expected = ({"model","material_number"} if kind=="package" else
                {"covered_models","material_number","start_date","end_date"})
    if not set(fields) <= expected:
        result["kind"] = "unknown"
        return result
    frame = enclosing_frame(rows, [pixels(v[0]["bbox"],w,h) for v in fields.values()])
    if frame is None:
        return result
    box = normalize(frame,w,h)
    result["frame_bbox"] = box
    stock = None
    if header[3] < box[1]:
        header_px = pixels(header,w,h)
        surface, boundary = filled_package_face(rows,header_px,minimum_shade=169)
        outline = enclosing_frame(rows,[header_px,frame]) if surface else None
        if outline and encloses(surface,frame) and encloses(outline,surface):
            stock = dict(boundary, outline_px=outline)
            result["framed_stock"] = stock
    second = recognize(data, material, frame)
    result["local_ocr"] = dict(pixel_crop=frame, scale=2, lines=second["lines"])
    local = read_fields(second)
    numeric_fields = {"material_number","start_date","end_date"}
    corroborate = numeric_fields | ({"model","covered_models"} if stock else set())
    for name in expected & fields.keys() & local.keys() & corroborate:
        if len(local[name]) == 1:
            result["readings"][name] = number_reading(name, fields[name][0], local[name][0], rows,w,h)
            if stock and not result["readings"][name].get("value"):
                from .annotation_lines import field_tail
                title = next(title for title,key in FIELDS.items() if key==name)
                first_tail = field_tail(ocr, fields[name][0], title, rows, [0,0,w,h])
                next_tail = field_tail(second, local[name][0], title, rows, frame)
                if first_tail and next_tail and first_tail[0][0]==next_tail[0][0] and first_tail[0][0].endswith((":", "：")):
                    result["readings"][name] = number_reading(name, dict(fields[name][0],text=first_tail[0][1]),
                                                               dict(local[name][0],text=next_tail[0][1]), rows,w,h)
    inside = [(t,b) for t,b in seen if encloses(box,b)]
    secondary = [compact(t) for t,_ in lines_by_row(second)]
    secondary_fields = {compact(entry["raw"]) for group in local.values() for entry in group}
    captions = PLACEMENT | {"附签","HANGTAG"} if kind=="package" else set()
    geometry, joint_ink = ({}, [])
    if kind == "package":
        geometry, joint_ink = carrier_geometry(rows, ocr, frame, seen, header, secondary)
        result["geometry"] = geometry
    if geometry.get("basis")=="printed_caption_and_label_within_package_surface":
        captions = captions | PRINTED
    secondary_extra = [t for t in secondary if t not in secondary_fields and
                       not status_mark(t) and t not in captions]
    first_marks = [(status_mark(t),b) for t,b in inside if status_mark(t)]
    second_marks = [status_mark(t) for t in secondary if status_mark(t)]
    field_rows = {compact(v[0]["raw"]) for v in fields.values()}
    outside = [(t,b) for t,b in seen if not encloses(box,b) and b!=header and
               b!=geometry.get("package_caption_bbox") and not ADMIN.fullmatch(t)]
    extras = [(t,b) for t,b in inside if t not in field_rows and not status_mark(t) and t not in captions]
    if (kind=="package" and material["role"]=="package_photos" and result.get("face_heading")
            and not outside and not first_marks and not second_marks and len(inside)==len(secondary)==3
            and set(fields)==set(local)==expected and len(extras)==len(secondary_extra)==1
            and extras[0][0]==secondary_extra[0] in {"附签","固定附签","HANGTAG"}):
        from .b001_surface import overlapping_tag
        from .annotation_lines import field_tail
        tag_geometry=overlapping_tag(rows,ocr,second,frame,header,extras[0][1])
        if tag_geometry:
            confirmed={}
            for title,name in (("型号","model"),("材料编号","material_number")):
                primary=fields[name][0]
                first_tail=field_tail(ocr,primary,title,rows,[0,0,w,h])
                local_tail=field_tail(second,local[name][0],title,rows,frame)
                if not first_tail or not local_tail or first_tail[0][0]!=local_tail[0][0] or not first_tail[0][0].endswith("："):
                    break
                proof=number_reading(name,dict(primary,text=first_tail[0][1]),
                                     dict(local[name][0],text=local_tail[0][1]),rows,w,h)
                if not proof.get("value"):
                    break
                confirmed[name]=proof
            if set(confirmed)==expected:
                result.update(geometry=tag_geometry,complete=True,voided="no",status_bbox=box,
                              readings=confirmed,basis="two_reads_on_closed_tag_and_accounted_scene")
                return result
    reread_boxes = []
    if (kind == "certificate" and material["role"] == "certificate_pages"
            and stock and not outside and not first_marks and not second_marks
            and len(extras) == len(secondary_extra) == 1 and len(inside) == len(secondary) == len(expected)
            and set(fields) == set(local) == numeric_fields
            and all(result["readings"].get(n,{}).get("value") for n in numeric_fields)):
        local_box = next(b for t,b in lines_by_row(second) if compact(t)==secondary_extra[0])
        neighbours = [b for t,b in seen if b!=extras[0][1]]
        reread = reread_coverage_row(data,material,rows,frame,extras[0][1],local_box,neighbours)
        if reread:
            result["coverage_reread"] = reread
            result["readings"]["covered_models"] = reread["proof"]
            fields["covered_models"] = local["covered_models"] = [reread["field"]]
            reread_boxes = reread["word_boxes_px"]
            extras, secondary_extra = [], []
    result["unclassified_rows"] = [t for t,b in outside+extras]+secondary_extra
    # Establish that no certificate page was supplied without asserting any field value or active status.
    # This gate only covers a flat, closed, single packaging record. Unaccounted marks defeat it.
    marks = [t for t,_ in extras] + secondary_extra
    if (kind == "package" and not outside and set(fields) == set(local) == expected
            and all(len(local[n]) == 1 for n in expected)
            and all(re.fullmatch(r"(?:记录)?状态[:。.·．]?(?:有效|已作废|作废|未作废)", t) for t in marks)):
        # For source inventory only, explain punctuation between words on already identified text rows.
        # Keep all intervening rows, margin and space to the right available for detecting additional content.
        spans = [pixels(b, w, h) for _,b in seen]
        residual, _ = unaccounted_ink(rows, ocr, frame, second, geometry, joint_ink, classified_spans=spans)
        result["single_package_only"] = residual <= 6
    if result["unclassified_rows"]:
        result["unclassified_regions"] = [b for t,b in outside+extras]
        for t,b in lines_by_row(second):
            if compact(t) in secondary_extra:
                x,y,right,bottom = frame
                result["unclassified_regions"].append(normalize(
                    [x+b[0]*(right-x), y+b[1]*(bottom-y), x+b[2]*(right-x), y+b[3]*(bottom-y)],w,h))
        result["basis"] = "unclassified_page_marks"
        return result
    residual, residual_box = unaccounted_ink(rows, ocr, frame, second, geometry, joint_ink,
                                           classified_spans=reread_boxes, stock=stock)
    result["unexplained_pixels"] = residual
    if residual > 6:
        result["unexplained_bbox"] = normalize(residual_box,w,h)
        result["basis"] = "ink_outside_recognized_regions"
        return result
    agreed = (set(fields)==expected==set(local) and all(len(local[n])==1 for n in expected)
              and all((re.fullmatch(PATTERNS[n],fields[n][0]["text"]) and
                      fields[n][0]["text"]==local[n][0]["text"]) or
                      re.fullmatch(PATTERNS[n], result["readings"].get(n,{}).get("value") or "")
                      for n in expected-{"material_number","start_date","end_date"})
              and all(result["readings"].get(n,{}).get("value") for n in expected & {"material_number","start_date","end_date"}))
    if len(first_marks)==1 and second_marks==[first_marks[0][0]]:
        result.update(voided=second_marks[0], status_bbox=first_marks[0][1], basis="twice_read_status_in_record")
    elif not first_marks and not second_marks and agreed and len(secondary)==len(inside):
        result.update(voided="no", status_bbox=box, basis="closed_record_two_reads_and_explained_page_ink")
    result["complete"] = bool(agreed and result["voided"]!="unknown")
    # A closed certificate can be fully inspected while a printed identifier is unreadable.
    # Require two spatially corresponding observations of every field and an explicit status.
    if (not agreed and kind == "certificate" and material["role"] == "certificate_pages"
            and result.get("status_bbox") and result["basis"] == "twice_read_status_in_record"
            and not re.fullmatch(PATTERNS["covered_models"], fields.get("covered_models",[{"text":""}])[0]["text"])
            and header[3] < box[1] and residual == 0 and len(inside) == len(secondary) == len(expected)+1
            and set(fields) == set(local) == expected and all(len(local[n]) == 1 for n in expected)
            and all(result["readings"].get(n, {}).get("value") for n in ("material_number","start_date","end_date"))
            and all(fields[n][0]["text"] and local[n][0]["text"] for n in expected)):
        def same_row(first, second_box):
            left, top, right, bottom = box
            mapped = (left+second_box[0]*(right-left), top+second_box[1]*(bottom-top),
                      left+second_box[2]*(right-left), top+second_box[3]*(bottom-top))
            overlap = max(0,min(first[2],mapped[2])-max(first[0],mapped[0])) * max(0,min(first[3],mapped[3])-max(first[1],mapped[1]))
            area = max((first[2]-first[0])*(first[3]-first[1]), (mapped[2]-mapped[0])*(mapped[3]-mapped[1]))
            return area > 0 and overlap >= 0.75*area

        status_local = next(b for raw,b in lines_by_row(second) if status_mark(compact(raw)))
        if (same_row(result["status_bbox"], status_local) and
                all(same_row(fields[n][0]["bbox"], local[n][0]["bbox"]) for n in expected)):
            result["complete"] = True
            result["scope_basis"] = "closed_certificate_all_rows_located_twice"

    if (review_evidence and kind == "package" and set(fields) == set(local) == {"material_number"}
            and len(inside) == len(secondary) == 1 and not first_marks and not second_marks
            and result["readings"].get("material_number", {}).get("value")):
        blank = blank_around_number(color_rows, frame, pixels(fields["material_number"][0]["bbox"], w, h))
        result["uniform_blank_interior_verified"] = blank
        if blank:
            result.update(complete=True, voided="no", status_bbox=box, absent_model_bbox=box,
                          basis="closed_number_only_label_with_verified_blank_interior")
    return result
