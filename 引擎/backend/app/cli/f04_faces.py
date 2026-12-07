"""Inspect closed single-column surfaces. Field values are immaterial to placement."""
import re
import unicodedata

from app.rules.f04_faces import FacePage, Surface
from .b001_extract import encloses, enclosing_frame, lines_by_row, normalize, pixel_rows, recognize
from .f01_views import CAPTION, FACES
from .count_geometry import align_text, ink_bbox
from .r026 import INK, bounds, components, is_disk
from .r035 import opaque_patch
from .r008 import clear_panel, jpeg_panel_clear
from .r021 import clear_face, face_around, jpeg_face


CARRIERS = {
    "商品本体": "body", "PRODUCTBODY": "body", "固定铭牌": "plate",
    "FIXEDPLATE": "plate", "可取下说明纸": "paper", "可自由取下的说明纸": "paper",
    "REMOVABLESHEET": "paper", "外包装": "package", "包装正面": "front",
    "型号标签": "model_label", "主型号标签": "model_label", "包装背面": "back", "包装侧面": "side", "PACKAGEFRONT": "front",
    "PACKAGEBACK": "back", "PACKAGESIDE": "side",
}
MARK = re.compile(r"^(主型号|型号|MODEL|序列号|SERIAL(?:NUMBER)?|S/N)(?:[:：.。·]|$)")
OTHER = re.compile(r"^(?:批次|BATCH):[A-Z0-9-]+$")


def read_prefix(data, material, frame, original, box, words, log):
    heading = re.match(r"^([\u4e00-\u9fff]+)[:：.·]", original)
    if not heading:
        return None
    # A distinct, narrow separator locates the physical right edge of the key.
    n = len(heading[1])
    if n >= len(words) or words[n][2]-words[n][0] >= (box[3]-box[1])//2:
        return None
    left, top, right, bottom = frame
    prefix = [max(left+4, box[0]-8), max(top+4, box[1]-8),
              min(right-4, words[n][0]-1), min(bottom-4, box[3]+8)]
    if prefix[0] >= prefix[2] or prefix[1] >= prefix[3]:
        return None
    line = [prefix[0], prefix[1], min(right-4, box[2]+8), prefix[3]]
    readings = []
    for region in (prefix, line):
        found = list(lines_by_row(recognize(data, material, region, scale=1)))
        if len(found) != 1:
            return None
        readings.append(unicodedata.normalize("NFKC", "".join(found[0][0].split())))
    log.update(prefix_read=readings[0], line_read=readings[1])
    key = MARK.match(readings[1])
    return key[1] if key and key[1] == readings[0] else None


def printed_package_panel(data, material, rows, frames, surfaces, recognized, log, ref):
    """Bind a single printed panel to a separately captioned, continuous package face."""
    from .f04_geometry import single_flat_face

    if material["role"] != "package_photos" or len(frames) != 2 or len(surfaces) != 1:
        return False
    parent = surfaces[0]
    if parent.kind not in {"front", "back", "side", "left", "right", "top", "bottom", "package"}:
        return False
    outer = recognized[0]
    child = next(box for box in frames if box != outer)
    if not encloses(outer, child) or len(frames[outer]) != 1:
        return False
    jpeg = material["media_type"] == "image/jpeg"
    stock = jpeg_face(rows, child) if jpeg else face_around(rows, child)
    if not stock or not encloses(outer, stock[0]) or not encloses(stock[0], frames[outer][0][1]):
        return False
    if not clear_face(rows, stock[0], stock[1], [child, frames[outer][0][1]]):
        if not jpeg:
            return False
        from .f02_identity import jpeg_clear_face
        if not jpeg_clear_face(rows, stock[0], stock[1], [child, frames[outer][0][1]]):
            return False
    flat = single_flat_face(rows)
    if flat is None or not encloses(flat, outer):
        return False
    # A caption belonging to a loose card, tag or second view prevents transfer.
    if len(frames[child]) != 1:
        return False
    original, box, words = frames[child][0]
    if not jpeg_panel_clear(data, rows, child, [*words, box]) or opaque_patch(rows, box):
        return False
    reads = []
    for scale in (1, 2):
        crop = recognize(data, material, child, scale=scale)
        lines = list(lines_by_row(crop))
        if len(lines) != 1:
            return False
        reads.append("".join(unicodedata.normalize("NFKC", lines[0][0]).upper().split()))
    log["printed_panel"] = dict(boundary=list(child), readings=reads)
    neutral = original == "包装说明" and all(s == original for s in reads)
    keys = [m[1] if (m := MARK.match(s)) else None for s in reads]
    if not neutral:
        if None in keys:
            local = read_prefix(data, material, child, original, box, words, log["printed_panel"])
            keys = [key or local for key in keys]
        if keys[0] is None or keys[0] != keys[1]:
            return False
        initial = MARK.match(original)
        if initial and initial[1] != keys[0]:
            return False
    changes = {"complete": True}
    if not neutral:
        key = "model" if keys[0] in ("主型号", "型号", "MODEL") else "serial"
        changes[key] = [*getattr(parent, key), ref(box)]
    surfaces[0] = Surface.model_validate({**parent.model_dump(), **changes})
    return True


def inspect_page(data, material, log):
    page = recognize(data, material)
    rows = pixel_rows(page)
    w, h = page["width"], page["height"]
    log["ocr"] = page
    src = {k: material[k] for k in ("material_id", "page_index")}

    def ref(box):
        return dict(src, bbox=normalize(box, w, h))

    frames = {}
    # Keep OCR lines separate even when two different carriers share a scanline.
    for line in page["lines"]:
        words = [[round(x), round(y), round(x + dx), round(y + dy)]
                 for word in line["words"] for x, y, dx, dy in [word["rect"]]]
        if not words:
            continue
        box = [min(b[0] for b in words), min(b[1] for b in words),
               max(b[2] for b in words), max(b[3] for b in words)]
        frame = enclosing_frame(rows, [box])
        if frame:
            text = "".join(unicodedata.normalize("NFKC", line["text"]).upper().split())
            frames.setdefault(tuple(frame), []).append((text, align_text(rows, box) or box, words))

    surfaces = []
    recognized = []
    for frame, readings in frames.items():
        captions, model, serial, known_words = [], [], [], []
        unknown = False
        for text, box, words in readings:
            face = CAPTION.fullmatch(text)
            kind = FACES[face[1]] if face else CARRIERS.get(text)
            match = MARK.match(text)
            if kind:
                captions.append((kind, box))
            elif match:
                dest = model if match[1] in ("主型号", "型号", "MODEL") else serial
                dest.append(ref(box))
            elif not OTHER.fullmatch(text):
                unknown = True
            known_words.extend(words)
        if len(captions) != 1:
            continue
        kind, caption = captions[0]
        complete = not unknown and jpeg_panel_clear(data, rows, frame, known_words)
        left, top, right, bottom = frame
        interior = [left+4, top+4, right-4, bottom-4]
        mask = opaque_patch(rows, interior)
        if mask:
            complete = False
            # Inspect the text immediately beside the covered value. A patch
            # covering the field name gives no positive evidence.
            ml, mt, _, mb = mask
            crop = [interior[0], max(interior[1], mt-14), ml, min(interior[3], mb+14)]
            nested = any(child != frame and encloses(frame, child) for child in frames)
            if not nested and not (model or serial) and crop[2]-crop[0] > 20 and ink_bbox(rows, crop):
                reading = recognize(data, material, crop)
                log.setdefault("field_crops", []).append(dict(region=crop, ocr=reading))
                candidates = list(lines_by_row(reading))
                if len(candidates) == 1:
                    raw, _ = candidates[0]
                    field = "".join(unicodedata.normalize("NFKC", raw).upper().split())
                    match = MARK.match(field)
                    actual = ink_bbox(rows, crop)
                    if match and enclosing_frame(rows, [actual]) == list(frame):
                        target = model if match[1] in ("主型号", "型号", "MODEL") else serial
                        target.append(ref(actual))
        fasteners = []
        if kind == "plate":
            # Two separately visible corner rivets on the simulated fixed plate.
            margin = min(40, (right-left)//4, (bottom-top)//4)
            for x in (left+5, right-margin-5):
                y = top+5
                corner = [row[x:x+margin] for row in rows[y:y+margin]]
                disks = [bounds(c) for c in components(corner, INK) if is_disk(c, bounds(c))]
                if len(disks) == 1:
                    a, b, c, d = disks[0]
                    fasteners.append(ref([x+a,y+b,x+c,y+d]))
        surfaces.append(Surface(kind=kind, boundary=ref(frame), caption=ref(caption),
                                model=model, serial=serial, complete=complete, fasteners=fasteners))
        recognized.append(frame)
    # A fixed plate is supported only inside a separately identified body.
    # A loose paper inside the silhouette stays a distinct carrier.
    for plate, frame in zip(surfaces, recognized):
        if plate.kind not in {"plate", "model_label"}:
            continue
        parents = [(s, f) for s, f in zip(surfaces, recognized) if f != frame and encloses(f, frame)]
        if len(parents) != 1:
            continue
        parent = parents[0][0]
        if parent.kind == "body" and plate.kind == "plate" and len(plate.fasteners) == 2:
            parent.serial.extend(plate.serial)
        if parent.kind in {"front", "package"} and plate.kind == "model_label":
            parent.model.extend(plate.model)
    complete = printed_package_panel(data, material, rows, frames, surfaces, recognized, log, ref)
    outer_clear = bool(surfaces) and clear_face(rows, [0, 0, w, h], 255, recognized)
    if not outer_clear and surfaces and material["media_type"] == "image/jpeg":
        from .f02_identity import jpeg_clear_face
        from .r035 import jpeg_surface_clear
        outer_clear = (jpeg_clear_face(rows, [0, 0, w, h], 255, recognized)
                       or jpeg_surface_clear(data, rows, [0, 0, w, h], 255, recognized))
    complete |= outer_clear
    return FacePage(source=src, surfaces=surfaces, complete=complete)

