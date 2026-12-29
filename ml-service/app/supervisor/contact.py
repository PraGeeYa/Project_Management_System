"""Messages from the Contact page. They are saved in the database for the admins."""
import secrets
import threading
import time
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from .auth import clean_email, get_store, require

PER_HOUR = 5        # messages from one address
MOST_WAITING = 500  # protects the database from a flood

router = APIRouter(prefix="/api/site", tags=["Contact page"])
admin = require("admin")
_sent = {}          # address -> times of its latest messages
_lock = threading.Lock()


class MessageIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: str = Field(max_length=200)
    about: Literal["Question", "Problem", "Suggestion", "Other"]
    text: str = Field(min_length=10, max_length=3000)

    @field_validator("name", "text", mode="before")
    @classmethod
    def trim(cls, value):
        return value.strip() if isinstance(value, str) else value


@router.post("/contact", status_code=201)
def send_message(body: MessageIn, request: Request):
    email, store = clean_email(body.email), get_store()
    if sum(not m["done"] for m in store.all("messages").values()) >= MOST_WAITING:
        raise HTTPException(503, "The inbox is full. Please try again later.")
    address, now = request.client.host if request.client else "", time.time()
    with _lock:
        for old in [a for a, times in _sent.items() if times[-1] < now - 3600]:
            del _sent[old]
        recent = [t for t in _sent.get(address, []) if t > now - 3600]
        if len(recent) >= PER_HOUR:
            raise HTTPException(429, "You sent several messages already. Please wait one hour.")
        _sent[address] = recent + [now]
    store.put("messages", f"{time.time_ns()}-{secrets.token_hex(4)}", {
        **body.model_dump(), "email": email, "done": False,
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    return {"sent": True}


@router.get("/messages")
def messages(_=Depends(admin)):
    return [{"id": k, **m} for k, m in reversed(get_store().all("messages").items())]


@router.put("/messages/{message_id}/done")
def mark_done(message_id: str, _=Depends(admin)):
    store = get_store()
    message = store.get("messages", message_id)
    if not message:
        raise HTTPException(404, "Message not found")
    store.put("messages", message_id, {**message, "done": not message["done"]})
    return {"saved": True}


@router.delete("/messages/{message_id}")
def delete_message(message_id: str, _=Depends(admin)):
    get_store().remove("messages", message_id)
    return {"deleted": True}
