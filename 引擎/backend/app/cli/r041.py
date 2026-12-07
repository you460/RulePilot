"""Bind the printed nominal weight to its field, retaining the decimal glyph."""
import re

from app.rules.b001_normalization import normalize_text
from app.rules.r041 import WeightPage
from .b001_extract import encloses, lines_by_row, normalize, pixel_rows, pixels, recognize
from .r035 import inspect_page as inspect_text, opaque_patch, panels

KEY=re.compile(r"^\s*标\s*称\s*重\s*量")
VALUE=re.compile(r"[^0-9+\-]*?([+\-]?[0-9][0-9\s.·。]*)\s*(kg|g)\s*$")


def transcription(raw):
    """Recognize the entire suffix. A misread field separator is independently checked in pixels."""
    match=KEY.match(raw)
    if not match:
        return None
    tail=normalize_text(raw[match.end():])
    m=VALUE.fullmatch(tail)
    if not m:
        return None
    prefix=tail[:m.start(1)].strip()
    if len(prefix)>1 and not re.fullmatch(r"[:：.·。]\s*[.·。一]",prefix):
        return None
    value=m[1].strip()
    parts=re.split(r"[.·。]",value)
    if len(parts)>2 or any(not p.strip() for p in parts):
        return None
    return dict(digits="".join(re.findall(r"[0-9]",value)),sign=value[0] if value[0] in "+-" else "",
                point=len(re.findall(r"[0-9]",parts[0])) if len(parts)==2 else None,unit=m[2])


def glyphs(rows,frame):
    l,t,r,b=frame
    left=l+4
    band=rows[t+4:b-4]
    occupied=bytes(any(row[x]<140 for row in band) for x in range(left,r-4))
    result=[]
    for m in re.finditer(b"\x01+",occupied):
        x,end=left+m.start(),left+m.end()
        ys=bytes(min(row[x:end])<140 for row in band)
        runs=[(t+4+v.start(),t+4+v.end()) for v in re.finditer(b"\x01+",ys)]
        result.append(([x,runs[0][0],end,runs[-1][1]],runs))
    return result


def printed_value(rows,frame,reads):
    first,second=reads
    if any(first[k]!=second[k] for k in ("digits","unit")):
        return None
    shapes=glyphs(rows,frame)
    # A colon has two short, separate vertical runs in the same narrow column.
    colons=[i for i,(box,runs) in enumerate(shapes) if i>=3 and len(runs)==2 and
            box[2]-box[0] < .45*(box[3]-box[1]) and all(end-start <= 2*(box[2]-box[0]) for start,end in runs)]
    if len(colons)!=1:
        return None
    tail=[box for box,_ in shapes[colons[0]+1:]]
    units=len(first["unit"])
    if len(tail)<=units:
        return None
    numeric=tail[:-units]
    height=max(b-t for _,t,_,b in numeric)
    baseline=max(b for _,_,_,b in numeric)
    digits=first["digits"]
    number=""
    point=None
    count=0
    l,t,r,b=numeric[0]
    minus=r-l>=2*(b-t) and .24*height <= baseline-b <= .7*height
    if any(rd["sign"]=="+" or (rd["sign"]=="-" and not minus) for rd in reads):
        return None
    if minus:
        numeric.pop(0)
        number="-"
    for i,(l,t,r,b) in enumerate(numeric):
        if i and l-numeric[i-1][2]>.55*height:
            return None
        if b-t>=.7*height and abs(b-baseline)<=.2*height and count<len(digits):
            number+=digits[count]
            count+=1
        elif (point is None and 0<count<len(digits) and b-t<=.28*height and
              r-l<=.28*height and abs(b-baseline)<=.15*height and .55<=(r-l)/(b-t)<=1.8):
            point=count
            number+="."
        else:
            return None
    if point is not None and not any(rd["point"]==point for rd in reads):
        return None
    if count!=len(digits) or any(rd["point"] not in (None,point) for rd in reads):
        return None
    return number,first["unit"],tail


def inspect_page(data,material,log):
    src={k:material[k] for k in ("material_id","page_index")}
    page=recognize(data,material)
    rows=pixel_rows(page)
    log["ocr"]=page
    w,h=page["width"],page["height"]
    lines=[(raw,pixels(b,w,h)) for raw,b in lines_by_row(page)]
    captions={m[1] for raw,_ in lines if (m:=re.match(r"^包装资料/(正面|背面)(?:$|档案)","".join(raw.split())))}
    caption={"正面":"front","背面":"back"}.get(next(iter(captions))) if len(captions)==1 else None
    def result(basis,box=None,**extra):
        return WeightPage(source=src,caption_face=caption,field=dict(src,bbox=normalize(box,w,h)) if box else None,
                          basis=basis,**extra)
    if len(captions)>1:
        return result("包装页出现冲突面标题。")
    jpeg = material["media_type"] == "image/jpeg"
    frames=[f for f,_ in panels(rows, jpeg=jpeg)]
    entries=[(raw,box,f) for raw,box in lines if KEY.match(raw) for f in frames if encloses(f,box)]
    if not entries and not any(KEY.match(raw) for raw,_ in lines):
        # Reuse the existing two-read text/coverage proof only for proving absence.
        text=inspect_text(data,material,log)
        absent=text.complete and bool(text.readings) and all(
            re.match(r"^(?:净重|总重|容量|长度|高度|宽度)\s*[:：]",v.text) for v in text.readings)
        if absent:
            return WeightPage(source=src,field=text.source,caption_face=caption,absent=True,
                              basis="完整包装面只见其他已识别的参数字段。")
        return result("标称重量字段或检查范围未确认。")
    if len(entries)!=1:
        return result("标称重量字段未唯一定位。")
    raw,box,frame=entries[0]
    l,t,r,b=frame
    log.update(frame_px=frame,raw=raw)
    mask=opaque_patch(rows,[l+4,t+4,r-4,b-4])
    if mask:
        log["opaque_px"]=mask
        return result("标称重量区域可见遮挡。",mask)
    primary=transcription(raw)
    log["crop_attempts"]=[]
    verified=None
    # Re-read the same bounded field without its enclosing rule if the border
    # disrupted OCR. Each candidate still needs the page reading and glyph proof.
    for region in (frame,[l+4,t+4,r-4,b-4]):
        crop=recognize(data,material,region)
        local=[s for s,_ in lines_by_row(crop)]
        log["crop_attempts"].append(dict(region=region,ocr=crop,raw=local))
        secondary=transcription(local[0]) if len(local)==1 else None
        if primary and secondary:
            verified=printed_value(rows,frame,[primary,secondary])
            if verified:
                break
    if not verified:
        return result("两次读数与原图字形无法共同确认数值、符号和单位。",box)
    number,unit,boxes=verified
    log.update(numeric_and_unit_px=boxes,parsed_number=number,unit=unit)
    return result("已核对标称重量字段、单位及原图数字和小数点位置。",frame,number=number,unit=unit)
