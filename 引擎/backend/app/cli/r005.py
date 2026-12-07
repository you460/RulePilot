"""Extract field, mask and independent identifier from one bounded record."""
import re

from app.rules.b001_normalization import normalize_model
from app.rules.r005 import Field, PackageView
from .annotation_lines import masked_region, page_box
from .b001_extract import encloses, enclosing_frame, normalize, number_reading, pixel_rows, pixels, read_fields, recognize


def inspect_page(data, material, log):
    src = {k: material[k] for k in ("material_id", "page_index")}
    ocr = recognize(data, material)
    rows = pixel_rows(ocr)
    log["ocr"] = ocr
    w, h = ocr["width"], ocr["height"]
    first = read_fields(ocr)
    keys = ("model", "material_number")
    boxes = [pixels(e["bbox"], w, h) for key in keys for e in first.get(key, [])]
    frames = {tuple(f) for box in boxes if (f := enclosing_frame(rows, [box]))}
    if len(frames) != 1:
        return PackageView(source=src, fields={})
    frame = list(frames.pop())
    if not all(encloses(frame, b) for b in boxes):
        return PackageView(source=src, fields={})
    crop = recognize(data, material, frame)
    local = read_fields(crop)
    crop.pop("raster", None)
    log.update(frame_px=frame, crop_ocr=crop, reads={})
    def ref(box):
        return dict(src, bbox=normalize(box, w, h))
    fields = {}
    for key in keys:
        full, zoom = first.get(key, []), local.get(key, [])
        if max(len(full), len(zoom)) != 1:
            continue
        box = pixels(full[0]["bbox"], w, h) if full else page_box(zoom[0]["bbox"], frame)
        other = page_box(zoom[0]["bbox"], frame) if zoom else box
        if max(box[0],other[0]) >= min(box[2],other[2]) or max(box[1],other[1]) >= min(box[3],other[3]):
            continue
        fields[key] = Field(source=ref(box), status="unknown")
        mask = masked_region(rows, box, frame) or masked_region(rows, other, frame)
        if mask:
            fields[key] = Field(source=ref(box), status="covered", mask=ref(mask))
            continue
        if not full or not zoom:
            continue
        right = max(box[2], other[2])+3
        if right >= frame[2]-4 or any(min(r[right:frame[2]-4]) < 245 for r in rows[box[1]:box[3]]):
            continue
        values = [re.sub(r"^·\s+", "", e["text"]) for e in (full[0],zoom[0])]
        value = None
        if key == "material_number":
            proof = number_reading(key, full[0], zoom[0], rows, w, h)
            log["reads"][key] = proof
            value = proof.get("value")
            if not value and values[0] == values[1] and re.fullmatch(r"[A-Za-z0-9]+",values[0]):
                value = values[0]
        elif all(re.fullmatch(r"[A-Za-z0-9][ A-Za-z0-9._-]*", v) for v in values):
            if normalize_model(values[0]) == normalize_model(values[1]):
                value = normalize_model(values[0])
        if value:
            fields[key] = Field(source=ref(box), status="clear", value=value)
    return PackageView(source=ref(frame), fields=fields)
