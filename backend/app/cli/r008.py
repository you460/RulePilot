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
    if not clear_panel(rows,frame,words):
        return fact("unexplained_ink_or_occlusion",frame,True)
    return fact("closed_list_two_reads_all_marks_accounted_for",frame,True,models,True)
