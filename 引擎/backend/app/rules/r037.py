from .f07_units import evaluate_units

QUOTE = "包装容量与 declared_capacity_ml 须一致，允许 1 L 等于 1000 mL 的换算，不允许其他单位或额外误差。"


def evaluate(task,facts):
    return evaluate_units("R037",QUOTE,task,facts)


def readiness():
    task=dict(rule_id="R037",rule_version="3.0",metadata={},materials=[])
    if evaluate(task,[])["label"]!="ambiguous":
        raise ValueError("R037 readiness failed")
