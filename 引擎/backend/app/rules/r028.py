"""Select the required package dot from the declared colour version."""
from .b001_normalization import normalize_text
from .f05_measure import ColourDot, MeasurePage, cite, pages, result

QUOTE = "声明“蓝版”的包装标识区须包含蓝色圆点，声明“黄版”须包含黄色圆点。黑白照片无法判断颜色时判为 ambiguous。"
REQUIRED = {"蓝版": "blue", "黄版": "yellow"}
NAMES = {"blue": "蓝色", "yellow": "黄色", "other": "其他颜色", "uncertain": "颜色不确定"}


def declared_versions(meta):
    scenario = meta.get("scenario")
    if scenario is not None and not isinstance(scenario, dict):
        return set()
    declarations = [scenario.get("declared_color_version") if isinstance(scenario, dict) else None,
                    meta.get("declared_color_name")]
    if any(v is not None and not isinstance(v, str) for v in declarations):
        return set()
    return {normalize_text(v) for v in declarations if isinstance(v, str) and v.strip()}


def condition(metadata):
    values = declared_versions(metadata)
    if len(values) != 1 or values & {"unknown", "未知"}:
        return result("ambiguous", "version_unknown", "颜色版本声明缺失或有冲突。", [], "unknown")
    version = values.pop()
    if version not in REQUIRED:
        return result("pass", "rule_not_applicable", "声明版本不属于蓝版或黄版。", [], "not_applicable")

    return None


def evaluate(task, facts):
    if (task["rule_id"],task["rule_version"]) != ("R028","3.0"):
        raise ValueError("unsupported rule or version")
    meta = task["metadata"]
    outcome = condition(meta)
    if outcome is not None:
        return outcome
    version, = declared_versions(meta)
    evidence = []
    matched = absent = False
    for material, page in pages(task, facts, "R028"):
        if material["role"] != "package_photos":
            evidence.append(cite(page.source, "材料角色未指定为包装图。", QUOTE))
            continue
        evidence.append(cite(page.panel or page.source, page.basis or "标识区未确认。", QUOTE))
        if meta.get("image_color_mode") == "grayscale" or not page.colour_visible:
            continue
        for dot in page.dots:
            evidence.append(cite(dot.source, f"包装标识区中定位到圆点，{NAMES[dot.colour]}。", QUOTE))
            matched |= dot.colour == REQUIRED[version]
        absent |= page.panel_complete and all(d.colour != "uncertain" for d in page.dots)
    if matched:
        return result("pass", "required_dot_visible", f"{version}标识区有要求的圆点。", evidence)
    if absent:
        return result("reject", "required_dot_absent", f"已完整核实的彩色标识区内缺少{NAMES[REQUIRED[version]]}圆点。", evidence)
    return result("ambiguous", "colour_unconfirmed", "彩色信息、标识区边界或可见范围不足。", evidence)


def readiness():
    material = dict(material_id="probe", page_index=1, role="package_photos")
    src = dict(material_id="probe", page_index=1)
    task = dict(rule_id="R028", rule_version="3.0", materials=[material], metadata=dict(declared_color_name="蓝版"))
    page = MeasurePage(source=src, panel=src, colour_visible=True, panel_complete=True,
                       dots=[ColourDot(source=src, colour="yellow")])
    if evaluate(task, [page])["label"] != "reject":
        raise ValueError("R028 probe failed")
