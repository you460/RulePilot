"""Refine one frozen visual observation using a source-bound, full-image Windows OCR page.

Pass a normal trace observation {material, sha256, ocr}, or add material_id,
page_index and sha256 directly to the full-image OCR result. Cropped OCR must
never be supplied as original-image OCR. Only bbox changes on success.
"""
import math
import re
import unicodedata


FIELDS = {
    "model": re.compile(r"^型\s*号(?:\s*:\s*|\s+|$)"),
    "document_version": re.compile(r"^版\s*本(?:\s*:\s*|\s+|$)"),
}


def _text(s):
    return unicodedata.normalize("NFKC", s).strip()


def _rows(page):
    width, height = page["width"], page["height"]
    if any(type(n) is not int or n <= 0 for n in (width, height)):
        raise ValueError
    fragments = []
    for line in page["lines"]:
        words = []
        for word in line["words"]:
            x, y, w, h = word["rect"]
            if not all(type(n) in (int, float) and math.isfinite(n) for n in (x,y,w,h)):
                raise ValueError
            if not (0 <= x < x+w <= width and 0 <= y < y+h <= height):
                raise ValueError
            token = _text(word["text"])
            if not token:
                raise ValueError
            words.append((token, x, y, x+w, y+h))
        if not words:
            if line["text"].strip():
                raise ValueError
            continue
        # Windows inserts spaces between words. Check that the boxed words
        # account for the entire transcription, including punctuation.
        if "".join(_text(line["text"]).split()) != "".join("".join(w[0].split()) for w in words):
            raise ValueError
        fragments.append((min(w[2] for w in words),max(w[4] for w in words),words))

    groups = []
    for top,bottom,words in sorted(fragments,key=lambda f:f[0]):
        compatible = [group for group in groups if all(
            min(bottom,b)-max(top,t) >= 0.5*min(bottom-top,b-t) for t,b,_ in group)]
        if len(compatible)>1:
            raise ValueError
        if compatible:
            compatible[0].append((top,bottom,words))
        else:
            groups.append([(top,bottom,words)])
    for group in groups:
        yield sorted((word for _,_,words in group for word in words), key=lambda w:w[1])


def _line_value(words, start):
    """Reconstruct word boundaries from original ink spacing, preserving punctuation."""
    offset, prior, value = 0, None, ""
    for word in words:
        token = word[0]
        end = offset+len(token)
        if end > start:
            part = token[max(0,start-offset):]
            if prior is not None:
                gap = word[1]-prior[3]
                size = max(prior[4]-prior[2],word[4]-word[2])
                if 0 <= gap <= size*0.20:
                    pass
                elif size*0.40 <= gap <= size*0.70:
                    value += " "
                else:
                    return None
            value += part
            prior = word
        offset = end+1
    return value


def refine(evidence, ocr):
    """Return (evidence, reason). Inputs are never mutated."""
    if evidence.get("status") != "readable":
        return evidence, "not_readable"
    label = FIELDS.get(evidence.get("field"))
    if not label:
        return evidence, "unsupported_field"
    value = evidence.get("value")
    if not isinstance(value,str) or not _text(value):
        return evidence, "missing_value"
    if not isinstance(ocr,dict):
        return evidence, "ocr_unbound"
    material = ocr.get("material",ocr)
    digest = evidence.get("sha256")
    if (not isinstance(material,dict) or not isinstance(digest,str) or
        not re.fullmatch("[0-9a-f]{64}",digest) or digest != ocr.get("sha256") or
        not isinstance(evidence.get("material_id"),str) or not evidence["material_id"] or
        type(evidence.get("page_index")) is not int or type(material.get("page_index")) is not int or
        any(material.get(k)!=evidence[k] for k in ("material_id","page_index"))):
        return evidence, "ocr_unbound"

    page = ocr.get("ocr",ocr)
    candidates = []
    field_name = "型号" if evidence["field"]=="model" else "版本"
    try:
        for words in _rows(page):
            raw = " ".join(w[0] for w in words)
            match = label.match(raw)
            # A second labelled cell is a competing candidate even when it
            # shares the row or its transcription disagrees with the model.
            if re.search(r"\s*".join(field_name)+r"\s*:",raw[match.end():] if match else raw):
                return evidence, "competing_fields"
            if match:
                candidates.append((_line_value(words,match.end()),words))
    except (KeyError,TypeError,ValueError,AttributeError,OverflowError):
        return evidence, "invalid_ocr_geometry"
    if len(candidates)!=1:
        return evidence, "competing_fields" if candidates else "no_labelled_row"
    reading, words = candidates[0]
    if reading != _text(value):
        return evidence, "ocr_value_conflict"
    width,height = page["width"],page["height"]
    bbox = [min(w[1] for w in words)/width,min(w[2] for w in words)/height,
            max(w[3] for w in words)/width,max(w[4] for w in words)/height]
    coarse = evidence.get("bbox")
    if (not isinstance(coarse,(list,tuple)) or len(coarse)!=4 or
        not all(type(n) in (int,float) and math.isfinite(n) and 0<=n<=1 for n in coarse) or
        any(max(coarse[i],bbox[i]) >= min(coarse[i+2],bbox[i+2]) for i in (0,1))):
        return evidence, "original_region_unconfirmed"
    return {**evidence,"bbox":bbox}, "unique_ocr_field_row"
