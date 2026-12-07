from .f06_warn import evaluate_warning

QUOTE = "同一包装若出现“仅供室内使用”，不得同时出现“适合室外长期放置”。两句均明确可见即判为 reject，不以字号大小决定优先级。"


def evaluate(task,facts):
    return evaluate_warning("R032",QUOTE,task,facts)


def readiness():
    task=dict(rule_id="R032",rule_version="3.0",materials=[])
    if evaluate(task,[])["label"] != "ambiguous":
        raise ValueError("R032 readiness failed")
