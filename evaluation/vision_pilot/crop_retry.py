"""Experimental two-scale confirmation of a label missed on the full page."""
import math
import re
import unicodedata

from app.cli.b001_extract import ExtractionFailure, recognize

def norm(text):
    return unicodedata.normalize("NFKC", text).strip()

def crop_retry(evidence, page, material, raw, reason):
    # An ambiguous field, a conflicting read, or a missing carrier never enters this retry.
    if reason != "no_labelled_row":
        return evidence, reason
    field = evidence["field"]
    required_role = {"model":"package_photos","document_version":"certificate_pages"}[field]
    if material["role"] != required_role:
        return evidence, "material_role_mismatch"
    value = norm(evidence["value"])
    if sum(norm(line["text"]) == value for line in page["lines"]) != 1:
        return evidence, "full_value_not_unique"
    width, height = page["width"], page["height"]
    if 4*width*height > 8_000_000:
        return evidence, "crop_scale_limit"
    a,b,c,d = evidence["bbox"]
    region = [max(0,math.floor((a-.25)*width)), max(0,math.floor((b-.07)*height)),
              min(width,math.ceil((c+.13)*width)), min(height,math.ceil((d+.07)*height))]
    try:
        window = recognize(raw, material, region)
    except ExtractionFailure:
        return evidence, "crop_ocr_failed"
    left, top, right, bottom = region
    if (window["width"],window["height"]) != (2*(right-left),2*(bottom-top)):
        return evidence, "crop_geometry_unconfirmed"
    # Require exactly the two unambiguous OCR fragments within this window.
    lines = window["lines"]
    if len(lines) != 2:
        return evidence, "crop_pair_unconfirmed"
    title = "型号" if field == "model" else "版本"
    labels = [ln for ln in lines if re.sub(r"\s+", "", norm(ln["text"])) in (title,title+":")]
    values = [ln for ln in lines if norm(ln["text"]) == value]
    if len(labels)!=1 or len(values)!=1 or labels[0] is values[0]:
        return evidence, "crop_pair_unconfirmed"
    def bounds(line):
        rects = [word["rect"] for word in line["words"]]
        if not rects or not all(len(r)==4 and all(math.isfinite(n) for n in r) and
                0<=r[0]<r[0]+r[2]<=window["width"] and 0<=r[1]<r[1]+r[3]<=window["height"] for r in rects):
            return None
        return (min(x for x,y,w,h in rects),min(y for x,y,w,h in rects),
                max(x+w for x,y,w,h in rects),max(y+h for x,y,w,h in rects))
    key, val = bounds(labels[0]), bounds(values[0])
    if key is None or val is None:
        return evidence, "crop_geometry_unconfirmed"
    scale = max(key[3]-key[1],val[3]-val[1])
    if not (0 <= val[0]-key[2] <= 5*scale and abs(val[1]+val[3]-key[1]-key[3]) <= 2*scale):
        return evidence, "crop_alignment_unconfirmed"
    box = [(left+key[0]/2)/width,(top+min(key[1],val[1])/2)/height,
           (left+val[2]/2)/width,(top+max(key[3],val[3])/2)/height]
    if max(a,box[0]) >= min(c,box[2]) or max(b,box[1]) >= min(d,box[3]):
        return evidence, "original_region_unconfirmed"
    return dict(evidence,bbox=box), "confirmed_crop_pair"
