"""R007/R008 v3.0. Input is a validated task and observations of its target field.

A complete observation covers the entire readable target (empty models means
confirmed absence). Incomplete observations contain only fully legible models.
Views must describe the same task target. Never join cropped lists to infer
completeness. Material access failures belong to the caller's execution path.
"""
from typing import Literal

from pydantic import model_validator

from .b001_facts import Source, StrictModel
from .b001_normalization import normalize_model


QUOTES = {
    "R007": "包装中标为“型号”的字段须与 declared_model 按总则型号规则一致。"
            "完整型号区域内明确缺失或不一致判为 reject；读不清判为 ambiguous。",
    "R008": "套装外包装列出的组件型号集合须等于 declared_component_models，重复出现不增加覆盖。"
            "缺少或多出任何型号判为 reject；列表不完整可见时判为 ambiguous。",
}
TARGETS = {"R007": "包装型号", "R008": "套装外包装组件型号列表"}


class Observation(StrictModel):
    source: Source
    target: Literal["包装型号", "套装外包装组件型号列表", "其他内容", "对象未确认"]
    visibility: Literal["complete", "partial", "unreadable", "unknown"]
    models: list[str]

    @model_validator(mode="after")
    def check_readings(self):
        if any(not normalize_model(model) for model in self.models):
            raise ValueError("a reading must contain an identifiable model")
        if self.visibility in {"unknown", "unreadable"} and self.models:
            raise ValueError("illegible fields cannot supply model readings")
        if self.target == "包装型号" and len(self.models) > 1:
            raise ValueError("one observation describes one labelled model")
        return self


def _has_model(value):
    return isinstance(value, str) and bool(normalize_model(value))


def evaluate(task: dict, observations: list[Observation]) -> dict:
    """Return applicability, label, reason_code, reason and protocol evidence.

    Caller validates the official task, binds extracted facts to this unit,
    adds execution/trace/artifact fields and validates the assembled output.
    """
    rule = task["rule_id"]
    if rule not in QUOTES or task["rule_version"] != "3.0":
        raise ValueError("unsupported F02 rule or version")
    pages = {(m["material_id"], m["page_index"]): m["role"] for m in task["materials"]}
    meta = task["metadata"]
    evidence = []
    complete = []
    partial_models = set()
    for obs in observations:
        src = obs.source
        role = pages.get((src.material_id, src.page_index))
        if role is None:
            raise ValueError("observation outside task materials/pages")
        fact = f"材料角色 {role}，可见对象 {obs.target}，检查范围 {obs.visibility}，完整可读型号 {obs.models!r}。"
        item = src.model_dump(exclude_none=True) | {"fact": fact, "rule_quote": QUOTES[rule]}
        if item not in evidence:
            evidence.append(item)
        # The role describes expected use. The extractor identifies the actual
        # carrier and field from the page, including in supplementary views.
        if obs.target == TARGETS[rule]:
            if obs.visibility == "complete":
                complete.append({normalize_model(v) for v in obs.models})
            elif obs.visibility == "partial":
                partial_models.update(normalize_model(v) for v in obs.models)

    def result(label, code, reason, applicability="applicable"):
        return dict(label=label, reason_code=code, reason=reason,
                    applicability=applicability, evidence=evidence)

    if len(evidence) > 1000:
        raise ValueError("evidence exceeds output protocol limit")

    if rule == "R008":
        declaration = meta.get("declared_component_models")
        # In an R008 unit the component-model declaration identifies its bundle
        # context. Pack counts alone do not establish (or disprove) a bundle.
        if not isinstance(declaration, list) and not _has_model(meta.get("declared_bundle_model")):
            return result("ambiguous", "bundle_context_unknown",
                          "申报未提供组件型号清单或套装整体型号，无法确认套装条件。", "unknown")

    if pages and not evidence:
        raise ValueError("material inspection facts required for a visual decision")
    if not complete:
        return result("ambiguous", "target_not_fully_readable",
                      f"未取得可确认的完整{TARGETS[rule]}区域。")

    if rule == "R007":
        if any(not models for models in complete):
            return result("reject", "package_model_absent", "完整清晰的包装型号区域内明确缺少型号。")
        declaration = meta.get("declared_model")
        if not _has_model(declaration):
            return result("ambiguous", "declared_model_unknown", "缺少可比较的 declared_model。")
        expected = {normalize_model(declaration)}
    else:
        if not isinstance(declaration, list) or not all(_has_model(v) for v in declaration):
            return result("ambiguous", "component_declaration_unknown",
                          "已知套装，但 declared_component_models 缺失或含未确定型号。")
        expected = {normalize_model(v) for v in declaration}

    for actual in complete:
        if actual != expected:
            if rule == "R007":
                return result("reject", "package_model_mismatch",
                              f"包装型号与 declared_model={declaration!r} 规范化后不一致。")
            return result("reject", "component_set_mismatch",
                          f"与申报集合比较，规范化后缺少 {sorted(expected - actual)!r}，"
                          f"多出 {sorted(actual - expected)!r}。")
    if partial_models - expected:
        return result("ambiguous", "inconsistent_views", "局部视图的可读型号与完整视图冲突。")
    return result("pass", "models_match", f"{TARGETS[rule]}与申报 {declaration!r} 规范化后一致。")
