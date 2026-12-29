"""The API for the student page.

Students never receive other teams' projects, exact workloads, exact scores or
the decision history. Each student account can send one request, for its team.
"""
from dataclasses import asdict, replace

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from . import data
from .auth import require
from .routes import check_lecturers, current, drop_recommendation, new_project_id

router = APIRouter(prefix="/api/student", tags=["Student requests"])
student = require("student")


class TopicIn(BaseModel):
    title: str = Field(min_length=5, max_length=300)
    abstract: str = Field(min_length=20, max_length=5000)
    keywords: str = Field("", max_length=500)

    @field_validator("title", "abstract", "keywords", mode="before")
    @classmethod
    def trim(cls, value):
        return value.strip() if isinstance(value, str) else value


class RequestIn(TopicIn):
    team: str = Field(min_length=2, max_length=100)
    preferences: list[str] = Field(min_length=1, max_length=3)

    @field_validator("team", mode="before")
    @classmethod
    def trim_team(cls, value):
        return value.strip() if isinstance(value, str) else value


def my_request(service, user):
    return next((p for p in service.projects if p.owner == user["username"]), None)


def check_choices(service, project):
    check_lecturers(service, project.preferences)
    for i in project.preferences:
        why = service.blockers(project, service.position[i])
        if why:
            reason = "has no free place" if why[0].startswith("full") else "cannot take this project"
            raise HTTPException(409, f"{service.lecturers[service.position[i]].name} {reason}. "
                                     "Please choose someone else.")


@router.post("/matches")
def find_matches(body: TopicIn, user=Depends(student)):
    """Check a topic and suggest supervisors. Nothing is saved."""
    service, _ = current()
    mine = my_request(service, user)  # my own project is not "similar"
    project = data.Project(id=mine.id if mine else "", **body.model_dump())
    return {"check": service.check_abstract(project),
            # only say THAT a similar project exists, not whose it is
            "similar_exists": bool(service.similar_projects(project)),
            "supervisors": service.suggest(project)}


@router.post("/request", status_code=201)
def send_request(body: RequestIn, user=Depends(student)):
    service, store = current()
    if my_request(service, user):
        raise HTTPException(409, "You already sent a request. You can change it instead.")
    if any(p.team.casefold() == body.team.casefold() for p in service.projects if p.team):
        raise HTTPException(409, "This team already sent a request. Ask your team leader.")
    project = data.Project(id=new_project_id(store), **body.model_dump(),
                           owner=user["username"])
    check_choices(service, project)
    store.put("projects", project.id, asdict(project))
    store.log("request: sent", project.id, "", user["name"])
    return {"saved": True}


@router.get("/request")
def request_status(user=Depends(student)):
    """My team's request, or null if nothing was sent yet."""
    service, store = current()
    p = my_request(service, user)
    if not p:
        return None
    names = {l.id: l.name for l in service.lecturers}
    decision = store.decisions("allocation").get(p.id)
    rows = store.all("proposals").get("allocation", {}).get("rows", [])
    status = ("confirmed" if decision else "returned" if p.status == "returned"
              else "review" if any(r["project_id"] == p.id for r in rows) else "submitted")
    answers = store.all("answers")
    accepted = bool(decision) and all(
        answers.get(f"{p.id}|{decision[k]}", {}).get("answer") == "accepted"
        for k in ("supervisor_id", "co_supervisor_id"))
    return {"status": status, "accepted": accepted, "team": p.team, "title": p.title, "keywords": p.keywords,
            "abstract": p.abstract, "preferences": p.preferences,
            "choices": [names.get(i, "?") for i in p.preferences],
            "comment": p.comment if status == "returned" else "",
            "supervisor": names.get(decision["supervisor_id"]) if decision else None,
            "co_supervisor": names.get(decision["co_supervisor_id"]) if decision else None}


@router.put("/request")
def change_request(body: RequestIn, user=Depends(student)):
    """Change a request that is not confirmed yet, and send it again."""
    service, store = current()
    old = my_request(service, user)
    if not old:
        raise HTTPException(404, "You have not sent a request yet.")
    if old.id in store.decisions("allocation"):
        raise HTTPException(409, "Your supervisors are confirmed. Ask the coordinator to change them.")
    if any(p.team.casefold() == body.team.casefold() and p.id != old.id
           for p in service.projects if p.team):
        raise HTTPException(409, "Another team already uses this name.")
    project = replace(old, **body.model_dump(), status="open", comment="")
    check_choices(service, project)
    store.put("projects", project.id, asdict(project))
    store.log("request: changed", project.id, "", user["name"])
    drop_recommendation(store, project.id)
    return {"saved": True}
