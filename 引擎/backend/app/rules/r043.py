from .f08_fields import evaluate_fields

QUOTE="证明文件首页须有非空“材料编号”字段。不能用文件名、二维码或页脚流水号替代首页字段。"


def evaluate(task,facts):
    return evaluate_fields("R043",QUOTE,task,facts)


def readiness():
    task=dict(rule_id="R043",rule_version="3.0",metadata={},materials=[])
    if evaluate(task,[])["label"]!="ambiguous":
        raise ValueError("R043 readiness failed")
