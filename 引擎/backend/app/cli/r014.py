"""Read batch numbers from a named packaging field and verify punctuation in pixels."""
import math
import re
from statistics import median

from app.rules.b001_normalization import normalize_text
from app.rules.r014 import BatchField
from .b001_surface import panel_at
from .annotation_lines import masked_region, page_box
from .b001_extract import encloses, enclosing_frame, lines_by_row, normalize, pixel_rows, pixels, recognize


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


def same_heading(a,b):
    area=(a[2]-a[0])*(a[3]-a[1])
    overlap=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    return area>0 and overlap>=0.70*max(area,(b[2]-b[0])*(b[3]-b[1]))


def matches_glyph(rows, box, expected, symbols, limit):
    """Check the ink from OCR fragments against one printed character."""
    from .f07_units import signature, templates
    left, top, right, bottom = box
    ink = [(x, y) for y in range(top, bottom) for x in range(left, right) if rows[y][x] < 145]
    if not ink:
        return False
    x0, x1 = min(x for x, _ in ink), max(x for x, _ in ink) + 1
    y0, y1 = min(y for _, y in ink), max(y for _, y in ink) + 1
    shape, ratio = signature([bytes(v < 145 for v in row[x0:x1]) for row in rows[y0:y1]])
    scores = []
    for char, variants in templates(symbols).items():
        if variants:
            distance = min((shape ^ other).bit_count() / 320 + .22 * abs(math.log(ratio / aspect))
                           for other, aspect in variants)
            scores.append((round(distance, 3), char))
    scores.sort()
    return (len(scores) >= 2 and scores[0][1] == expected and scores[0][0] < limit
            and scores[1][0] - scores[0][0] > .05)


def split_outer_heading(data, material, page, rows, local_rows, frame, field_box):
    """Return a bound source box only when both OCR views agree on its location."""
    split_title = "夕卜包装"
    native = [line for line in page["lines"] if "".join(line["text"].split()) == split_title]
    local = [page_box(box, frame) for text, box in local_rows if "".join(text.split()) == split_title]
    if len(native) != 1:
        return None
    line = native[0]
    fragments = line["words"][:2]
    if [word["text"] for word in fragments] != ["夕", "卜"]:
        return None
    width, height = page["width"], page["height"]
    _, normalized = next(lines_by_row(dict(page, lines=[line])))
    heading = pixels(normalized, width, height)
    panel = panel_at(rows, heading)
    if panel and encloses(panel, frame) and heading[3] < frame[1]:
        # The package title can sit above a separately ruled batch label.
        # Reread only the title on that same physical panel at native resolution.
        pad = heading[3] - heading[1]
        roi = (max(panel[0], heading[0]-pad), max(panel[1], heading[1]-pad),
               min(panel[2], heading[2]+pad), min(frame[1], heading[3]+pad))
        titles = list(lines_by_row(recognize(data, material, roi, scale=1)))
        if len(titles) == 1:
            title, box = titles[0]
            if "".join(title.split()) == "外包装" and same_heading(heading, page_box(box, roi)):
                return heading
    if (len(local) != 1 or not same_heading(heading, local[0]) or panel != tuple(frame)
            or panel_at(rows, field_box) != tuple(frame)):
        return None
    rects = [word["rect"] for word in fragments]
    glyph = (max(0, min(x for x, y, w, h in rects) - 2),
             max(0, min(y for x, y, w, h in rects) - 2),
             min(width, max(x+w for x, y, w, h in rects) + 2),
             min(height, max(y+h for x, y, w, h in rects) + 2))
    return heading if matches_glyph(rows, glyph, "外", "外处夕卜", .13) else None


def split_batch_key(line, rows):
    """Recover split radicals only when their source ink forms the named key."""
    words = line["words"]
    pos = 0
    split = False
    for expected, radicals in (("批", ("扌", "比")), ("次", ("冫", "欠"))):
        if pos < len(words) and words[pos]["text"] == expected:
            pos += 1
            continue
        fragments = words[pos:pos+2]
        if tuple(w["text"] for w in fragments) != radicals:
            return False
        rects = [w["rect"] for w in fragments]
        box = (min(x for x,y,w,h in rects), min(y for x,y,w,h in rects),
               max(x+w for x,y,w,h in rects), max(y+h for x,y,w,h in rects))
        if not matches_glyph(rows, box, expected, "批次号扌比冫欠", .26):
            return False
        pos += 2
        split = True
    return split and pos < len(words) and words[pos]["text"].rstrip("：:") == "号"


def inspect_page(data,material,log):
    src={k:material[k] for k in ("material_id","page_index")}
    page=recognize(data,material)
    rows=pixel_rows(page)
    log["ocr"]=page
    w,h=page["width"],page["height"]
    owner_confirmed = False
    def fact(basis,box=None,value=None):
        if value is not None:
            log["transcribed_batch"] = value
            if not owner_confirmed:
                basis = "批次号字形已复核，尚未确认属于包装。"
                value = None
        log["basis"]=basis
        ref=dict(src,bbox=normalize(box,w,h)) if box else src
        return BatchField(source=ref,value=value,basis=basis)
    lines=list(lines_by_row(page))
    if material["role"] != "package_photos":
        return fact("材料角色与包装图不符。")
    def is_package(text):
        return re.match(r"^(包装资料|包装正面|包装背面|包装侧面|外包装|OUTERPACKAGE)(?:/|档案|$)", "".join(text.split()).upper())
    headings=[b for t,b in lines if is_package(t)]
    def foreign(text):
        return re.search(r"说明卡|说明书|随箱附件|质检记录|工序留样", "".join(text.split()))
    fields=[(s,pixels(b,w,h)) for s,b in lines if KEY.match(s)]
    for line in page["lines"]:
        if split_batch_key(line, rows):
            fields.extend((s,pixels(b,w,h)) for s,b in lines_by_row(dict(page, lines=[line])))
    if len(fields)!=1:
        return fact("批次号字段未能唯一定位。")
    raw,box=fields[0]
    frame=enclosing_frame(rows,[box])
    # A light stock panel can have a closed perimeter without an inked ruling.
    ruled_frame = bool(frame)
    if not frame:
        frame=panel_at(rows,box)
    if frame and (frame[0] == 0 or frame[2] == w):
        stock = panel_at(rows, box)
        if stock:
            frame = stock
            ruled_frame = False
    closed = frame is not None
    if not closed:
        pad=max(5,(box[3]-box[1])//2)
        frame=[max(0,box[0]-pad),max(0,box[1]-pad),min(w,box[2]+pad),min(h,box[3]+pad)]
    crop=recognize(data,material,frame)
    local_rows=list(lines_by_row(crop))
    # A package heading elsewhere on a composite image does not override a card.
    competing = any(foreign(t) for t,_ in lines+local_rows)
    # OCR fragments outside a colored panel may share the heading's baseline.
    # Require the intact native heading and its crop to occupy the same source pixels.
    local_heads=[page_box(b,frame) for t,b in local_rows if is_package(t)]
    native_heads=[pixels(b,w,h) for line in page["lines"] if is_package(line["text"])
                  for _,b in lines_by_row(dict(page,lines=[line]))]
    bound_heading=(closed and len(local_heads)==len(native_heads)==1
                   and same_heading(local_heads[0],native_heads[0]) and not any(foreign(t) for t,_ in local_rows))
    owner_confirmed=bool(bound_heading or (ruled_frame and len(headings)==1 and not competing))
    heading_box = local_heads[0] if bound_heading else None
    if closed and not competing and not owner_confirmed:
        heading_box = split_outer_heading(data, material, page, rows, local_rows, frame, box)
        owner_confirmed = heading_box is not None
        log["split_heading_verified"] = owner_confirmed
    log["bound_heading_px"] = heading_box
    log.update(frame_px=frame,crop_ocr=crop,raw_line=raw,
               region_closed=closed,package_heading_count=len(headings),
               competing_caption=bool(competing),owner_confirmed=owner_confirmed)
    local=[s for s,b in lines_by_row(crop) if
           min(page_box(b,frame)[3],box[3])>max(page_box(b,frame)[1],box[1])]
    mask=masked_region(rows,box,frame)
    if mask and closed and not ruled_frame and mask[0]>=box[2]-1 and mask[2]==frame[2]:
        # The flat panel perimeter and the whitespace after the word have the same stock.
        x,y,r,b=frame
        stock=rows[y][x]
        if rows[mask[1]][mask[0]]==stock and all(rows[j][r-1]==stock for j in range(y,b)):
            log["mask_is_panel_stock"]=True
            mask=None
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
        colon_index = 0
        # OCR may split the tip of 号's horizontal stroke into a punctuation token.
        # Only skip ink continuously joined to the key when followed by an actual colon.
        a,b = spans[0]
        if (len(spans)>1 and a==0 and start>0 and b<=(y1-y0)*.2
                and all(min(row[start:start+b])>=145 or max(row[start-1:start+b])<145
                        for row in rows[y0:y1])):
            colon_index = 1
        a,b=spans[colon_index]
        bands=re.findall(b"\x01+",bytes(min(row[a:b])<145 for row in strip))
        if len(bands)==2 and b-a<=(y1-y0)*.23 and a<(y1-y0):
            spans=spans[colon_index+1:]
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
    # A narrow printed 1 has extra whitespace on each side within its digit cell.
    text = left + "|" + right
    widths = [b-a for (a,b), char in zip(spans,text) if char.isdigit() and char != "1"]
    typical_width = median(widths) if widths else 0
    bearings = [max(0, typical_width-(b-a))/2 if char == "1" else 0
                for (a,b), char in zip(spans,text)]
    excess = [gap-bearings[i]-bearings[i+1] for i,gap in enumerate(gaps)]
    if not symbol or max(excess)>max(median(gaps)*2+2,height*.35):
        return fact("分隔字形或内部间距无法确认。",box)
    return fact("整行与局部读取的数字组一致，原图逐字形核对分隔符。",box,left+symbol+right)
