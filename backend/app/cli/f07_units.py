"""Read corroborated quantity lines from a visible package, including single-frame views."""
import ctypes
from ctypes import wintypes
from functools import lru_cache
import math
import re

from app.rules.r035 import Reading
from app.rules.f07_units import UnitsPage, KEYS
from .b001_extract import normalize, recognize, pixel_rows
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


@lru_cache(maxsize=1)
def templates():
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
    symbols=set("".join(KEYS)+"整箱产品包装长度宽额定0123456789mLlcgkbpfustoz至到")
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


def inspect_page(data,material,log):
    page=read_package(data,material,log)
    readings=[r for panel in page.panels for r in panel.readings]
    if not page.package or "flat" not in log:
        return UnitsPage(source=page.source,package=page.package,complete=page.complete,basis=page.basis,readings=readings)
    # Count actual ink bands inside the closed sheet, including glyphs missed by OCR.
    ocr=recognize(data,material)
    rows=pixel_rows(ocr)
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
    return UnitsPage(source=page.source,package=True,complete=bool(complete),readings=fixed,
                     basis="包装参数文字区域按原图墨迹逐行核对。" if complete else "包装参数文字含未确认区域。")
