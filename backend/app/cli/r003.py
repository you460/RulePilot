"""Read the printed page label twice and retain its area on the material."""
import re
import unicodedata

from app.rules.r003 import CertificatePage
from .b001_extract import lines_by_row, normalize, pixel_rows, pixels, recognize
from .certificate_pages import PAGE_AND_TOTAL, certificate_title
from .r035 import opaque_patch


def compact(text):
    return "".join(unicodedata.normalize("NFKC", text).split())


def page_value(text):
    pair = PAGE_AND_TOTAL.fullmatch(text)
    if pair:
        return int(pair[1]), int(pair[2])
    solo = re.fullmatch(r"第([0-9]+)页", text)
    return (int(solo[1]), None) if solo else None


def inspect_page(data, material, log):
    source = {k: material[k] for k in ("material_id", "page_index")}
    if material["role"] != "certificate_pages":
        return CertificatePage(source=source, identified=False, basis="非证明材料")
    ocr = recognize(data, material)
    log["ocr"] = ocr
    lines = list(lines_by_row(ocr))
    identified = any(certificate_title(compact(raw)) for raw, _ in lines)
    candidates = [(raw, box) for raw, box in lines if "第" in raw or "共" in raw]
    if not identified or len(candidates) != 1:
        return CertificatePage(source=source, identified=identified, basis="未确认唯一的页码栏或证明标题")
    raw, box = candidates[0]
    w, h = ocr["width"], ocr["height"]
    l,t,r,b = pixels(box,w,h)
    margin = max(6, (b-t)//2)
    region = [max(0,l-margin), max(0,t-margin), min(w,r+margin), min(h,b+margin)]
    log["page_region_px"] = region
    patch = opaque_patch(pixel_rows(ocr), region)
    source["bbox"] = normalize(patch or region,w,h)
    value = page_value(compact(raw))
    if patch or not value:
        return CertificatePage(source=source, identified=True, raw=raw, basis="页号遮挡或格式无法完整核对")
    crop = recognize(data, material, region)
    if not crop["lines"]:
        # Short isolated labels may yield no tokens in a tightly cropped OCR
        # window. Keep the same row and require the entire second read to agree.
        log["empty_crop_px"] = region
        region = [0, max(0, t-2*margin), w, min(h, b+2*margin)]
        crop = recognize(data, material, region)
    log["crop_region_px"] = region
    log["page_crop_ocr"] = crop
    reads = [page_value(compact(text)) for text, _ in lines_by_row(crop)]
    if reads != [value]:
        return CertificatePage(source=source, identified=True, raw=raw, basis="整页与区域复读未能确认同一页号")
    return CertificatePage(source=source, identified=True, number=value[0], total=value[1],
                           raw=raw, basis="证明标题及印刷页码已定位，整页和局部读数一致")
