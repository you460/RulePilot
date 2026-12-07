"""Read paired model fields in one packaging record. No access to declarations."""
import re

from app.rules.r010 import Field, PackageFields
from app.rules.b001_normalization import normalize_model
from .annotation_lines import masked_region, page_box
from .b001_extract import enclosing_frame, lines_by_row, normalize, pixel_rows, pixels, recognize


KEY = re.compile(r"^\s*(主\s*型\s*号|兼\s*容\s*型\s*号)(?:\s*[:：]\s*|\s+|$)(.*)$")
MODEL = re.compile(r"[A-Za-z0-9]+(?:[ -]+[A-Za-z0-9]+)*")


def readings(ocr):
    fields = {}
    for text, box in lines_by_row(ocr):
        match = KEY.fullmatch(text)
        if match:
            name = "".join(match[1].split())
            fields.setdefault(name,[]).append((match[2].strip(),box))
    return fields


def inspect_page(data,material,log):
    src = {k:material[k] for k in ("material_id","page_index")}
    page = recognize(data,material)
    rows = pixel_rows(page)
    log["ocr"] = page
    w,h = page["width"],page["height"]
    def record(basis,fields=(),frame=None):
        log["basis"] = basis
        ref = dict(src,bbox=normalize(frame,w,h)) if frame else src
        return PackageFields(source=ref,fields=list(fields),basis=basis)

    if not any(re.match(r"^(包装资料|外包装|OUTERPACKAGE)(?:/|档案|$)", "".join(t.split()).upper())
               for t,_ in lines_by_row(page)):
        return record("包装表头未确认。")
    primary = readings(page)
    # Doubling the page can correct Windows OCR's displaced word boxes.
    scaled = recognize(data,material,[0,0,w,h]) if 4*w*h <= 8_000_000 else page
    log["position_ocr"] = scaled
    located = readings(scaled)
    if not located or any(len(v)!=1 for v in located.values()):
        return record("目标栏位未能唯一定位。")
    frames = [enclosing_frame(rows,[pixels(v[0][1],w,h)]) for v in located.values()]
    frame = frames[0]
    if not frame or any(other != frame for other in frames):
        return record("目标记录边界未确认。")
    crop = recognize(data,material,frame)
    log.update(crop_ocr=crop,frame_px=frame)
    local = readings(crop)
    fields = []
    for name,((text,bbox),) in located.items():
        box=pixels(bbox,w,h)
        status,values="unreadable",[]
        other=local.get(name,[])
        mask=masked_region(rows,box,frame)
        if len(other)==1 and mask is None:
            value,local_box=other[0]
            crop_px=page_box(local_box,frame)
            overlap=min(box[3],crop_px[3])>max(box[1],crop_px[1]) and min(box[2],crop_px[2])>max(box[0],crop_px[0])
            right=max(box[2],crop_px[2])+2
            band=rows[box[1]:box[3]]
            clear=right<frame[2]-4 and band and all(min(row[right:frame[2]-4])>=245 for row in band)
            original = primary.get(name, [])
            if len(original)==1 and normalize_model(original[0][0])==normalize_model(value):
                orig_px=pixels(original[0][1],w,h)
                if min(orig_px[3],box[3])>max(orig_px[1],box[1]) and min(orig_px[2],box[2])>max(orig_px[0],box[0]):
                    text=original[0][0]
            if overlap and clear and normalize_model(text)==normalize_model(value):
                parts=re.split(r"\s*[,，、;；/]\s*",text) if name=="兼容型号" else [text]
                if all(MODEL.fullmatch(part) for part in parts):
                    status,values="value",parts
                elif not text and primary.get(name) and not primary[name][0][0]:
                    status="blank"
        fields.append(Field(name=name,status=status,values=values,
                            source=dict(src,bbox=normalize(mask or box,w,h))))
    return record("同一包装记录内逐栏定位。",fields,frame)
