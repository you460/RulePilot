from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app import product_releases
from app.api.builds import local_workbench


router = APIRouter(prefix="/releases", dependencies=[Depends(local_workbench)])


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: Literal["baseline", "candidate"]
    revision: int = Field(ge=0)


@router.get("")
def releases():
    return {"items": product_releases.list_releases()}


@router.post("/{release_id}/select")
def select(release_id: str, body: Selection):
    try:
        return product_releases.select(release_id, body.target, body.revision)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except (OSError, ValueError) as exc:
        raise HTTPException(409, str(exc)) from exc

