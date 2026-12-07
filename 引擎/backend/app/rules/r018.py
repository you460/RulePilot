"""R018 v3.0 verifies two nonempty name fields on bilingual packaging."""
from typing import Literal

from app.rules.b001_facts import Source, StrictModel

QUOTE = "标为双语版的包装须同时提供“产品名称”和“Product Name”两个非空字段。"
EDITIONS = {"中文": "中文版", "英文": "英文版", "双语": "双语版"}


class NameField(StrictModel):
    name: Literal["产品名称", "Product Name"]
    state: Literal["nonempty", "empty", "absent", "occluded", "unknown"]
    source: Source
    basis: str


class BilingualPage(StrictModel):
    source: Source
    editions: list[str]
    fields: list[NameField]
    localized: bool


def evaluate(task, pages):
    if (task["rule_id"], task["rule_version"]) != ("R018", "3.0"):
        raise ValueError("unsupported rule")
    members = {(m["material_id"], m["page_index"]) for m in task["materials"]}
    mode = task["metadata"].get("language_mode")
    if mode is None and task["metadata"].get("edition") in ("中文版", "英文版", "双语版"):
        mode = task["metadata"]["edition"][:-1]
    evidence = []
    labels = []
    seen = set()
    for page in pages:
        key = page.source.material_id, page.source.page_index
        if key not in members or {f.name for f in page.fields} != {"产品名称", "Product Name"} or len(page.fields) != 2:
            raise ValueError("invalid bilingual page")
        seen.update(page.editions)
        for field in page.fields:
            if (field.source.material_id, field.source.page_index) != key:
                raise ValueError("field outside source page")
            evidence.append(dict(field.source.model_dump(exclude_none=True),
                                 fact=f"{field.name}：{field.basis}", rule_quote=QUOTE))
        if page.localized:
            states = {f.state for f in page.fields}
            labels.append("reject" if states & {"empty", "absent"} else
                          "pass" if states == {"nonempty"} else "ambiguous")

    def result(label, app, code, reason):
        return dict(label=label, applicability=app, reason_code=code, reason=reason, evidence=evidence)

    if mode not in ("中文", "英文", "双语"):
        return result("ambiguous", "unknown", "language_mode_unknown", "缺少可信的语言版本申报。")
    if seen and seen != {EDITIONS[mode]}:
        return result("ambiguous", "unknown", "language_mode_conflict", "包装版别与申报不一致。")
    if mode != "双语":
        return result("pass", "not_applicable", "rule_not_applicable", "明确申报为单语包装。")
    if "reject" in labels:
        return result("reject", "applicable", "bilingual_field_missing", "已定位包装标签，至少一个必需名称栏缺失或为空。")
    if labels and all(label == "pass" for label in labels):
        return result("pass", "applicable", "bilingual_fields_present", "同一标签上的两个名称栏均有非空文字。")
    return result("ambiguous", "applicable", "bilingual_fields_unconfirmed", "现有包装标签证据不足以确认两个名称栏。")


def readiness():
    task = dict(rule_id="R018", rule_version="3.0", metadata={"language_mode": "英文"}, materials=[])
    if evaluate(task, [])["reason_code"] != "rule_not_applicable":
        raise ValueError("language-mode readiness")
