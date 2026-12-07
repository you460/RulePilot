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


def text_parts(ocr, entry, title, *, printed_period=False):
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
            if parts[-1].endswith(("：","．")) and len(key_starts)>=2:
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
    separator = r"([:：．])" if printed_period else r"([:：])"
    key = re.match(r"^"+r"\s*".join(title)+r"\s*"+separator,line)
    if not key:
        return None
    return title+key[1],line[key.end():]


def printed_ink_box(rows, approximate, frame):
    """Refine an OCR row against separated foreground strokes on the page."""
    left, top, right, bottom = approximate
    h = bottom - top
    if h < 4:
        return approximate
    x0, x1 = max(frame[0], left - h // 2), min(frame[2], right + h // 2)
    y0, y1 = max(frame[1], top - h), min(frame[3], bottom + h)
    spans = []
    for y in range(y0, y1):
        marks = [x for x in range(x0, x1) if rows[y][x] < 128]
        if marks:
            if spans and y - spans[-1][3] < max(2, h // 4):
                span = spans[-1]
                span[0] = min(span[0], marks[0])
                span[2] = max(span[2], marks[-1] + 1)
                span[3] = y + 1
            else:
                spans.append([marks[0], y, marks[-1]+1, y+1])
    candidates = [s for s in spans if x0 < s[0] < s[2] < x1 and y0 < s[1] < s[3] < y1
                  and abs(s[0]-left) <= h/2 and abs(s[2]-right) <= h/2
                  and abs(s[1]+s[3]-top-bottom) <= h and .5*h <= s[3]-s[1] <= 1.5*h]
    return candidates[0] if len(candidates)==1 else approximate


def shaded_line_box(rows, box, frame):
    strict = uniform_strip(rows, box, frame)
    if strict:
        return strict
    l,t,r,b = box
    left,top,right,bottom = frame
    h=b-t
    if h<7 or min(l-left,right-r,t-top,bottom-b)<5:
        return None
    mid=rows[(t+b)//2]
    tone=mid[l-4]
    if not 184<=tone<=248 or abs(mid[r+3]-tone)>2:
        return None
    x0,x1=l-4,r+4
    while x0>left and abs(mid[x0-1]-tone)<=2:
        x0-=1
    while x1<right and abs(mid[x1]-tone)<=2:
        x1+=1
    if not (3<=l-x0<=2*h and 3<=x1-r<=2*h and x0>=left+4 and x1<=right-4):
        return None
    a,z=x0+2,x1-3
    y0,y1=t,b
    while y0>top and all(abs(rows[y0-1][x]-tone)<=2 for x in (a,z)):
        y0-=1
    while y1<bottom and all(abs(rows[y1][x]-tone)<=2 for x in (a,z)):
        y1+=1
    if not (top+4<=y0<t-1 and b+1<y1<=bottom-4 and y1-y0<=2.5*h):
        return None
    # Sample past the interpolated edge. Require bright exterior, uniform sides
    # and no neighboring ink anywhere in the proposed field margin.
    for y in range(y0+2,y1-2):
        row=rows[y]
        if min(row[x0-3],row[x1+2])<tone+5 or max(abs(row[x]-tone) for x in (a,z))>2:
            return None
        spans=[row[a:z+1]] if y<t-2 or y>=b+2 else [row[a:l-2],row[r+2:z+1]]
        if any(min(span,default=tone)<tone-15 for span in spans):
            return None
    for y in (y0-3,y1+2):
        if min(rows[y][a:z+1])<tone+5:
            return None
    for y in (y0+2,y1-3):
        band=rows[y][a:z+1]
        if min(band)<tone-2 or max(band)>tone+2:
            return None
    return [x0,y0,x1,y1]


def uniform_strip(rows, box, frame):
    """Use an isolated, uniform printed strip only when it encloses the confirmed text."""
    x0, y0, x1, y1 = box
    left, top, right, bottom = frame
    h = y1 - y0
    if h < 1 or not (left < x0 < x1 < right and top < y0 < y1 < bottom):
        return None
    mid = rows[(y0 + y1) // 2]
    tone = mid[x0 - 1]
    if not 184 <= tone <= 248 or mid[x1] != tone:
        # A faint antialiased stroke can extend past the dark ink bounds.
        # Sample a short uniform margin on both sides; the four edge checks
        # below must still establish a single enclosing strip.
        pad = max(1, min(3, h // 12))
        if x0 - pad - 3 < left or x1 + pad + 3 > right:
            return None
        left_margin = mid[x0-pad-3:x0-pad]
        right_margin = mid[x1+pad:x1+pad+3]
        tone = left_margin[0]
        if not 184 <= tone <= 248 or left_margin != bytes([tone])*3 or right_margin != left_margin:
            return None
        x0 -= pad
        x1 += pad
    # Require margins on all four sides; a grey word, mask or whole panel is insufficient.
    a, b = x0 - 1, x1 + 1
    while a > left and x0 - a <= 2*h and mid[a - 1] == tone:
        a -= 1
    while b < right and b - x1 <= 2*h and mid[b] == tone:
        b += 1
    if a <= left or b >= right or x0 - a > 2*h or b - x1 > 2*h:
        return None
    t, u = y0, y1
    while t > top and y0 - t <= h and rows[t - 1][a] == rows[t - 1][b - 1] == tone:
        t -= 1
    while u < bottom and u - y1 <= h and rows[u][a] == rows[u][b - 1] == tone:
        u += 1
    if not (top < t < y0 and y1 < u < bottom and u - t <= 2.5 * h):
        return None
    edge = bytes([tone]) * (b - a)
    if rows[t][a:b] != edge or rows[u - 1][a:b] != edge:
        return None
    # The four sides must be straight and separated from the surrounding page.
    for y in range(t, u):
        if rows[y][a] != tone or rows[y][b - 1] != tone:
            return None
        if rows[y][a - 1] <= tone + 4 or rows[y][b] <= tone + 4:
            return None
    if min(rows[t - 1][a:b]) <= tone + 4 or min(rows[u][a:b]) <= tone + 4:
        return None
    for y in range(t, u):
        # A shared panel, neighboring caption or symbol is not a single field strip.
        spans = [(a, b)] if y < y0 - 2 or y >= y1 + 2 else [(a, x0 - 2), (x1 + 2, b)]
        if any(min(rows[y][l:r], default=tone) < tone - 20 for l, r in spans if l < r):
            return None
    return [a, t, b, u]


def corroborated_colon(ocr, entry, title, rows, box, offset, scale, other):
    """Require the recognized key, a colon in the other read and the two printed dots."""
    if not other or other[0][-1] not in ":：":
        return None
    local = pixels(entry["bbox"], ocr["width"], ocr["height"])
    words = []
    for line in ocr["lines"]:
        for word in line["words"]:
            x, y, w, h = word["rect"]
            if local[0] <= x+w/2 <= local[2] and local[1] <= y+h/2 <= local[3]:
                words.append(word)
    words.sort(key=lambda w: w["rect"][0])
    n = len(title)
    if len(words) < n+2 or [w["text"] for w in words[:n]] != list(title):
        return None
    if words[n]["text"] not in {".", "．", "。", "·"}:
        return None
    x, _, w, _ = words[n-1]["rect"]
    l = max(0, round(offset + (x+w)/scale))
    r = min(len(rows[0]), round(offset + words[n+1]["rect"][0]/scale))
    if not 0 < r-l <= 2*(box[3]-box[1]):
        return None
    from .r041 import glyphs
    shapes = glyphs(rows, [l-4, box[1]-4, r+4, box[3]+4])
    if len(shapes) != 1:
        return None
    (left, top, right, bottom), runs = shapes[0]
    width = right-left
    if len(runs) != 2 or width >= .5*(bottom-top) or any(end-start > 1.7*width for start,end in runs):
        return None
    words[n] = dict(words[n], text=other[0][-1])
    return text_parts(dict(ocr, lines=[dict(words=words)]), entry, title)


def field_tail(ocr, entry, title, rows, crop):
    """Locate an intact key and a printed two-dot separator before a Latin value."""
    from .r041 import glyphs
    width, height = ocr["width"], ocr["height"]
    rect = pixels(entry["bbox"], width, height)
    words = []
    for line in ocr["lines"]:
        for word in line["words"]:
            x,y,w,h = word["rect"]
            if rect[0] <= x+w/2 <= rect[2] and rect[1] <= y+h/2 <= rect[3]:
                words.append(word)
    words.sort(key=lambda token: token["rect"][0])
    n = len(title)
    if len(words) <= n or [word["text"] for word in words[:n]] != list(title):
        return None
    index = next((i for i in range(n,len(words)) if re.search(r"[A-Za-z0-9]",words[i]["text"])),None)
    if index is None or any(re.search(r"[^:：.．·。，,]",word["text"]) for word in words[n:index]):
        return None
    sx=(crop[2]-crop[0])/width
    sy=(crop[3]-crop[1])/height
    xx=lambda x:round(crop[0]+x*sx)
    yy=lambda y:round(crop[1]+y*sy)
    x,y,w,h=words[n-1]["rect"]
    y0,y1=yy(rect[1]),yy(rect[3])
    first,last=xx(x+w),xx(words[index]["rect"][0])
    if not 0 < last-first < 2*(y1-y0):
        return None
    # Include vertical OCR offset but exclude adjacent text rows.
    pad=max(2,(y1-y0)//3)
    shapes=glyphs(rows,[first-4,max(0,y0-pad)-4,last+4,min(len(rows),y1+pad)+4])
    dots=[(b,runs) for b,runs in shapes if len(runs)==2 and
          b[2]-b[0]<.48*(b[3]-b[1]) and all(.4*(b[2]-b[0])<=end-start<=1.75*(b[2]-b[0]) for start,end in runs)]
    punctuation="："
    if len(dots)==1:
        b,_=dots[0]
    elif len(shapes)==1 and [w["text"] for w in words[n:index]]==["．"]:
        b,runs=shapes[0]
        h=y1-y0
        if not (len(runs)==1 and 0<b[3]-b[1]<=h*.26 and
                .55<=(b[2]-b[0])/(b[3]-b[1])<=1.8 and
                b[1]>=y0+.55*h):
            return None
        punctuation="．"
    else:
        return None
    if any(box!=b and box[0]>b[0] and box[2]<last-2 for box,_ in shapes):
        return None
    # Keep all suffix words, with spacing reconstructed from their original positions.
    x0=(b[0]-crop[0])/sx
    x1=(b[2]-crop[0])/sx
    sep={"text":punctuation,"rect":[x0,rect[1],x1-x0,rect[3]-rect[1]]}
    reconstructed=text_parts(dict(ocr,lines=[dict(words=words[:n]+[sep]+words[index:])]),entry,title,printed_period=punctuation=="．")
    return (reconstructed, rect) if reconstructed else None


def confirmed_field_transcription(data, material, ocr, rows, entry, field):
    from .b001_extract import ExtractionFailure, recognize
    title=TITLES[field]
    width,height=ocr["width"],ocr["height"]
    first=field_tail(ocr,entry,title,rows,[0,0,width,height])
    if first is None:
        return
    (prefix,raw),box=first
    h=box[3]-box[1]
    if not re.fullmatch(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*",raw):
        return
    rect=[max(0,box[0]-h),max(0,box[1]-h),min(width,box[2]+h),min(height,box[3]+h)]
    try:
        enlarged=recognize(data,material,rect)
    except ExtractionFailure:
        return
    second = read_fields(enlarged).get(field, [])
    aligned = field_tail(enlarged, second[0], title, rows, rect) if len(second)==1 else None
    if not aligned or aligned[0] != (prefix,raw):
        return
    bounds=printed_ink_box(rows,box,[0,0,width,height])
    bounds=shaded_line_box(rows,bounds,[0,0,width,height]) or bounds
    status="invalid_value" if field=="material_number" and not re.fullmatch(PATTERNS[field],raw) else "value"
    return dict(status=status,value=prefix+raw,bbox=normalize(bounds,width,height),
                       basis="printed_separator_and_corroborated_crop",line_px=bounds)


def read_record_lines(data, material, ocr, inspection, rows):
    """Reread a unique named field even when the document heading is unfamiliar."""
    if inspection.get("local_ocr"):
        return observe_lines(ocr, inspection, rows)
    from .b001_extract import ExtractionFailure, recognize
    width, height = ocr["width"], ocr["height"]
    result = {}
    for field, entries in read_fields(ocr).items():
        if field not in TITLES or len(entries) != 1:
            continue
        left, top, right, bottom = pixels(entries[0]["bbox"], width, height)
        margin = max(4, bottom - top)
        crop = [max(0, left - margin), max(0, top - margin),
                min(width, right + margin), min(height, bottom + margin)]
        try:
            detail = recognize(data, material, crop)
        except ExtractionFailure:
            continue
        local = dict(pixel_crop=crop, scale=2, lines=detail["lines"])
        reread = observe_lines(ocr, dict(inspection, local_ocr=local), rows)
        if field in reread:
            result[field] = reread[field]
    return result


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
        if entries and detail and bool(a) != bool(b):
            if a:
                b = corroborated_colon(second, detail[0], title, rows, box, crop[0], scale, a)
            else:
                a = corroborated_colon(ocr, entries[0], title, rows, box, 0, 1, b)
            if a and b:
                observation["separator_basis"] = "two_aligned_dots_and_independent_colon"
        if not a or not b:
            observation["failure"] = "line_transcription_unconfirmed"
            continue
        prefix, value = a
        if field=="material_number":
            proof = inspection["readings"].get(field,{})
            # Independent transcriptions above verified the key and colon in both views.
            # Validate the printed number separator even on pages without document-level readings.
            if not proof.get("value") and entries and detail:
                from .b001_extract import number_reading
                proof = number_reading(field, dict(entries[0], text=a[1]), dict(detail[0], text=b[1]),
                                       rows, width, height)
            if proof.get("value"):
                # Physical separator/spacing check used both reads. Keep the observed
                # prefix separator and any measured leading space before the number.
                value = value[:len(value)-len(value.lstrip())]+proof["value"]
            elif a!=b or re.search(r"[.．。·一]",value):
                observation["failure"] = "number_glyphs_unconfirmed"
                continue
        elif (model_value := inspection.get("readings",{}).get("model",{}).get("value")) and a[0]==b[0] and all(
                raw.strip().replace("一","-")==model_value for _,raw in (a,b)):
            value = value.replace("一","-")
        elif a!=b:
            observation["failure"] = "line_transcription_unconfirmed"
            continue
        if not value.strip():
            observation["failure"] = "value_region_unconfirmed"
            continue
        status = "value"
        if field=="material_number" and not re.fullmatch(PATTERNS[field],value.strip()):
            status = "invalid_value"
        box = printed_ink_box(rows, box, crop)
        observation["bbox"] = normalize(box, width, height)
        strip = shaded_line_box(rows, box, crop)
        if strip:
            observation["text_ink_px"] = box
            box = strip
            observation["bbox"] = normalize(box, width, height)
        observation.update(status=status,value=prefix+value,basis="page_and_record_crop",
                           line_px=box)
    return result

def number_from_strokes(data, material, ocr, rows, entry):
    """Resolve an identifier only when two crops and the printed shapes agree."""
    from .b001_extract import ExtractionFailure, recognize
    from .f08_fields import glyph_value
    width,height=ocr["width"],ocr["height"]
    box=pixels(entry["bbox"],width,height)
    l,t,r,b=box
    full=[0,0,width,height]
    parts=[]
    for fraction in (.35,.65):
        pad=max(4,round(fraction*(b-t)))
        region=[max(0,l-pad),max(0,t-pad),min(width,r+pad),min(height,b+pad)]
        try:
            detail=recognize(data,material,region)
        except ExtractionFailure:
            return None
        fields=read_fields(detail).get("material_number",[])
        line=field_tail(detail,fields[0],TITLES["material_number"],rows,region) if len(fields)==1 else None
        if not line:
            return None
        parts.append(line[0])
    if parts[0][0]!=parts[1][0]:
        return None
    reads=[value for _,value in parts]
    normalized=[re.fullmatch(r"([A-Z]{4})([-·．一])([0-9]+)",value) for value in reads]
    ink=printed_ink_box(rows,box,full)
    if not all(normalized):
        # OCR may split one crop at the number separator. Check the original
        # ink for both the separator shape and the absence of a printed gap.
        if not any(normalized) or any(v != v.strip() for v in reads):
            return None
        from .b001_extract import number_reading
        observed = dict(entry, text=reads[0], bbox=normalize(ink,width,height))
        proof = number_reading("material_number", observed, dict(entry,text=reads[1]),rows,width,height)
        if not proof.get("value"):
            return None
        normalized=[re.fullmatch(r"([A-Z]{4})([-·．一])([0-9]+)", "".join(v.split())) for v in reads]
        if not all(normalized) or proof["value"] != normalized[0][1]+"-"+normalized[0][3]:
            return None
    codes=[m[1]+"-"+m[3] for m in normalized]
    if codes[0]!=codes[1] or glyph_value(rows,ink,reads,"版本",{})!=codes[0]:
        return None
    bounds=shaded_line_box(rows,ink,full) or ink
    status="value" if re.fullmatch(PATTERNS["material_number"],codes[0]) else "invalid_value"
    return dict(status=status,value=parts[0][0]+codes[0],bbox=normalize(bounds,width,height),
                line_px=bounds,basis="two_crops_and_printed_number_strokes")


def read_annotation_lines(data, material, ocr, inspection, rows):
    result = read_record_lines(data, material, ocr, inspection, rows)
    for field, entries in read_fields(ocr).items():
        if field in TITLES and len(entries)==1 and "status" not in result.get(field,{}):
            recovered = confirmed_field_transcription(data, material, ocr, rows, entries[0], field)
            if not recovered and field=="material_number":
                recovered=number_from_strokes(data,material,ocr,rows,entries[0])
            if recovered:
                result[field] = recovered
    if "model" in result:
        from .model_glyph import inspect
        inspect(result["model"],rows)
    return result
