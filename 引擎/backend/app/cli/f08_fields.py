"""Bind certificate field labels and their values to the same printed row."""
import re
import math
from unicodedata import normalize as nf

from app.rules.f08_fields import Entry, FieldsPage
from .b001_extract import encloses, normalize, pixel_rows, recognize
from .certificate_pages import certificate_title, PAGE_AND_TOTAL
from .count_geometry import align_text, ink_bbox
from .r026 import INK, bounds, components
from .r035 import opaque_patch, panels, transcriptions
from .r041 import glyphs
from .r050 import alphabet, ink, signature
from .r008 import clear_panel
from .r021 import clear_face


def compact(text):
    return "".join(nf("NFKC",text).split())


def title(text):
    return bool(certificate_title(text) or re.fullmatch(
        r"(?:产品|商品|虚构|检测|练习)?(?:证明文件|证明书|合格证明|检验证明|证明页|证明)(?:[/（(：:]?(?:首页|封面|续页|第[0-9]+页)[）)]?)?",text))


def flat_frames(rows):
    height,width=len(rows),len(rows[0])
    for spans in components(rows,INK):
        l,t,r,b=bounds(spans)
        if r-l<width*.25 or b-t<height*.20 or min(l,t)<1 or r>=width or b>=height:
            continue
        if (all(min(line[l:l+3])<145 and min(line[r-3:r])<145 for line in rows[t:b])
                and all(sum(v<145 for v in rows[y][l:r])>.94*(r-l) for y in (t,b-1))):
            yield [l,t,r,b]


def first_page(text):
    if text in ("首页","封面","第一页") or (title(text) and text.endswith(("首页","封面"))):
        return True
    if text=="续页" or (title(text) and text.endswith("续页")):
        return False
    if title(text) and "/" in text:
        text=text.split("/")[-1]
    m=PAGE_AND_TOTAL.fullmatch(text) or re.fullmatch(r"第([1-9][0-9]*)页",text)
    if m and (m.lastindex==1 or 1<=int(m[1])<=int(m[2])):
        return int(m[1])==1
    return None


FIELD=re.compile(r"^(材料编号|覆盖型号|文件版本|版本)(?:\s*[:：.。·，,]\s*|\s+|(?=[A-Za-z0-9])|$)(.*)$")
OTHER=re.compile(r"^(?:流水号|页脚流水号|打印日期|签发日|有效起始日|有效截止日|档案号|证书编号|登记编号|证明编号|二维码|设备版本|备注)\s*[:：.。·，,]")


def field_lines(ocr):
    # Windows OCR can split label, separator and value into distinct lines
    # on one baseline. Require vertical overlap and a small horizontal gap.
    grouped=[]
    for box,text,words in sorted(transcriptions(ocr),key=lambda v:(v[0][1],v[0][0])):
        for group in grouped:
            left,top,right,bottom=group[0]
            height=min(bottom-top,box[3]-box[1])
            if min(bottom,box[3])-max(top,box[1])>.55*height and max(box[0]-right,left-box[2])<3*height:
                group[0]=[min(left,box[0]),min(top,box[1]),max(right,box[2]),max(bottom,box[3])]
                group[1].append((box[0],text))
                group[2].extend(words)
                break
        else:
            grouped.append([box,[(box[0],text)],list(words)])
    return [(box," ".join(s for _,s in sorted(parts)),words) for box,parts,words in grouped]


def glyph_value(rows,box,readings,key,log):
    l,t,r,b=box
    pieces=glyphs(rows,[l-4,t-4,r+4,b+4])
    colons=[i for i,(bb,runs) in enumerate(pieces) if i>0 and len(runs)==2
            and bb[2]-bb[0] < .5*(bb[3]-bb[1])
            and all(end-y<=1.7*(bb[2]-bb[0]) for y,end in runs)]
    if len(colons)!=1:
        return None
    tail=[bb for bb,_ in pieces[colons[0]+1:]]
    if not tail:
        return ""
    if key=="材料编号":
        # Agreement on non-empty textual content suffices; no required ID format.
        if all(any(c.isalnum() for c in s) for s in readings):
            return readings[0]
        return None
    if any(any(term in s for term in ("全部型号","所有型号","系列","*","?")) for s in readings):
        for term in ("全部型号","所有型号","系列","*","?"):
            if all(term in compact(s) for s in readings):
                return next(s for s in readings if term in compact(s))
        return None
    height=max(z[3]-z[1] for z in tail)
    floor=max(z[3] for z in tail)
    raw=["".join(s.split()).replace("×","X").replace("一","-").replace("·",".").replace("。",".") for s in readings]
    symbols=[]
    ranks=[]
    for index,bb in enumerate(tail):
        l,t,r,b=bb
        dx,dy=r-l,b-t
        if dx>2.1*dy and dy<.33*height and .15*height<floor-b<.75*height:
            ch="-"
        elif dy<=.34*height and abs(b-floor)<.28*height:
            marks=[s[index] for s in raw if len(s)==len(tail)]
            if key=="覆盖型号" and marks and all(c in "、,;" for c in marks):
                ch=","
            elif .42<dx/dy<1.9:
                ch="."
            else:
                return None
        else:
            ratio,bits=signature(ink(rows,bb))
            scores={}
            for c,aspect,other in alphabet():
                dist=(bits^other).bit_count()/(bits|other).bit_count()+.4*abs(math.log(ratio/aspect))
                scores[c]=min(scores.get(c,99),dist)
            ordered=sorted(scores,key=scores.get)
            if key=="覆盖型号":
                ordered=[c for j,c in enumerate(ordered) if not any(p.upper()==c.upper() for p in ordered[:j])]
            ch=ordered[0]
            candidates=[s[index] for s in raw if len(s)==len(tail)]
            agreed=next((c for c in candidates if c in scores and scores[c]<.46 and scores[c]<scores[ch]+.065),None)
            if agreed is not None:
                ch=agreed
            elif scores[ch]>.35 or scores[ordered[1]]-scores[ch]<.025:
                return None
            if any(ch in family and any(c!=ch and scores[c]-scores[ch]<(.012 if candidates.count(ch)>=2 else .045)
                                          for c in family) for family in ("O0","I1l")):
                return None
            if key=="版本" and ch in "vV" and any(c.isdigit() for s in raw for c in s):
                ratio=dy/height
                if (ch=="V" and ratio<.85) or (ch=="v" and ratio>.88):
                    return None
            ranks.append((ch,round(scores[ch],3)))
        if index and l-tail[index-1][2]>.34*height and key=="版本":
            return None
        symbols.append(ch)
    value="".join(symbols)
    if not any(re.findall("[0-9]",value)==re.findall("[0-9]",s) for s in raw):
        return None
    log.update(glyphs=tail,ranking=ranks)
    return value


def sheet_bounds(rows, lines, *, minimum=180):
    h, width = len(rows), len(rows[0])
    # A light rectangular sheet must separate every cited row from the table.
    light_run = re.compile(b"["+bytes([minimum])+b"-\xff]+")
    spans = [(y, m.start(), m.end()) for y, row in enumerate(rows)
             if (m := light_run.search(row)) and m.end()-m.start() > width*.5]
    if not spans:
        return None
    bottom, left2, right2 = spans[-1]
    # A second sheet or dark caption may precede the first full-width row.
    # Require a matching paper edge above every field and below the last one.
    bounds = [span for span in spans if abs(span[1]-left2)<=3 and abs(span[2]-right2)<=3]
    if len(bounds)<3:
        return None
    top, left, right = bounds[0]
    if min(top, left, width-right, h-bottom) < 2 or abs(left-left2)>3 or abs(right-right2)>3:
        return None
    frame = [left+2, top+2, right-2, bottom-2]
    if not all(encloses(frame, box) for box, _, _ in lines):
        return None
    return frame


def single_subject_version(data, material, rows, lines, log):
    """Read one version row on a separately visible, single-subject certificate."""
    text = [compact(s) for _, s, _ in lines]
    if len(text) != 4:
        return None
    subjects = [i for i, s in enumerate(text) if re.fullmatch(r"对象:.+", s)]
    headings = [i for i, s in enumerate(text) if re.fullmatch(
        r"(?:[一-龥]{1,8})证明文件", s) and not any(
            word in s for word in ("示例", "样例", "样本", "样张", "草稿", "范本", "附件", "摘录", "无效", "作废", "参考", "培训", "复印"))]
    pages = [i for i, s in enumerate(text) if first_page(s) is True]
    versions = [(i, m) for i, (_, s, _) in enumerate(lines)
                if (m := FIELD.fullmatch(s)) and m[1] in ("版本", "文件版本")]
    if any(len(group) != 1 for group in (subjects, headings, pages, versions)):
        return None
    h, width = len(rows), len(rows[0])
    frame = sheet_bounds(rows,lines)
    if frame is None:
        return None
    index, match = versions[0]
    box = align_text(rows, lines[index][0]) or lines[index][0]
    l,t,r,b = box
    pad = max(8, round(.65*(b-t)))
    crop = [l-pad,t-pad,r+pad,b+pad]
    if not encloses(frame,crop):
        return None
    # Around the printed row, a dark cover or crossing edge precludes a reading.
    if any(min(rows[y][crop[0]:crop[2]])<175 for y in (crop[1],crop[3]-1)):
        return None
    if any(min(rows[y][crop[0]],rows[y][crop[2]-1])<175 for y in range(crop[1],crop[3])):
        return None
    reread = field_lines(recognize(data, material, crop))
    if len(reread)!=1 or not (second:=FIELD.fullmatch(reread[0][1])) or second[1]!=match[1]:
        return None
    if compact(second[2]) != compact(match[2]):
        return None
    detail = {}
    value = glyph_value(rows, box, (match[2],second[2]), "版本", detail)
    if not value:
        return None
    def source(bounds):
        return dict(material_id=material["material_id"],page_index=material["page_index"],
                    bbox=normalize(bounds,width,h))
    log["version_row"] = dict(region=crop, **detail)
    return FieldsPage(source=source(lines[headings[0]][0]), identified=True, first=True,
                      pagination=source(lines[pages[0]][0]), complete=False,
                      entries=[Entry(source=source(box),name="版本",value=value)],
                      basis="证件标题、对象及首页页码可见；版本行经整页、局部及原图字形核对。")


def inspect_page(data,material,log,*,version_only=False):
    src={k:material[k] for k in ("material_id","page_index")}
    def unknown(reason):
        return FieldsPage(source=src,identified=False,first=None,pagination=None,complete=False,entries=[],basis=reason)
    if material["role"]!="certificate_pages":
        return unknown("材料角色不是证明页。")
    ocr=recognize(data,material)
    rows=pixel_rows(ocr)
    log["ocr"]=ocr
    h,w=len(rows),len(rows[0])
    def ref(box):
        return dict(src,bbox=normalize(box,w,h))
    lines=field_lines(ocr)
    if version_only and material["media_type"]=="image/jpeg":
        version_page=single_subject_version(data,material,rows,lines,log)
        if version_page is not None:
            return version_page
    headings=[box for box,s,_ in lines if title(compact(s))]
    if version_only and material["media_type"]=="image/png":
        from .version_reread import DOCUMENT_SECTION, corroborate
        explicit_scope = any(DOCUMENT_SECTION.fullmatch(compact(s)) for _,s,_ in lines)
        if len(headings)!=1 or explicit_scope:
            details = log["version_reread"] = {}
            reread = corroborate(data, material, details, ocr, rows)
            if reread is not None:
                return reread
            if explicit_scope:
                return unknown("证件栏目下的版本行无法唯一绑定或复读。")
    if len(headings)!=1:
        return unknown("证件标题无法唯一定位。")
    nested=list(panels(rows))
    if nested and len({tuple(face) for _,(face,_) in nested})==1:
        frames=[f for f,_ in nested]
        face,shade=nested[0][1]
        complete=clear_face(rows,face,shade,frames)
    else:
        frames=list(flat_frames(rows))
        if len(frames)>1:
            return unknown("多个框无法绑定到单一证件。")
        complete=bool(frames)
        frames=frames or [[0,0,w,h]]
    entries=[]
    ids=[]
    log["regions"]=[]
    for frame in frames:
        l,t,r,b=frame
        explained=[]
        mask=opaque_patch(rows,[l+4,t+4,r-4,b-4])
        complete &= not mask
        for initial,s,words in lines:
            box=align_text(rows,initial) or initial
            raw=compact(s)
            is_title=title(raw)
            inside=encloses(frame,box)
            flag=first_page(raw)
            if not inside and not (is_title or flag is not None):
                continue
            if inside:
                explained.append(box)
            if is_title and flag is None:
                continue
            if not inside and len(frames)>1:
                continue
            match=FIELD.fullmatch(s)
            row_mask=opaque_patch(rows,[l+4,max(t+4,box[1]-3),r-4,min(b-4,box[3]+3)]) if inside else None
            if row_mask or (mask and inside and mask[1]<box[3]+3 and box[1]-3<mask[3]):
                if match:
                    entries.append(Entry(source=ref(box),name=match[1].removeprefix("文件"),value=None))
                continue
            if flag is None and not match and OTHER.match(s):
                continue
            if flag is None and not match:
                complete=False
                continue
            pad=max(10,round((box[3]-box[1])*.7))
            region=[max(0,box[0]-pad),max(0,box[1]-pad),min(w,box[2]+pad),min(h,box[3]+pad)]
            crop=recognize(data,material,region)
            local=field_lines(crop)
            log["regions"].append(dict(region=region,ocr=crop))
            if flag is not None:
                if any(first_page(compact(text))==flag for _,text,_ in local):
                    ids.append((flag,ref(box)))
                continue
            others=[m for _,text,_ in local if (m:=FIELD.fullmatch(text)) and m[1]==match[1]]
            key=match[1].removeprefix("文件")
            value=None
            if len(others)==1:
                first,second=match[2].strip(),others[0][2].strip()
                value=glyph_value(rows,box,(first,second),key,log["regions"][-1])
                if value is None and key=="材料编号" and first and second and first==second:
                    value=first
                if value is None and first==second=="":
                    value=""
            if value=="" and ink_bbox(rows,[box[2]+2,max(t+3,box[1]-4),r-4,min(b-3,box[3]+4)]):
                value=None
            if key=="材料编号":
                entries.append(Entry(source=ref(box),name=key,value=None,
                                     nonempty=bool(value) if value is not None else None))
            else:
                entries.append(Entry(source=ref(box),name=key,value=value))
        complete &= clear_panel(rows,frame,explained)
    first=ids[0][0] if ids and len({x[0] for x in ids})==1 else None
    return FieldsPage(source=ref(headings[0]),identified=True,first=first,pagination=ids[0][1] if ids else None,
                      complete=bool(complete),entries=entries,basis="已识别证明标题；按原图核对文字框和字段行。")

