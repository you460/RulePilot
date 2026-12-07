from .f09_identity import evaluate_identity

QUOTE="两份均未作废且材料编号相同的证明文件，如果联系方名称不同，应判为 ambiguous 并指出冲突，不自行选择最新上传文件。"


def evaluate(task,facts):
    return evaluate_identity("R054",QUOTE,task,facts)


def readiness():
    task=dict(rule_id="R054",rule_version="3.0",metadata={},materials=[])
    if evaluate(task,[])["label"]!="ambiguous":
        raise ValueError("R054 readiness failed")
