from .f06_warn import evaluate_warning

QUOTE = "包装须完整出现“仅供练习使用”六个汉字，允许字符间换行，不允许缺字、同音替换或只写“练习用”。"


def evaluate(task,facts):
    return evaluate_warning("R031",QUOTE,task,facts)


def readiness():
    task=dict(rule_id="R031",rule_version="3.0",materials=[])
    if evaluate(task,[])["label"] != "ambiguous":
        raise ValueError("R031 readiness failed")
