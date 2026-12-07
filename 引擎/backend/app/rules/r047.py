from .f08_fields import evaluate_fields

QUOTE="证明文件“版本”须与 required_document_version 完全一致。版本高低不自动代表可替代，不允许用更新版本自行覆盖指定版本。"


def evaluate(task,facts):
    return evaluate_fields("R047",QUOTE,task,facts)


def readiness():
    task=dict(rule_id="R047",rule_version="3.0",metadata={},materials=[])
    if evaluate(task,[])["label"]!="ambiguous":
        raise ValueError("R047 readiness failed")
