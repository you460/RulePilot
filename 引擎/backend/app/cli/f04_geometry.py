"""Translate visible carrier and badge geometry to source-page evidence."""
from app.rules.f04_geometry import CarrierPage, BadgePage
from .b001_extract import (carrier_geometry, compact, encloses, enclosing_frame,
                           lines_by_row, normalize, pixel_rows, pixels, read_fields, recognize)
from .r021 import face_around
from .r008 import clear_panel
from .annotation_lines import page_box


def inspect_carrier(data, material, log):
    source = {k: material[k] for k in ("material_id", "page_index")}
    unknown = CarrierPage(source=source)
    if material["role"] not in {"package_photos", "tag_photos", "product_photos"}:
        return unknown
    page = recognize(data, material)
    log["ocr"] = page
    w, h = page["width"], page["height"]
    seen = [(compact(raw).upper(), box) for raw, box in lines_by_row(page)]
    fields = read_fields(page).get("material_number", [])
    if len(fields) != 1 or not fields[0]["text"]:
        return unknown
    number = fields[0]
    rows = pixel_rows(page)
    frame = enclosing_frame(rows, [pixels(number["bbox"], w, h)])
    if not frame:
        return unknown
    crop = recognize(data, material, frame)
    log["crop_lines"] = crop["lines"]
    local = read_fields(crop).get("material_number", [])
    if len(local) != 1 or compact(local[0]["text"]) != compact(number["text"]):
        return unknown
    headers = [box for name, box in seen if name.startswith(("包装资料", "包装标签", "附签资料"))]
    if len(headers) != 1:
        return unknown
    secondary = [compact(raw).upper() for raw, _ in lines_by_row(crop)]
    proof, _ = carrier_geometry(rows, page, frame, seen, headers[0], secondary)
    log["geometry"] = proof
    kind = {
        "label_inside_package_outline": "package",
        "printed_caption_and_label_within_package_surface": "package",
        "affixation_caption_and_label_within_package_surface": "package",
        "continuous_stroke_touches_both_frames": "attached",
        "two_terminated_free_ends_and_open_gap": "detached",
    }.get(proof["basis"], "unknown")
    if kind == "attached" and not {"附签", "HANGTAG"}.intersection(secondary):
        kind = "unknown"
    regions = {key: dict(source, bbox=proof[key]) for key in
               ("package_bbox", "label_bbox", "relation_bbox") if key in proof}
    return CarrierPage(source=source, number=dict(source, bbox=number["bbox"]),
                       carrier=kind, regions=regions)


def single_flat_face(rows):
    background = rows[0][:1]
    if rows[0].strip(background) or rows[-1].strip(background):
        return None
    bands = [(y, len(row)-len(row.lstrip(background)), len(row.rstrip(background)))
             for y, row in enumerate(rows) if row.strip(background)]
    if not bands:
        return None
    top, left, right = bands[0]
    bottom = bands[-1][0]+1
    if left == 0 or right == len(rows[0]) or len(bands) != bottom-top:
        return None
    if any((start, end) != (left, right) for _, start, end in bands):
        return None
    if any(all(row[x] == background[0] for row in rows[top:bottom]) for x in range(left, right)):
        return None
    return left, top, right, bottom


def badge_component(rows, face, seed):
    """Follow the connected fill surrounding the title, within the face."""
    left, top, right, bottom = face
    limit = min(200_000, (right-left)*(bottom-top)//3)
    shade = rows[seed[1]][seed[0]]
    seen, pending = {seed}, [seed]
    while pending:
        x, y = pending.pop()
        for xx, yy in ((x-1, y), (x+1, y), (x, y-1), (x, y+1)):
            if (left <= xx < right and top <= yy < bottom and
                    rows[yy][xx] == shade and (xx, yy) not in seen):
                seen.add((xx, yy))
                pending.append((xx, yy))
        if len(seen) > limit:
            return None
    return seen


def inset_carrier(rows, face, badge):
    left, top, right, bottom = face
    x0, y0, x1, y1 = badge
    mid = (x0+x1)//2
    for y in (y0-1, y1):
        row = rows[y]
        shade = row[mid:mid+1]
        start = len(row[:mid].rstrip(shade))
        end = len(row)-len(row[mid:].lstrip(shade))
        if left < start <= x0 and x1 <= end < right and all(rows[i][mid] != shade[0] for i in (top, bottom-1)):
            return True
    return False


def flat_badge(material, rows, lines, crop_lines):
    if material.get("role") not in {"package_photos", "product_photos"} or len(rows)*len(rows[0]) > 2_400_000:
        return None
    titles = [box for name, box in lines if name == "练习标志"]
    excluded = ("说明卡", "说明书", "附件", "背面", "反面", "侧面")
    if len(titles) != 1 or any(word in name for name, _ in lines for word in excluded):
        return None
    face = single_flat_face(rows)
    if not face:
        return None
    left, top, right, bottom = face
    x0, y0, x1, y1 = titles[0]
    if not (left < x0 < x1 < right and top < y0 < y1 < bottom):
        return None
    mid = (x0+x1)//2
    for offset in range(1, max(2, (y1-y0)//3)):
        above, below = y0-offset, y1+offset
        if above <= top or below >= bottom:
            break
        if len(set(rows[above][x0:x1]+rows[below][x0:x1])) != 1:
            continue
        fill = badge_component(rows, face, (mid, above))
        if fill is None:
            return None
        if (mid, below) not in fill:
            continue
        a, b = min(x for x, _ in fill), min(y for _, y in fill)
        c, d = max(x for x, _ in fill)+1, max(y for _, y in fill)+1
        badge = (a, b, c, d)
        if not (left < a < x0 < x1 < c < right and top < b < y0 < y1 < d < bottom) or inset_carrier(rows, face, badge):
            continue
        if [compact(s) for s, _ in crop_lines(badge)] == ["练习标志"]:
            return face, badge
    return None


def framed_badge(rows, lines, crop_lines):
    h = len(rows)
    titles = [box for name, box in lines if name.startswith("练习")]
    if len(titles) == 1:
        frame = enclosing_frame(rows, titles)
        surface = face_around(rows, frame) if frame else None
        if surface:
            local = crop_lines(frame)
            if len(local) != 1 or compact(local[0][0]) != "练习标志":
                return None
            text_box = page_box(local[0][1], frame)
            if not clear_panel(rows, frame, [text_box]):
                return None
            face, shade = surface
            # Verify both horizontal transitions across the whole face.
            l, t, r, b = face
            if (0 < t < b < h and all(shade not in rows[y][l:r] for y in (t-1, b))
                    and all(rows[y][l:r].count(shade) == r-l for y in (t, b-1))
                    and sum(encloses(frame, box) for _, box in lines) == 1):
                return face, frame
    return None


def inspect_badge(data, material, log):
    source = {key: material[key] for key in ("material_id", "page_index")}
    page = recognize(data, material)
    log["ocr"] = page
    w, h = page["width"], page["height"]
    rows = pixel_rows(page)
    lines = [(compact(text), pixels(box, w, h)) for text, box in lines_by_row(page)]
    crops = {}

    def crop_lines(box):
        key = tuple(box)
        if key not in crops:
            page_crop = recognize(data, material, box)
            crops[key] = page_crop["lines"], list(lines_by_row(page_crop))
        log["badge_crop_lines"], local_lines = crops[key]
        return local_lines

    geometry = framed_badge(rows, lines, crop_lines) or flat_badge(material, rows, lines, crop_lines)
    if not geometry:
        return BadgePage(source=source)
    face, badge = geometry
    log.update(face_px=face, badge_px=badge)
    return BadgePage(source=source, face=dict(source, bbox=normalize(face, w, h)),
                     badge=dict(source, bbox=normalize(badge, w, h)),
                     face_y_sum=face[1]+face[3], badge_y_sum=badge[1]+badge[3])
