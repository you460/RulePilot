import unicodedata

from .f05_shapes import evaluate_views, result

QUOTE = "申报使用“圆标”的包装须展示一个闭合空心圆，圆内不得有文字。实心圆或明显未闭合圆弧不符合；遮挡无法确认判为 ambiguous。"


def classify(page):
    if any(i.kind == "ring" for i in page.icons):
        return "pass", "clear_ring", "可定位闭合且内部空白的圆标。"
    if page.complete:
        return "reject", "required_ring_missing", "完整检查区域内未见合格的空心圆标。"
    return "ambiguous", "circle_unconfirmed", "圆标或其内部受遮挡或无法确认。"


def condition(metadata):
    scene = metadata.get("scenario") if isinstance(metadata, dict) else None
    value = scene.get("declared_mark_type") if isinstance(scene, dict) else None
    value = unicodedata.normalize("NFKC", value).strip() if isinstance(value,str) else ""
    if value in {"", "unknown", "未知"}:
        return result("ambiguous","mark_declaration_unknown","缺少明确的标志类型申报。",[],"unknown")
    if value != "圆标":
        return result("pass","rule_not_applicable","申报使用其他类型标志。",[],"not_applicable")
    return None


def evaluate(task, facts):
    if (task["rule_id"], task["rule_version"]) != ("R025","3.0"):
        raise ValueError("unsupported rule")
    decision = condition(task["metadata"])
    if decision is not None:
        return decision
    return evaluate_views(task,facts,"R025",QUOTE,classify)


def readiness():
    task = dict(rule_id="R025",rule_version="3.0",metadata={},materials=[])
    if evaluate(task,[])["applicability"] != "unknown":
        raise ValueError("R025 probe failed")
