"""Bind case-sensitive readings to visible text panels and account for unread ink."""
import re

from app.rules.b001_normalization import normalize_text
from app.rules.r035 import LanguagePage, Reading
from .annotation_lines import page_box
from .b001_extract import encloses, lines_by_row, normalize, pixel_rows, pixels, recognize
from .r008 import clear_panel
from .r021 import clear_face, face_around, jpeg_face


def panels(rows, *, jpeg=False):
    """Closed rectangular panels on a separately visible flat supporting surface."""
    spans={}
    limit = 180 if jpeg else 168
    pat = rb"[\x00-\xb4]{40,}" if jpeg else rb"[\x00-\xa8]{40,}"
    emitted = set()
    for y,row in enumerate(rows):
        for match in re.finditer(pat,row):
            l,r=match.span()
            key = (l, r)
            start = spans.get(key)
            if start is None and jpeg:
                for (sl, sr), sy in spans.items():
                    if abs(sl - l) <= 2 and abs(sr - r) <= 2:
                        l, r, start = max(l, sl), min(r, sr), sy
                        key = (sl, sr)
                        break
            if start is not None and y-start>12 and all(
                    min(line[max(0,l):l+3])<=limit and min(line[max(0,r-3):r])<=limit
                    for line in rows[start:y+1]):
                frame=[l,start,r,y+1]
                if not any(abs(frame[i]-e[i])<=3 for e in emitted for i in range(4)) or not emitted:
                    if not any(all(abs(frame[i]-e[i])<=3 for i in range(4)) for e in emitted):
                        surface=jpeg_face(rows,frame) if jpeg else face_around(rows,frame)
                        if surface:
                            emitted.add(tuple(frame))
                            yield frame,surface
            spans[key]=y


def transcriptions(ocr, region=None):
    result=[]
    for line in ocr["lines"]:
        words=[]
        for token in line["words"]:
            x,y,w,h=token["rect"]
            box=[x,y,x+w,y+h]
            if region:
                box=page_box(normalize(box,ocr["width"],ocr["height"]),region)
            words.append((box,token["text"]))
        if not words:
            continue
        words.sort(key=lambda w:w[0][0])
        box=[min(b[0] for b,_ in words),min(b[1] for b,_ in words),
             max(b[2] for b,_ in words),max(b[3] for b,_ in words)]
        height=max(1,box[3]-box[1])
        text=""
        for i,(b,word) in enumerate(words):
            if i:
                gap=(b[0]-words[i-1][0][2])/height
                if gap>=.24:
                    text+=" "*max(1,round(gap/.38))
            text+=word
        result.append((box,normalize_text(text),words))
    return result


def printed_k(rows, boxes, expected):
    """Check the first letter against its printed ascending strokes.

    A capital K has ink on the right near cap height. A lowercase k starts
    with only its ascender. Indistinct glyphs do not certify either reading.
    """
    for l,t,r,b in boxes:
        band=rows[max(0,t-2):min(len(rows),b+2)]
        if not band:
            continue
        columns=bytes(any(row[x]<140 for row in band) for x in range(l,r))
        glyph=re.search(b"\\x01+",columns)
        if not glyph:
            continue
        start,end=(l+x for x in glyph.span())
        strokes=[row[start:end] for row in band if min(row[start:end])<140]
        if len(strokes)<8 or end-start<4:
            continue
        upper=strokes[1:max(2,len(strokes)//5)]
        right=any(min(row[len(row)*2//3:])<140 for row in upper)
        if right==(expected=="K"):
            return True
    return False


def opaque_patch(rows,box):
    """A flat dark block is unexplained even if OCR put a word box over it."""
    l,t,r,b=box
    active={}
    for y in range(t,b):
        runs={(l+m.start(),l+m.end(),m[1]) for m in re.finditer(rb"([\x00-\xdf])\1{9,}",rows[y][l:r],re.DOTALL)}
        for key in active.keys()-runs:
            start=active.pop(key)
            if y-start>=8:
                return [key[0],start,key[1],y]
        for key in runs:
            active.setdefault(key,y)
    return next(([a,start,e,b] for (a,e,_),start in active.items() if b-start>=8),None)


def jpeg_surface_clear(data, rows, face, shade, regions):
    from .r026 import clear_jpeg_edge_noise
    l,t,r,b=face
    inner=[l+2,t+2,r-2,b-2]
    residual=[bytearray(row[l+2:r-2]) for row in rows[t+2:b-2]]
    for x0,y0,x1,y1 in regions:
        low,high=max(l+2,x0-4),min(r-2,x1+4)
        if low>=high:
            continue
        for y in range(max(t+2,y0-4),min(b-2,y1+4)):
            residual[y-t-2][low-l-2:high-l-2]=bytes([shade])*(high-low)
    return clear_jpeg_edge_noise(data,rows,residual,inner,face,shade,True)


def inspect_page(data,material,log):
    src={k:material[k] for k in ("material_id","page_index")}
    ocr=recognize(data,material)
    rows=pixel_rows(ocr)
    log["ocr"]=ocr
    w,h=ocr["width"],ocr["height"]
    def ref(box):
        return dict(src,bbox=normalize(box,w,h))
    def result(basis,readings=(),complete=False,box=None):
        return LanguagePage(source=ref(box) if box else src,complete=complete,readings=list(readings),basis=basis)

    lines=[("".join(raw.split()),pixels(b,w,h)) for raw,b in lines_by_row(ocr)]
    if not any(re.match(r"^(包装资料|包装标签|外包装|说明书|说明资料|使用说明|OUTERPACKAGE)(?:/|$)",s) for s,_ in lines):
        return result("未确认包装或说明文字载体。")
    first=transcriptions(ocr)
    readings=[]
    inspected=[]
    surfaces=set()
    all_clear=True
    log["panels"]=[]
    jpeg=material["media_type"]=="image/jpeg"
    def confirmed_panel(frame, boxes):
        from .r008 import jpeg_list_panel_clear
        return clear_panel(rows,frame,boxes) or (jpeg and jpeg_list_panel_clear(rows,frame,boxes))
    for frame,(face,shade) in panels(rows,jpeg=jpeg):
        inspected.append(frame)
        surfaces.add((*face,shade))
        l,t,r,b=frame
        region=frame
        crop=recognize(data,material,region)
        attempts=[dict(region=region,ocr=crop)]
        if not crop["lines"]:
            region=[l+3,t+3,r-3,b-3]
            crop=recognize(data,material,region)
            attempts.append(dict(region=region,ocr=crop))
        second=transcriptions(crop,region)
        remaining=[item for item in second if encloses(frame,item[0])]
        page_lines=[item for item in first if encloses(frame,item[0])]
        ink=[]
        matched=True
        info=dict(frame_px=frame,crop_attempts=attempts,readings=[])
        log["panels"].append(info)
        patch=opaque_patch(rows,[l+4,t+4,r-4,b-4])
        if patch:
            info["opaque_px"]=patch
        for box,text,words in page_lines:
            candidates=[item for item in remaining if item[1]==text and
                        min(box[2],item[0][2])>max(box[0],item[0][0]) and
                        abs((box[1]+box[3])-(item[0][1]+item[0][3]))<=2*(box[3]-box[1])]
            if len(candidates)!=1:
                matched=False
                continue
            other=candidates[0]
            remaining.remove(other)
            tokens=words+other[2]
            boxes=[b for b,_ in tokens]
            ink.extend(boxes)
            # Only a whole unobscured line can establish a sentence. Inspect
            # the lateral margins to avoid certifying a visible clipped suffix.
            band=[l,max(t,min(box[1],other[0][1])-4),r,min(b,max(box[3],other[0][3])+4)]
            unobscured=not patch or patch[3]<=band[1] or patch[1]>=band[3]
            case_ok=True
            for spelling in ("Keep","keep"):
                if spelling+" dry" in text:
                    glyph_boxes=[b for b,token in tokens if token.startswith(spelling[0])]
                    case_ok &= printed_k(rows,glyph_boxes,spelling[0])
            if unobscured and case_ok and confirmed_panel(band,boxes):
                readings.append(Reading(source=ref(box),text=text))
                info["readings"].append(text)
            else:
                matched=False
        clear=matched and not remaining and not patch and confirmed_panel(frame,ink)
        info["complete"]=bool(clear)
        all_clear &= bool(clear)
    if len(surfaces)!=1:
        return result("未能完整定位单一材料面及其文字区域。",readings)
    *face,shade=surfaces.pop()
    decoration=[box for s,box in lines if re.fullmatch(r"运输记录[0-9]+批次备注[A-Za-z0-9]+",s)]
    complete=all_clear and clear_face(rows,face,shade,inspected+decoration)
    if not complete and all_clear and jpeg:
        complete=jpeg_surface_clear(data,rows,face,shade,inspected+decoration)
    log.update(face_px=face,complete=complete)
    return result("完整材料面及文字区域已核对。" if complete else "材料面有未确认文字、遮挡或无法解释的像素。",
                  readings,complete,face)
