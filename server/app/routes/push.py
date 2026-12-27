"""Timers of the web page that also ring when it's closed, and its evening reminders (see push.py)."""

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


class Evening(BaseModel):
    at: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    zone: str = Field(max_length=60, pattern=r"^[A-Za-z][\w+\-/]*$")
    subscription: dict


class Endpoint(BaseModel):
    endpoint: str = Field(max_length=2000)


@router.put("/evening")
def set_evening(body: Evening, user=Depends(auth.current_user)):
    """Tell this browser in the evening when something has to be done for tomorrow's meals."""
    try:
        push.set_evening(user["id"], body.at, body.zone, body.subscription)
    except push.PushProblem as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"at": body.at}


@router.post("/evening/now")
def evening_now(body: Endpoint, user=Depends(auth.current_user)):
    """The time set for this browser, or null."""
    return {"at": push.evening_of(user["id"], body.endpoint)}


@router.post("/evening/stop")
def stop_evening(body: Endpoint, user=Depends(auth.current_user)):
    push.stop_evening(user["id"], body.endpoint)
    return {"ok": True}
