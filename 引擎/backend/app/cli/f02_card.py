"""Read named identity fields on a closed record printed on a single identified face."""
import math
import re
import string

from app.rules.advanced_f02 import Observation, TARGETS
from app.rules.f02_identity import IdentityPage
from app.rules.r010 import Field, PackageFields
from .b001_extract import compact, encloses, lines_by_row, normalize, pixel_rows, pixels, recognize
from .b001_surface import _ruled_layers
from .f07_units import signature, templates
from .r007 import PACKAGE_TITLE
from .r007_print import value_crop
from .r035 import opaque_patch
from .r041 import glyphs
from .r050 import ink_box, runs

KEYS={"R007":{"型号"}, "R008":{"组件型号"}, "R009":{"序列号"},
      "R010":{"主型号","兼容型号"}, "R011":{"旧型号","型号","替代关系","型号目录"}, "R012":{"型号"}}
SYMBOLS=string.ascii_letters+string.digits+"-、,→←一二三四五六七八九十"
CONFUSABLE=("0Oo","1IiLl")


def scores(rows, box):
    x,y,r,b=box
    shape,ratio=signature([bytes(v<145 for v in line[x:r]) for line in rows[y:b]])
    return {c:[(shape^other).bit_count()/320+.22*abs(math.log(ratio/aspect))
               for other,aspect in variants] for c,variants in templates(SYMBOLS).items()
            if c in SYMBOLS and variants}


def read_symbols(rows, boxes, ocr_values, *, serial=False):
    """Cross-check OCR against local typefaces. Calibrate ambiguous glyphs on their neighbours."""
    if not boxes or len(boxes)>100:
        return
    candidates=[s for s in ocr_values if len(s)==len(boxes)]
    if len(candidates)!=len(ocr_values):
        return
    ranked=[scores(rows,box) for box in boxes]
    letters=[]
    anchors=[]
    sensitive={}
    for i,(box,d) in enumerate(zip(boxes,ranked)):
        observed={s[i] for s in candidates}
        best=min(d,key=lambda c:min(d[c]))
        group=next((g for g in CONFUSABLE if best in g or observed & set(g)),None)
        if group:
            if not observed<=set(group):
                return
            sensitive[i]=group
            letters.append(None)
            continue
        if best in "-一" and observed<=set("-一.·．。–—"):
            x,y,r,b=box
            if r-x<2*(b-y) or b-y>.30*max(v[3]-v[1] for v in boxes):
                return
            letters.append("-")
        elif best in "、,→←" and min(d[best])<.20:
            possible={"、":set("、,"),",":set("、,"),"→":set("→一-"),"←":set("←一-")}
            if not observed<=possible[best]:
                return
            letters.append(best)
        else:
            agreed=[c for c in observed if c.isascii() and c.isalnum() and c in d
                    and min(d[c])<.20 and min(d[c])-min(d[best])<.035]
            if len(agreed)!=1 or any(v.casefold()!=agreed[0].casefold() for v in observed):
                return
            letters.append(agreed[0])
            anchors.append(d[agreed[0]])
    for i,group in sensitive.items():
        d=ranked[i]
        # The atlas contains the same six families for each ASCII glyph.
        if not anchors or any(len(v)!=6 for v in anchors) or any(len(d[c])!=6 for c in group):
            return
        fit=[sum(a[k] for a in anchors)/len(anchors) for k in range(6)]
        families=[k for k in range(6) if fit[k]<=min(fit)+.025]
        choices=set()
        for k in families:
            # Model comparisons fold case, serial numbers preserve it.
            alternatives={}
            for c in group:
                key=c if serial else c.casefold()
                alternatives[key]=min(alternatives.get(key,1.),d[c][k])
            first,second=sorted(alternatives,key=alternatives.get)[:2]
            if alternatives[first]>.17 or alternatives[second]-alternatives[first]<.045:
                return
            choices.add(first)
        if len(choices)!=1:
            return
        identity=choices.pop()
        letters[i]=next((s[i] for s in candidates if (s[i] if serial else s[i].casefold())==identity),
                        min((c for c in group if (c if serial else c.casefold())==identity),key=lambda c:min(d[c])))
    return "".join(letters)


def printed_item(rows, header, page_title, page):
    match=re.fullmatch(r"(商品|产品)([一二三]?)",page_title)
    if not match:
        return
    x,y,r,b=header
    words=[word for line in page["lines"] for word in line["words"]
           if y-(b-y)*.4 < word["rect"][1]+word["rect"][3]/2 < b+(b-y)*.4]
    words.sort(key=lambda w:w["rect"][0])
    if [w["text"] for w in words[:2]]!=list(match[1]):
        return
    wx,_,ww,_=words[1]["rect"]
    end=wx+ww
    extra=ink_box(rows,[end+1,y,r,b])
    if (not extra or extra[0]-end>(b-y)*.4
            or not .75*(b-y)<=extra[2]-extra[0]<=1.25*(b-y)):
        return
    a,t,z,bot=extra
    strokes=runs(min(row[a:z])<145 for row in rows[t:bot])
    if not 1<=len(strokes)<=3:
        return
    if len(strokes)==1 and not .35<(t+bot-2*y)/(2*(b-y))<.65:
        return
    if len(strokes)>1 and not .38<(bot-t)/(b-y)<.9:
        return
    for v,e in strokes:
        if e-v>max(3,(b-y)*.13):
            return
        if any(sum(n<145 for n in line[a:z])<(z-a)*.55 for line in rows[t+v:t+e]):
            return
    ordinal="一二三"[len(strokes)-1]
    return match[1]+ordinal if match[2] in ("",ordinal) else None


def confirmed_key(rows,page,band,primary,alternative):
    from .r014 import matches_glyph
    if len(primary)!=len(alternative):
        return False
    tokens=[word for line in page["lines"] for word in line["words"]
            if band[1]-2 <= word["rect"][1]+word["rect"][3]/2 <= band[3]+2]
    tokens.sort(key=lambda w:w["rect"][0])
    pieces=glyphs(rows,[band[0]-4,band[1]-4,band[2]+4,band[3]+4])
    if (len(pieces)<=len(primary) or [w["text"] for w in tokens[:len(primary)]]!=list(primary)
            or len(pieces[len(primary)][1])!=2):
        return False
    for i,(c,other) in enumerate(zip(primary,alternative)):
        if c==other:
            continue
        x,y,w,h=tokens[i]["rect"]
        rect=pieces[i][0]
        if not rect[0]-2<=x+w/2<=rect[2]+2:
            return False
        if not matches_glyph(rows,rect,c,"主中申王干丰"+primary+alternative,.20):
            return False
    return True


def card(rule,data,material,log,*,page_rows=None):
    if material["media_type"]!="image/png":
        return
    if page_rows is None:
        page=recognize(data,material)
        rows=pixel_rows(page)
    else:
        page,rows=page_rows
    w,h=page["width"],page["height"]
    layers=_ruled_layers(rows)
    if len(layers)!=2:
        return
    (outer,stroke,border,shade),(frame,line,inner_edge,paper)=layers
    if not encloses(outer,frame) or paper<245 or abs(paper-shade)<15:
        return
    l,t,r,b=frame
    fl,ft,fr,fb=outer
    inner=[l+line,t+line,r-line,b-line]
    header=ink_box(rows,[fl+stroke,ft+stroke,fr-stroke,t])
    lines=list(lines_by_row(page))
    titles=[(compact(raw),box) for raw,box in lines if pixels(box,w,h)[3]<t]
    if not header or len(titles)!=1 or opaque_patch(rows,inner):
        return
    title,title_box=titles[0]
    if not title.startswith(("商品","产品")) or rule!="R009":
        if max(abs(a-b) for a,b in zip(header,pixels(title_box,w,h)))>(header[3]-header[1])*.45:
            pad=(header[3]-header[1])//2
            roi=[max(fl+stroke,header[0]-pad),max(ft+stroke,header[1]-pad),
                 min(fr-stroke,header[2]+pad),min(t,header[3]+pad)]
            check=[compact(s) for s,_ in lines_by_row(recognize(data,material,roi,scale=1))]
            if check!=[title]:
                return
    role=material["role"]
    item=printed_item(rows,header,title,page) if rule=="R009" else None
    if rule=="R009":
        if role not in ("package_photos","product_photos") or not item:
            return
    elif role=="certificate_pages":
        if rule!="R011" or title not in {"证明文件","型号替代证明"}:
            return
    elif role!="package_photos" or not PACKAGE_TITLE.fullmatch(title):
        return
    # Every non-field pixel must belong to the two visible rectangles or the title.
    for y,raw in enumerate(rows):
        expected=bytearray([rows[0][0]])*w
        for (xl,yt,xr,yb),thickness,edge,fill in layers:
            if yt<=y<yb:
                expected[xl:xr]=bytes([edge])*(xr-xl)
                if yt+thickness<=y<yb-thickness:
                    expected[xl+thickness:xr-thickness]=bytes([fill])*(xr-xl-2*thickness)
        if inner[1]<=y<inner[3]:
            expected[inner[0]:inner[2]]=raw[inner[0]:inner[2]]
        if header[1]-2<=y<header[3]+2:
            expected[header[0]-2:header[2]+2]=raw[header[0]-2:header[2]+2]
        if raw!=expected:
            return
    local=recognize(data,material,frame)
    grouped=[(compact(s),pixels(box,w,h)) for s,box in lines]
    local_lines=[(compact(s),[l+v[0]*(r-l),t+v[1]*(b-t),l+v[2]*(r-l),t+v[3]*(b-t)]) for s,v in lines_by_row(local)]
    fields={}
    spans=runs(min(raw[inner[0]:inner[2]])<245 for raw in rows[inner[1]:inner[3]])
    if not spans or len(spans)>8:
        return
    source={k:material[k] for k in ("material_id","page_index")}
    def ref(box):
        return dict(source,bbox=normalize(box,w,h))
    for a,z in spans:
        box=ink_box(rows,[inner[0],inner[1]+a,inner[2],inner[1]+z])
        if not box:
            return
        top,end=box[1],box[3]
        pairs=[[s for s,bb in view if min(bb[3],end)-max(bb[1],top)>.4*min(bb[3]-bb[1],end-top)
                and min(bb[2],box[2])>max(bb[0],box[0])] for view in (grouped,local_lines)]
        if any(len(v)!=1 for v in pairs):
            return
        names=[]
        tails=[]
        for s, in pairs:
            m=re.fullmatch(r"([\u3400-\u9fff]+)[:．。.·](.*)",s)
            if not m:
                return
            names.append(m[1])
            tails.append(m[2])
        key=names[0]
        if key!=names[1]:
            pad=max(5,(end-top)//2)
            region=[max(l+line,box[0]-pad),max(t+line,top-pad),min(r-line,box[2]+pad),min(b-line,end+pad)]
            reread=[compact(s) for s,_ in lines_by_row(recognize(data,material,region,scale=1))]
            if len(reread)!=1 or not re.match(re.escape(key)+r"[:．。.·]",reread[0]):
                if not confirmed_key(rows,page,box,key,names[1]):
                    return
        if key not in KEYS[rule] or key in fields:
            return
        if tails==["",""] and rule in {"R007","R009"}:
            printed=glyphs(rows,[box[0]-4,top-4,box[2]+4,end+4])
            if not printed:
                return
            (x0,y0,x1,y1),dots=printed[-1]
            if (len(dots)!=2 or x1-x0>.35*(y1-y0) or r-line-x1<2*(end-top)
                    or any(min(raw[x1+2:inner[2]],default=255)<245 for raw in rows[top:end])):
                return
            fields[key]=("",ref(box))
            continue
        crop=value_crop(None,rows,box,{})
        if not crop:
            return
        value_box=ink_box(rows,[crop[0],top,box[2],end])
        if not value_box:
            return
        x,y,right,bottom=value_box
        parts=[bb for bb,_ in glyphs(rows,[x-4,y-4,right+4,bottom+4])]
        value=read_symbols(rows,parts,tails,serial=rule=="R009")
        if not value:
            return
        fields[key]=(value,ref(box))
    detail=dict(title=title,visible_item=item,scene_px=outer,frame_px=frame,fields=fields)
    log["identity_card"]=detail
    pattern=r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*"
    regions=[ref(header),ref(frame),*(f[1] for f in fields.values())]
    basis=f"{item or title}的完整记录栏内读到 {dict((k,v[0]) for k,v in fields.items())}。"
    if rule in ("R007","R008"):
        key="型号" if rule=="R007" else "组件型号"
        if set(fields)!={key}:
            return
        text,loc=fields[key]
        models=re.split("[、,]",text) if rule=="R008" else ([text] if text else [])
        if all(re.fullmatch(pattern,m) for m in models):
            return Observation(source=loc,target=TARGETS[rule],visibility="complete",models=models)
    elif rule=="R010":
        if set(fields)!=KEYS[rule] or not re.fullmatch(pattern,fields["主型号"][0]):
            return
        named=[]
        for k,(v,s) in fields.items():
            models=re.split("[、,]",v)
            if not all(re.fullmatch(pattern,m) for m in models):
                return
            named.append(Field(name=k,status="value",values=models,source=s))
        return PackageFields(source=ref(frame),fields=named,basis=basis)
    else:
        facts=dict(source=source,regions=regions,sha256=log["sha256"],basis=basis,complete=True)
        if role=="certificate_pages":
            if len(fields)!=1:
                return
            k,(v,_)=next(iter(fields.items()))
            if k=="型号目录" and all(re.fullmatch(pattern,m) for m in re.split("[、,]",v)):
                return IdentityPage(**facts,kind="proof")
            match=re.fullmatch(f"({pattern})([→←])({pattern})",v)
            if k=="替代关系" and match:
                a,direction,b=match.groups()
                return IdentityPage(**facts,kind="proof",pairs=[(a,b) if direction=="→" else (b,a)])
        elif len(fields)==1:
            k,(v,_)=next(iter(fields.items()))
            if item and k=="序列号" and not v:
                return IdentityPage(**facts,kind="numbered_product",blank=True,item=item)
            if k in {"型号","旧型号","序列号"} and re.fullmatch(pattern,v):
                return IdentityPage(**facts,kind="numbered_product" if item else "package",value=v,item=item)
