from .f08_fields import evaluate_fields

QUOTE="证明文件“覆盖型号”须逐项列出完整型号并包含 declared_model。通配符、系列名和“全部型号”不满足要求。"


def evaluate(task,facts):
    return evaluate_fields("R045",QUOTE,task,facts)


def readiness():
    task=dict(rule_id="R045",rule_version="3.0",metadata={},materials=[])
    if evaluate(task,[])["label"]!="ambiguous":
        raise ValueError("R045 readiness failed")
