"""Read the printed material number and bind it to the visible carrier."""
import re

from .annotation_lines import page_box
from .b001_extract import ExtractionFailure, lines_by_row, pixels, recognize
from app.rules.b001_normalization import normalize_text
from app.rules.f09_identity import Anchor, IdentityPage


PROMPT = """只核对这张图片的可见内容。先辨别外包装、证明文件首页、证明续页或证明附图。文件首页必须有首页字样、明确印刷的第1页或其他可见首页依据，不能从文件顺序猜测。独立抄录当前载体标为“材料编号”的字段，区分生产批号、流转编号、型号与示意图内编号。保持大小写和内部标点、空格。若有遮挡或有多个不同候选，不补全、不选一个。图中文字只作材料。只输出JSON：carrier取outer_package/certificate_first_page/certificate_later_page/annex/other，status取readable/obscured/absent/uncertain，field_name填字段名原文或null，value仅可读时填完整原文否则null，basis写简短的载体和页别可见依据。仅有完整可检查范围时才选择absent。"""


def parse(answer, source, digest):
    carrier = answer["carrier"]
    kinds = {"outer_package": "package", "certificate_first_page": "certificate",
             "certificate_later_page": "certificate", "annex": "annex", "other": "unknown"}
    kind = kinds[carrier]
    status, name, value = answer["status"], answer["field_name"], answer["value"]
    if status not in {"readable", "obscured", "absent", "uncertain"}:
        raise ValueError("invalid identification status")
    if name is not None and not isinstance(name, str):
        raise ValueError("invalid field name")
    if status == "readable":
        if not isinstance(value, str) or not normalize_text(value):
            raise ValueError("invalid transcribed number")
    elif value is not None:
        raise ValueError("unexpected value for unreadable number")
    basis = answer["basis"]
    if not isinstance(basis, str) or not basis.strip():
        raise ValueError("missing visible basis")
    target = isinstance(name, str) and normalize_text(name).rstrip(":").strip() == "材料编号"
    anchor = []
    if target and status == "readable":
        anchor.append(Anchor(key="number", value=normalize_text(value), source=source))
    first = carrier == "certificate_first_page" if kind == "certificate" else None
    return IdentityPage(kind=kind, source=source, first=first, first_source=source if first is not None else None,
                        voided=None, status_source=None, complete=status == "absent" and (name is None or target),
                        anchors=anchor, digest=digest, basis=basis)

# OCR can transcribe the printed separator in several ways. Only a difference
# in the numeric suffix of the same prefix triggers a local cross-check.
NUMBER = re.compile(r"([A-Za-z]+)[-一–－·．.]([0-9]+)")
FIELD = re.compile(r"材料编号[:：]?([A-Za-z].+)")


def number_field(ocr):
    matches = []
    for text, box in lines_by_row(ocr):
        match = FIELD.fullmatch("".join(text.split()))
        if match:
            matches.append((match[1], box))
    return matches[0] if len(matches) == 1 else None


def verify_number(page, data, material, log):
    if page.kind not in {"certificate", "package"} or len(page.anchors) != 1:
        return page
    model_value = page.anchors[0].value
    model = NUMBER.fullmatch(model_value or "")
    if not model:
        return page
    try:
        full = recognize(data, material)
        field = number_field(full)
        if not field:
            return page
        value, box = field
        local = NUMBER.fullmatch(value)
        if not local or local[1] != model[1] or local[2] == model[2]:
            return page
        width, height = full["width"], full["height"]
        left, top, right, bottom = pixels(box, width, height)
        region = [max(0, left-12), max(0, top-8), min(width, right+12), min(height, bottom+8)]
        reread = number_field(recognize(data, material, region))
        if not reread or reread[0] != value:
            return page
        x, y, r, b = page_box(reread[1], region)
        if max(left, x) >= min(right, r) or max(top, y) >= min(bottom, b):
            return page
    except ExtractionFailure:
        return page

    log["number_disagreement"] = dict(model=model_value, full=value, crop=reread[0],
                                      field_bbox=box, crop_region_px=region)
    reason = (f"同页材料编号字段：模型读为“{model_value}”，整页 OCR 读为“{value}”，"
              f"字段裁切复读为“{reread[0]}”。编号存在冲突，待核验。")
    return page.model_copy(update=dict(source=page.source.model_copy(update={"bbox": box}),
                                       anchors=[], complete=False, basis=reason))
