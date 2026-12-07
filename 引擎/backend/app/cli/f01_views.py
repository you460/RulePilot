"""Read bounded packaging views and labelled variable fields from source pixels."""
import re
import unicodedata

from app.rules.f01_views import Reading, View
from .b001_extract import enclosing_frame, lines_by_row, normalize, pixel_rows, pixels, recognize
from .r021 import clear_face
from .r035 import opaque_patch
from .f01_boundary import FOREIGN_SOURCE, panel_view

FACES = {"正面":"front","背面":"back","左面":"left","右面":"right","顶面":"top","底面":"bottom"}
CAPTION = re.compile(r"(?:外包装|包装资料)/?(正面|背面|左面|右面|顶面|底面)")
FIELD = re.compile(r"^(批\s*次\s*号|序\s*列\s*号|型\s*号|批\s*次\s*备\s*注)\s*[:：]?\s*(.*)$")


def parse(raw):
    text = unicodedata.normalize("NFKC", raw).strip()
    m = FIELD.fullmatch(text)
    if not m:
        return None
    return "".join(m[1].split()), m[2].strip()


def inspect_page(data, material, log):
    source = {k: material[k] for k in ("material_id","page_index")}
    page = recognize(data,material)
    rows = pixel_rows(page)
    w,h = page["width"],page["height"]
    log.update(ocr=page, regions=[])
    page_lines = [(raw,pixels(box,w,h)) for raw,box in lines_by_row(page)]
    foreign_boxes = [box for s,box in page_lines if FOREIGN_SOURCE.search("".join(s.split()))]
    view = panel_view(data,material,rows,page_lines)
    if view:
        log["panel_view"] = view
        title = dict(source,bbox=normalize(view["title"],w,h))
        reading = Reading(source=title,key=view["face"],raw=view["raw"])
        if view["exhaustive"]:
            return View(source=source,faces=[reading],fields=[],faces_complete=True,fields_complete=True)
    frames = {}
    for raw, box in page_lines:
        frame = enclosing_frame(rows,[box])
        if frame:
            frames.setdefault(tuple(frame),[]).append((raw,box))
    faces, fields = [], []
    # On this supported layout every view is independently outlined on a
    # clean sheet. Unexplained marks preclude an exhaustive negative finding.
    jpeg = material["media_type"] == "image/jpeg"
    complete = bool(frames) and clear_face(rows,[0,0,w,h],255,list(frames))
    if not complete and frames and jpeg:
        from .f02_identity import jpeg_clear_face
        from .r035 import jpeg_surface_clear
        complete = (jpeg_clear_face(rows,[0,0,w,h],255,list(frames))
                    or jpeg_surface_clear(data,rows,[0,0,w,h],255,list(frames)))
    face_complete = field_complete = complete
    for frame, lines in frames.items():
        l,t,r,b = frame
        inside = [l+4,t+4,r-4,b-4]
        def ref(box):
            return dict(source,bbox=normalize(box,w,h))
        # Windows OCR boxes can drift on sparse pages. Bind each reading to
        # a distinct horizontal ink band of the bounded, single-column view.
        x0,y0,x1,y1 = inside
        bands = [m.span() for m in re.finditer(b"\x01+",bytes(min(row[x0:x1]) < 200 for row in rows[y0:y1]))]
        aligned = []
        used = set()
        for raw,box in lines:
            center = (box[1]+box[3])/2
            nearby = [(a,e) for a,e in bands if abs(y0+(a+e)/2-center) < max(e-a,box[3]-box[1])]
            if len(nearby) != 1 or nearby[0] in used:
                field_complete = face_complete = False
                continue
            a,e = nearby[0]
            used.add((a,e))
            strip = rows[y0+a:y0+e]
            xs = [x for x in range(x0,x1) if any(row[x]<200 for row in strip)]
            aligned.append((raw,[min(xs),y0+a,max(xs)+1,y0+e]))
        lines = aligned
        captions = []
        product = False
        for raw, box in lines:
            title = "".join(raw.split())
            m = CAPTION.fullmatch(title)
            if m:
                captions.append(Reading(source=ref(box),key=FACES[m[1]],raw=raw))
            product |= title in ("商品本体","铭牌","附签")
        competing = any(l<=(x+z)/2<=r and t<=(y+end)/2<=b for x,y,z,end in foreign_boxes)
        identified = (len(captions)==1 and not product and not competing
                      and material["role"] in ("package_photos","product_photos")) or (not captions and product)
        log["regions"].append(dict(frame_px=frame, identified=identified))
        if not identified:
            face_complete = field_complete = False
            continue
        faces.extend(captions)
        def padded(box, scale):
            pad = max(6, round((box[3]-box[1])*scale))
            return [max(inside[0],box[0]-pad),max(inside[1],box[1]-pad),
                    min(inside[2],box[2]+pad),min(inside[3],box[3]+pad)]
        known_boxes = [padded(box,.35) for _,box in lines]
        explained = clear_face(rows,inside,255,known_boxes)
        if not explained and jpeg:
            from .r008 import jpeg_panel_clear
            explained = jpeg_panel_clear(data,rows,frame,known_boxes)
        field_complete &= explained
        face_complete &= explained
        for raw, box in lines:
            if CAPTION.fullmatch("".join(raw.split())) or "".join(raw.split()) in ("商品本体","铭牌","附签"):
                continue
            primary = parse(raw)
            if primary and primary[0] in ("型号","批次备注"):
                continue
            band = [inside[0],padded(box,.35)[1],inside[2],padded(box,.35)[3]]
            mask = opaque_patch(rows,band)
            accepted = None
            readings = []
            if primary:
                readings.append(primary)
            if not mask:
                for scale in (1.1, 1.7):
                    region = padded(box,scale)
                    crop = recognize(data,material,region)
                    local = [parse(s) for s,_ in lines_by_row(crop)]
                    log["regions"][-1].setdefault("crops",[]).append(dict(region_px=region,ocr=crop))
                    if len(local)==1 and local[0]:
                        readings.append(local[0])
                    if readings and readings.count(readings[-1]) >= 2:
                        if primary is None or primary == readings[-1]:
                            accepted = readings[-1]
                        break
            key_value = accepted or primary or next(iter(readings),None)
            if not key_value or key_value[0] not in ("序列号","批次号"):
                field_complete = False
                continue
            key, value = key_value
            verified = value if accepted and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*",value) else None
            fields.append(Reading(source=ref(mask or box),key=key,raw=raw,value=verified))
    if view:
        if not any(r.key==reading.key for r in faces):
            faces.append(reading)
        face_complete = False
    return View(source=source,faces=faces,fields=fields,faces_complete=bool(face_complete),
                fields_complete=bool(field_complete))
