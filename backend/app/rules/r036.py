from .f06_warn import evaluate_warning

QUOTE = "需要“请勿倒置”的包装，不能仅显示“请倒置”或“倒置”。明确缺少否定词判为 reject；否定词被遮挡导致无法辨认判为 ambiguous。"


def evaluate(task,facts):
    return evaluate_warning("R036",QUOTE,task,facts)


def readiness():
    task=dict(rule_id="R036",rule_version="3.0",materials=[])
    if evaluate(task,[])["label"] != "ambiguous":
        raise ValueError("R036 readiness failed")
