from .f04_faces import decide


def evaluate(task, facts):
    return decide("R019", task, facts)


def readiness():
    task = dict(rule_id="R019", rule_version="3.0", metadata={}, materials=[])
    if evaluate(task, [])["label"] != "ambiguous":
        raise ValueError("R019 readiness failed")
