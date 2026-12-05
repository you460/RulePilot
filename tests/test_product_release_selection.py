import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app import product_releases as releases


def test_guarded_selection_survives_reopen_and_rejects_stale_actions(tmp_path, monkeypatch):
    monkeypatch.setattr(releases, "INDEX", tmp_path / "db/index.sqlite")
    seen = []
    monkeypatch.setattr(releases, "check_reference", lambda entry: seen.append(entry["root"]))
    base, candidate = {"root":"base"}, {"root":"candidate"}
    gate = {"eligible":False}
    with releases.registry() as db:
        db.execute("INSERT INTO releases VALUES(?,?,?,?,?,?)",
                   ("pair",json.dumps(base),json.dumps(candidate),json.dumps(gate),"baseline",0))
    with pytest.raises(ValueError, match="门槛"):
        releases.select("pair","candidate",0)
    assert releases.list_releases()[0]["active"] == "baseline"
    with releases.registry() as db:
        db.execute("UPDATE releases SET gate=?", (json.dumps({"eligible":True}),))
    assert releases.select("pair","candidate",0)["revision"] == 1
    with pytest.raises(ValueError, match="已更新"):
        releases.select("pair","baseline",0)
    assert releases.list_releases()[0]["active"] == "candidate"
    assert releases.select("pair","baseline",1)["revision"] == 2
    assert seen == ["candidate","base"]

