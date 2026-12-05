import json
from prepare import HERE, build_views


def test_registered_views_reproduce_and_match_independent_expectations():
    views=build_views()
    assert views==json.loads((HERE/"views.json").read_bytes())
    full,partial=views["paired"],views["incomplete"]
    assert [(r["id"],r["group"],r["decision_changed"]) for r in full["rows"]]==[
        ("synthetic-0","fixed",True),("synthetic-1","new_error",True),
        ("synthetic-2","unchanged",False),("synthetic-3","unchanged",True)]
    assert [(r["id"],r["issues"]) for r in partial["rows"] if r["group"]=="excluded"]==[
        ("synthetic-1",["candidate/artifact_version_not_executed"]),("synthetic-2",["candidate/missing"]),
        ("synthetic-3",["candidate/duplicate_output"]),("synthetic-extra",["outside_scope"])]
    assert [r["id"] for r in partial["rows"] if r["group"]!="excluded"]==["synthetic-0"]
    for view in views.values():
        assert set(view)=={"scope_count","baseline_versions","candidate_versions","rows"}
        for r in view["rows"]:
            assert set(r)=={"id","baseline","candidate","issues","group","decision_changed"}
            for rec in r["baseline"]+r["candidate"]:
                assert set(rec)=={"rule_id","rule_version","artifact_version","label","applicability"}
