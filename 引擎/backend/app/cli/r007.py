"""R007 single-field extraction for closed, visibly identified packaging faces."""
from pathlib import Path
import re
import unicodedata

from app.protocol.validation import validate_semantics
from app.rules.advanced_f02 import Observation, evaluate
from app.rules.b001_normalization import normalize_model
from app.security.path_policy import PathPolicy, PathPolicyError, authorize_input, open_input
from .annotation_lines import masked_region, page_box
from .b001_extract import (ExtractionFailure, encloses, enclosing_frame, filled_package_face,
                           lines_by_row, normalize, pixel_rows, pixels, recognize)
from .runtime import MAX_BYTES, sha


FIELD = re.compile(r"^\s*型\s*号(?:\s*[:：]\s*|\s+|$)(.*)$")


def model_lines(ocr):
    return [(m[1].strip(), box) for raw, box in lines_by_row(ocr) if (m := FIELD.match(raw))]


PACKAGE_TITLE = re.compile(
    r"(?:(?:商品|产品|零售|销售|套装)?(?:外包装|包装盒|包装)(?:正面|背面|侧面|标签|标识|实拍|正面标签|背面标签)"
    r"|外包装|OUTERPACKAGE(?:FRONT|BACK|SIDE|LABEL)?)"
)
FOREIGN = re.compile(r"样例|示例|样张|参考图|说明书|证明|证书|合格证|申报表|内包装|配件型号|组件型号")
SIBLING = re.compile(r"^(?:产品名称|商品名称|品名|名称|规格|颜色|批次|批号|材料编号|条码|生产日期|净含量|产地|品牌|包装材质|包装材料|外箱材质)[:.。]")
PAPERBOARD = re.compile(r"^(?:包装材质|包装材料|外箱材质):[\u3400-\u9fff]{0,10}(?:纸板|瓦楞纸|牛皮纸)$")
PRODUCT_NAME = re.compile(r"^(?:产品名称|商品名称|品名):.+$")


def printed(text):
    return "".join(unicodedata.normalize("NFKC", text).split()).upper()


def package_title(text):
    return bool(PACKAGE_TITLE.fullmatch(re.sub(r"[/·｜|]", "", printed(text))))


def overlaps(a, b):
    dx = min(a[2], b[2]) - max(a[0], b[0])
    dy = min(a[3], b[3]) - max(a[1], b[1])
    return dx > 0 and dy > min(a[3]-a[1], b[3]-b[1])/2


def carton_top(rows, front):
    """Two connected sloping seams and an offset parallel rim above the front."""
    left, top, right, bottom = front
    width = right-left
    rim = re.compile(rb"[\x00-\xb4]{%d,}" % max(30, width-4))
    def seam(a, b, y):
        for py in range(y+1,top):
            px=round(a+(b-a)*(py-y)/(top-y))
            if min(rows[py][px-2:px+3])>180:
                return False
        return True

    for y in range(max(2,top-min(width//3,(bottom-top)//2)), top-9):
        for span in rim.finditer(rows[y]):
            x,end = span.span()
            delta = x-left
            if abs((end-right)-delta)>3 or not 8<=abs(delta)<=width//3:
                continue
            if min(x,left)<2 or max(end,right)>len(rows[0])-2:
                continue
            if seam(x,left,y) and seam(end-1,right-1,y):
                return [[x,y],[end-1,y],[right-1,top],[left,top]]
    return None


def taped_carton(rows, front, rim):
    """Confirm the third side and a narrow wrapping strip crossing the lid fold."""
    left, top, right, bottom = front
    back_left, back_top = rim[0]
    back_right = rim[1][0]
    dx, dy = back_left-left, top-back_top
    side, rear = (right-1,back_right) if dx>0 else (left,back_left)
    width, height = right-left, bottom-top

    def segment(x0,y0,x1,y1):
        steps=max(abs(x1-x0),abs(y1-y0))
        for i in range(steps+1):
            x=round(x0+(x1-x0)*i/steps)
            y=round(y0+(y1-y0)*i/steps)
            if min(rows[y][x-1:x+2])>180:
                return False
        return True

    if not (segment(rear,back_top,rear,bottom-1-dy) and
            segment(rear,bottom-1-dy,side,bottom-1)):
        return None
    # The bottom of the seal is a short run inside the upper front face.
    narrowest, widest = max(7, width//40), width//5
    if widest < narrowest:
        return None
    strip = re.compile(rb"[\x00-\xb4]{%d,%d}" % (narrowest,widest))
    for y in range(top+max(7,height//40),top+height//4):
        for m in strip.finditer(rows[y],left+width//8,right-width//8):
            a,b=m.start(),m.end()-1
            if rows[y][a-1]<=180 or rows[y][b+1]<=180:
                continue
            if all(segment(x,y,x,top) and segment(x,top,x+dx,back_top) for x in (a,b)):
                return [[rear,back_top],[rear,bottom-1-dy],[side,bottom-1],
                        [a+dx,back_top],[a,y],[b,y],[b+dx,back_top]]
    return None


def flat_package(data, material, log, page, rows, fact):
    """Verify a labelled model row on one photographed, closed packaging face."""
    from .f06_steps import thin_frame
    from .r035 import opaque_patch

    if material["role"] != "package_photos":
        return fact("additional_view_carrier_unconfirmed")
    w, h = page["width"], page["height"]
    primary = [(text, pixels(box, w, h)) for text, box in lines_by_row(page)]
    titles = [box for text, box in primary if package_title(text)]
    board = [(printed(text),box) for text,box in primary if PAPERBOARD.fullmatch(printed(text))]
    from_board = not titles and len(board)==1
    fields = [box for raw,box in primary if FIELD.fullmatch(unicodedata.normalize("NFKC",raw))]
    physical = not titles and not board and len(fields)==1
    if not (from_board or physical) and len(titles)!=1:
        return fact("package_caption_unconfirmed")
    anchor = fields[0] if physical else board[0][1] if from_board else titles[0]
    if physical:
        log["unbound_model_line_px"]=anchor
    if any(FOREIGN.search(printed(text)) for text,_ in primary):
        return fact("competing_document_or_object", box=anchor)
    face = thin_frame(rows, anchor) or filled_package_face(rows, anchor)[0]
    if not face or not encloses([2, 2, w-2, h-2], face):
        return fact("package_boundary_unconfirmed", box=anchor)
    if any(not encloses(face,box) for box in fields):
        return fact("competing_model_outside_package", box=face)
    if from_board or physical:
        top_face=carton_top(rows,face)
        if not top_face:
            if physical and material.get("media_type") == "image/jpeg":
                from .f04_geometry import graphic_package_face
                card = graphic_package_face(data, rows)
                if (card and all(encloses(card, b) for _, b in primary)
                        and any(b[3] < anchor[1] and len(printed(t)) >= 2 for t, b in primary)):
                    fh = anchor[3] - anchor[1]
                    win = [max(card[0] + 4, anchor[0] - fh), max(card[1] + 4, anchor[1] - fh),
                           min(card[2] - 4, anchor[2] + fh), min(card[3] - 4, anchor[3] + fh)]
                    band_ocr = recognize(data, material, win)
                    page_m = model_lines(page)
                    crop_m = model_lines(band_ocr)
                    if (len(page_m) == 1 and len(crop_m) == 1
                            and page_m[0][0] and normalize_model(page_m[0][0]) == normalize_model(crop_m[0][0])):
                        log["package_px"] = list(card)
                        log["carrier_basis"] = "graphic_package_card_corroborated_model"
                        log["field_crop_px"] = win
                        return fact("ok", "包装型号", "complete", anchor, [page_m[0][0]])
            return fact("carton_seams_unconfirmed",box=face)
        log["carton_rim_px"]=top_face
        if physical:
            seal=taped_carton(rows,face,top_face)
            if not seal or any(not encloses(face,b) for _,b in primary):
                return fact("physical_packaging_unconfirmed",box=face)
            log["carton_side_and_seal_px"]=seal
            log["carrier_basis"]="closed_front_side_lid_and_wrapping_seal"
        else:
            log["material_statement_px"]=anchor
            log["carrier_basis"]="printed_paperboard_statement_and_closed_lid"
    else:
        log["caption_px"]=anchor
        log["carrier_basis"]="printed_packaging_caption_and_closed_face"
    log["package_px"]=face
    first = [(text, box) for text, box in primary if encloses(face, box)]
    panel = recognize(data, material, face)
    log["panel_ocr"] = panel
    second = [(text, page_box(box, face)) for text, box in lines_by_row(panel)]

    # Titles, labels and their order must actually be on this surface. A
    # second object or an unlabelled continuation cannot certify one model.
    readings = []
    for lines in (first, second):
        ordered = sorted(lines, key=lambda line:line[1][1])
        if physical:
            # Unlabelled brand and product print inside the face are supporting
            # content. Neither their text nor their identity is a carton cue.
            identified=any(b[3]<anchor[1] and len(printed(text))>=2 for text,b in ordered)
        elif from_board:
            identified=(sum(printed(text)==board[0][0] and overlaps(b,anchor) for text,b in ordered)==1
                        and sum(bool(PRODUCT_NAME.match(printed(text))) for text,_ in ordered)==1)
        else:
            identified=bool(ordered and package_title(ordered[0][0]) and overlaps(ordered[0][1],anchor))
        if not identified or any(FOREIGN.search(printed(text)) for text, _ in ordered):
            return fact("packaging_object_or_title_uncertain", box=face)
        fields = [(i, match[1].strip(), box) for i,(text,box) in enumerate(ordered)
                  if (match := FIELD.fullmatch(unicodedata.normalize("NFKC",text)))]
        if len(fields) != 1:
            return fact("model_field_not_uniquely_located", box=face)
        i, value, box = fields[0]
        if i + 1 < len(ordered):
            following, next_box = ordered[i + 1]
            fragment = unicodedata.normalize("NFKC", following).replace(" ", "").strip()
            height = box[3] - box[1]
            gap = next_box[1] - box[3]
            if (re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9./-]{0,23}", fragment)
                    and -height / 3 <= gap <= 2 * height
                    and box[0] <= next_box[0] < box[2]):
                return fact("possible_model_value_on_next_line", "包装型号", "partial", box)
        if any(not SIBLING.match(printed(text)) for text, _ in ordered[i+1:]):
            return fact("model_continuation_or_other_object", "包装型号", "partial", box)
        readings.append((value,box))
    value, box = readings[0]
    local_value, local = readings[1]
    field_observations = (box, local)
    if not overlaps(box,local) or normalize_model(value)!=normalize_model(local_value):
        from .count_geometry import align_text
        # Crop and full-page OCR can place the same line at different heights.
        # Only rebind it if both boxes resolve to the same printed ink.
        ink = align_text(rows,box)
        local_ink = align_text(rows,local)
        def separator_repaired(noisy, clean, ocr, region):
            parts = re.fullmatch(r"[.．]\s+(.+)", noisy)
            if not parts or normalize_model(parts[1]) != normalize_model(clean) or not ink:
                return False
            from itertools import groupby
            words = [word for line in ocr["lines"] for word in line["words"] if word["text"] in {".","．"}]
            matches = 0
            for word in words:
                x,y,d,h = word["rect"]
                mark = page_box([x/ocr["width"],y/ocr["height"],(x+d)/ocr["width"],(y+h)/ocr["height"]],region)
                if not encloses(ink,mark):
                    continue
                left,right = mark[0],mark[2]
                if right<=left or right-left > (ink[3]-ink[1])//4:
                    continue
                runs = [list(group) for dark,group in groupby(range(ink[1], ink[3]),
                        key=lambda j: min(rows[j][left:right])<145) if dark]
                if len(runs)==2 and all(1<=len(run)<=right-left+2 for run in runs):
                    matches += 1
            return matches == 1
        if not ink or not local_ink or ink != local_ink:
            return fact("field_reads_disagree", "包装型号", "partial", box)
        if normalize_model(value)!=normalize_model(local_value):
            if separator_repaired(value,local_value,page,[0,0,w,h]):
                value = local_value
            elif not separator_repaired(local_value,value,panel,face):
                from .r007_print import match_print
                verified = match_print(data,rows,ink,(value,local_value),log)
                if not verified or re.search(r"[Il1O0]",verified) or normalize_model(verified) not in {normalize_model(value),normalize_model(local_value)}:
                    return fact("field_reads_disagree", "包装型号", "partial", box)
                value = verified
                log["ink_confirmed"] = verified
        box = local = ink
        log["field_ink_alignment_px"] = ink
    # Rebind agreeing transcripts too, but only to the same physical ink.
    if overlaps(box,local) and normalize_model(value)==normalize_model(local_value):
        from .count_geometry import align_text
        first_ink, second_ink = align_text(rows,box), align_text(rows,local)
        if first_ink and first_ink==second_ink:
            box=local=first_ink
    # A nested rectangle may delimit just the model field. Never adopt a
    # table or a printed document embedded in the packaging face.
    inner = thin_frame(rows, box)
    scope = inner or face
    if not encloses(face,scope) or (scope!=face and any(
            encloses(scope,b) and not overlaps(b,box) for _,b in first+second)):
        return fact("nested_field_ownership_unconfirmed", "包装型号", "partial", box)
    left,top,right,bottom=scope
    height=max(box[3]-box[1],local[3]-local[1])
    x0,y0,x1,y1=min(box[0],local[0]),min(box[1],local[1]),max(box[2],local[2]),max(box[3],local[3])
    band=[left+3,max(top+3,y0-height//2),right-3,min(bottom-3,y1+height//2)]
    if min(x0-band[0],band[2]-x1)<height/2 or min(y0-band[1],band[3]-y1)<3:
        return fact("model_row_clipped", "包装型号", "partial", box)
    if any(other not in field_observations and not overlaps(other,box) and other[3]>band[1] and other[1]<band[3] for _,other in first+second):
        return fact("model_row_not_isolated", "包装型号", "partial", box)
    log["field_row_px"]=band
    # Require white paper across the row and space after the last glyph.
    # This also catches a pale printed-over slip outside the transcription.
    for y in range(band[1],band[3]):
        row=rows[y]
        strips=(row[band[0]:band[2]],) if y<y0-2 or y>=y1+2 else (row[band[0]:x0-2],row[x1+2:band[2]])
        if any(strip.strip(b"\xff") for strip in strips):
            return fact("unexplained_ink_in_model_row", "包装型号", "partial", band)
    # An unrecognised continuation still occupies paper. Inspect up to the
    # next labelled row (or the field boundary) in the same horizontal span.
    next_line=min((other[1] for _,other in first+second if encloses(scope,other)
                  and other[1]>=band[3]),default=bottom-3)
    if any(row[band[0]:band[2]].strip(b"\xff") for row in rows[band[3]:max(band[3],next_line-3)]):
        return fact("unexplained_model_continuation", "包装型号", "partial", band)
    # Include pale rectangles inside OCR word boxes as well as dark ones.
    shades=bytes(min(i,223) for i in range(255))+b"\xff"
    row_pixels=[r[band[0]:band[2]].translate(shades) for r in rows[band[1]:band[3]]]
    if opaque_patch(row_pixels,[0,0,band[2]-band[0],band[3]-band[1]]):
        return fact("opaque_patch_in_model_row", "包装型号", "unreadable", band)
    # OCR a padded text window independently. The original full-width band
    # above establishes visibility of the remainder of the field.
    window=[max(left+2,x0-height),max(top+2,y0-height),
            min(right-2,x1+height),min(bottom-2,y1+height)]
    band_ocr=recognize(data,material,window)
    log.update(field_row_ocr=band_ocr,field_crop_px=window)
    last=list(lines_by_row(band_ocr))
    model=model_lines(band_ocr)
    if len(last)!=1 or len(model)!=1 or not overlaps(page_box(model[0][1],window), box):
        return fact("row_crop_not_confirmed", "包装型号", "partial", band)
    final_read = model[0][0]
    # Exclude the printed field delimiter by cropping the value itself.
    prefix = re.fullmatch(r"[.]\s+(.+)", value)
    if (prefix and normalize_model(prefix[1]) == normalize_model(final_read)
            and re.fullmatch(r"[A-Za-z0-9]+,[A-Za-z0-9]+", normalize_model(final_read))):
        from .r007_print import value_crop
        rect = value_crop(data, rows, box, log)
        if rect:
            x,y,width,height = rect
            cropped = recognize(data, material, [x,y,x+width,y+height])
            exact = list(lines_by_row(cropped))
            if len(exact)==1 and normalize_model(exact[0][0])==normalize_model(final_read):
                value = final_read
    if normalize_model(value)!=normalize_model(final_read):
        # A mark misread as an apostrophe must precede the entire value.
        separator = re.fullmatch(r"['．.]\s+(.+)",final_read)
        if log.get("ink_confirmed")!=value:
            return fact("row_crop_reads_disagree", "包装型号", "partial", band)
        if not separator or normalize_model(separator[1])!=normalize_model(value):
            observed = normalize_model(final_read)
            if observed.count("·")!=1 or observed.replace("·",".")!=normalize_model(value):
                return fact("row_crop_reads_disagree", "包装型号", "partial", band)
            # Whole-word overlap understates the difference between a period
            # on the baseline and a raised middle dot. Locate the specific glyph.
            from .r007_print import value_crop, groups
            word = "".join(value.split())
            rect = value_crop(data,rows,box,log)
            if not rect or not re.fullmatch(r"[A-Za-z0-9]+[.][A-Za-z0-9]+",word):
                return fact("row_crop_reads_disagree", "包装型号", "partial", band)
            x,y,width,height = rect
            columns = groups(x,x+width,lambda col:any(row[col]<145 for row in rows[y:y+height]))
            if len(columns)!=len(word):
                return fact("row_crop_reads_disagree", "包装型号", "partial", band)
            def extent(cols):
                ys=[j for j in range(y,y+height) if min(rows[j][cols[0]:cols[-1]+1])<145]
                return min(ys),max(ys)
            index=word.index(".")
            dot=columns[index]
            top,bottom=extent(dot)
            adj=[extent(columns[i]) for i in (index-1,index+1)]
            if not all(b-t>=12 and top>=t+.75*(b-t) and abs(bottom-b)<=.16*(b-t)
                       and len(dot)<=.25*(b-t) and bottom-top+1<=.25*(b-t) for t,b in adj):
                return fact("dot_height_unconfirmed", "包装型号", "partial", band)
            log["period_pixels"] = [dot[0],top,dot[-1]+1,bottom+1]
    if value and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ,./_+\-]*",unicodedata.normalize("NFKC",value)):
        return fact("model_glyphs_uncertain", "包装型号", "partial", box)
    if not value:
        return fact("bounded_blank_model_row", "包装型号", "complete", band)
    return fact("packaging_model_row_reread", "包装型号", "complete", box, [value])


def inspect_page(data, material, log):
    source = {k: material[k] for k in ("material_id", "page_index")}
    ocr = recognize(data, material)
    rows = pixel_rows(ocr)
    log["ocr"] = ocr
    w, h = ocr["width"], ocr["height"]

    def fact(basis, target="对象未确认", visibility="unknown", box=None, models=()):
        log["basis"] = basis
        ref = dict(source, bbox=normalize(box, w, h)) if box else source
        return Observation(source=ref, target=target, visibility=visibility, models=list(models))

    if material.get("role") != "package_photos":
        return fact("package_role_unconfirmed")

    captions = [pixels(box, w, h) for raw, box in lines_by_row(ocr)
                if re.sub(r"\s+", "", raw).upper() in {"外包装", "OUTERPACKAGE"}]
    if len(captions) != 1:
        return flat_package(data, material, log, ocr, rows, fact)
    face, _ = filled_package_face(rows, captions[0])
    face = face or enclosing_frame(rows, captions)
    if not face:
        return flat_package(data, material, log, ocr, rows, fact)
    log.update(package_px=face, caption_px=captions[0])
    matches = [(v, pixels(b, w, h)) for v, b in model_lines(ocr) if encloses(face, pixels(b, w, h))]
    if not matches and 4*w*h <= 8_000_000:
        enlarged = recognize(data, material, [0, 0, w, h])
        log["enlarged_ocr"] = enlarged
        matches = [(v, pixels(b, w, h)) for v, b in model_lines(enlarged) if encloses(face, pixels(b, w, h))]
    if len(matches) != 1:
        return fact("model_field_not_uniquely_located", box=face)
    value, box = matches[0]
    frame = enclosing_frame(rows, [box])
    if not frame or not encloses(face, frame) or frame == face:
        return flat_package(data, material, log, ocr, rows, fact)
    mask = masked_region(rows, box, frame)
    if mask:
        log["field_frame_px"] = frame
        return fact("opaque_patch_after_field", "包装型号", "unreadable", mask)
    left, top, right, bottom = frame
    crop_box = [max(0, left-4), max(0, top-4), min(w, right+4), min(h, bottom+4)]
    crop = recognize(data, material, crop_box)
    log.update(field_frame_px=frame, crop_px=crop_box, crop_ocr=crop)
    second = model_lines(crop)
    if len(second) != 1:
        return fact("crop_field_unconfirmed", "包装型号", "partial", frame)
    local_value, local_bbox = second[0]
    local = page_box(local_bbox, crop_box)
    if not value and not local_value:
        # The crop is a field-only transcription. Bind it to the page key by
        # verifying that every other interior pixel is clear on the original.
        x0, y0, x1, y1 = box
        band = rows[top+4:bottom-4]
        if (len(list(lines_by_row(crop))) == 1 and x1 < right-(y1-y0) and
                all(all(p >= 245 for p in (
                    row[left+4:right-4] if y < y0-2 or y >= y1+2
                    else row[left+4:max(left+4,x0-2)] + row[x1+2:right-4]))
                    for y, row in enumerate(band, top+4))):
            return fact("bounded_blank_value_after_key", "包装型号", "complete", frame)
        return fact("blank_region_unconfirmed", "包装型号", "partial", frame)
    if min(box[2], local[2]) <= max(box[0], local[0]) or min(box[3], local[3]) <= max(box[1], local[1]):
        return fact("field_locations_disagree", "包装型号", "partial", frame)
    if normalize_model(value) != normalize_model(local_value):
        return fact("field_reads_disagree", "包装型号", "unreadable", frame)
    mask = masked_region(rows, local, frame)
    if mask:
        return fact("opaque_patch_after_field", "包装型号", "unreadable", mask)
    # Only a clean, closed one-line value region supports absence. A missed
    # OCR row, unexplained ink, or a clipped right edge cannot certify it.
    x = max(box[2], local[2]) + 2
    band = rows[top+4:bottom-4]
    if not band or right-4-x < local[3]-local[1] or any(min(row[x:right-4]) < 245 for row in band):
        return fact("value_region_not_clear", "包装型号", "partial", frame)
    if not normalize_model(value):
        return fact("model_reading_unconfirmed", "包装型号", "unreadable", local)
    return fact("same_model_in_page_and_field_crop", "包装型号", "complete", local, [value])


def confirm_model(model, data, material, log):
    source = {key: material[key] for key in ("material_id", "page_index")}
    if material.get("role") != "package_photos":
        return Observation(source=source, target="对象未确认", visibility="unknown", models=[])
    if model.visibility != "complete":
        return model
    try:
        local = inspect_page(data, material, log)
    except ExtractionFailure as exc:
        log["local_check_error"] = exc.code
        return Observation(source=source, target="包装型号", visibility="unknown", models=[])

    if local.target == "包装型号" and local.visibility == "complete":
        agrees = list(map(normalize_model, local.models)) == list(map(normalize_model, model.models))
        if agrees:
            return model
        log["basis"] = "conflicting_complete_package_model_reads"
    elif log.get("basis") not in {
        "competing_document_or_object", "competing_model_outside_package",
        "package_boundary_unconfirmed", "carton_seams_unconfirmed", "possible_model_value_on_next_line",
        "physical_packaging_unconfirmed", "opaque_patch_after_field", "opaque_patch_in_model_row"
    }:
        return model
    return Observation(source=local.source, target="包装型号", visibility="unknown", models=[])


def prediction(task, facts, artifact_version, trace_id):
    row = {k: task[k] for k in ("audit_unit_id", "rule_id", "rule_version")}
    evaluator = evaluate
    if task["rule_id"] == "R025":
        from app.rules.r025 import evaluate as evaluator
    if task["rule_id"] == "R027":
        from app.rules.r027 import evaluate as evaluator
    if task["rule_id"] == "R028":
        from app.rules.r028 import evaluate as evaluator
    if task["rule_id"] == "R029":
        from app.rules.r029 import evaluate as evaluator
    if task["rule_id"] == "R030":
        from app.rules.r030 import evaluate as evaluator
    if task["rule_id"] == "R019":
        from app.rules.r019 import evaluate as evaluator
    if task["rule_id"] == "R037":
        from app.rules.r037 import evaluate as evaluator
    if task["rule_id"] == "R038":
        from app.rules.r038 import evaluate as evaluator
    if task["rule_id"] == "R039":
        from app.rules.r039 import evaluate as evaluator
    if task["rule_id"] == "R040":
        from app.rules.r040 import evaluate as evaluator
    if task["rule_id"] == "R042":
        from app.rules.r042 import evaluate as evaluator
    if task["rule_id"] == "R043":
        from app.rules.r043 import evaluate as evaluator
    if task["rule_id"] == "R045":
        from app.rules.r045 import evaluate as evaluator
    if task["rule_id"] == "R047":
        from app.rules.r047 import evaluate as evaluator
    if task["rule_id"] == "R044":
        from app.rules.r044 import evaluate as evaluator
    if task["rule_id"] == "R046":
        from app.rules.r046 import evaluate as evaluator
    if task["rule_id"] == "R055":
        from app.rules.r055 import evaluate as evaluator
    if task["rule_id"] == "R056":
        from app.rules.r056 import evaluate as evaluator
    if task["rule_id"] == "R057":
        from app.rules.r057 import evaluate as evaluator
    if task["rule_id"] == "R058":
        from app.rules.r058 import evaluate as evaluator
    if task["rule_id"] == "R059":
        from app.rules.r059 import evaluate as evaluator
    if task["rule_id"] == "R049":
        from app.rules.r049 import evaluate as evaluator
    if task["rule_id"] == "R053":
        from app.rules.r053 import evaluate as evaluator
    if task["rule_id"] == "R054":
        from app.rules.r054 import evaluate as evaluator
    if task["rule_id"] == "R051":
        from app.rules.r051 import evaluate as evaluator
    if task["rule_id"] == "R052":
        from app.rules.r052 import evaluate as evaluator
    if task["rule_id"] == "R031":
        from app.rules.r031 import evaluate as evaluator
    if task["rule_id"] == "R032":
        from app.rules.r032 import evaluate as evaluator
    if task["rule_id"] == "R033":
        from app.rules.r033 import evaluate as evaluator
    if task["rule_id"] == "R034":
        from app.rules.r034 import evaluate as evaluator
    if task["rule_id"] == "R036":
        from app.rules.r036 import evaluate as evaluator
    if task["rule_id"] == "R020":
        from app.rules.r020 import evaluate as evaluator
    if task["rule_id"] == "R018":
        from app.rules.r018 import evaluate as evaluator
    if task["rule_id"] == "R017":
        from app.rules.r017 import evaluate as evaluator
    if task["rule_id"] == "R016":
        from app.rules.r016 import evaluate as evaluator
    if task["rule_id"] == "R009":
        from app.rules.r009 import evaluate as evaluator
    if task["rule_id"] == "R011":
        from app.rules.r011 import evaluate as evaluator
    if task["rule_id"] == "R012":
        from app.rules.r012 import evaluate as evaluator
    if task["rule_id"] == "R001":
        from app.rules.r001 import evaluate as evaluator
    if task["rule_id"] == "R004":
        from app.rules.r004 import evaluate as evaluator
    if task["rule_id"] == "R002":
        from app.rules.r002 import evaluate as evaluator
    if task["rule_id"] == "R006":
        from app.rules.r006 import evaluate as evaluator
    if task["rule_id"] == "R003":
        from app.rules.r003 import evaluate as evaluator
    if task["rule_id"] == "R010":
        from app.rules.r010 import evaluate as evaluator
    if task["rule_id"] == "R013":
        from app.rules.r013 import evaluate as evaluator
    if task["rule_id"] == "R015":
        from app.rules.r015 import evaluate as evaluator
    if task["rule_id"] == "R014":
        from app.rules.r014 import evaluate as evaluator
    if task["rule_id"] == "R022":
        from app.rules.r022 import evaluate as evaluator
    if task["rule_id"] == "R023":
        from app.rules.r023 import evaluate as evaluator
    if task["rule_id"] == "R024":
        from app.rules.r024 import evaluate as evaluator
    if task["rule_id"] == "R021":
        from app.rules.r021 import evaluate as evaluator
    if task["rule_id"] == "R060":
        from app.rules.r060 import evaluate as evaluator
    if task["rule_id"] == "R050":
        from app.rules.r050 import evaluate as evaluator
    if task["rule_id"] == "R048":
        from app.rules.r048 import evaluate as evaluator
    if task["rule_id"] == "R041":
        from app.rules.r041 import evaluate as evaluator
    if task["rule_id"] == "R035":
        from app.rules.r035 import evaluate as evaluator
    if task["rule_id"] == "R026":
        from app.rules.r026 import evaluate as evaluator
    if task["rule_id"] == "R005":
        from app.rules.r005 import evaluate as evaluator
    return dict(row, **evaluator(task, facts), execution_status="completed",
                artifact_version=artifact_version, trace_id=trace_id, cost_units=None)


def inspect_task(task, job, trace, artifact_version):
    reader = inspect_page
    if task["rule_id"] in {"R025", "R028"}:
        if task["rule_id"] == "R025":
            from app.rules.r025 import condition
        else:
            from app.rules.r028 import condition
        if condition(task["metadata"]) is not None:
            trace["facts"] = []
            return prediction(task, [], artifact_version, trace["trace_id"])
    if task["rule_id"] in {"R037", "R038", "R039"}:
        from .f07_units import inspect_page as reader
        if task["rule_id"] in {"R037", "R039"}:
            from functools import partial
            reader = partial(reader, capacity=task["rule_id"] == "R037", height=task["rule_id"] == "R039")
    if task["rule_id"] in {"R040", "R042"}:
        from .f07_parts import inspect_page as reader
    if task["rule_id"] in {"R043", "R045", "R047"}:
        from .f08_fields import inspect_page as reader
        if task["rule_id"] == "R047":
            from functools import partial
            reader = partial(reader, version_only=True)
    if task["rule_id"] in {"R044", "R046"}:
        from .f08_status import inspect_page as reader
    if task["rule_id"] in {"R055", "R056", "R059"}:
        if task["rule_id"] == "R055":
            from app.rules.r055 import condition
        elif task["rule_id"] == "R056":
            from app.rules.r056 import condition
        else:
            from app.rules.r059 import condition
        if condition(task["metadata"]) is not None:
            trace["facts"] = []
            return prediction(task, [], artifact_version, trace["trace_id"])
    if task["rule_id"] in {"R055", "R056", "R058"}:
        from .f10_condition import inspect_page as reader
    if task["rule_id"] in {"R057", "R059"}:
        from .f10_boundary import inspect_page as reader
    if task["rule_id"] in {"R049", "R053", "R054"}:
        from .f09_identity import inspect_page as reader
        if task["rule_id"] == "R049":
            from functools import partial
            reader = partial(reader, number_only=True)
    if task["rule_id"] in {"R051", "R052"}:
        from .f09_spec import inspect_page as reader
    if task["rule_id"] in {"R031", "R032", "R036"}:
        from .f06_warn import inspect_page as reader
        if task["rule_id"]=="R031":
            from functools import partial
            reader=partial(reader,practice=True)
    if task["rule_id"] in {"R033", "R034"}:
        if task["rule_id"] == "R034":
            from app.rules.r034 import condition
            if condition(task["metadata"]) is not None:
                trace["facts"] = []
                return prediction(task, [], artifact_version, trace["trace_id"])
        from .f06_steps import inspect_page as reader
    if task["rule_id"] in {"R025","R027","R029"}:
        from .f05_shapes import inspect_page as reader
        if task["rule_id"] == "R027":
            from functools import partial
            reader = partial(reader, select_front=True, contexts=task["metadata"].get("material_context"))
    if task["rule_id"] in {"R028","R030"}:
        from .f05_measure import inspect_page as reader
    if task["rule_id"] in {"R019", "R020"}:
        from .f04_faces import inspect_page as reader
    if task["rule_id"] == "R018":
        from .r018 import inspect_page as reader
    if task["rule_id"] == "R017":
        from .r017 import inspect_page as reader
    if task["rule_id"] == "R016":
        from .r016 import inspect_page as reader
    if task["rule_id"] in {"R009","R011","R012"}:
        trace["identity_context"] = dict(task["metadata"])
        if task["rule_id"] == "R009":
            from app.rules.r009 import condition
            if condition(task["metadata"]):
                trace["facts"] = []
                return prediction(task, [], artifact_version, trace["trace_id"])
        from .f02_identity import inspect_page as reader
    if task["rule_id"] in {"R001","R004"}:
        trace["boundary_context"] = {k: task["metadata"].get(k) for k in ("scenario","material_context")}
        scenario = task["metadata"].get("scenario")
        flag = "has_outer_package" if task["rule_id"] == "R001" else "uses_tag"
        if not isinstance(scenario,dict) or scenario.get(flag) is not True:
            trace["facts"] = []
            return prediction(task, [], artifact_version, trace["trace_id"])
        if task["rule_id"] == "R001":
            from .f01_boundary import inspect_front as reader
        else:
            from .f01_boundary import inspect_tag as reader
    if task["rule_id"] in {"R002","R006"}:
        trace["view_context"] = {k: task["metadata"].get(k) for k in ("required_faces","material_context")}
        from .f01_views import inspect_page as reader
    if task["rule_id"] == "R003":
        trace["page_context"] = {k: task["metadata"].get(k) for k in ("expected_page_count", "material_context")}
        from .r003 import inspect_page as reader
    if task["rule_id"] == "R008":
        from .r008 import inspect_page as reader
    if task["rule_id"] == "R010":
        from .r010 import inspect_page as reader
    if task["rule_id"] == "R013":
        from .r013 import inspect_page as reader
    if task["rule_id"] == "R015":
        from .r015 import inspect_page as reader
    if task["rule_id"] == "R014":
        from .r014 import inspect_page as reader
    if task["rule_id"] == "R022":
        from .f04_geometry import inspect_carrier as reader
    if task["rule_id"] == "R023":
        from .r021 import inspect_page as reader
    if task["rule_id"] == "R024":
        from .f04_geometry import inspect_badge as reader
    if task["rule_id"] == "R021":
        from .r021 import inspect_page as reader
    if task["rule_id"] == "R060":
        scenario = task["metadata"].get("scenario")
        practice = scenario.get("is_practice_box") if isinstance(scenario,dict) else None
        trace["placement_context"] = {"scenario.is_practice_box": practice,
                                      "package_longest_edge_mm": task["metadata"].get("package_longest_edge_mm")}
        if practice is not True:
            trace["facts"] = []
            return prediction(task, [], artifact_version, trace["trace_id"])
        from .r060 import inspect_page as reader
    if task["rule_id"] == "R050":
        from .r050 import inspect_page as reader
    if task["rule_id"] == "R048":
        trace["date_context"] = {"review_date": task["review_date"],
                                 "metadata.withdrawal_date": task["metadata"].get("withdrawal_date")}
        from .r048 import inspect_page as reader
    if task["rule_id"] == "R041":
        from .r041 import inspect_page as reader
    if task["rule_id"] == "R035":
        from .r035 import inspect_page as reader
    if task["rule_id"] == "R026":
        from .r026 import inspect_page as reader
    if task["rule_id"] == "R005":
        from .r005 import inspect_page as reader
    if task["rule_id"] in {"R022","R023","R024"}:
        trace["geometry_context"] = dict(task["metadata"])
    if task["rule_id"] in {"R009","R011"}:
        from functools import partial
        from .f02_identity import inspect_bound_identity
        reader = partial(inspect_bound_identity, task["rule_id"])
    elif task["rule_id"] in {"R007","R008","R010","R012"}:
        from .f02_card import card
        original_reader=reader
        def reader(data,material,log):
            fact=original_reader(data,material,log)
            if (getattr(fact,"complete",False) or getattr(fact,"visibility",None)=="complete"
                    or getattr(fact,"fields",None) and all(f.status=="value" for f in fact.fields)):
                return fact
            return card(task["rule_id"],data,material,log) or fact
    facts = []
    for material in task["materials"]:
        log = {"material": material}
        trace["observations"].append(log)
        name = material["relative_path"]
        try:
            with PathPolicy(Path(job["input"]).parent, job["output_root"], [name], MAX_BYTES, MAX_BYTES) as policy:
                with authorize_input(policy, name) as token, open_input(token) as stream:
                    data = stream.read()
        except (OSError, PathPolicyError) as exc:
            raise ExtractionFailure("material_access_error", material) from exc
        log["sha256"] = sha(data)
        from .media_loader import prepare_material_image
        try:
            data, _effective_mime = prepare_material_image(data, material)
        except ValueError as exc:
            raise ExtractionFailure(str(exc), material) from exc
        if material["media_type"] == "application/pdf":
            log["pdf_rendered_sha256"] = sha(data)
        from .qwen_generic import DEDICATED_VISION_RULES
        from .qwen_units import supported
        if (job.get("vision_model") and task["rule_id"] in job["vision_rules"]
                and task["rule_id"] in DEDICATED_VISION_RULES
                and (task["rule_id"] != "R039" or supported(task))):
            from .qwen import visual_fact
            try:
                fact = visual_fact(data, task["rule_id"], material, log, job)
            except (ExtractionFailure, ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
                log.pop("vision", None)
                log["local_fallback"] = exc.code if isinstance(exc, ExtractionFailure) else "vision_response_invalid"
                fact = reader(data, material, log)
            else:
                if task["rule_id"] == "R007":
                    fact = confirm_model(fact, data, material, log)
            facts.append(fact)
        else:
            facts.append(reader(data, material, log))
    trace["facts"] = [f.model_dump(exclude_none=True) for f in facts]
    row = prediction(task, facts, artifact_version, trace["trace_id"])
    if (row.get("label") == "ambiguous"
            and job.get("vision_model")
            and task["rule_id"] in job.get("vision_rules", ())
            and (job.get("qwen_cache") or job.get("qwen_spool"))):
        from .qwen_generic import corroborate_generic
        corroborated = corroborate_generic(task, facts, row, trace["observations"], job, artifact_version, trace["trace_id"])
        if corroborated is not None:
            new_row, new_facts, review_mode = corroborated
            row = new_row
            trace["generic_visual_review"] = review_mode
            if new_facts is not None:
                trace["facts"] = [f.model_dump(exclude_none=True) for f in new_facts]
    if task["rule_id"] == "R027" and facts and not row["evidence"]:
        from app.rules.r027 import QUOTE
        material = task["materials"][0]
        row["evidence"].append(dict(material_id=material["material_id"], page_index=material["page_index"],
                                    rule_quote=QUOTE, fact="所提交材料中没有可用于位置比较的指定包装正视图。"))
    if task["rule_id"] == "R039" and facts and not row["evidence"]:
        from app.rules.r039 import QUOTE
        material = task["materials"][0]
        row["evidence"].append(dict(material_id=material["material_id"], page_index=material["page_index"],
                                    rule_quote=QUOTE, fact=f"所提交材料角色 {material['role']} 未提供可核验的包装高度字段。"))
    if task["rule_id"] == "R047" and facts and not row["evidence"]:
        from app.rules.r047 import QUOTE
        material = task["materials"][0]
        row["evidence"].append(dict(material_id=material["material_id"], page_index=material["page_index"],
                                    rule_quote=QUOTE, fact=f"所提交材料角色 {material['role']} 未提供可用于版本比较的证明文件页。"))
    return row


def readiness(artifact_version, rule="R007"):
    material = dict(material_id="probe", page_index=1, role="package_photos",
                    relative_path="probe.png", media_type="image/png")
    task = dict(audit_unit_id="r007-probe", sample_id="probe", rule_id=rule, rule_version="3.0",
                review_date="2026-01-01", metadata={"declared_model": "A-O"}, materials=[material])
    target = "包装型号"
    if rule == "R008":
        target = "套装外包装组件型号列表"
        task["metadata"] = {"declared_component_models": ["A-O"]}
    for value, expected in (("ao", "pass"), ("A0", "reject")):
        obs = Observation(source=dict(material_id="probe", page_index=1), target=target,
                          visibility="complete", models=[value])
        row = prediction(task, [obs], artifact_version, "readiness")
        row["latency_ms"] = 0
        validate_semantics("output", row, task=task, expected_artifact_version=artifact_version)
        if row["label"] != expected:
            raise ValueError(f"{rule} executor readiness failed")
