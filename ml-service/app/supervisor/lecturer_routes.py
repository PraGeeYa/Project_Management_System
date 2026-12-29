"""The API for the lecturer page.

Until the team's login is ready, the coordinator gives each lecturer a secret
code. A lecturer sees only their own profile, their own teams and the topics to rate.
"""
import secrets

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import ratings
from .routes import SettingsIn, current, outside_work

router = APIRouter(prefix="/api/lecturer", tags=["Lecturer page"])


class ProfileIn(BaseModel):
    interests: str = Field(max_length=2000)
    available: bool
    max_supervise: int = Field(ge=0, le=10)
    max_co_supervise: int = Field(ge=0, le=10)


class RatingIn(BaseModel):
    rating: int = Field(ge=1, le=5)


class AnswerIn(BaseModel):
    accept: bool
    reason: str = Field("", max_length=1000)


def open_page(code):
    service, store = current()
    typed = code.strip().upper().encode()
    for lecturer_id, saved in store.all("codes").items():
        if secrets.compare_digest(saved.encode(), typed) and lecturer_id in service.position:
            return service, store, service.lecturers[service.position[lecturer_id]]
    raise HTTPException(404, "This code is not correct. Please ask the coordinator.")


def my_teams(service, store, lecturer_id):
    names = {l.id: l.name for l in service.lecturers}
    projects = {p.id: p for p in service.projects}
    answers = store.all("answers")
    teams = []
    for pid, d in store.decisions("allocation").items():
        if lecturer_id not in (d["supervisor_id"], d["co_supervisor_id"]) or pid not in projects:
            continue
        main = d["supervisor_id"] == lecturer_id
        answer = answers.get(f"{pid}|{lecturer_id}", {})
        teams.append({
            "project_id": pid, "title": projects[pid].title, "team": projects[pid].team,
            "abstract": projects[pid].abstract, "role": "Supervisor" if main else "Co-supervisor",
            "partner": names.get(d["co_supervisor_id"] if main else d["supervisor_id"], "?"),
            "answer": answer.get("answer", "waiting"), "reason": answer.get("reason", "")})
    return teams


@router.get("/{code}")
def page(code: str):
    service, store, l = open_page(code)
    topics = {t.id: t for t in store.topics()}
    saved = store.all("ratings").get(l.id) or {}
    if not saved.get("topics"):
        saved = {"topics": ratings.choose_topics(service, list(topics.values()), l.id),
                 "given": {}, "agreed": False}
        store.put("ratings", l.id, saved)  # the same topics every time
    return {"name": l.name, "role": l.role, "interests": l.interests, "available": l.available,
            "can_supervise": l.can_supervise, "papers": len(l.papers),
            "max_supervise": l.max_supervise, "used": l.current_supervise,
            "max_co_supervise": l.max_co_supervise, "co_used": l.current_co_supervise,
            "teams": my_teams(service, store, l.id), "agreed": saved["agreed"],
            "topics": [{"id": i, "title": topics[i].title, "abstract": topics[i].abstract,
                        "rating": saved["given"].get(i)} for i in saved["topics"] if i in topics]}


@router.put("/{code}/profile")
def save_profile(code: str, body: ProfileIn):
    _, store, l = open_page(code)
    settings = SettingsIn(**{**outside_work(l, store), "available": body.available,
                             "max_supervise": body.max_supervise,
                             "max_co_supervise": body.max_co_supervise})
    store.put("settings", l.id, settings.model_dump())
    if body.interests.strip() != l.interests.strip():
        store.put("interests", l.id, body.interests.strip())
    store.log("lecturer: updated profile", "", "", l.name)
    return {"saved": True}


@router.put("/{code}/teams/{project_id}")
def answer_team(code: str, project_id: str, body: AnswerIn):
    service, store, l = open_page(code)
    if project_id not in [t["project_id"] for t in my_teams(service, store, l.id)]:
        raise HTTPException(404, "This project is not assigned to you.")
    if not body.accept and not body.reason.strip():
        raise HTTPException(422, "Please give a short reason, so the coordinator can help the team.")
    answer = "accepted" if body.accept else "declined"
    reason = "" if body.accept else body.reason.strip()
    store.put("answers", f"{project_id}|{l.id}", {"answer": answer, "reason": reason})
    store.log(f"lecturer: {answer}", project_id, reason, l.name)
    return {"saved": True}


@router.post("/{code}/agree")
def agree(code: str):
    """The lecturer agrees that the ratings are used for the research."""
    page(code)
    _, store, l = open_page(code)
    store.put("ratings", l.id, {**store.all("ratings")[l.id], "agreed": True})
    return {"saved": True}


@router.put("/{code}/ratings/{topic_id}")
def rate(code: str, topic_id: str, body: RatingIn):
    _, store, l = open_page(code)
    saved = store.all("ratings").get(l.id) or {"topics": [], "given": {}, "agreed": False}
    if not saved["agreed"]:
        raise HTTPException(409, "Please agree to take part first.")
    if topic_id not in saved["topics"]:
        raise HTTPException(404, "This topic is not in your list.")
    saved["given"][topic_id] = body.rating
    store.put("ratings", l.id, saved)
    return {"saved": True}


@router.delete("/{code}/ratings")
def withdraw(code: str):
    """Delete all of this lecturer's ratings."""
    _, store, l = open_page(code)
    saved = store.all("ratings").get(l.id)
    if saved:
        store.put("ratings", l.id, {**saved, "given": {}, "agreed": False})
    return {"deleted": True}
