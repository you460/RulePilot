from pathlib import Path
import sys
from uuid import uuid4
import pytest
from fastapi import HTTPException
from pydantic import ValidationError

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from app.api import plugin_batches as api


@pytest.mark.parametrize("extra", [{"dataset":"elsewhere"},{"references":"other"},{"plugin":"arbitrary:func"},
                                   {"quality":"false"},{"command":"test"}])
def test_only_checkbox_choices(extra):
    with pytest.raises(ValidationError):
        api.Choices.model_validate({"quality":True,"evidence":False,**extra})


def test_no_batch_on_bad_dataset(monkeypatch,tmp_path):
    monkeypatch.setattr(api,"DATA",tmp_path)
    monkeypatch.setattr(api,"RUNS",tmp_path/"runs")
    with pytest.raises(HTTPException) as err:
        api.submit(api.Choices(quality=True,evidence=True))
    assert err.value.status_code==409 and not api.RUNS.exists()


def test_unknown_batch(monkeypatch,tmp_path):
    monkeypatch.setattr(api,"RUNS",tmp_path)
    with pytest.raises(HTTPException) as err:
        api.detail(uuid4())
    assert err.value.status_code==404
