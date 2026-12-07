"""R039 source and endpoint corroboration, before applying the existing quantity rule."""
import re
import unicodedata

from app.rules.f07_units import FIELD, INTERVAL, KEYS, base_values
from .b001_extract import ExtractionFailure, lines_by_row, recognize
from .f06_warn import TITLE
from .qwen_units import inside, intersects, page_for


def field_value(text):
    text = unicodedata.normalize("NFKC", text).strip()
    # OCR inserts spaces between Chinese glyphs. Keep the English field name intact.
    text = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", text)
    match = FIELD.fullmatch(text)
    if not match or KEYS[match[1]] not in ("height", "height_cm"):
        return None
    value = match[2]
    if KEYS[match[1]] == "height_cm" and not re.search("[A-Za-z]$", value):
        value += " cm"
    limits = INTERVAL.fullmatch(value)
    if not limits:
        return ()
    lo, u1, hi, u2 = limits.groups()
    units = (u1 or u2, u2)
    numbers = base_values("height", [(lo, units[0]), (hi, units[1])])
    if numbers is None or numbers[0] > numbers[1]:
        return ()
    return numbers, units


def confirmed_page(raw, material, answer, response, model, log):
    def fallback(code):
        raise ExtractionFailure("height_" + code, material)

    if response.get("model") != model or not isinstance(response.get("id"), str) or not response["id"].strip():
        fallback("response_unverified")
    page = page_for(material, answer, "height")
    if not page.readings:
        log["height_source_issue"] = page.basis
        fallback("source_unverified")
    reading, = page.readings
    target = field_value(reading.text)
    if not target:
        fallback("interval_unverified")

    ocr = recognize(raw, material)
    width, height = ocr["width"], ocr["height"]
    face = page.source.bbox
    excluded = [[v / 1000 for v in other["box"]] for other in answer["others"]]
    face_lines = []
    for line in ocr["lines"]:
        words = []
        for word in line["words"]:
            x, y, dx, dy = word["rect"]
            rect = [x/width, y/height, (x+dx)/width, (y+dy)/height]
            if inside(rect, face) and not any(intersects(rect, other) for other in excluded):
                words.append(word)
        if words:
            face_lines.append(dict(words=words, text=" ".join(w["text"] for w in words)))
    rows = list(lines_by_row(dict(width=width, height=height, lines=face_lines)))
    titles = ["".join(text.split()).upper() for text, _ in rows]
    if not any(TITLE.fullmatch(t) for t in titles) or any("说明卡" in t or "INSERT" in t for t in titles):
        fallback("package_unverified")
    located = False
    for text, rect in rows:
        # Only on the independent OCR side: Windows often renders a horizontal
        # range separator as 一 and a lowercase l as uppercase I in the heading.
        text = re.sub(r"^AdjustabIe(?=\s+height)", "Adjustable", text)
        text = re.sub(r"(?<=[0-9a-zA-Z])\s*一\s*(?=[0-9])", "-", text)
        value = field_value(text)
        if value is None:
            continue
        if not value:
            fallback("line_unverified")
        if value[0] != target[0]:
            fallback("range_conflict")
        l,t,r,b = reading.source.bbox
        midx,midy = (rect[0]+rect[2])/2,(rect[1]+rect[3])/2
        if value[1] == target[1] and l <= midx <= r and t <= midy <= b:
            located = True
    if not located:
        fallback("line_unverified")
    log["height_corroboration"] = dict(face=face, line=reading.source.bbox, text=reading.text)
    return page

