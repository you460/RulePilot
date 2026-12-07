"""Bind printed percentages, the production day and use statement to a visible page."""
import re
import unicodedata
from app.rules.f07_parts import Part,PartsPage
from .annotation_lines import page_box
from .b001_extract import number_reading
from .r041 import glyphs,printed_value
from .b001_extract import compact,encloses,lines_by_row,normalize,pixel_rows,pixels,recognize
from .f06_steps import thin_frame
from .r008 import clear_panel, jpeg_panel_clear
from .r035 import opaque_patch

FILL="(?:练习)?填充(?:物|料)"
ID=r"(?:[A-Z甲乙丙丁一二三四1234](?:类|种)?|第[一二三四1234]类)"
NAME=r"[A-Za-z\u3400-\u9fff]{1,12}"
KEY=re.compile(rf"^({FILL}(?:{ID}|{NAME})|(?:{ID}|{NAME}){FILL}|{ID}|{NAME}?)(?:占比|比例)?[:：]?([+-]?[0-9]{{1,4}}(?:\.[0-9]{{1,12}})?%)?$")
LABELS={"包装资料","包装正面","外包装","包装标签","包装说明","使用说明","说明书","包装资料/正面"}
FILL_TITLES={"练习填充物","三类练习填充物","填充物比例","练习填充物比例","填充物百分比","三类填充物比例"}
DAY=re.compile(r"^生产(?:日期|日)[:：]?([0-9]{4}-[0-9]{2}-[0-9]{2})$")


def reading(raw):
    s=compact(unicodedata.normalize("NFKC",raw))
    s=re.sub(r":一(?=[0-9])",":-",s)
    # OCR frequently renders the colon as a period, comma or omits it.
    return re.sub(r"(?<=[A-Za-z\u3400-\u9fff])[:.,。·](?=[+0-9%-]|$)","",s)


def inspect_page(data,material,log):
    src={k:material[k] for k in ("material_id","page_index")}
    page=recognize(data,material)
    rows=pixel_rows(page)
    log["ocr"]=page
    w,h=page["width"],page["height"]
    def ref(box):
        return dict(src,bbox=normalize(box,w,h))
    def unknown(reason):
        return PartsPage(source=src,basis=reason)
    if material["role"] not in {"package_photos","instruction_photos"}:
        return unknown("材料角色不在检查范围。")
    first=[(reading(text),pixels(box,w,h)) for text,box in lines_by_row(page)]
    def fill_title(s):
        return s.rstrip(":") in FILL_TITLES or bool(re.fullmatch(r"(?:三类)?(?:练习)?填充物(?:组成|配比|成分|声明|百分比|比例|含量)(?:表)?",s.rstrip(":")))
    def header(s):
        labels=re.split(r"[/|·]",s.rstrip(":"))
        return fill_title(s) or s.rstrip(":") in LABELS or (
            len(labels)>1 and all(fill_title(v) or v in LABELS for v in labels))
    titles=[(s,b) for s,b in first if header(s)]
    explicit_fields=[(s,b) for s,b in first if re.search(FILL,s) and KEY.fullmatch(s)]
    if not titles and material["role"]=="package_photos" and len(explicit_fields)>=2:
        titles=explicit_fields
    if not titles:
        return unknown("未确认包装或说明版面的标题。")
    # A heading can be printed just above the closed declaration area.
    panel=next((f for _,b in titles if (f:=thin_frame(rows,b))),None)
    if not panel:
        panel=next((f for s,b in first if (KEY.fullmatch(s) or DAY.fullmatch(s)) and (f:=thin_frame(rows,b))
                    and any(t[3]<=f[1] and f[0]<=t[0]<t[2]<=f[2] for _,t in titles)),None)
    if not panel or not encloses([1,1,w-1,h-1],panel):
        return unknown("声明区域边界未确认。")
    crop=recognize(data,material,panel)
    local=[(reading(s),page_box(b,panel)) for s,b in lines_by_row(crop)]
    log["crop"]=dict(region=panel,lines=crop["lines"])
    parts=[]
    date_rows=[]
    claim=None
    accounted=[]
    known=True
    named_section=any(any(fill_title(v) for v in re.split(r"[/|·]",s)) for s,_ in titles)
    for s,b in first:
        if not encloses(panel,b):
            known &= (s,b) in titles
            continue
        peers=[(s2,b2) for s2,b2 in local if min(b[3],b2[3])>max(b[1],b2[1]) and min(b[2],b2[2])>max(b[0],b2[0])]
        # Re-read the full row when a column was omitted or the two scales disagree.
        if not header(s) and (not peers or peers[0][0]!=s or (KEY.fullmatch(s) and "%" not in s)):
            padding=max(5,(b[3]-b[1])//3)
            band=[panel[0]+3,max(panel[1]+3,b[1]-padding),panel[2]-3,min(panel[3]-3,b[3]+padding)]
            zoom=recognize(data,material,band)
            reread=[(reading(raw),page_box(box,band)) for raw,box in lines_by_row(zoom)]
            log.setdefault("row_crops",[]).append(dict(region=band,lines=zoom["lines"]))
            if len(reread)==1:
                z,zbox=reread[0]
                if z==s:
                    peers=reread
                elif len(peers)==1 and peers[0][0]==z:
                    s=z
        if len(peers)==1 and s.startswith(("生产日期","生产日")):
            key="生产日期" if s.startswith("生产日期") else "生产日"
            peer=peers[0][0]
            if peer.startswith(key):
                proof=number_reading("start_date",dict(text=s[len(key):],bbox=normalize(b,w,h)),
                                     dict(text=peer[len(key):]),rows,w,h)
                log["date_reading"]=proof
                date_rows.append((proof.get("value"),ref(b)))
                accounted.append(b)
                continue
        if len(peers)!=1 or peers[0][0]!=s:
            known=False
            continue
        b2=peers[0][1]
        union=[min(b[0],b2[0]),min(b[1],b2[1]),max(b[2],b2[2]),max(b[3],b2[3])]
        if header(s):
            accounted.append(union)
            continue
        if s.removeprefix("用途:").removeprefix("声明:").rstrip("。")=="生产后30天内用于练习":
            claim=ref(union)
        elif (day:=DAY.fullmatch(s)):
            date_rows.append((day[1],ref(union)))
        elif s.startswith(("生产日期","生产日")):
            date_rows.append((None,ref(union)))
        elif (part:=KEY.fullmatch(s)) and (named_section or re.search(FILL,part[1])) and part[1] not in {"湿度","温度","净重","折扣","含水率"}:
            name=re.sub(FILL,"",part[1]).removeprefix("第").rstrip("类种")
            value=part[2][:-1] if part[2] else None
            if value is not None:
                pad=max(6,(union[3]-union[1])//3)
                band=[panel[0],max(panel[1],union[1]-pad),panel[2],min(panel[3],union[3]+pad)]
                shapes=glyphs(rows,band)
                has_colon=any(i>=3 and len(runs)==2 and box[2]-box[0]<.45*(box[3]-box[1])
                              for i,(box,runs) in enumerate(shapes))
                # Independently check a short horizontal stroke just before the digits.
                # This also catches a dropped minus in both OCR passes.
                body=value.lstrip("+-")
                prior=len(shapes)-len(body)-2
                minus=False
                if prior>=0:
                    (xl,yt,xr,yb),_=shapes[prior]
                    digit=shapes[prior+1][0]
                    height=digit[3]-digit[1]
                    minus=(xr-xl>=2*(yb-yt) and digit[0]-xr<height and
                           .25*height<=digit[3]-yb<=.72*height)
                if value.startswith("-") and not minus:
                    value=None
                    known=False
                elif minus:
                    value="-"+body
                if value is not None and has_colon:
                    number=value.lstrip("+-")
                    tokens=dict(digits=number.replace(".",""),sign=value[0] if value[0] in "+-" else "",
                                point=number.find(".") if "." in number else None,unit="%")
                    visual=printed_value(rows,band,[tokens,tokens])
                    if visual:
                        value=visual[0]
                    else:
                        value=None
                        known=False
            parts.append(Part(name=name,percent=value,source=ref(union)))
        else:
            known=False
            continue
        accounted.append(union)
    inner=[panel[0]+4,panel[1]+4,panel[2]-4,panel[3]-4]
    patch=opaque_patch(rows,inner)
    if patch:
        log["mask_px"]=patch
        def visible(source):
            a=pixels(source["bbox"] if isinstance(source,dict) else source.bbox,w,h)
            return min(a[2],patch[2])<=max(a[0],patch[0]) or min(a[3],patch[3])<=max(a[1],patch[1])
        parts=[a for a in parts if visible(a.source)]
        date_rows=[(v,s) for v,s in date_rows if visible(s)]
        if claim and not visible(claim):
            claim=None
    complete=bool((named_section or parts) and known and not patch and len(accounted)==len(local)
                  and jpeg_panel_clear(data,rows,panel,accounted))
    if not explicit_fields and not named_section and not any(s.startswith(("包装","外包装")) for s,_ in titles):
        parts,complete=[],False
    production,date_ref=date_rows[0] if len(date_rows)==1 else (None,ref(panel) if date_rows else None)
    return PartsPage(source=ref(panel),parts=parts,complete=complete,production=production,date_ref=date_ref,
                     claim=claim,basis="包装或说明的有界声明区已按实际文字复读。")
