"""Inspect closed single-column surfaces. Field values are immaterial to placement."""
import re
import unicodedata

from app.rules.f04_faces import FacePage, Surface
from .b001_extract import encloses, enclosing_frame, lines_by_row, normalize, pixel_rows, recognize
from .f01_views import CAPTION, FACES
from .count_geometry import align_text, ink_bbox
from .r026 import INK, bounds, components, is_disk
from .r035 import opaque_patch
from .r008 import clear_panel
from .r021 import clear_face


CARRIERS = {
    "商品本体": "body", "PRODUCTBODY": "body", "固定铭牌": "plate",
    "FIXEDPLATE": "plate", "可取下说明纸": "paper", "可自由取下的说明纸": "paper",
    "REMOVABLESHEET": "paper", "外包装": "package", "包装正面": "front",
    "型号标签": "model_label", "主型号标签": "model_label", "包装背面": "back", "包装侧面": "side", "PACKAGEFRONT": "front",
    "PACKAGEBACK": "back", "PACKAGESIDE": "side",
}
MARK = re.compile(r"^(主型号|型号|MODEL|序列号|SERIAL(?:NUMBER)?|S/N)(?:[:：.。·]|$)")
OTHER = re.compile(r"^(?:批次|BATCH):[A-Z0-9-]+$")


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
        complete = not unknown and clear_panel(rows, frame, known_words)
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
    complete = bool(surfaces) and clear_face(rows, [0, 0, w, h], 255, recognized)
    return FacePage(source=src, surfaces=surfaces, complete=complete)

