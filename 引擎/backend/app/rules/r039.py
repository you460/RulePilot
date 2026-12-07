from .f07_units import evaluate_units

QUOTE = "包装声明的可调高度区间须包含 declared_height_cm，区间端点允许等于申报值。只允许 cm 与 mm 按 10 倍换算。"


def evaluate(task,facts):
    return evaluate_units("R039",QUOTE,task,facts)


def readiness():
    task=dict(rule_id="R039",rule_version="3.0",metadata={},materials=[])
    if evaluate(task,[])["label"]!="ambiguous":
        raise ValueError("R039 readiness failed")
