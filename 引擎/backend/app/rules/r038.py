from .f07_units import evaluate_units

QUOTE = "包装同时给出的净重和总重须为正数，且净重不大于总重。仅允许 g 与 kg 按 1000 倍换算。"


def evaluate(task,facts):
    return evaluate_units("R038",QUOTE,task,facts)


def readiness():
    task=dict(rule_id="R038",rule_version="3.0",metadata={},materials=[])
    if evaluate(task,[])["label"]!="ambiguous":
        raise ValueError("R038 readiness failed")
