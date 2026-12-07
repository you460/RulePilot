"""Offline reader for a framed component list on a visible outer package."""
import re

from app.rules.advanced_f02 import Observation
from .b001_extract import (encloses, enclosing_frame, filled_package_face, lines_by_row,
                           normalize, pixel_rows, pixels, recognize)


def compact(text):
    return "".join(text.split()).upper()


def clear_panel(rows, frame, words):
    """Every nonwhite interior mark must belong to an OCR word on this panel."""
    left, top, right, bottom = frame
    for y in range(top+4, bottom-4):
        strip = bytearray(rows[y][left+4:right-4])
        for x0, y0, x1, y1 in words:
            if y0-2 <= y < y1+2:
                a, b = max(0, x0-left-6), min(len(strip), x1-left-2)
                if b > a:
                    strip[a:b] = b"\xff"*(b-a)
        if strip and min(strip) < 245:
            return False
    return True


HEADINGS = {"COMPONENTMODELS", "组件型号", "组件型号列表"}
TOTAL = re.compile(r"(?:TOTAL|合计)([0-9]{1,4})")


from statistics import median
from collections import Counter

def jpeg_list_panel_clear(rows, frame, words):
    """Only isolated pale points in the same JPEG MCU as verified character ink are exempt."""
    l,t,r,b=frame
    word_blocks=set()
    for x0,y0,x1,y1 in words:
        for y in range(y0,y1):
            for bx in range(x0//16,(x1-1)//16+1):
                if min(rows[y][max(x0,bx*16):min(x1,(bx+1)*16)])<120:
                    word_blocks.add((bx,y//16))
    counts=Counter()
    previous=set()
    for y in range(t+4,b-4):
        strip=bytearray(rows[y][l+4:r-4])
        for x0,y0,x1,y1 in words:
            if y0-2<=y<y1+2:
                a=max(0,x0-l-6);end=min(len(strip),x1-l-2)
                if end>a:strip[a:end]=b'\xff'*(end-a)
        if not strip or min(strip)>=245:
            previous=set();continue
        current=set()
        for offset,value in enumerate(strip):
            if value>=245:continue
            x=l+4+offset;block=(x//16,y//16)
            if (value<238 or block not in word_blocks or x-1 in current or
                    any(k in previous for k in (x-1,x,x+1))):
                return False
            counts[block]+=1
            if counts[block]>4:return False
            current.add(x)
        previous=current
    return True


def jpeg_panel_clear(data, rows, frame, words, background=None):
    """Verify no unexplained interior marks on PNG (exact) or JPEG (bounded MCU edge noise)."""
    if clear_panel(rows, frame, words):
        return True
    if not data or not data.startswith(b"\xff\xd8\xff"):
        return False
    if background is None and jpeg_list_panel_clear(rows, frame, words):
        return True
    from .r026 import clear_jpeg_edge_noise
    l, t, r, b = frame
    inner = [l + 5, t + 5, r - 5, b - 5]
    if inner[2] <= inner[0] or inner[3] <= inner[1]:
        return False
    if background is None:
        samples = list(rows[inner[1]][inner[0]:inner[2]]) + list(rows[inner[3] - 1][inner[0]:inner[2]])
        background = round(median(samples)) if samples else 255
    fill = bytes([background])
    residual = [bytearray(row[inner[0]:inner[2]]) for row in rows[inner[1]:inner[3]]]
    for x0, y0, x1, y1 in words:
        for y in range(max(inner[1], y0 - 4), min(inner[3], y1 + 4)):
            a = max(0, x0 - 4 - inner[0])
            end = min(inner[2] - inner[0], x1 + 4 - inner[0])
            if end > a:
                residual[y - inner[1]][a:end] = fill * (end - a)
    if background >= 245 and all(not row or min(row) >= 242 for row in residual):
        return True
    return clear_jpeg_edge_noise(data, rows, residual, inner, frame, background, True)


def jpeg_caption_face(rows, caption):
    """Find a flat package face, requiring the same four stock-to-face transitions."""
    x0,y0,x1,y1=caption
    h,w=len(rows),len(rows[0])
    candidates=set()
    for y in (y0-4,y1+4):
        if not (4<=x0<x1<w-4):continue
        if not 5<y<h-5:continue
        row=rows[y]
        inner=round(median(row[x0:x1]))
        if inner<192:continue
        left=x0;right=x1
        while left>4 and abs(row[left-1]-inner)<10:left-=1
        while right<w-4 and abs(row[right]-inner)<10:right+=1
        if left<=4 or right>=w-4 or left>=x0-3 or right<=x1+3:continue
        stock=round(median(row[left-4:left]))
        if abs(stock-inner)<16 or abs(median(row[right:right+4])-stock)>4:continue
        def edge(line):
            return (abs(median(line[left+1:left+4])-inner)<=5 and abs(median(line[right-4:right-1])-inner)<=5
                    and abs(median(line[left-4:left-1])-stock)<=5 and abs(median(line[right+1:right+4])-stock)<=5)
        top=y;bottom=y+1
        while top>0 and edge(rows[top-1]):top-=1
        while bottom<h and edge(rows[bottom]):bottom+=1
        if not (3<top<y0 and y1<bottom<h-3):continue
        # Long straight horizontal edges must be consistently supported all the way across.
        def horizontal(inside,outside):
            for x in range(left+3,right-3,3):
                if abs(median(inside[x-1:x+2])-inner)>6 or abs(median(outside[x-1:x+2])-stock)>6:
                    return False
            return True
        if horizontal(rows[top+2],rows[top-2]) and horizontal(rows[bottom-3],rows[bottom+1]):
            candidates.add((left,top,right,bottom))
    return list(next(iter(candidates))) if len(candidates)==1 else None


def inspect_page(data, material, log):
    source = {k: material[k] for k in ("material_id", "page_index")}
    page = recognize(data, material)
    rows = pixel_rows(page)
    log["ocr"] = page
    w, h = page["width"], page["height"]

    def fact(basis, frame=None, identified=False, models=(), complete=False):
        log["basis"] = basis
        ref = dict(source, bbox=normalize(frame,w,h)) if frame else source
        return Observation(source=ref, target="套装外包装组件型号列表" if identified else "对象未确认",
                           visibility="complete" if complete else "partial", models=list(models))

    lines = [(text,pixels(box,w,h)) for text,box in lines_by_row(page)]
    captions = [box for text,box in lines if compact(text) in {"OUTERPACKAGE","外包装"}]
    if len(captions) != 1:
        return fact("package_caption_unconfirmed")
    face, _ = filled_package_face(rows,captions[0])
    face = face or enclosing_frame(rows,captions)
    if not face and data.startswith(b"\xff\xd8\xff"):
        face = jpeg_caption_face(rows,captions[0])
        log["jpeg_caption_face"] = face
    if not face:
        return fact("package_boundary_unconfirmed")
    heads = [box for text,box in lines if compact(text) in HEADINGS and encloses(face,box)]
    if len(heads) != 1:
        return fact("component_list_not_located",face)
    frame = enclosing_frame(rows,heads)
    if not frame or frame == face or not encloses(face,frame):
        return fact("list_boundary_unconfirmed",face,True)
    log.update(package_px=face, list_frame_px=frame)
    crop = recognize(data,material,frame)
    log["crop_ocr"] = crop
    first = [text for text,box in lines if encloses(frame,box)]
    second = [text for text,_ in lines_by_row(crop)]
    if (len(first)<2 or len(second)<2 or compact(first[0]) not in HEADINGS or
            compact(second[0]) != compact(first[0]) or not TOTAL.fullmatch(compact(first[-1])) or
            compact(second[-1]) != compact(first[-1])):
        return fact("list_extent_unconfirmed",frame,True)
    models = first[1:-1]
    if models != second[1:-1] or not all(re.fullmatch(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*",v) for v in models):
        return fact("model_rows_unconfirmed",frame,True)
    if len(models) != int(TOTAL.fullmatch(compact(first[-1]))[1]):
        return fact("printed_total_not_accounted_for",frame,True,models)
    words = []
    for line in page["lines"]:
        for word in line["words"]:
            x,y,width,height = word["rect"]
            box = [round(x),round(y),round(x+width),round(y+height)]
            if encloses(frame,box):
                words.append(box)
    if not clear_panel(rows,frame,words) and not (
        data.startswith(b"\xff\xd8\xff") and jpeg_list_panel_clear(rows,frame,words)
    ):
        return fact("unexplained_ink_or_occlusion",frame,True)
    return fact("closed_list_two_reads_all_marks_accounted_for",frame,True,models,True)
