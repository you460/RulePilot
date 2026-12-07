"""Read conditional packaging text and case-sensitive printed model prefixes."""
import math
import re

from app.rules.f10_condition import ConditionPage, Prefix
from app.rules.r035 import Reading
from .b001_extract import encloses, normalize, pixels, pixel_rows, recognize
from .count_geometry import align_text
from .f06_warn import TITLE, inspect_page as inspect_package
from .f08_fields import compact, field_lines, flat_frames
from .r008 import clear_panel
from .r035 import opaque_patch, transcriptions
from .r041 import glyphs
from .r050 import alphabet, ink, signature


FIELD = re.compile(r"^(?:主型号|(?:商品|产品)?型号|(?i:model))(?:\s*[:：.。·，,]\s*|\s+|(?=[A-Za-z0-9])|$)(.*)$")
HEADINGS = {"product_photos": {"商品本体", "产品本体", "商品实物", "产品铭牌"},
            "tag_photos": {"附签", "固定附签", "商品附签"}}


def printed_prefix(rows, box, readings, log):
    left, top, right, bottom = box
    parts = glyphs(rows, [left-4, top-4, right+4, bottom+4])
    separators = [i for i, (bb, spans) in enumerate(parts) if i and len(spans)==2
                  and bb[2]-bb[0] < .5*(bb[3]-bb[1])
                  and all(end-start <= 1.7*(bb[2]-bb[0]) for start,end in spans)]
    if len(separators)!=1:
        return None
    tail = [bb for bb,_ in parts[separators[0]+1:]][:4]
    if len(tail)<4:
        return None
    height = max(b-t for l,t,r,b in tail)
    floor = max(b for l,t,r,b in tail)
    reads = ["".join(s.split()) for s in readings]
    result = []
    for index, bb in enumerate(tail):
        l,t,r,b = bb
        if index and l-tail[index-1][2] > .36*height:
            return None
        if r-l > 1.9*(b-t) and b-t < .34*height and .13*height < floor-b < .75*height:
            if (r-l)/height > .65 or not any(s[index:index+1]=="-" for s in reads):
                return None
            result.append("-")
            continue
        ratio, bits = signature(ink(rows,bb))
        scores = {}
        for ch, other_ratio, other in alphabet():
            distance = (bits^other).bit_count()/(bits|other).bit_count()+.4*abs(math.log(ratio/other_ratio))
            scores[ch] = min(scores.get(ch,99),distance)
        best = min(scores,key=scores.get)
        candidates = {s[index] for s in reads if len(s)>index}
        supported = [c for c in candidates if c in scores and scores[c] < .43 and scores[c] <= scores[best]+.032]
        if (len(candidates)==1 and reads[0][index:index+1]==reads[1][index:index+1]
                and best.swapcase() in candidates and scores.get(best.swapcase(),99)<.53):
            best = best.swapcase()
        elif len(supported)==1:
            best = supported[0]
        elif scores[best]>.26 or sum(v < scores[best]+.035 for v in scores.values())>1:
            return None
        result.append(best)
    log["prefix_glyphs_px"] = tail
    return "".join(result)


def corroborate_fields(data, material, page, rows, lines, log):
    """Resolve drift at physically visible colons on an otherwise accounted-for flat panel."""
    flat = log["flat"]
    frame = flat["frame_px"]
    l,t,r,b = frame
    h,w = len(rows),len(rows[0])
    if flat["mask_px"] or len(page.panels)!=1:
        return page
    panel = page.panels[0]
    readings = list(panel.readings)
    explained = [pixels(row.source.bbox,w,h) for row in readings]
    complete = 0<l<r<w and 0<t<b<h
    for initial,text,_ in lines:
        box = align_text(rows,initial) or initial
        if any(abs(box[1]-bb[1])<3 and abs(box[0]-bb[0])<3 for bb in explained):
            continue
        if TITLE.fullmatch(compact(text).upper()):
            explained.append(box)
            continue
        if not encloses(frame,box):
            complete = False
            continue
        x,y,x2,y2 = box
        pieces = glyphs(rows,[x-4,y-4,x2+4,y2+4])
        dots = [bb for bb,spans in pieces if len(spans)==2 and bb[2]-bb[0]<.5*(bb[3]-bb[1])
                and all(end-start<=1.7*(bb[2]-bb[0]) for start,end in spans)]
        def reading(s):
            # OCR word boundaries after CJK list separators vary with crop scale.
            text = re.sub(r"\s*([、，,])\s*",r"\1",s.strip())
            if len(dots)==1:
                match = re.fullmatch(r"([\u4e00-\u9fff]{1,12})\s*[:.。·，,]?\s*(.*)",text)
                if match:
                    return match[1]+":"+match[2]
            return text
        rendered = reading(text)
        region = [l+4,max(t+4,y-2*(y2-y)),r-4,min(b-4,y2+2*(y2-y))]
        local = recognize(data,material,region)
        local_values = [reading(s) for bb,s,_ in transcriptions(local,region)
                        if abs(bb[1]+bb[3]-y-y2)<2.4*(y2-y)
                        and min(bb[2],x2)-max(bb[0],x)>.5*(x2-x)]
        log.setdefault("field_checks",[]).append(dict(box=box,region=region,local=local_values))
        if local_values.count(rendered)!=1:
            complete = False
            continue
        readings.append(Reading(source=panel.source.model_copy(update={"bbox":normalize(box,w,h)}),text=rendered))
        explained.append(box)
    complete = bool(complete and clear_panel(rows,frame,explained))
    panel = panel.model_copy(update={"readings":readings,"complete":complete})
    return page.model_copy(update={"panels":[panel],"complete":complete,
        "basis":"已核对有界包装内的文字与字段分隔符。" if complete else page.basis})


def inspect_page(data,material,log):
    source = {k:material[k] for k in ("material_id","page_index")}
    role = material["role"]
    package = inspect_package(data,material,log)
    page = ConditionPage(source=package.source,package=package.package,complete=package.complete,
                         panels=package.panels,prefixes=[],basis=package.basis)
    if role not in HEADINGS and not package.package:
        return page
    if package.complete and not any(FIELD.fullmatch(s) for _,s,_ in field_lines(log["ocr"])):
        return page
    ocr = recognize(data,material)
    rows = pixel_rows(ocr)
    h,w = len(rows),len(rows[0])
    lines = field_lines(ocr)
    if package.package and not package.complete and "flat" in log:
        page = corroborate_fields(data,material,page,rows,lines,log)
    if package.package:
        frames = [pixels(panel.source.bbox,w,h) for panel in page.panels if panel.source.bbox]
    else:
        heads = [bb for bb,s,_ in lines if compact(s) in HEADINGS[role]]
        if len(heads)!=1:
            return page
        frames = [f for f in flat_frames(rows) if encloses(f,heads[0])]
        if len(frames)!=1:
            return page
        page = page.model_copy(update={"source":page.source.model_copy(update={"bbox":normalize(heads[0],w,h)}),
                                      "basis":"已确认实物或附签标题与材料角色一致。"})
    log["prefix_regions"] = []
    for initial,text,_ in lines:
        field = FIELD.fullmatch(text)
        if not field:
            continue
        box = align_text(rows,initial) or initial
        frames_here = [f for f in frames if encloses(f,box)]
        if len(frames_here)!=1:
            continue
        frame = frames_here[0]
        patch = opaque_patch(rows,[frame[0]+4,box[1]-3,frame[2]-4,box[3]+3])
        pad = max(10,round((box[3]-box[1])*.7))
        crop_box = [max(0,box[0]-pad),max(0,box[1]-pad),min(w,box[2]+pad),min(h,box[3]+pad)]
        log_entry = {"row_px":box,"crop_px":crop_box}
        log["prefix_regions"].append(log_entry)
        value = None
        if not patch:
            local = recognize(data,material,crop_box)
            matches = [m for _,s,_ in field_lines(local) if (m:=FIELD.fullmatch(s))]
            if len(matches)==1:
                value = printed_prefix(rows,box,[field[1],matches[0][1]],log_entry)
                log_entry["reads"] = [field[1],matches[0][1]]
        page.prefixes.append(Prefix(source=dict(source,bbox=normalize(patch or box,w,h)),text=value))
    return page

