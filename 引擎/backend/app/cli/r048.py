"""Locate certificate dates by field name and confirm separators on the original PNG."""
import re

from app.rules.r048 import CertificateDates, DateField, FIELDS, date_value
from .annotation_lines import page_box
from .b001_extract import enclosing_frame, lines_by_row, normalize, number_reading, pixel_rows, pixels, recognize
from .r035 import opaque_patch

KEYS={name:re.compile(r"^\s*"+r"\s*".join(name)+r"(?:\s*[:：。·]\s*|\s+|$)") for name in FIELDS}


def dated_lines(ocr):
    for raw,bbox in lines_by_row(ocr):
        for name,pattern in KEYS.items():
            match=pattern.match(raw)
            if match:
                yield name,dict(raw=raw,bbox=bbox,text=raw[match.end():].strip())
                break


def inspect_page(data,material,log):
    src={k:material[k] for k in ("material_id","page_index")}
    if material["role"]!="certificate_pages":
        return CertificateDates(source=src,identified=False,fields=[])
    page=recognize(data,material)
    rows=pixel_rows(page)
    log["ocr"]=page
    w,h=page["width"],page["height"]
    headings=[pixels(b,w,h) for raw,b in lines_by_row(page)
              if re.match(r"^证明文件(?:/|档案|$)","".join(raw.split()))]
    if len(headings)!=1:
        return CertificateDates(source=src,identified=False,fields=[])
    def ref(box):
        return dict(src,bbox=normalize(box,w,h))
    crops={}
    log["crops"]=[]
    log["date_fields"]=[]
    fields=[]
    for name,entry in dated_lines(page):
        box=pixels(entry["bbox"],w,h)
        frame=enclosing_frame(rows,[box])
        info=dict(name=name,raw=entry["raw"],field_px=box,frame_px=frame)
        log["date_fields"].append(info)
        value=None
        basis="字段未在可辨证书区域内得到独立复读。"
        if frame:
            l,t,r,b=frame
            band=[l+4,max(t+4,box[1]-3),r-4,min(b-4,box[3]+3)]
            patch=opaque_patch(rows,band)
            if patch:
                info["occlusion_px"]=patch
                basis="该字段的值区可见遮挡。"
            else:
                key=tuple(frame)
                if key not in crops:
                    crop=recognize(data,material,frame)
                    crops[key]=list(dated_lines(crop))
                    log["crops"].append(dict(frame_px=frame,ocr=crop))
                matches=[]
                for other_name,other in crops[key]:
                    other_box=page_box(other["bbox"],frame)
                    if (other_name==name and min(box[2],other_box[2])>max(box[0],other_box[0])
                            and abs((box[1]+box[3])-(other_box[1]+other_box[3]))<=2*(box[3]-box[1])):
                        matches.append(other)
                if len(matches)==1:
                    proof=number_reading(name,entry,matches[0],rows,w,h)
                    info["proof"]=proof
                    if proof.get("value") and date_value(proof["value"]):
                        value=proof["value"]
                        basis="整页和局部数字读数一致，并在原图核验了两个日期分隔符。"
                    else:
                        basis="数字、原图分隔符或公历日期未获确认。"
        fields.append(DateField(name=name,source=ref(box),raw=entry["raw"],value=value,basis=basis))
    return CertificateDates(source=ref(headings[0]),identified=True,fields=fields)
