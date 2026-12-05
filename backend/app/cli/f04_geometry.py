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


def inspect_badge(data, material, log):
    source = {k: material[k] for k in ("material_id", "page_index")}
    page = recognize(data, material)
    log["ocr"] = page
    w, h = page["width"], page["height"]
    rows = pixel_rows(page)
    lines = [(compact(raw), pixels(box, w, h)) for raw, box in lines_by_row(page)]
    titles = [box for name, box in lines if name.startswith("练习")]
    if len(titles) == 1:
        frame = enclosing_frame(rows, titles)
        surface = face_around(rows, frame) if frame else None
        if surface:
            crop = recognize(data, material, frame)
            log["badge_crop_lines"] = crop["lines"]
            local = list(lines_by_row(crop))
            if len(local) != 1 or compact(local[0][0]) != "练习标志":
                return BadgePage(source=source)
            text_box = page_box(local[0][1], frame)
            if not clear_panel(rows, frame, [text_box]):
                return BadgePage(source=source)
            face, shade = surface
            # Verify both horizontal transitions across the whole face.
            l, t, r, b = face
            if (0 < t < b < h and all(shade not in rows[y][l:r] for y in (t-1,b))
                    and all(rows[y][l:r].count(shade) == r-l for y in (t,b-1))
                    and sum(encloses(frame, box) for _, box in lines) == 1):
                log.update(face_px=face, badge_px=frame)
                return BadgePage(source=source, face=dict(source, bbox=normalize(face,w,h)),
                                 badge=dict(source, bbox=normalize(frame,w,h)),
                                 badge_y_sum=frame[1]+frame[3], face_y_sum=t+b)
    return BadgePage(source=source)
