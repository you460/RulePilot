"""Read a complete, bounded certificate sheet with prose, lists or directional rows."""
import re
import unicodedata
from statistics import median

from app.rules.f02_identity import IdentityPage
from .b001_extract import enclosing_frame, normalize, recognize
from .f02_card import read_symbols
from .r011_proof import direction
from .r021 import face_around
from .r035 import opaque_patch
from .r041 import glyphs
from .r050 import ink_box, runs, word_boxes

CODE = r"[A-Z0-9×一—–.-]+"
OLD = r"(?:原型号|旧型号|原)"
NEW = r"(?:新型号|现型号)"
RELATION = r"(?:替代关系|型号替代关系|型号替换关系)"
LIST = r"(?:适用型号|收录型号|型号目录|型号清单|型号列表|产品登记)"
TITLE = {"证明文件","型号替代证明","型号替换证明","替代证明","型号替代证明书"}
TRANSLATE = str.maketrans({"一":"-","—":"-","–":"-","×":"X"})
# Capture codes in reading order. Relations specify which end is the old model.
STATEMENTS = [
    (rf"{NEW}({CODE})(?:替代|替换|取代){OLD}({CODE})", "reverse"),
    (rf"{OLD}({CODE})(?:由|被)(?:{NEW})?({CODE})(?:替代|替换|取代)", "forward"),
    (rf"{OLD}({CODE})(?:替换为|变更为|更新为|更换为|替代为)(?:{NEW})?({CODE})", "forward"),
    (rf"{OLD}({CODE})(?:同时)?对应(?:两个|两种|多个)新型号:?", "many"),
    (rf"{LIST}:?({CODE})(?:[、,]({CODE}))?", "list"),
    (rf"{OLD}:({CODE})", "old_field"),
    (rf"{NEW}:({CODE})", "new_field"),
    (rf"({CODE})[、,]({CODE})", "values"),
]

def text_line(words, band):
    left,top,right,bottom=band
    selected=sorted((box[0],word,box) for word,box in words
                    if top-(bottom-top)*.35 <= (box[1]+box[3])/2 <= bottom+(bottom-top)*.35
                    and min(right+12,box[2])>max(left-12,box[0]))
    raw=[];positions=[]
    for _,word,(x,y,r,b) in selected:
        word="".join(unicodedata.normalize("NFKC",word).upper().split())
        for i,ch in enumerate(word):
            raw.append(ch)
            positions.append((x+(r-x)*i/len(word),x+(r-x)*(i+1)/len(word)))
    return "".join(raw),positions

def certified_code(rows,parts,reads):
    if not parts or not all(reads):
        return None
    candidates=[text.translate(TRANSLATE) for text in reads]
    last=parts[-1]
    if len(parts)>1:
        h=median(b-y for x,y,r,b in parts[:-1])
        # Windows OCR sometimes includes a sentence-final full stop in a model token.
        if last[3]-last[1]<.53*h and .55 < (last[2]-last[0])/max(1,last[3]-last[1]) < 1.8:
            parts=parts[:-1]
            candidates=[v[:-1] if len(v)==len(parts)+1 and v[-1] in ".。0O" else v for v in candidates]
    candidates=[c.rstrip("。.") for c in candidates]
    value=read_symbols(rows,parts,candidates)
    return value if value and re.fullmatch(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*",value) else None

def parse_line(rows, band, views, pending):
    l,t,r,b=band
    components=glyphs(rows,[l-4,t-4,r+4,b+4])
    normalized=[]
    for raw,position in views:
        prefix=re.match(rf"(?:{OLD}|{NEW}|{LIST}|{RELATION})([.,。、·])",raw)
        if prefix:
            i=prefix.start(1)
            start,end=position[i]
            for (x,y,z,bot),strokes in components:
                if (not start-3 <= (x+z)/2 <= end+3 or len(strokes)!=2
                        or z-x>.55*(bot-y) or any(v-u>1.7*(z-x) for u,v in strokes)):
                    continue
                raw=raw[:i]+":"+raw[i+1:]
                break
        normalized.append((raw,position))
    views=normalized
    text=[v[0] for v in views]
    if not all(text):
        return None
    if text[0]==text[1]:
        heading=text[0].rstrip(":")
        if heading in TITLE:
            return "title", []
        if re.fullmatch(RELATION,heading) or heading=="型号替代说明":
            return "relation", []
        if re.fullmatch(LIST,heading):
            return "catalog", []
    parts=[box for box,_ in components]
    arrows=[(i,d) for i,part in enumerate(parts) if (d:=direction(rows,part))]
    if len(arrows)==1:
        i,d=arrows[0]
        # Attach the arrow to its endpoints, even when OCR dropped the symbol.
        if not i or i==len(parts)-1:
            return None
        ax,_,ar,_=parts[i]
        left=[];right=[]
        for raw,pos in views:
            lhs="".join(ch for ch,(x,z) in zip(raw,pos) if (x+z)/2<ax)
            rhs="".join(ch for ch,(x,z) in zip(raw,pos) if (x+z)/2>ar)
            label=re.match(RELATION+r":?",lhs)
            if pending!="relation" and not label:
                return None
            lhs=lhs[label.end():] if label else lhs
            left.append(lhs);right.append(rhs)
        first_view=text[1]
        heading=re.match(RELATION+r":?",first_view)
        if heading:
            edge=views[1][1][heading.end()-1][1]
            first=[p for p in parts[:i] if (p[0]+p[2])/2>edge]
        else:
            first=parts[:i]
        a=certified_code(rows,first,left);z=certified_code(rows,parts[i+1:],right)
        if not a or not z:
            return None
        return {"→":"forward","←":"reverse","↔":"both"}[d],[a,z]
    for pattern,kind in STATEMENTS:
        matches=[re.fullmatch(pattern+r"[。.]?",raw) for raw in text]
        if not all(matches) or len(matches[0].groups())!=len(matches[1].groups()):
            continue
        codes=[]
        for i in range(1,len(matches[1].groups())+1):
            if matches[0][i] is None and matches[1][i] is None:
                continue
            if not matches[0][i] or not matches[1][i]:
                return None
            a,z=matches[1].span(i)
            left,right=views[1][1][a][0],views[1][1][z-1][1]
            ink=[p for p in parts if left-2<=(p[0]+p[2])/2<=right+2]
            value=certified_code(rows,ink,[m[i] for m in matches])
            if not value:
                return None
            codes.append(value)
        return kind,codes
    return None

def read_document(data,material,log,*,page_rows):
    if material["role"]!="certificate_pages":
        return None
    page,rows=page_rows
    w,h=page["width"],page["height"]
    words=word_boxes(page)
    title_boxes=[]
    for line in page["lines"]:
        if "".join(line["text"].split()) in TITLE:
            boxes=[bb for _,bb in word_boxes({"lines":[line]})]
            if boxes:
                title_boxes.append([min(q[0] for q in boxes),min(q[1] for q in boxes),
                                    max(q[2] for q in boxes),max(q[3] for q in boxes)])
    if len(title_boxes)!=1:
        return None
    frame=enclosing_frame(rows,title_boxes)
    if not frame:
        stock=face_around(rows,title_boxes[0])
        frame=stock[0] if stock else None
    if not frame:
        return None
    l,t,r,b=frame
    if min(l,t,w-r,h-b)<2 or r-l<80 or b-t<60:
        return None
    left,top,right,bottom=l+5,t+5,r-5,b-5
    paper=rows[top][left]
    if paper<180 or any(rows[y][left]!=paper or rows[y][right-1]!=paper for y in range(top,bottom)):
        return None
    if rows[top][left:right].count(paper)!=right-left or rows[bottom-1][left:right].count(paper)!=right-left:
        return None
    # A shadow may border the sheet. Unbound text elsewhere on the submitted image cannot complete it.
    if any(not(l<=x<z<=r and t<=y<bb<=b) for _,(x,y,z,bb) in words):
        return None
    # A pale sheet shadow is allowed outside the frame, but no disconnected printing.
    bg=rows[0][0]
    exterior=set()
    for y,row in enumerate(rows):
        strips=(row,) if y<t-5 or y>=b+5 else (row[:max(0,l-5)],row[min(w,r+5):])
        for strip in strips:
            exterior.update(strip)
            if len(exterior)>2 or any(v<max(155,bg-60) for v in exterior):
                return None
    spans=runs(min(row[left:right])<paper-18 for row in rows[top:bottom])
    if not spans or len(spans)>32:
        return None
    for begin,end in zip([0]+[z for _,z in spans], [a for a,_ in spans]+[bottom-top]):
        if any(row[left:right].count(paper)!=right-left for row in rows[top+begin+1:top+end-1]):
            log["certificate_unreadable"]=dict(reason="unexplained_background")
            return None
    src={k:material[k] for k in ("material_id","page_index")}
    ref=lambda box:dict(src,bbox=normalize(box,w,h))
    evidence=[ref(frame)];statements=[];pairs=[];pending=None;old=None
    form={};replacement_heading=False
    for a,z in spans:
        y,end=top+a,top+z
        dark=ink_box(rows,[left,y,right,end])
        if dark is None:
            return None
        x,y,xr,end=dark
        if end-y<=6 and xr-x>(right-left)*.28 and all(max(row[x:xr])-min(row[x:xr])<=3 for row in rows[y:end]):
            continue
        if opaque_patch(rows,dark):
            log["certificate_unreadable"]=dict(reason="covered_region",bbox=ref(dark)["bbox"])
            return None
        pad=max(8,(end-y)//2)
        crop=[max(left,x-pad),max(top,y-pad),min(right,xr+pad),min(bottom,end+pad)]
        local=recognize(data,material,crop,scale=1)
        views=[text_line(source,dark) for source in (words,word_boxes(local,crop))]
        parsed=parse_line(rows,dark,views,pending)
        if parsed is None:
            log["certificate_unreadable"]=dict(reason="unresolved_statement",bbox=ref(dark)["bbox"],
                                              readings=[v[0] for v in views])
            return None
        kind,values=parsed
        if (not statements and kind!="title") or (statements and kind=="title"):
            return None
        if kind=="title":
            replacement_heading=bool(re.search("替代|替换",views[1][0]))
        elif kind=="relation":
            replacement_heading=True
        if kind in ("old_field","new_field"):
            if any(k not in ("title","relation","old_field","new_field") for k,_ in statements):
                return None
            form.setdefault(kind,set()).add(values[0])
        elif form:
            return None
        if pending=="many" and kind!="values":
            return None
        if kind=="values":
            if pending!="many" or len(values)!=2:
                return None
            pairs.extend((old,v) for v in values);old=None
        elif kind=="many":
            old=values[0]
        elif kind in ("forward","reverse","both"):
            a,b=values
            if kind!="reverse":pairs.append((a,b))
            if kind!="forward":pairs.append((b,a))
        evidence.append(ref(dark));statements.append((kind,values))
        pending=kind
    if form:
        if set(form)!={"old_field","new_field"}:
            return None
        if replacement_heading:
            if min(len(form["old_field"]),len(form["new_field"]))>1:
                return None
            pairs.extend((a,b) for a in sorted(form["old_field"]) for b in sorted(form["new_field"]))
    if not statements or pending in ("many","relation") or not (form or pairs or any(k=="list" for k,_ in statements)):
        return None
    log["certificate_statements"]=statements
    return IdentityPage(source=src,kind="proof",complete=True,regions=evidence,pairs=pairs,
                        sha256=log["sha256"],basis=f"完整证明页中的陈述与有向替代关系为 {statements}，对应关系 {pairs}。")

