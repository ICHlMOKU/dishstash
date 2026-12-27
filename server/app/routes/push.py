"""Timers of the web page that also ring when it's closed (see push.py)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import auth, push

router = APIRouter(prefix="/api/push")


@router.get("/key")
def key(user=Depends(auth.current_user)):
    return {"key": push.public_key()}


class Timer(BaseModel):
    key: str = Field(pattern=r"^[\w-]{1,40}$")
    label: str = Field(max_length=300)
    seconds: float = Field(gt=0, le=24 * 3600)
    place: str = Field("/", max_length=200, pattern=r"^/(?:[\w?=-][\w/?=-]*)?$")  # the page to open, on this server only
    subscription: dict


@router.post("/timers")
def add(body: Timer, user=Depends(auth.current_user)):
    try:
        push.add_timer(user["id"], body.key, body.label, body.seconds, body.place, body.subscription)
    except push.PushProblem as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True}


@router.delete("/timers/{key}")
def stop(key: str, user=Depends(auth.current_user)):
    push.stop_timer(user["id"], key)
    return {"ok": True}
