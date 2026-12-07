"""Read corroborated quantity lines from a visible package, including single-frame views."""
from collections import deque
import ctypes
from ctypes import wintypes
from functools import lru_cache
import math
import re

from app.rules.r035 import Reading
from app.rules.f07_units import UnitsPage, KEYS, INTERVAL
from .b001_extract import lines_by_row, normalize, recognize, pixel_rows
from .f04_geometry import single_flat_face
from .r041 import glyphs
from .r035 import opaque_patch
from .f06_warn import TITLE, inspect_page as read_package


def signature(rows):
    height,width=len(rows),len(rows[0])
    # Nearest-centre sampling gives a comparable silhouette for different font sizes.
    shape=0
    for y in range(20):
        row=rows[min(height-1,(2*y+1)*height//40)]
        for x in range(16):
            shape=(shape<<1)|bool(row[min(width-1,(2*x+1)*width//32)])
    return shape,width/height


@lru_cache(maxsize=2)
def templates(extra_symbols=""):
    """Read glyph silhouettes from installed Windows typefaces; no external fonts."""
    gdi=ctypes.WinDLL("gdi32",use_last_error=True)
    handle=ctypes.c_void_p
    gdi.CreateCompatibleDC.argtypes=[handle]
    gdi.CreateCompatibleDC.restype=handle
    gdi.CreateFontW.argtypes=[ctypes.c_int]*5+[wintypes.DWORD]*8+[wintypes.LPCWSTR]
    gdi.CreateFontW.restype=handle
    gdi.SelectObject.argtypes=[handle,handle]
    gdi.SelectObject.restype=handle
    gdi.DeleteObject.argtypes=[handle]
    gdi.DeleteDC.argtypes=[handle]
    class Metrics(ctypes.Structure):
        _fields_=[("width",wintypes.UINT),("height",wintypes.UINT),("origin",wintypes.POINT),
                  ("advance_x",ctypes.c_short),("advance_y",ctypes.c_short)]
    gdi.GetGlyphOutlineW.argtypes=[handle,wintypes.UINT,wintypes.UINT,ctypes.POINTER(Metrics),
                                   wintypes.DWORD,handle,handle]
    gdi.GetGlyphOutlineW.restype=wintypes.DWORD
    transform=(ctypes.c_int32*4)(65536,0,0,65536)
    dc=gdi.CreateCompatibleDC(None)
    symbols=set(extra_symbols+"".join(KEYS)+"整箱产品包装长度宽额定0123456789mLlcgkbpfustoz至到")
    atlas={c:[] for c in symbols}
    try:
        for family in ("Microsoft YaHei","SimSun","SimHei","Arial","Segoe UI","Consolas"):
            font=gdi.CreateFontW(-36,0,0,0,400,0,0,0,1,0,0,4,0,family)
            old=gdi.SelectObject(dc,font)
            try:
                for char in symbols:
                    metrics=Metrics()
                    size=gdi.GetGlyphOutlineW(dc,ord(char),6,ctypes.byref(metrics),0,None,transform)
                    if not 0<size<65536:
                        continue
                    buf=ctypes.create_string_buffer(size)
                    if gdi.GetGlyphOutlineW(dc,ord(char),6,ctypes.byref(metrics),size,buf,transform)!=size:
                        continue
                    stride=(metrics.width+3)&~3
                    data=buf.raw
                    rows=[bytes(v>=24 for v in data[y*stride:y*stride+metrics.width]) for y in range(metrics.height)]
                    xs=[x for x in range(metrics.width) if any(row[x] for row in rows)]
                    ys=[y for y,row in enumerate(rows) if any(row)]
                    if xs and ys:
                        atlas[char].append(signature([row[xs[0]:xs[-1]+1] for row in rows[ys[0]:ys[-1]+1]]))
            finally:
                gdi.SelectObject(dc,old)
                gdi.DeleteObject(font)
    finally:
        gdi.DeleteDC(dc)
    return atlas


def visual_line(rows,band,heading_hint):
    pieces=glyphs(rows,[band[0]-4,band[1]-4,band[2]+4,band[3]+4])
    if len(pieces)>120:
        return None
    boxes=[box for box,_ in pieces]
    sep=[i for i,(box,runs) in enumerate(pieces) if i>0 and len(runs)==2 and
         box[2]-box[0]<.50*(box[3]-box[1]) and all(end-start<=1.6*(box[2]-box[0]) for start,end in runs)]
    if not sep:
        return None
    atlas=templates()
    @lru_cache(None)
    def sample(i,j):
        block=boxes[i:j]
        x,y=block[0][0],min(b[1] for b in block)
        r,b=block[-1][2],max(b[3] for b in block)
        return signature([bytes(v<145 for v in row[x:r]) for row in rows[y:b]])
    def distance(i,j,c):
        bits,aspect=sample(i,j)
        return min(((bits^other).bit_count()/320+.22*abs(math.log(aspect/ratio))
                    for other,ratio in atlas.get(c,())),default=1.)
    def spelling(name,end):
        scores={0:0.}
        for char in name:
            nxt={}
            for start,total in scores.items():
                for stop in range(start+1,min(end,start+5)+1):
                    d=distance(start,stop,char)
                    if d<.39:
                        nxt[stop]=min(nxt.get(stop,999),total+d)
            scores=nxt
        return scores.get(end,999)/len(name)
    names=list(KEYS)+["整箱容量","包装长度","产品高度","额定功率","包装宽度"]
    candidates=[]
    for i in sep:
        for name in names:
            score=spelling(name,i) if not name.isascii() else (0.05 if heading_hint.lower()==name.lower() else 999)
            if score<.245:
                candidates.append((score,i,name))
    if not candidates:
        return None
    score,i,name=min(candidates)
    if any(n!=name and s<score+.035 for s,_,n in candidates):
        return None
    tail=boxes[i+1:]
    if not tail:
        return None
    h=max(z[3]-z[1] for z in tail)
    bottom=max(z[3] for z in tail)
    tokens=[]
    for j,(x,y,r,b) in enumerate(tail,i+1):
        dx,dy=r-x,b-y
        neighbors=boxes[j-1:j]+boxes[j+1:j+2]
        digit_base=[v[3] for v in neighbors if v[3]-v[1]>.60*h]
        if (dy<h*.30 and .38<=dx/dy<=2.1 and len(digit_base)==2
                and all(abs(b-base)<.23*h for base in digit_base)):
            tokens.append(".")
        elif dy<h*.32 and dx>dy*2 and .20*h<bottom-b<.72*h:
            tokens.append("-")
        else:
            choices=sorted((distance(j,j+1,c),c) for c in "0123456789mLlcgkbpfustoz至到")
            if choices[0][0]>.29 or choices[1][0]-choices[0][0]<.018:
                return None
            tokens.append(choices[0][1])
    return name+": "+"".join(tokens)


def stacked_pairs(ocr):
    """Find an unambiguous quantity directly under a full printed field heading."""
    from app.rules.f07_units import INTERVAL, SINGLE
    rows = list(lines_by_row(ocr))
    headings = {"".join(key.split()).casefold():key for key in KEYS}
    previous_box = None
    previous_text = ""
    for raw, box in rows:
        text = "".join(raw.split())
        field = headings.get(previous_text.rstrip(":：").casefold())
        if field and previous_box:
            prev_height = previous_box[3] - previous_box[1]
            gap = box[1] - previous_box[3]
            if 0 <= gap <= 2.7 * prev_height and abs(previous_box[0] - box[0]) <= 0.025:
                parser = INTERVAL if KEYS[field].startswith("height") else SINGLE
                if parser.fullmatch(text):
                    yield field, text, previous_box, [min(previous_box[0],box[0]),previous_box[1],max(previous_box[2],box[2]),box[3]]
        previous_box = box
        previous_text = text


def panel_capacity(ocr, rows, panels, source):
    """Read capacity labels from their printed glyphs and region-matched OCR."""
    if len(panels) != 1 or panels[0]["patch_px"] is not None:
        return []
    panel = panels[0]
    left, top, right, bottom = panel["frame_px"]
    width, height = ocr["width"], ocr["height"]
    native = []
    for raw, box in lines_by_row(ocr):
        text = "".join(raw.split())
        if TITLE.fullmatch(text.upper()):
            continue
        cx = (box[0] + box[2]) * width / 2
        cy = (box[1] + box[3]) * height / 2
        if not (left < cx < right and top < cy < bottom):
            return []
        native.append((text, cy))

    crop = panel["crop"]
    local = []
    for line in crop["lines"]:
        rects = [word["rect"] for word in line["words"]]
        if rects:
            center = (min(r[1] for r in rects) + max(r[1]+r[3] for r in rects)) / 2
            local.append(("".join(line["text"].split()), top + center*(bottom-top)/crop["height"]))

    capacity_keys = [key for key, field in KEYS.items() if field == "capacity"]
    headings = "|".join(map(re.escape, capacity_keys))
    separator = r"[:：.．·,，]"
    quantity = r"([0-9]+(?:[.．·][0-9]+)?[A-Za-z]+)"
    pattern = re.compile(rf"(?:{headings})?{separator}?{quantity}")
    decimal = str.maketrans({"．": ".", "·": "."})
    occupied = bytes(min(row[left+4:right-4]) < 145 for row in rows[top+4:bottom-4])
    readings = []
    bands = list(re.finditer(b"\x01+", occupied))
    for band in bands:
        y = top + 4 + band.start()
        end = top + 4 + band.end()
        native_row = [s for s, cy in native if len(bands)==1 or y-3 <= cy <= end+3]
        crop_row = [s for s, cy in local if len(bands)==1 or y-3 <= cy <= end+3]
        words = native_row + crop_row
        hint = next((key for key in capacity_keys if any(s.startswith(key) for s in words)), "")
        if not hint or not native_row or not crop_row:
            return []
        printed = visual_line(rows, [left+4,y,right-4,end], hint)
        if not printed or not printed.startswith(hint + ": "):
            return []
        value = printed.split(": ", 1)[1]
        if not re.fullmatch(quantity, value):
            return []
        # Some fonts lose the decimal at both OCR scales. Its low physical position
        # between two digits was checked by visual_line. An explicit conflicting
        # digit, decimal position or unit from either readable OCR vetoes recovery.
        matches = [m[1].translate(decimal) for s in words if (m := pattern.fullmatch(s))]
        if not matches or any(s != value and not ("." not in s and s == value.replace(".", ""))
                              for s in matches):
            return []
        xs = [x for x in range(left+4,right-4) if any(row[x] < 145 for row in rows[y:end])]
        box = normalize([xs[0], y, xs[-1]+1, end], width, height)
        readings.append(Reading(source=dict(material_id=source.material_id,
                                            page_index=source.page_index,bbox=box),text=printed))
    return readings


def inspect_page(data, material, log, *, height=False, capacity=False):
    decoded = None
    if material["role"] == "package_photos":
        ocr = recognize(data, material)
        rows = pixel_rows(ocr)
        decoded = ocr, rows
    page = read_package(data, material, log, decoded=decoded)
    if height and decoded is not None and (not page.package or "graphic_card_px" in log):
        fallback = flat_height(data, material, log, page, ocr, rows)
        if fallback:
            return fallback
    readings=[r for panel in page.panels for r in panel.readings]
    if capacity and page.package and log.get("panels"):
        recovered=panel_capacity(ocr,rows,log["panels"],page.source)
        if recovered:
            readings=recovered
            log["capacity_pixel_check"]=[reading.model_dump() for reading in recovered]
    if not page.package or "flat" not in log:
        return UnitsPage(source=page.source,package=page.package,complete=page.complete,basis=page.basis,readings=readings)
    # Count actual ink bands inside the closed sheet, including glyphs missed by OCR.
    w,h=ocr["width"],ocr["height"]
    frame=log["flat"]["frame_px"]
    l,t,r,b=frame
    x0,x1=l+4,r-4
    mask=opaque_patch(rows,[x0,t+4,x1,b-4])
    occupied=bytes(min(row[x0:x1])<145 for row in rows[t+4:b-4])
    complete=frame!=[0,0,w,h] and not mask
    fixed=[]
    log["numeric_bands"]=[]
    for match in re.finditer(b"\x01+",occupied):
        top,end=t+4+match.start(),t+4+match.end()
        if mask and top<mask[3] and mask[1]<end:
            complete=False
            continue
        hits=[line["text"] for line in ocr["lines"] if any(
            top-4<=word["rect"][1]+word["rect"][3]/2<=end+4 for word in line["words"])]
        raw="".join("".join(hits).split())
        if TITLE.fullmatch(raw.upper()):
            continue
        hint=re.split("[:：]", " ".join(hits))[0].strip()
        band=[x0,top,x1,end]
        text=visual_line(rows,band,hint)
        ink=[x for x in range(x0,x1) if any(row[x]<145 for row in rows[top:end])]
        box=[ink[0],top,ink[-1]+1,end]
        log["numeric_bands"].append(dict(region=box,ocr=hits,visual=text))
        if text:
            digits="".join(re.findall(r"[0-9]",text))
            variants=[raw]
            for crop in log["flat"]["crops"]:
                region=crop["region"]
                if region[1]<=top and end<=region[3]:
                    variants.extend(line["text"] for line in crop["ocr"]["lines"])
            if digits and not any("".join(re.findall(r"[0-9]",s))==digits for s in variants):
                complete=False
                log["numeric_bands"][-1]["issue"]="digit_sequence_not_corroborated"
                continue
            fixed.append(Reading(source=dict(material_id=material["material_id"],page_index=material["page_index"],
                                             bbox=normalize(box,w,h)),text=text))
        else:
            consistent=[v for v in readings if top-5<=(v.source.bbox[1]+v.source.bbox[3])*h/2<=end+5]
            # A fused Latin unit (e.g. ft) can still be read twice. Verify
            # horizontal separators and decimal points against neighbouring digits.
            accepted=False
            for reading in consistent:
                numeric=reading.text
                if not any(raw.startswith(key) for key in KEYS):
                    continue
                geometry=glyphs(rows,[x0-4,top-4,x1+4,end+4])
                bars=points=0
                for pos in range(1,len(geometry)-1):
                    left,mid,right=(geometry[k][0] for k in (pos-1,pos,pos+1))
                    height=min(left[3]-left[1],right[3]-right[1])
                    dx,dy=mid[2]-mid[0],mid[3]-mid[1]
                    if height<8 or dy>=.36*height:
                        continue
                    if dx>2*dy and all(.16*height<base-mid[3]<.8*height for base in (left[3],right[3])):
                        bars+=1
                    elif .38<=dx/dy<=2.1 and all(abs(base-mid[3])<.23*height for base in (left[3],right[3])):
                        points+=1
                numeric=numeric.replace("一","-").replace("−","-").replace("·",".")
                if numeric.count(".")!=points or numeric.count("-")!=bars:
                    continue
                fixed.append(Reading(source=reading.source,text=numeric))
                accepted=True
            if not accepted:
                complete=False
    # Two-scale confirmation ties both the heading and value to the same region.
    for field,value,heading_box,span in stacked_pairs(ocr):
        region = [max(0,int(span[0]*w)-20),max(0,int(span[1]*h)-15),
                  min(w,math.ceil(span[2]*w)+20),min(h,math.ceil(span[3]*h)+15)]
        if not (l<=region[0] and t<=region[1] and region[2]<=r and region[3]<=b):
            continue
        crop = recognize(data,material,region)
        texts = ["".join(raw.split()) for raw,_ in lines_by_row(crop)]
        if len(texts)!=2 or texts[0].rstrip(":：").casefold()!="".join(field.split()).casefold() or texts[1]!=value:
            continue
        def consumed_heading(reading):
            if "".join(reading.text.split()).rstrip(":：").casefold() != "".join(field.split()).casefold():
                return False
            box = reading.source.bbox
            cx,cy=(box[0]+box[2])/2,(box[1]+box[3])/2
            return heading_box[0]<=cx<=heading_box[2] and heading_box[1]<=cy<=heading_box[3]
        fixed = [reading for reading in fixed if not consumed_heading(reading)]
        fixed.append(Reading(source=dict(material_id=material["material_id"],page_index=material["page_index"],bbox=span),
                             text=field+": "+value))
        log.setdefault("stacked_fields",[]).append(dict(field=field,value=value,region=region,crop_lines=texts))
    return UnitsPage(source=page.source,package=True,complete=bool(complete),readings=fixed,
                     basis="包装参数文字区域按原图墨迹逐行核对。" if complete else "包装参数文字含未确认区域。")


def height_interval(ocr):
    """Bind the range to its height caption, including an OCR dash read as 一."""
    matches = []
    for heading, line in zip(ocr["lines"], ocr["lines"][1:]):
        if "".join(heading["text"].split()) != "可调高度" or not heading["words"] or not line["words"]:
            continue
        words = line["words"]
        left, top, _, height = heading["words"][0]["rect"]
        x, y, _, _ = words[0]["rect"]
        if abs(left - x) > ocr["width"] * .04 or not 0 <= y - top - height <= 3 * height:
            continue
        tokens = [word["text"] for word in words]
        for index, token in enumerate(tokens):
            if token != "一":
                continue
            if not 0 < index < len(words) - 1:
                return None
            _, y, width, h = words[index]["rect"]
            neighbors = (words[index - 1], words[index + 1])
            if width < 2 * h or not all(
                w["text"].isdigit() and w["rect"][1] < y + h / 2 < w["rect"][1] + w["rect"][3]
                for w in neighbors
            ):
                return None
            tokens[index] = "-"
        value = "".join(tokens)
        if INTERVAL.fullmatch(value):
            boxes = [word["rect"] for word in heading["words"] + words]
            bounds = (min(x for x, _, _, _ in boxes), min(y for _, y, _, _ in boxes),
                      max(x + width for x, _, width, _ in boxes), max(y + h for _, y, _, h in boxes))
            matches.append((value, bounds))
    return matches[0] if len(matches) == 1 else None


def on_outer_stock(rows, bounds, *, data=None, jpeg=False):
    """Require the field's stock to reach the face edge on both axes."""
    from .f04_geometry import graphic_package_face
    face = single_flat_face(rows) or (jpeg and graphic_package_face(data, rows))
    if not face:
        return False
    left, top, right, bottom = face
    if min(left, top, len(rows[0]) - right, len(rows) - bottom) < 2:
        return False
    x0, y0, x1, y1 = bounds
    if not (left < x0 < x1 < right and top < y0 < y1 < bottom):
        return False
    left, top, right, bottom = left + 3, top + 3, right - 3, bottom - 3
    corners = [(x, y) for x in (x0, x1) for y in (y0, y1)]
    shade = rows[y0][x0]
    tol = 10 if jpeg else 0
    if any(abs(rows[y][x] - shade) > tol for x, y in corners):
        return False

    def has_side_stroke(columns):
        return any(sum(abs(rows[y][x] - shade) > tol for y in range(y0, y1 + 1)) >= .9 * (y1 - y0 + 1)
                   for x in columns)

    if has_side_stroke(range(left + 1, x0)) and has_side_stroke(range(x1 + 1, right - 1)):
        return False
    # Traverse solid eight-pixel tiles. A gap in the edge of a card is insufficient.
    size = 8
    width, height = (right - left) // size, (bottom - top) // size
    pending_corners = {((x - left) // size, (y - top) // size) for x, y in corners}
    queue = deque([min(pending_corners)])
    visited = set()
    side = end = False
    while queue:
        col, row = queue.popleft()
        if (col, row) in visited or not (0 <= col < width and 0 <= row < height):
            continue
        visited.add((col, row))
        x, y = left + col * size, top + row * size
        if jpeg:
            if any(abs(v - shade) > tol for line in rows[y:y + size] for v in line[x:x + size]):
                continue
        elif any(line[x:x + size].count(shade) != size for line in rows[y:y + size]):
            continue
        pending_corners.discard((col, row))
        side |= col in (0, width - 1)
        end |= row in (0, height - 1)
        if not pending_corners and side and end:
            return True
        queue.extend(((col - 1, row), (col + 1, row), (col, row - 1), (col, row + 1)))
    return False


def flat_height(data, material, log, page, ocr, rows):
    width, height = ocr["width"], ocr["height"]
    lines = ["".join(line["text"].split()).upper() for line in ocr["lines"]]
    if (width * height > 2_400_000 or len(lines) != 3 or
            any(re.search(r"说明|附件|附页|卡片|背面|CARD|INSERT|MANUAL", text) for text in lines)):
        return None
    field = height_interval(ocr)
    if not field:
        return None
    value, bounds = field
    x, y, right, bottom = bounds
    jpeg = material.get("media_type") == "image/jpeg"
    if not on_outer_stock(rows, (x - 6, y - 6, right + 6, bottom + 6), data=data, jpeg=jpeg):
        return None
    crop_box = [max(0, x - 20), max(0, y - 15), min(width, right + 20), min(height, bottom + 15)]
    crop = recognize(data, material, crop_box)
    confirmation = height_interval(crop)
    if len(crop["lines"]) != 2 or not confirmation or confirmation[0] != value:
        return None
    source = dict(material_id=material["material_id"], page_index=material["page_index"],
                  bbox=normalize(bounds, width, height))
    log["height_interval"] = dict(value=value, region=crop_box)
    return UnitsPage(source=page.source, package=True, complete=False,
                     basis="包装图的连续印刷面上可见高度字段。",
                     readings=[Reading(source=source, text="可调高度: " + value)])

