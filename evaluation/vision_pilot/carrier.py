"""Conservative single-page R007 carrier correction on bound full-image OCR.

Return (evidence, explanation). Only the carrier can change. The explanation
contains the observed title and normalized title/field boxes on correction.
Caller owns the association between the original image bytes and OCR.
"""
import math
import re
import unicodedata


BODY = re.compile(r"(?:产品本体|商品本体|设备本体|本体|机身|设备|产品本体上的)铭牌")
CERT = re.compile(r"(?:产品|商品|制造|部件|配件|零件|材料|质量|检验|检测|出厂)?(?:证明文件|合格证书|合格证)")
PACKAGE = re.compile(r"包装|外箱|盒面|箱面|外盒|封套")
QUOTED = re.compile(r"竞品|对照|参照|对比|示例|样例|示意|样张|参考|举例|例如|说明书|非本品|展示图|比较|仿制|样本")
MODEL = re.compile(r"^型\s*号(?:\s*:\s*|\s+|$)(.*)$")


def _read_lines(page):
    width,height = page["width"],page["height"]
    if any(type(n) is not int or n<=0 for n in (width,height)):
        raise ValueError
    for line in page["lines"]:
        text = unicodedata.normalize("NFKC",line["text"]).strip()
        parts,boxes = [],[]
        for word in line["words"]:
            x,y,w,h = word["rect"]
            if not all(type(n) in (int,float) and math.isfinite(n) for n in (x,y,w,h)):
                raise ValueError
            if not (0<=x<x+w<=width and 0<=y<y+h<=height):
                raise ValueError
            parts.append(unicodedata.normalize("NFKC",word["text"]))
            boxes.append((x/width,y/height,(x+w)/width,(y+h)/height))
        if not text and not boxes:
            continue
        if not boxes or "".join(text.split())!="".join("".join(parts).split()):
            raise ValueError
        yield text, [min(b[0] for b in boxes),min(b[1] for b in boxes),
                     max(b[2] for b in boxes),max(b[3] for b in boxes)]


def _overlap(a,b):
    return all(min(a[i+2],b[i+2])>max(a[i],b[i]) for i in (0,1))


def resolve(evidence, material, ocr):
    """Accept the OCR envelope {material,sha256,ocr} or an identity-bound OCR page."""
    if (evidence.get("field"),evidence.get("status"),evidence.get("carrier"))!=("model","readable","outer_package"):
        return evidence,"无需裁定可读包装型号的载体。"
    value=evidence.get("value")
    coarse=evidence.get("bbox")
    if not isinstance(value,str) or not value.strip() or not isinstance(coarse,(tuple,list)) or len(coarse)!=4:
        return evidence,"缺少可读型号或原始引用。"
    if not all(type(n) in (int,float) and math.isfinite(n) for n in coarse) or not (
            0<=coarse[0]<coarse[2]<=1 and 0<=coarse[1]<coarse[3]<=1):
        return evidence,"原始引用范围无效。"
    bound=ocr.get("material",ocr) if isinstance(ocr,dict) else None
    digest=evidence.get("sha256")
    if (not isinstance(bound,dict) or not isinstance(material,dict) or
        not isinstance(digest,str) or not re.fullmatch("[0-9a-f]{64}",digest) or digest!=ocr.get("sha256") or
        not isinstance(evidence.get("material_id"),str) or not evidence["material_id"] or
        any(type(obj.get("page_index")) is not int for obj in (evidence,material,bound)) or
        any(evidence[key]!=obj.get(key) for obj in (material,bound) for key in ("material_id","page_index")) or
        ("role" in bound and bound["role"]!=material.get("role")) or
        any("sha256" in obj and obj["sha256"]!=digest for obj in (material,bound))):
        return evidence,"材料、页码、图像摘要或材料角色无法绑定。"
    try:
        lines=list(_read_lines(ocr.get("ocr",ocr)))
    except (TypeError,ValueError,KeyError,AttributeError,OverflowError):
        return evidence,"原图 OCR 的文字与词框无法核对。"
    compact=["".join(text.split()) for text,_ in lines]
    if any(PACKAGE.search(s) or QUOTED.search(s) for s in compact):
        return evidence,"可见包装、引用或对照语境，保留原载体。"
    titles=[]
    for (text,box),s in zip(lines,compact):
        heading=s.lstrip("·•。")
        if BODY.fullmatch(heading):
            titles.append(("product_photos",text,box))
        if CERT.fullmatch(heading):
            titles.append(("certificate_pages",text,box))
    if len(titles)!=1 or titles[0][0]!=material.get("role"):
        return evidence,"缺少与材料相符的唯一独立载体标题。"
    _,title,t=titles[0]
    keys=[(match[1].strip(),box) for text,box in lines if (match:=MODEL.fullmatch(text))]
    if len(keys)!=1 or sum(s.count("型号") for s in compact)!=1:
        return evidence,"型号行未唯一绑定。"
    read,key=keys[0]
    value=unicodedata.normalize("NFKC",value).strip()
    standalones=[box for text,box in lines if text==value]
    if read==value and not standalones:
        field=key
    elif not read and len(standalones)==1:
        v=standalones[0]
        overlap_y=min(key[3],v[3])-max(key[1],v[1])
        if (overlap_y < .35*min(key[3]-key[1],v[3]-v[1]) or
                not -.015 <= v[0]-key[2] <= .30 or not _overlap(coarse,v)):
            return evidence,"型号键与独立数值行缺少同栏同行证据。"
        field=[min(key[0],v[0]),min(key[1],v[1]),max(key[2],v[2]),max(key[3],v[3])]
    else:
        return evidence,"型号转录与唯一可见字段未相互印证。"
    # A title must lead this field in the same column, at a modest physical
    # distance. A title in another panel cannot invalidate packaging evidence.
    if (not _overlap(coarse,field) or not -.015<=field[1]-t[3]<=.25 or
            min(t[2],field[2])<=max(t[0],field[0]) or
            any(t[3]<b[1] and b[3]<field[1] and _overlap([field[0],t[3],field[2],field[1]],b)
                for _,b in lines)):
        return evidence,"标题与型号不在可确认的同一区域内。"
    return {**evidence,"carrier":"other"}, (
        f"同页独立标题「{title}」{t} 与唯一型号「{value}」{field} 位于同栏，"
        f"材料角色 {material['role']} 与标题一致。")
