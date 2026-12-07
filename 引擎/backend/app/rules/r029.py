from .f05_shapes import evaluate_views

QUOTE = "包装正面须恰好出现三个未作废的实心星形标志。两枚或四枚均不符合；主面未完整展示时不能认定数量满足。"


def classify(page):
    if not page.complete:
        return "ambiguous", "star_scope_unconfirmed", "主面范围、图形或关联作废状态无法完整核查。"
    count = sum(i.kind == "star" for i in page.icons)
    reason = f"该完整正面可定位 {count} 个未作废的实心星形标志。"
    return ("pass","three_active_stars",reason) if count == 3 else ("reject","active_star_count",reason)


def evaluate(task, facts):
    return evaluate_views(task,facts,"R029",QUOTE,classify)


def readiness():
    if evaluate(dict(rule_id="R029",rule_version="3.0",metadata={},materials=[]),[])["label"] != "ambiguous":
        raise ValueError("R029 probe failed")
