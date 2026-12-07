"""Identify each physical source before reading its cross-material anchor fields."""
import hashlib
import re

from app.rules.f09_identity import Anchor, IdentityPage
from .b001_extract import ADMIN, encloses, normalize, number_reading, pixel_rows, recognize, status_mark
from .count_geometry import align_text
from .f06_warn import TITLE as PACKAGE
from .f08_fields import compact, field_lines, first_page, flat_frames, glyph_value, sheet_bounds, title
from .r008 import clear_panel, jpeg_panel_clear
from .r021 import clear_face
from .r026 import INK, bounds, components, is_ring
from .r035 import jpeg_surface_clear, opaque_patch, panels
from .r041 import glyphs

ANNEX=re.compile(r"^(?:证明文件|证明书|证书|证明)(?:[/：: -])?(?:包装)?附图(?:页|[0-9]{1,3})?(?:[/：:（( -].*)?$")
FIELD=re.compile(r"^(材料编号|主型号|型号|联系方名称|联系方)(?:\s*[:：.。·，,]\s*|\s+|(?=[A-Za-z0-9])|$)(.*)$")
KEY={"材料编号":"number","主型号":"model","型号":"model","联系方名称":"contact","联系方":"contact"}


def heading(s):
    if ANNEX.fullmatch(s):
        return "annex"
    if title(s):
        return "certificate"
    if PACKAGE.fullmatch(s) or re.fullmatch(r"(?:商品)?包装(?:实拍图?|照片)(?:[/：:].+)?",s):
        return "package"
    return None


def status(s):
    return status_mark(re.sub(r"^(?:文件|证明|证件)?状态[.:，,·。]?","",s))


def read_anchor(key,reads,rows,box,w,h,info):
    a,b=reads
    if key=="contact":
        return a if a==b else None
    if key=="number":
        bbox=normalize(box,w,h)
        proof=number_reading("material_number",dict(text=a,bbox=bbox),dict(text=b),rows,w,h)
        info["separator_proof"]=proof
        # The four-letter layout is supported, not imposed on all identifiers.
        if proof.get("value") and proof.get("issue") is None:
            exact=glyph_value(rows,box,reads,"版本",info)
            if exact==proof["value"]:
                return exact
    mode="覆盖型号" if key=="model" else "精确编号"
    val=glyph_value(rows,box,reads,mode,info)
    if val is not None and key=="number" and info.get("glyphs"):
        # Retain a printed internal space only when both transcriptions and
        # the physical gap after that exact glyph agree.
        boxes=info["glyphs"]
        gaps=[bb[0]-prev[2] for prev,bb in zip(boxes,boxes[1:])]
        height=max(bb[3]-bb[1] for bb in boxes)
        base=sorted(gaps)[len(gaps)//2] if gaps else 0
        rebuilt=[]
        for i,c in enumerate(val):
            rebuilt.append(c)
            if i>=len(gaps) or gaps[i]<=max(.32*height,base+height*.16):
                continue
            spaces=[]
            for read in reads:
                pos=0
                for part in re.findall(r"\S| +",read):
                    if part.isspace() and pos==i+1:
                        spaces.append(part)
                    elif not part.isspace():
                        pos+=1
            if len(spaces)!=2 or spaces[0]!=spaces[1]:
                return None
            rebuilt.append(spaces[0])
        return "".join(rebuilt)
    if val is not None:
        return val
    if a==b=="":
        return ""
    return None


def certified_number(data, material, page, rows, lines, common, log):
    if len(lines)!=4:
        return None
    text=[compact(s) for _,s,_ in lines]
    if any(re.search(r"作废|样[例本张]|示例|范本|附[件图]|草稿|培训|摘录|参考",s) for s in text):
        return None
    titles=[box for (box,_,_),s in zip(lines,text) if re.fullmatch(r"[一-龥]{1,8}证明文件",s)]
    first=[box for (box,_,_),s in zip(lines,text) if first_page(s) is True]
    anchors=[(box,m) for box,s,_ in lines if (m:=FIELD.fullmatch(s)) and m[1]=="材料编号"]
    if len(titles)!=1 or len(first)!=1 or len(anchors)!=1:
        return None
    corners=[rows[y][x] for y in (0,-1) for x in (0,-1)]
    if max(corners)-min(corners)>10 or max(corners)>225:
        return None
    frame=sheet_bounds(rows,lines,minimum=max(180,max(corners)+18))
    if frame is None:
        return None
    box,match=anchors[0]
    box=align_text(rows,box) or box
    l,t,r,b=box
    pad=max(8,round((b-t)*.65))
    crop=[l-pad,t-pad,r+pad,b+pad]
    if not encloses(frame,crop) or not (titles[0][3]<t and b<first[0][1]):
        return None
    local=field_lines(recognize(data,material,crop))
    if len(local)!=1 or not (other:=FIELD.fullmatch(local[0][1])) or other[1]!="材料编号":
        return None
    if compact(match[2])!=compact(other[2]):
        return None
    width,height=page["width"],page["height"]
    audit=log["certificate_number_row"]={"region":crop}
    val=read_anchor("number",(match[2],other[2]),rows,box,width,height,audit)
    if not val:
        return None
    def ref(bounds):
        return dict(material_id=material["material_id"],page_index=material["page_index"],bbox=normalize(bounds,width,height))
    info=dict(common,source=ref(titles[0]),first=True,first_source=ref(first[0]),
              anchors=[Anchor(key="number",value=val,source=ref(box))])
    return IdentityPage(kind="certificate",basis="证明标题、印刷首页页码及材料编号行经原图核对。",**info)


def inspect_page(data,material,log,*,number_only=False):
    source={k:material[k] for k in ("material_id","page_index")}
    common=dict(digest=hashlib.sha256(data).hexdigest(),source=source,first=None,first_source=None,
                voided=None,status_source=None,complete=False,anchors=[])
    def unknown(reason):
        return IdentityPage(kind="unknown",basis=reason,**common)
    if material["role"] not in {"package_photos","certificate_pages"}:
        return unknown("材料角色不属于包装或证明。")
    page=recognize(data,material)
    rows=pixel_rows(page)
    h,w=len(rows),len(rows[0])
    log["ocr"]=page
    lines=field_lines(page)
    if number_only and material["role"]=="certificate_pages" and material["media_type"]=="image/jpeg":
        found=certified_number(data,material,page,rows,lines,common,log)
        if found is not None:
            return found
    if number_only and material["role"]=="package_photos" and material["media_type"]=="image/jpeg":
        from .f04_geometry import graphic_package_face
        card = graphic_package_face(data, rows)
        if card and lines and all(encloses(card, bx) for bx, _, _ in lines):
            if not any(re.search(r"说明卡|说明书|附件|附签|证明|证书|样例|草稿|作废|背面|侧面", compact(s)) for _, s, _ in lines):
                # Locate the exact 材料编号 token cluster even when printed beside a product title.
                num_hits = []
                for ln in page["lines"]:
                    ws = ln["words"]
                    full = "".join(wd["text"] for wd in ws)
                    pos = full.find("材料编号")
                    if pos < 0:
                        continue
                    acc = 0
                    kept = []
                    for wd in ws:
                        if acc + len(wd["text"]) > pos:
                            kept.append(wd)
                        acc += len(wd["text"])
                    if kept:
                        rx0 = min(round(wd["rect"][0]) for wd in kept)
                        ry0 = min(round(wd["rect"][1]) for wd in kept)
                        rx1 = max(round(wd["rect"][0] + wd["rect"][2]) for wd in kept)
                        ry1 = max(round(wd["rect"][1] + wd["rect"][3]) for wd in kept)
                        txt = "".join(wd["text"] for wd in kept)
                        m = FIELD.fullmatch(compact(txt))
                        if m and m[1] == "材料编号" and m[2]:
                            num_hits.append(([rx0, ry0, rx1, ry1], m[2]))
                if len(num_hits) == 1:
                    nbox, nval = num_hits[0]
                    pad = max(10, round((nbox[3] - nbox[1]) * 0.7))
                    crop_box = [max(card[0] + 2, nbox[0] - pad), max(card[1] + 2, nbox[1] - pad),
                                min(card[2] - 2, nbox[2] + pad), min(card[3] - 2, nbox[3] + pad)]
                    local = field_lines(recognize(data, material, crop_box))
                    if len(local) == 1 and (om := FIELD.fullmatch(compact(local[0][1]))) and om[1] == "材料编号":
                        audit = log["package_number_row"] = {"region": crop_box}
                        val = read_anchor("number", (nval, om[2]), rows, nbox, w, h, audit)
                        if val:
                            def ref_g(bounds):
                                return dict(source, bbox=normalize(bounds, w, h))
                            return IdentityPage(
                                kind="package",
                                basis="完整平面包装卡面及材料编号行经局部复读与原图分隔符核对。",
                                **{**common, "source": ref_g(card), "complete": True,
                                   "anchors": [Anchor(key="number", value=val, source=ref_g(nbox))]},
                            )
    heads=[(heading(compact(s).upper()),box) for box,s,_ in lines if heading(compact(s).upper())]
    kinds={kind for kind,_ in heads}
    inset=None
    if kinds=={"annex","certificate"}:
        annex_headers=[box for kind,box in heads if kind=="annex"]
        cert_headers=[box for kind,box in heads if kind=="certificate"]
        if len(annex_headers)!=1 or len(cert_headers)!=1:
            return unknown("同页附图身份不唯一。")
        candidates=[f for f in flat_frames(rows) if encloses(f,annex_headers[0]) and not encloses(f,cert_headers[0])]
        if len(candidates)!=1:
            return unknown("证明正文与附图同页，但附图检查范围无法独立绑定。")
        inset=candidates[0]
        heads=[("annex",annex_headers[0])]
    if len(heads)!=1:
        return unknown("材料标题不能唯一确认载体。")
    kind,header=heads[0]
    if (kind=="package")!=(material["role"]=="package_photos"):
        return unknown("材料角色与可见标题不一致。")
    def ref(box):
        return dict(source,bbox=normalize(box,w,h))
    jpeg=material["media_type"]=="image/jpeg"
    nested=list(panels(rows,jpeg=jpeg))
    if inset:
        frame=inset
        complete=True
    elif nested:
        if len(nested)!=1:
            return unknown("多块独立记录面未建立唯一归属。")
        frame,(face,shade)=nested[0]
        complete=clear_face(rows,face,shade,[frame]) or (jpeg and jpeg_surface_clear(data,rows,face,shade,[frame]))
    else:
        frames=list(flat_frames(rows))
        if len(frames)>1:
            return unknown("多个嵌套记录框未建立唯一归属。")
        frame=frames[0] if frames else [0,0,w,h]
        complete=bool(frames)
    l,t,r,b=frame
    interior=[l+4,t+4,r-4,b-4]
    art=[]
    if kind=="annex":
        for spans in components(rows,INK):
            bb=bounds(spans)
            if encloses(interior,bb) and min(bb[2]-bb[0],bb[3]-bb[1])>=28 and is_ring(spans,bb):
                art.append(bb)
    explained=list(art)
    complete &= not opaque_patch(rows,interior)
    flags=[]
    statuses=[]
    anchors=[]
    log["rows"]=[]
    for initial,text,_ in lines:
        box=align_text(rows,initial) or initial
        raw=compact(text)
        inside=encloses(frame,box)
        if inset and not inside:
            continue
        is_title=heading(raw.upper())
        flag=first_page(raw)
        if not inside and not is_title and flag is None:
            if not ADMIN.fullmatch(raw):
                complete=False
            continue
        if inside:
            explained.append(box)
        if is_title and flag is None:
            continue
        if any(encloses(bb,box) or encloses(box,bb) for bb in art):
            continue
        field=FIELD.fullmatch(text)
        state=status(raw)
        decoration=bool(re.fullmatch(r"(?:图案|颜色|版式|图案说明|页脚流水号|签发日|有效起始日|有效截止日|文件版本|版本)[:：.。·].+",raw))
        if not field and flag is None and not state and not decoration:
            if not ADMIN.fullmatch(raw):
                complete=False
            continue
        patch=opaque_patch(rows,[l+4,max(t+4,box[1]-4),r-4,min(b-4,box[3]+4)]) if inside else None
        if patch:
            if field:
                anchors.append(Anchor(key=KEY[field[1]],source=ref(patch),value=None))
            complete=False
            continue
        pad=max(12,round((box[3]-box[1])*.75))
        region=[max(0,box[0]-pad),max(0,box[1]-pad),min(w,box[2]+pad),min(h,box[3]+pad)]
        crop=recognize(data,material,region)
        local=[s for _,s,_ in field_lines(crop)]
        info=dict(box=box,crop_region=region,crop=crop)
        log["rows"].append(info)
        if decoration:
            complete &= any(compact(s)==raw for s in local)
            continue
        if flag is not None:
            if any(first_page(compact(s))==flag for s in local):
                flags.append((flag,ref(box)))
            continue
        if state:
            if any(status(compact(s))==state for s in local):
                statuses.append((state=="yes",ref(box)))
            else:
                complete=False
            continue
        matches=[m for s in local if (m:=FIELD.fullmatch(s)) and m[1]==field[1]]
        key=KEY[field[1]]
        value=None
        if len(matches)==1:
            value=read_anchor(key,(field[2].strip(),matches[0][2].strip()),rows,box,w,h,info)
        if value=="" and any(min(row[box[2]+2:r-4],default=255)<230 for row in rows[box[1]:box[3]]):
            value=None
        complete &= value is not None
        anchors.append(Anchor(source=ref(box),key=key,value=value))
    complete=bool(complete and jpeg_panel_clear(data,rows,frame,explained))
    first=flags[0][0] if len({v for v,_ in flags})==1 else None
    voided=statuses[0][0] if len({v for v,_ in statuses})==1 else None
    status_ref=statuses[0][1] if voided is not None else None
    if complete and not statuses and kind=="certificate":
        voided=False
        status_ref=ref(frame)
    return IdentityPage(kind=kind,source=ref(header),first=first,first_source=flags[0][1] if flags else None,
                        voided=voided,status_source=status_ref,complete=complete,anchors=anchors,
                        digest=common["digest"],certificate_body_unread=inset is not None,basis="已定位包装或证件标题并核查记录范围。")

