"""Serve two precomputed synthetic comparisons; no references are needed at request time."""
import json
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException

from app.api.builds import local_workbench

router = APIRouter(prefix="/result-comparisons", dependencies=[Depends(local_workbench)])
VIEWS = Path(__file__).resolve().parents[3] / "evaluation/comparisons/views.json"


@router.get("/{example}")
def comparison(example: Literal["paired", "incomplete"]):
    try:
        return json.loads(VIEWS.read_bytes())[example]
    except (OSError, KeyError, ValueError) as exc:
        raise HTTPException(503, "预生成的合成对比报告不可用") from exc
