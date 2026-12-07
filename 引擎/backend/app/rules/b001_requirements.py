"""B001 decision parameters shared by the executor and its published SOP."""

APPLICABILITY = (("market", "Q"), ("category", "桌面灯"), ("power_mode", "可充电"))
THRESHOLDS = {"3.0": 100, "3.1": 80}
MATERIAL_NUMBER_PATTERN = r"QLAB-[0-9]{6}"

APPLICABILITY_QUOTES = {
    "rule_not_applicable": "已知条件足以使适用表达式为假时，不因其他无关条件未知而改变已确定的不适用结论。",
    "applicability_unknown": "适用性未知：applicability=unknown，label=ambiguous，并记录缺失条件。",
}
