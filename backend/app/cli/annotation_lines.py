"""Transcribe observed field lines in page coordinates, independently of audit facts."""
import re

from .b001_extract import normalize, pixels, read_fields, PATTERNS


TITLES = {"model": "型号", "material_number": "材料编号"}


def page_box(local_box, crop):
    x, y, right, bottom = crop
    return [round(x + local_box[0]*(right-x)), round(y + local_box[1]*(bottom-y)),
            round(x + local_box[2]*(right-x)), round(y + local_box[3]*(bottom-y))]


def masked_region(rows, key, frame):
    """Find an opaque, uniform rectangle immediately after the observed key."""
    left, top, right, bottom = key
    height = max(1, bottom-top)
    x1, x2 = max(0,right-1), min(frame[2], right+2*height)
    y = (top+bottom)//2
    candidates = []
    for match in re.finditer(rb"(.)\1{3,}", rows[y][x1:frame[2]], flags=re.DOTALL):
        a,b = x1+match.start(),x1+match.end()
        color = match.group(1)[0]
        if a > x2 or color > 215 or b-a < height:
            continue
        band = bytes([color])*(b-a)
        lo,hi = y,y+1
        while lo>frame[1] and rows[lo-1][a:b]==band:
            lo-=1
        while hi<frame[3] and rows[hi][a:b]==band:
            hi+=1
        if .55*height <= hi-lo <= 3*height:
            candidates.append([a,lo,b,hi])
    return candidates[0] if len(candidates)==1 else None


def text_parts(ocr, entry, title):
    # Windows zh-Hans inserts a space between OCR tokens, including adjacent
    # Chinese glyphs. Use word boxes to distinguish those joins from printed gaps.
    box = pixels(entry["bbox"], ocr["width"], ocr["height"])
    words = []
    for line in ocr["lines"]:
        for word in line["words"]:
            x,y,w,h = word["rect"]
            if box[0]<=x+w/2<=box[2] and box[1]<=y+h/2<=box[3]:
                words.append((x,x+w,word["text"]))
    height = box[3]-box[1]
    parts = []
    previous_end = None
    key_starts = []
    for x,end,text in sorted(words):
        if previous_end is not None:
            gap = x-previous_end
            if parts[-1].endswith("：") and len(key_starts)>=2:
                # Chinese full-width punctuation consumes one character cell.
                pitch=(key_starts[-1]-key_starts[0])/(len(key_starts)-1)
                gap=x-(key_starts[-1]+2*pitch)
            if gap > height*.24:
                parts.append(" "*max(1,round(gap/(height*.36))))
        if len(text)==1 and text in title:
            key_starts.append(x)
        parts.append(text)
        previous_end = end
    line = "".join(parts)
    key = re.match(r"^"+r"\s*".join(title)+r"\s*([:：])",line)
    if not key:
        return None
    return title+key[1],line[key.end():]


def observe_lines(ocr, inspection, rows):
    full = read_fields(ocr)
    local = inspection.get("local_ocr")
    result = {}
    if not local:
        return result
    crop = local["pixel_crop"]
    scale = local["scale"]
    second = dict(width=(crop[2]-crop[0])*scale, height=(crop[3]-crop[1])*scale, lines=local["lines"])
    enlarged = read_fields(second)
    width,height = ocr["width"],ocr["height"]
    for field,title in TITLES.items():
        entries, detail = full.get(field,[]),enlarged.get(field,[])
        if len(entries)>1 or len(detail)>1:
            result[field] = dict(failure="multiple_candidate_lines")
            continue
        if not entries and not detail:
            continue
        observation = dict(raw_page=entries[0]["raw"] if entries else None,
                           raw_crop=detail[0]["raw"] if detail else None)
        result[field] = observation
        box = pixels(entries[0]["bbox"],width,height) if entries else page_box(detail[0]["bbox"],crop)
        observation["bbox"] = normalize(box,width,height)
        if detail and entries:
            bx = page_box(detail[0]["bbox"],crop)
            if min(bx[3],box[3])<=max(bx[1],box[1]) or min(bx[2],box[2])<=max(bx[0],box[0]):
                observation["failure"] = "line_locations_disagree"
                continue
        if all(not entry["text"] for entry in entries+detail):
            mask = masked_region(rows,box,crop)
            if mask:
                line = [min(box[0], mask[0]), min(box[1], mask[1]),
                        max(box[2], mask[2]), max(box[3], mask[3])]
                observation.update(status="unreadable", value=None, bbox=normalize(line, width, height),
                                   basis="field_key_next_to_opaque_rectangle", mask_px=mask, line_px=line)
            else:
                observation["failure"] = "value_region_unconfirmed"
            continue
        a = text_parts(ocr, entries[0], title) if entries else None
        b = text_parts(second, detail[0], title) if detail else None
        if not a and b and entries:
            # A split fragment of the final Chinese key glyph sometimes appears
            # as an extra punctuation token. Accept the crop reading only when
            # that token is physically inside the same glyph in the second read.
            local_words=[w for line in second["lines"] for w in line["words"] if w["text"]==title[-1]]
            for word in local_words:
                x,y,w,h=word["rect"]
                glyph=[crop[0]+x/scale,crop[1]+y/scale,crop[0]+(x+w)/scale,crop[1]+(y+h)/scale]
                if not box[1]<=glyph[1]<box[3]:
                    continue
                cleaned=[]
                for line in ocr["lines"]:
                    valid=[]
                    for token in line["words"]:
                        tx,ty,tw,th=token["rect"]
                        if (token["text"] in ("．",".","。") and glyph[0]<=tx and tx+tw<=glyph[2]
                                and glyph[1]<=ty and ty+th<=glyph[3]):
                            continue
                        valid.append(token)
                    cleaned.append(dict(words=valid))
                a=text_parts(dict(ocr,lines=cleaned),entries[0],title)
                if a:
                    break
        if not a or not b:
            observation["failure"] = "line_transcription_unconfirmed"
            continue
        prefix, value = a
        if field=="material_number":
            proof = inspection["readings"].get(field,{})
            if proof.get("value"):
                # Physical separator/spacing check used both reads. Keep the observed
                # prefix separator and any measured leading space before the number.
                value = value[:len(value)-len(value.lstrip())]+proof["value"]
            elif a!=b or re.search(r"[.．。·一]",value):
                observation["failure"] = "number_glyphs_unconfirmed"
                continue
        elif a!=b:
            observation["failure"] = "line_transcription_unconfirmed"
            continue
        if not value.strip():
            observation["failure"] = "value_region_unconfirmed"
            continue
        status = "value"
        if field=="material_number" and not re.fullmatch(PATTERNS[field],value.strip()):
            status = "invalid_value"
        observation.update(status=status,value=prefix+value,basis="page_and_record_crop",
                           line_px=box)
    return result
