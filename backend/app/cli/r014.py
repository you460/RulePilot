"""Read batch numbers from a named packaging field and verify punctuation in pixels."""
import re
from statistics import median

from app.rules.b001_normalization import normalize_text
from app.rules.r014 import BatchField
from .annotation_lines import masked_region, page_box
from .b001_extract import enclosing_frame, lines_by_row, normalize, pixel_rows, pixels, recognize


KEY = re.compile(r"^\s*批\s*次\s*号(?=\s|[:：]|$)")
DIGITS = re.compile(r"[0-9]+")


def separator(strip, span, body_top, body_height):
    a,b = span
    ink = [(x,y) for y,row in enumerate(strip) for x in range(a,b) if row[x]<145]
    lo,hi=min(y for x,y in ink),max(y for x,y in ink)
    height=hi-lo+1
    width=b-a
    mid=((lo+hi)/2-body_top)/body_height
    if height<=body_height*.28 and 1.8<=width/height and width<=body_height*.68 and .30<=mid<=.72:
        return "-"
    if height<=body_height*.32 and .5<=width/height<=1.7 and mid>=.72:
        return "."
    if height>=body_height*.75 and width<height:
        upper=[x for x,y in ink if y<lo+height*.25]
        lower=[x for x,y in ink if y>hi-height*.25]
        if median(upper)-median(lower)>width*.40:
            return "/"
    return None


def inspect_page(data,material,log):
    src={k:material[k] for k in ("material_id","page_index")}
    page=recognize(data,material)
    rows=pixel_rows(page)
    log["ocr"]=page
    w,h=page["width"],page["height"]
    def fact(basis,box=None,value=None):
        log["basis"]=basis
        ref=dict(src,bbox=normalize(box,w,h)) if box else src
        return BatchField(source=ref,value=value,basis=basis)
    lines=list(lines_by_row(page))
    if not any(re.match(r"^(包装资料|外包装|OUTERPACKAGE)(?:/|档案|$)","".join(t.split()).upper()) for t,_ in lines):
        return fact("包装表头未确认。")
    fields=[(s,pixels(b,w,h)) for s,b in lines if KEY.match(s)]
    if len(fields)!=1:
        return fact("批次号字段未能唯一定位。")
    raw,box=fields[0]
    frame=enclosing_frame(rows,[box])
    if not frame:
        return fact("批次号检查区域边界未确认。",box)
    crop=recognize(data,material,frame)
    log.update(frame_px=frame,crop_ocr=crop,raw_line=raw)
    local=[s for s,b in lines_by_row(crop) if
           min(page_box(b,frame)[3],box[3])>max(page_box(b,frame)[1],box[1])]
    mask=masked_region(rows,box,frame)
    if mask:
        log["mask_px"]=mask
        field_box=[min(box[0],mask[0]),min(box[1],mask[1]),max(box[2],mask[2]),max(box[3],mask[3])]
        return fact("批次号值区有遮挡。",field_box)
    if len(local)!=1:
        return fact("局部重读未定位同一行。",box)
    log["crop_line"]=local[0]
    groups=DIGITS.findall(normalize_text(raw))
    if groups!=DIGITS.findall(normalize_text(local[0])) or len(groups) not in (1,2):
        return fact("两次读取不足以确认完整字段。",box)
    # Use the printed key to bound the inspection; no digits from neighbouring rows.
    keys=[]
    for line in page["lines"]:
        for word in line["words"]:
            x,y,ww,hh=word["rect"]
            if box[1]<=y+hh/2<=box[3] and word["text"].rstrip("：:").endswith("号"):
                keys.append(round(x+ww))
    if len(keys)!=1:
        return fact("批次号字段名的右边界未确认。",box)
    start=keys[0]
    y0,y1=max(frame[1]+3,box[1]-2),min(frame[3]-3,box[3]+2)
    strip=[r[start:frame[2]-4] for r in rows[y0:y1]]
    spans=[m.span() for m in re.finditer(b"\x01+",bytes(any(row[x]<145 for row in strip)
           for x in range(len(strip[0]))))] if strip and strip[0] else []
    # A key delimiter can be outside the OCR key box. Verify its two vertically
    # separated dots before excluding it from the value.
    if spans:
        a,b=spans[0]
        bands=re.findall(b"\x01+",bytes(min(row[a:b])<145 for row in strip))
        if len(bands)==2 and b-a<=(y1-y0)*.23 and a<(y1-y0):
            spans=spans[1:]
    if len(groups)==1:
        gaps=[c-b for (_,b),(c,_) in zip(spans,spans[1:])]
        if len(spans)==len(groups[0]) and gaps and max(gaps)<=max(2*median(gaps)+2,(y1-y0)*.26):
            return fact("两次读取与逐位字形均为连续数字，未见分隔符。",box,groups[0])
        return fact("数字或分隔符的完整读数未确认。",box)
    left,right=groups
    if len(spans)!=len(left)+1+len(right):
        return fact("字形数与读取不一致，无法确认完整原值。",box)
    idx=len(left)
    digits=spans[:idx]+spans[idx+1:]
    ink_y=[y for y,row in enumerate(strip) if any(min(row[a:b])<145 for a,b in digits)]
    height=max(ink_y)-min(ink_y)+1
    symbol=separator(strip,spans[idx],min(ink_y),height)
    gaps=[c-b for (_,b),(c,_) in zip(spans,spans[1:])]
    log["glyph_check"]=dict(spans_px=[[a+start,b+start] for a,b in spans],separator=symbol,
                            ink_height=height,gaps=gaps)
    if not symbol or max(gaps)>max(median(gaps)*2+2,height*.35):
        return fact("分隔字形或内部间距无法确认。",box)
    return fact("整行与局部读取的数字组一致，原图逐字形核对分隔符。",box,left+symbol+right)
