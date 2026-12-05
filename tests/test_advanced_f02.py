"""Synthetic rule units, without OCR or evaluation-set fixtures."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.protocol.validation import validate_semantics
from app.rules.advanced_f02 import Observation, evaluate


def unit(rule, metadata):
    return dict(audit_unit_id="fixture-unit", sample_id="fixture-sample", rule_id=rule,
                rule_version="3.0", review_date="2026-01-01", metadata=metadata,
                materials=[dict(material_id="box", page_index=2, role="package_photos",
                                relative_path="fixture.png", media_type="image/png")])


def view(target, models, visibility="complete", *, page=2):
    return Observation(source=dict(material_id="box", page_index=page, bbox=[.1, .2, .9, .8]),
                       target=target, visibility=visibility, models=models)


def check(task, views, label, code, applicability="applicable"):
    decision = evaluate(task, views)
    assert (decision["label"], decision["reason_code"], decision["applicability"]) == (
        label, code, applicability)
    row = {k: task[k] for k in ("audit_unit_id", "rule_id", "rule_version")}
    row.update(decision, execution_status="completed", artifact_version="synthetic",
               trace_id="fixture-trace", latency_ms=0, cost_units=None)
    validate_semantics("output", row, task=task, expected_artifact_version="synthetic")
    if views:
        e = decision["evidence"][0]
        assert (e["material_id"], e["page_index"], e["bbox"]) == ("box", 2, [.1, .2, .9, .8])
        assert views[0].target in e["fact"] and views[0].visibility in e["fact"]
        assert repr(views[0].models) in e["fact"] and e["rule_quote"]
    return decision


@pytest.mark.parametrize("declared,readings,visibility,label,code", [
    ("ＥＤＵ－ ０１", ["edu01"], "complete", "pass", "models_match"),
    ("MO1", ["M01"], "complete", "reject", "package_model_mismatch"),
    ("AI", ["A1"], "complete", "reject", "package_model_mismatch"),
    ("Α1", ["α1"], "complete", "reject", "package_model_mismatch"),
    ("A.1", ["A1"], "complete", "reject", "package_model_mismatch"),
    ("X", [], "complete", "reject", "package_model_absent"),
    (None, [], "complete", "reject", "package_model_absent"),
    ("X", [], "partial", "ambiguous", "target_not_fully_readable"),
    ("X", [], "unreadable", "ambiguous", "target_not_fully_readable"),
    (None, ["X"], "complete", "ambiguous", "declared_model_unknown"),
])
def test_package(declared, readings, visibility, label, code):
    task = unit("R007", {"declared_model": declared})
    check(task, [view("包装型号", readings, visibility)], label, code)


@pytest.mark.parametrize("declared,readings,visibility,label,code", [
    (["Ａ１", "B-2", "B2"], ["b2", "a-1", "a1"], "complete", "pass", "models_match"),
    (["A", "B"], ["A", "A"], "complete", "reject", "component_set_mismatch"),
    (["A"], ["A", "B"], "complete", "reject", "component_set_mismatch"),
    (["A"], [], "complete", "reject", "component_set_mismatch"),
    (["O", "I"], ["0", "1"], "complete", "reject", "component_set_mismatch"),
    (["A"], ["A"], "partial", "ambiguous", "target_not_fully_readable"),
    (["A"], ["EXTRA"], "partial", "ambiguous", "target_not_fully_readable"),
    (["A"], [], "unreadable", "ambiguous", "target_not_fully_readable"),
    ([], [], "complete", "pass", "models_match"),
])
def test_bundle(declared, readings, visibility, label, code):
    task = unit("R008", {"declared_component_models": declared})
    result = check(task, [view("套装外包装组件型号列表", readings, visibility)], label, code)
    if declared == ["O", "I"]:
        assert "缺少 ['i', 'o']" in result["reason"]
        assert "多出 ['0', '1']" in result["reason"]


@pytest.mark.parametrize("meta", [{}, {"declared_component_models": None},
                                  {"scenario": {"is_single_pack": True}}])
def test_no_bundle_declaration(meta):
    check(unit("R008", meta), [], "ambiguous", "bundle_context_unknown", "unknown")


@pytest.mark.parametrize("models", [None, "A", ["A", None]])
def test_bundle_confirmed_but_comparison_unknown(models):
    task = unit("R008", {"declared_bundle_model": "Kit", "declared_component_models": models})
    check(task, [view("套装外包装组件型号列表", ["A"])],
          "ambiguous", "component_declaration_unknown")


def test_wrong_object_or_field_cannot_supply_model():
    task = unit("R007", {"declared_model": "X"})
    for target in ["其他内容", "对象未确认", "套装外包装组件型号列表"]:
        check(task, [view(target, ["X"])], "ambiguous", "target_not_fully_readable")
    task["materials"][0]["role"] = "certificate_pages"
    check(task, [view("其他内容", ["X"])], "ambiguous", "target_not_fully_readable")


def test_same_target_supplement():
    task = unit("R007", {"declared_model": "X"})
    check(task, [view("包装型号", [], "unreadable"), view("包装型号", ["X"])],
          "pass", "models_match")


def test_visible_packaging_field_on_supplementary_view():
    task = unit("R007", {"declared_model": "X"})
    task["materials"][0]["role"] = "supplementary_view"
    check(task, [view("包装型号", ["X"])], "pass", "models_match")


def test_partial_lists_do_not_establish_completeness():
    task = unit("R008", {"declared_component_models": ["A", "B"]})
    check(task, [view("套装外包装组件型号列表", [v], "partial") for v in ["A", "B"]],
          "ambiguous", "target_not_fully_readable")


def test_empty_submission_and_missing_inspection_are_distinct():
    task = unit("R007", {"declared_model": "A"})
    with pytest.raises(ValueError, match="inspection"):
        evaluate(task, [])
    task["materials"] = []
    check(task, [], "ambiguous", "target_not_fully_readable")


def test_wrong_source_and_version_fail():
    task = unit("R007", {"declared_model": "A"})
    with pytest.raises(ValueError, match="outside task"):
        evaluate(task, [view("包装型号", ["A"], page=1)])
    task["rule_version"] = "3.1"
    with pytest.raises(ValueError, match="unsupported"):
        evaluate(task, [])


def test_unreadable_cannot_carry_guessed_models():
    with pytest.raises(ValueError, match="illegible"):
        view("包装型号", ["A"], "unreadable")
