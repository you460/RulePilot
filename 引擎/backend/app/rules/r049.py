from .f09_identity import evaluate_identity

QUOTE="包装、证明首页和商品申报的材料编号须三方一致。仅任意两方一致不能满足本条。"


def evaluate(task,facts):
    return evaluate_identity("R049",QUOTE,task,facts)


def readiness():
    task=dict(rule_id="R049",rule_version="3.0",metadata={},materials=[])
    if evaluate(task,[])["label"]!="ambiguous":
        raise ValueError("R049 readiness failed")
