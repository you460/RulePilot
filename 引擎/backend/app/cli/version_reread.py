"""Experimental local R047 field reader. It accepts bytes and a material, never the declaration."""
import math
import re
import unicodedata
from app.cli.b001_extract import recognize, normalize
from app.cli.r041 import glyphs
from app.rules.f08_fields import FieldsPage, Entry

HEADING = re.compile(r"(?:[\u4e00-\u9fff]{0,8}(?:证明文件|证明书|检验证明|合格证))")
EXCLUDED = re.compile("样例|示例|仅供参考|样张|示意|作废|草稿|非正式|附件版本|附件修订|未提交|对照样本")
FIELD = re.compile(r"^(?:文件)?版本")
VERSION = re.compile(r"[A-Za-z0-9]+(?:[.·-][A-Za-z0-9]+)*")
def nf(value):
    return unicodedata.normalize("NFKC",value).strip()
def union(boxes):
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes),max(b[3] for b in boxes)]
def edges(word):
    x,y,w,h=word["rect"]
    return [x,y,x+w,y+h]

def printed_separator(rows, prefix, token):
    """Require two aligned ink dots next to the field label before skipping punctuation."""
    if nf(token["text"]) not in ("·", ".", "。"):
        return False
    l, t, r, b = union([edges(word) for word in prefix])
    x, _, right, _ = edges(token)
    height = b - t
    if not (0 <= x-r < height*.6 and 0 < right-x <= height*.33):
        return False
    x0, x1 = max(r, x-3), min(len(rows[0]), right+3)
    bands = []
    for y in range(max(0,t-2),min(len(rows),b+3)):
        ink = [i for i in range(x0,x1) if rows[y][i]<115]
        if ink:
            if bands and bands[-1][3]==y:
                band=bands[-1]
                band[0]=min(band[0],ink[0])
                band[2]=max(band[2],ink[-1]+1)
                band[3]=y+1
            else:
                bands.append([ink[0],y,ink[-1]+1,y+1])
    if len(bands)!=2:
        return False
    upper, lower = bands
    return (all(1 <= box[3]-box[1] <= height*.25 and
                .45 <= (box[2]-box[0])/(box[3]-box[1]) <= 2 for box in bands)
            and min(upper[2],lower[2])>max(upper[0],lower[0])
            and height*.12 < lower[1]-upper[3] < height*.65)


def bind_field(lines, rows):
    labels=[(s,words) for s,words in lines if FIELD.match(s)]
    if len(labels)!=1:
        return None
    text, words=labels[0]
    prefix=FIELD.match(text).group()
    target=prefix+(":" if text[len(prefix):].startswith(":") else "")
    collected=""
    for i,w in enumerate(words):
        collected+=nf(w["text"]).replace(" ","")
        if collected!=target:
            continue
        key=union([edges(z) for z in words[:i+1]])
        values=words[i+1:]
        if values and collected==prefix and printed_separator(rows, words[:i+1], values[0]):
            key=union([key,edges(values[0])])
            values=values[1:]
        for _,other in lines:
            if other is words:
                continue
            b=union([edges(z) for z in other])
            overlap=min(key[3],b[3])-max(key[1],b[1])
            h=min(key[3]-key[1],b[3]-b[1])
            if b[0]>=key[2] and overlap>=.38*h:
                if b[0]-key[2] <= 8*max(key[3]-key[1],b[3]-b[1]):
                    values=values+other
        return (key,sorted(values,key=lambda z:z["rect"][0])) if values else None
    return None

DOCUMENT_SECTION = re.compile(r"(?:证件|证书|文件|证明)(?:签发|修订|版本|登记|基本)(?:信息|记录|资料|栏)")
SECTION_HEADING = re.compile(r"[一-龥]{2,16}(?:信息|记录|资料|参数|明细|栏)")


def corroborate(raw, material, log, ocr, rows):
    w,h=ocr["width"],ocr["height"]
    lines=[("".join(nf(line["text"]).split()),line["words"]) for line in ocr["lines"] if line["words"]]
    log["text"]=[s for s,_ in lines]
    def stop(reason):
        log["status"]=reason
        return None
    titles=[(s,union([edges(x) for x in words])) for s,words in lines if HEADING.fullmatch(s)]
    if len(titles)!=1 or any(EXCLUDED.search(s) for s,_ in lines):
        return stop("document_scope_unconfirmed")
    # Bind a field to the closest preceding section in the same column.
    sections=[]
    for name,tokens in lines:
        if SECTION_HEADING.fullmatch(name):
            sections.append((name,union([edges(t) for t in tokens])))
    filtered=[]
    for name,tokens in lines:
        if FIELD.match(name):
            position=union([edges(t) for t in tokens])
            above=[(b[3],heading,b) for heading,b in sections
                   if b[3]<=position[1] and abs(b[0]-position[0])<.14*w]
            if above:
                _,heading,section_box=max(above)
                log.setdefault("bindings",[]).append(dict(field=name,section=heading,box=section_box))
                if not DOCUMENT_SECTION.fullmatch(heading):
                    continue
            elif sections:
                continue
        filtered.append((name,tokens))
    found=bind_field(filtered,rows)
    if not found:
        return stop("version_key_or_row_unconfirmed")
    key,words=found
    title,title_box=titles[0]
    if title_box[3]>=key[1] or abs(title_box[0]-key[0])>.20*w:
        return stop("title_and_row_unbound")
    box=union([edges(z) for z in words])
    first="".join(nf(z["text"]) for z in words)
    log.update(chinese=first,key=key,value_box=box)
    if not VERSION.fullmatch(first) or len(first)>32:
        return stop("outside_supported_transcription")
    padding=max(10,round((box[3]-box[1])*.48))
    region=[max(0,math.floor(box[0]-padding)),max(0,math.floor(box[1]-padding)),
            min(w,math.ceil(box[2]+padding)),min(h,math.ceil(box[3]+padding))]
    if 4*w*h>8_000_000:
        return stop("crop_size_limit")
    crop=recognize(raw,material,region)
    if (crop["width"],crop["height"])!=(2*(region[2]-region[0]),2*(region[3]-region[1])):
        return stop("unexpected_crop_geometry")
    en=crop["lines"]
    log["crop"]=[line["text"] for line in en]
    if len(en)!=1:
        return stop("second_transcription_unavailable")
    second="".join(nf(z["text"]) for z in en[0]["words"])
    if not VERSION.fullmatch(second) or first.replace("·",".")!=second.replace("·","."):
        return stop("transcriptions_disagree")
    # Check punctuation on the original raster. Decimal and middle dots are different
    # values. Neither an OCR's chosen glyph nor the declared value resolves them.
    frame=[max(0,int(box[0])-7),max(0,int(box[1])-7),min(w,int(box[2])+7),min(h,int(box[3])+7)]
    shapes=[b for b,_ in glyphs(rows,frame)]
    if len(shapes)!=len(second):
        return stop("glyph_count_unconfirmed")
    letters=[b for b,c in zip(shapes,second) if c.isalnum()]
    floor=sorted(b[3] for b in letters)[len(letters)//2]
    height=max(b[3]-b[1] for b in letters)
    # In a monospaced face a narrow dot may have large side bearings with no space.
    # Only accept that gap if the neighbouring character centres have a regular pitch.
    centers=[(b[0]+b[2])/2 for b in shapes]
    steps=[b-a for a,b in zip(centers,centers[1:])]
    regular_pitch=(len(steps)>=3 and min(steps)>0 and max(steps)<=1.18*min(steps))
    for i,(left,right) in enumerate(zip(shapes,shapes[1:])):
        if right[0]-left[2]>.38*height:
            if not regular_pitch or not any(c in ".·" for c in second[i:i+2]):
                return stop("internal_spacing_unconfirmed")
    symbols=[]
    for c,b in zip(second,shapes):
        if c in ".·":
            if b[3]-b[1]>.35*height or b[2]-b[0]>.45*height:
                return stop("punctuation_shape_unconfirmed")
            rel=(floor-(b[1]+b[3])/2)/height
            if -.05<=rel<=.22:
                c="."
            elif .34<=rel<=.68:
                c="·"
            else:
                return stop("punctuation_height_unconfirmed")
        symbols.append(c)
    value="".join(symbols)
    ref={k:material[k] for k in ("material_id","page_index")}
    line_box=normalize(union([key,box]),w,h)
    log.update(status="confirmed",title=title,title_box=normalize(title_box,w,h),value=value,bbox=line_box)
    return FieldsPage(source={**ref,"bbox":log["title_box"]}, identified=True, first=None, pagination=None,
                      complete=False, entries=[Entry(source={**ref,"bbox":line_box},name="版本",value=value)],
                      basis=f"原图证件标题「{title}」，版本行由全图中文 OCR 与局部二倍 OCR读数及原图字符位置共同确认。")
