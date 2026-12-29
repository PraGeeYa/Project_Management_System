"""STEP 6 - THE API used by the React screens. Try it at /docs."""
import secrets
import threading
from dataclasses import asdict, replace
from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from . import data, ratings
from .auth import actor, require
from .repair import Repair
from .service import Service
from .store import DatabaseProblem, Store

CODE_LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I/L
router = APIRouter(prefix="/api/supervisor", tags=["Supervisor and panel recommendation"],
                   dependencies=[Depends(require("admin"))])


class SettingsIn(BaseModel):
    available: bool
    can_supervise: bool
    max_supervise: int = Field(ge=0, le=20)
    current_supervise: int = Field(ge=0, le=20)
    max_co_supervise: int = Field(ge=0, le=20)
    current_co_supervise: int = Field(ge=0, le=20)
    max_panels: int = Field(ge=0, le=30)
    busy_slots: list[str] = []


class ProjectIn(BaseModel):
    title: str = Field(min_length=5, max_length=300)
    abstract: str = Field(min_length=20, max_length=5000)
    keywords: str = Field("", max_length=500)
    departments: list[str] = []


class AllocationIn(BaseModel):
    fairness: float = Field(0.3, ge=0, le=1)
    student_choice: float = Field(0.5, ge=0, le=1)


class ReturnIn(BaseModel):
    comment: str = Field(min_length=5, max_length=1000)


class DecisionIn(BaseModel):
    supervisor_id: str
    co_supervisor_id: str
    reason: str = Field("", max_length=1000)


class PanelIn(BaseModel):
    size: int = Field(2, ge=1, le=5)
    mix_departments: bool = True


class RulesIn(BaseModel):
    departments: list[str] = []
    slots: dict[str, str] = {}


class RepairIn(BaseModel):
    leaving: list[str] = []
    from_stage: str = data.STAGES[0]
    stability: float = Field(0.5, ge=0, le=1)


class PanelDecisionIn(BaseModel):
    member_ids: list[str] = Field(min_length=1, max_length=5)
    reason: str = Field("", max_length=1000)


@lru_cache(maxsize=1)
def base():
    """Loaded once. New files are imported into the database when the server starts."""
    if data.sample_wanted():
        source, store = "sample", Store("sample")
    else:
        source, store = "real", Store("real")
        if not data.has_csv() and not store.get("imports", "dataset"):
            store.close()
            source, store = "sample", Store("sample")
    if source == "sample" or data.has_csv():
        store.import_dataset(source)
    return Service(source, *store.dataset()), store


_first_load = threading.Lock()  # the page sends several requests at once


@lru_cache(maxsize=4)
def with_interests(changes):
    """The service after lecturers changed their interests (matching is rebuilt)."""
    service, new = base()[0], dict(changes)
    return Service(service.source, [replace(l, interests=new.get(l.id, l.interests))
                                    for l in service.lecturers], service.projects)


def outside_work(lecturer, store):
    """A lecturer's settings without the projects confirmed in this system."""
    confirmed = store.decisions("allocation").values()
    row = {k: getattr(lecturer, k) for k in data.SETTINGS}
    row["current_supervise"] -= sum(d["supervisor_id"] == lecturer.id for d in confirmed)
    row["current_co_supervise"] -= sum(d["co_supervisor_id"] == lecturer.id for d in confirmed)
    return row


def new_project_id(store):
    numbers = [int(k[1:]) for k in store.all("projects") if k.startswith("N")]
    return f"N{1 + max(numbers, default=0):03d}"


def new_code():
    return "".join(secrets.choice(CODE_LETTERS) for _ in range(10))


def current():
    """The service with saved settings, projects and confirmed work included."""
    try:
        with _first_load:
            service, store = base()
        changed = store.all("interests")
    except DatabaseProblem as problem:
        raise HTTPException(503, str(problem)) from None
    if changed:
        service = with_interests(tuple(sorted(changed.items())))
    settings, confirmed = store.all("settings"), store.decisions("allocation")
    lecturers = []
    for l in service.lecturers:
        if l.id in settings:
            l = replace(l, **settings[l.id], settings_confirmed=True)
        sup = sum(d["supervisor_id"] == l.id for d in confirmed.values())
        co = sum(d["co_supervisor_id"] == l.id for d in confirmed.values())
        lecturers.append(replace(l, current_supervise=l.current_supervise + sup,
                                 current_co_supervise=l.current_co_supervise + co))
    view = object.__new__(Service)
    view.__dict__.update(service.__dict__)
    view.lecturers = lecturers
    view.declined = {tuple(k.split("|")) for k, a in store.all("answers").items()
                     if a["answer"] == "declined"}
    projects = {p.id: p for p in service.projects}
    projects.update({k: data.Project(**p) for k, p in store.all("projects").items()})
    view.projects = list(projects.values())
    return view, store


def find_project(service, project_id):
    for p in service.projects:
        if p.id == project_id:
            return p
    raise HTTPException(404, "Project not found")


def open_projects(service, store):
    """Projects that still need a supervisor (not confirmed, not sent back)."""
    confirmed = store.decisions("allocation")
    return [p for p in service.projects if p.id not in confirmed and p.status != "returned"]


def drop_recommendation(store, project_id):
    """Forget an old recommendation after a project was changed or sent back."""
    saved = store.all("proposals").get("allocation")
    if saved:
        saved["rows"] = [r for r in saved["rows"] if r["project_id"] != project_id]
        store.put("proposals", "allocation", saved)


def check_lecturers(service, ids):
    for i in ids:
        if i not in service.position:
            raise HTTPException(404, f"Lecturer {i} not found")
    if len(set(ids)) != len(ids):
        raise HTTPException(422, "The same lecturer was chosen twice")


def make_repair(service, store, leaving=(), from_stage=data.STAGES[0], fairness=0.3):
    """Prepare a repair: count only outside work, and mark who is leaving."""
    plan = object.__new__(Service)
    plan.__dict__.update(service.__dict__)
    plan.lecturers = [replace(l, **{k: v for k, v in outside_work(l, store).items()
                                    if k != "available"},
                              available=l.available and l.id not in leaving)
                      for l in service.lecturers]
    known = {p.id for p in service.projects}
    confirmed = {k: (d["supervisor_id"], d["co_supervisor_id"])
                 for k, d in store.decisions("allocation").items() if k in known}
    stages = data.STAGES[data.STAGES.index(from_stage):]
    seats = {s: {k: d["member_ids"] for k, d in store.decisions(f"panel {s}").items()
                 if k in confirmed} for s in stages}
    saved = store.all("proposals").get("allocation", {})
    return Repair(plan, confirmed, seats, saved.get("fairness", fairness),
                  saved.get("student_choice", 0.5)), confirmed, seats


def snapshot(confirmed, seats):
    return {"pairs": {k: list(v) for k, v in confirmed.items()}, "seats": seats}


def check_stage(stage):
    if stage not in data.STAGES:
        raise HTTPException(404, f"Stage must be one of: {', '.join(data.STAGES)}")


@router.get("/overview")
def overview():
    service, store = current()
    return {"source": service.source, "database": store.name, "lecturers": len(service.lecturers),
            "papers": sum(len(l.papers) for l in service.lecturers),
            "projects": len(service.projects),
            "confirmed": len(store.decisions("allocation")),
            "panels": {s: len(store.decisions(f"panel {s}")) for s in data.STAGES},
            "messages": sum(not m["done"] for m in store.all("messages").values()),
            "waiting": sum(bool(p.team) for p in open_projects(service, store)),
            "broken": len(make_repair(service, store)[0].broken)
            if store.decisions("allocation") else 0,
            "departments": sorted({l.department for l in service.lecturers if l.department}),
            "settings_missing": sum(not l.settings_confirmed for l in service.lecturers),
            "stages": data.STAGES, "model": service.model.info,
            "weights": dict(zip(["closest_paper", "several_papers", "topic_match", "recent_work"],
                                service.model.weights.round(2).tolist()))}


@router.get("/lecturers")
def lecturers():
    service, store = current()
    confirmed, codes = store.decisions("allocation").values(), store.all("codes")
    rated = store.all("ratings")
    rows = []
    for l in service.lecturers:
        row = asdict(l)
        row["paper_count"] = len(row.pop("papers"))
        row["confirmed_here"] = sum(d["supervisor_id"] == l.id for d in confirmed)
        row["confirmed_co_here"] = sum(d["co_supervisor_id"] == l.id for d in confirmed)
        row["recent_papers"] = [
            {"title": p["title"], "year": p["year"]}
            for p in sorted(l.papers, key=lambda p: -(p["year"] or 0))[:5]]
        row["code"] = codes.get(l.id)
        row["rated"] = len(rated.get(l.id, {}).get("given", {}))
        rows.append(row)
    return rows


@router.post("/lecturers/{lecturer_id}/code")
def make_code(lecturer_id: str):
    """Make a new secret code for the lecturer page. An old code stops working."""
    service, store = current()
    check_lecturers(service, [lecturer_id])
    store.put("codes", lecturer_id, new_code())
    return {"code": store.all("codes")[lecturer_id]}


@router.get("/ratings")
def rating_results():
    """How well the system agrees with the lecturers' own ratings."""
    service, store = current()
    given = {k: v["given"] for k, v in store.all("ratings").items() if v["agreed"]}
    return ratings.results(service, store.topics(), given)


@router.put("/lecturers/{lecturer_id}/settings")
def save_settings(lecturer_id: str, body: SettingsIn):
    """"current" means work from outside this system; confirmed projects are added."""
    service, store = current()
    check_lecturers(service, [lecturer_id])
    store.put("settings", lecturer_id, body.model_dump())
    return {"saved": True}


@router.get("/projects")
def projects():
    service, store = current()
    confirmed = store.decisions("allocation")
    names = {l.id: l.name for l in service.lecturers}
    rows = []
    for p in service.projects:
        row = {**asdict(p), "confirmed": p.id in confirmed,
               "choices": [names.get(i, "?") for i in p.preferences],
               "similar": service.similar_projects(p) if p.team else []}
        row.pop("code")  # only the team may know its code
        rows.append(row)
    return rows


@router.put("/projects/{project_id}/rules")
def save_rules(project_id: str, body: RulesIn):
    """Which departments may supervise, and the time slot of each evaluation."""
    service, store = current()
    project = find_project(service, project_id)
    if set(body.departments) - {l.department for l in service.lecturers}:
        raise HTTPException(422, "Unknown department")
    for stage in body.slots:
        check_stage(stage)
    slots = {k: v.strip()[:50] for k, v in body.slots.items() if v.strip()}
    for stage in data.STAGES:
        if (slots.get(stage) != project.slots.get(stage)
                and project_id in store.decisions(f"panel {stage}")):
            raise HTTPException(409, f"The {stage} panel is confirmed. Undo it before you change its time.")
    store.put("projects", project_id,
              asdict(replace(project, departments=body.departments, slots=slots)))
    drop_recommendation(store, project_id)
    return {"saved": True}


@router.post("/projects/{project_id}/return")
def send_back(project_id: str, body: ReturnIn):
    """Send a team's request back with a comment, so they can improve it."""
    service, store = current()
    project = find_project(service, project_id)
    if not project.team:
        raise HTTPException(409, "Only requests from student teams can be sent back.")
    if project_id in store.decisions("allocation"):
        raise HTTPException(409, "This project is already confirmed. Undo it first.")
    store.put("projects", project_id,
              asdict(replace(project, status="returned", comment=body.comment.strip())))
    store.log("request: sent back", project_id, body.comment.strip(), actor.get())
    drop_recommendation(store, project_id)
    return {"saved": True}


@router.post("/projects", status_code=201)
def add_project(body: ProjectIn):
    service, store = current()
    known = {l.department for l in service.lecturers}
    if set(body.departments) - known:
        raise HTTPException(422, "Unknown department")
    project = data.Project(id=new_project_id(store), **body.model_dump())
    store.put("projects", project.id, asdict(project))
    return {k: v for k, v in asdict(project).items() if k != "code"}


@router.get("/projects/{project_id}/matches")
def matches(project_id: str):
    service, _ = current()
    return service.matches(find_project(service, project_id))


@router.get("/projects/{project_id}/explain/{lecturer_id}")
def explain(project_id: str, lecturer_id: str):
    service, _ = current()
    check_lecturers(service, [lecturer_id])
    j = service.position[lecturer_id]
    return {**service.person(j), **service.explain(find_project(service, project_id), j)}


@router.post("/allocation/run")
def run_allocation(body: AllocationIn):
    """Recommend for every project that is not confirmed yet."""
    service, store = current()
    result = service.allocate(open_projects(service, store), body.fairness, body.student_choice)
    store.put("proposals", "allocation", result)
    return allocation()


@router.get("/allocation")
def allocation():
    service, store = current()
    result = store.all("proposals").get("allocation") or {"rows": [], "compare": {}, "fairness": 0.3}
    decisions = store.decisions("allocation")
    names = {l.id: l.name for l in service.lecturers}
    answers = store.all("answers")
    return {**result, "decisions": {
        k: {**d, "answers": [answers.get(f"{k}|{d[who]}", {"answer": "waiting", "reason": ""})
                             for who in ("supervisor_id", "co_supervisor_id")],
            "supervisor": names.get(d["supervisor_id"], "?"),
            "co_supervisor": names.get(d["co_supervisor_id"], "?"),
            "project_title": next((p.title for p in service.projects if p.id == k), k)}
        for k, d in decisions.items()}}


@router.get("/projects/{project_id}/why-not/{lecturer_id}")
def why_not(project_id: str, lecturer_id: str):
    service, store = current()
    check_lecturers(service, [lecturer_id])
    project = find_project(service, project_id)
    confirmed = store.decisions("allocation")
    if project_id in confirmed:
        raise HTTPException(409, "This project is already confirmed. Undo it first.")
    saved = store.all("proposals").get("allocation", {})
    row = next((r for r in saved.get("rows", []) if r["project_id"] == project_id), {})
    if project.status == "returned":
        raise HTTPException(409, "This request was sent back to the team.")
    return service.why_not(open_projects(service, store), project,
                           lecturer_id, saved.get("fairness", 0.3),
                           row.get("supervisor", {}).get("id"), saved.get("student_choice", 0.5))


@router.post("/projects/{project_id}/decision")
def decide(project_id: str, body: DecisionIn):
    """The coordinator accepts or changes a recommendation."""
    service, store = current()
    project = find_project(service, project_id)
    ids = [body.supervisor_id, body.co_supervisor_id]
    check_lecturers(service, ids)
    if project_id in store.decisions("allocation"):
        raise HTTPException(409, "This project is already confirmed. Undo it first.")
    if project.status == "returned":
        raise HTTPException(409, "This request was sent back to the team.")
    s, c = (service.position[i] for i in ids)
    problems = ([f"{service.lecturers[s].name}: {w}" for w in service.blockers(project, s)]
                + [f"{service.lecturers[c].name}: {w}" for w in service.blockers(project, c, co=True)])
    if problems:
        raise HTTPException(409, "This breaks a rule. " + "; ".join(problems))
    saved = store.all("proposals").get("allocation", {})
    row = next((r for r in saved.get("rows", []) if r["project_id"] == project_id), {})
    recommended = [row.get(k, {}).get("id", "") for k in ("supervisor", "co_supervisor")]
    if recommended != ids and not body.reason.strip():
        raise HTTPException(422, "Please give a reason for changing the recommendation.")
    store.decide("allocation", project_id,
                 {"supervisor_id": ids[0], "co_supervisor_id": ids[1],
                  "changed": recommended != ids, "reason": body.reason.strip()},
                 " + ".join(recommended), " + ".join(ids), body.reason.strip(), actor.get())
    return {"saved": True}


@router.delete("/projects/{project_id}/decision")
def undo(project_id: str):
    _, store = current()
    if any(project_id in store.decisions(f"panel {s}") for s in data.STAGES):
        raise HTTPException(409, "Undo this project's confirmed panels first.")
    if not store.undo("allocation", project_id, actor.get()):
        raise HTTPException(404, "This project is not confirmed")
    return {"undone": True}


@router.post("/panels/{stage}/run")
def run_panels(stage: str, body: PanelIn):
    """Recommend panels for projects with a confirmed supervisor pair."""
    check_stage(stage)
    service, store = current()
    confirmed, done = store.decisions("allocation"), store.decisions(f"panel {stage}")
    items = [(p, confirmed[p.id]["supervisor_id"], confirmed[p.id]["co_supervisor_id"])
             for p in service.projects if p.id in confirmed and p.id not in done]
    # confirmed panels in this stage already use places and time slots
    used, busy = {}, {}
    for pid, d in done.items():
        slot = find_project(service, pid).slots.get(stage)
        for i in d["member_ids"]:
            used[i] = used.get(i, 0) + 1
            busy.setdefault(i, []).append(slot)
    service.lecturers = [replace(l, max_panels=max(l.max_panels - used.get(l.id, 0), 0),
                                 busy_slots=l.busy_slots + [b for b in busy.get(l.id, []) if b])
                         for l in service.lecturers]
    previous = {}
    for earlier in data.STAGES[:data.STAGES.index(stage)]:
        for pid, d in store.decisions(f"panel {earlier}").items():
            previous[pid] = d["member_ids"]
    result = service.make_panels(stage, items, body.size, previous, body.mix_departments)
    store.put("proposals", f"panel {stage}", result)
    return get_panels(stage)


@router.get("/panels/{stage}")
def get_panels(stage: str):
    check_stage(stage)
    service, store = current()
    names = {l.id: l.name for l in service.lecturers}
    result = store.all("proposals").get(f"panel {stage}") or {"stage": stage, "size": 2, "rows": []}
    return {**result, "ready": len(store.decisions("allocation")),
            "decisions": {k: {**d, "members": [names.get(i, "?") for i in d["member_ids"]]}
                          for k, d in store.decisions(f"panel {stage}").items()}}


@router.post("/panels/{stage}/{project_id}/decision")
def decide_panel(stage: str, project_id: str, body: PanelDecisionIn):
    check_stage(stage)
    service, store = current()
    project = find_project(service, project_id)
    check_lecturers(service, body.member_ids)
    pair = store.decisions("allocation").get(project_id)
    if not pair:
        raise HTTPException(409, "Confirm the supervisor and co-supervisor first.")
    done = store.decisions(f"panel {stage}")
    if project_id in done:
        raise HTTPException(409, "This panel is already confirmed. Undo it first.")
    slot, problems = project.slots.get(stage), []
    for i in body.member_ids:
        l = service.lecturers[service.position[i]]
        why = service.panel_blockers(project, service.position[i],
                                     (pair["supervisor_id"], pair["co_supervisor_id"]), slot)
        others = [k for k, d in done.items() if i in d["member_ids"]]
        if len(others) >= l.max_panels:
            why.append(f"already on {len(others)} panels")
        if slot and any(find_project(service, k).slots.get(stage) == slot for k in others):
            why.append(f"already on another panel at {slot}")
        problems += [f"{l.name}: {w}" for w in why]
    if problems:
        raise HTTPException(409, "This breaks a rule. " + "; ".join(problems))
    saved = store.all("proposals").get(f"panel {stage}", {})
    row = next((r for r in saved.get("rows", []) if r["project_id"] == project_id), {})
    recommended = sorted(m["id"] for m in row.get("members", []))
    final = sorted(body.member_ids)
    if recommended != final and not body.reason.strip():
        raise HTTPException(422, "Please give a reason for changing the recommendation.")
    store.decide(f"panel {stage}", project_id,
                 {"member_ids": body.member_ids, "changed": recommended != final,
                  "reason": body.reason.strip()},
                 " + ".join(recommended), " + ".join(final), body.reason.strip(), actor.get())
    return {"saved": True}


@router.delete("/panels/{stage}/{project_id}/decision")
def undo_panel(stage: str, project_id: str):
    check_stage(stage)
    _, store = current()
    if not store.undo(f"panel {stage}", project_id, actor.get()):
        raise HTTPException(404, "This panel is not confirmed")
    return {"undone": True}


@router.post("/repair/run")
def run_repair(body: RepairIn):
    """Plan how to repair confirmed teams and panels. Nothing changes yet."""
    check_stage(body.from_stage)
    service, store = current()
    check_lecturers(service, body.leaving)
    if not store.decisions("allocation"):
        raise HTTPException(409, "There are no confirmed teams to repair yet.")
    repair, confirmed, seats = make_repair(service, store, body.leaving, body.from_stage)
    names = {l.id: l.name for l in service.lecturers}
    titles = {p.id: p.title for p in service.projects}
    result = {**repair.run(body.stability), "leaving": body.leaving,
              "from_stage": body.from_stage, "before": snapshot(confirmed, seats)}
    result["leaving_names"] = [names[i] for i in body.leaving]
    result["panel_rows"] = [
        {"stage": stage, "project_title": titles[pid],
         "removed": [names[i] for i in change["old"] if i not in change["new"]],
         "added": [names[i] for i in change["new"] if i not in change["old"]],
         "missing": len(change["old"]) - len(change["new"])}
        for stage, rows in result["panels"].items() for pid, change in rows.items()]
    store.put("proposals", "repair", result)
    return {k: v for k, v in result.items() if k not in ("before", "pairs", "panels")}


@router.post("/repair/apply")
def apply_repair():
    """The coordinator accepts the whole repair plan. All changes are saved together."""
    service, store = current()
    plan = store.all("proposals").get("repair")
    if not plan or not plan.get("before"):
        raise HTTPException(409, "Make a repair plan first.")
    _, confirmed, seats = make_repair(service, store, plan["leaving"], plan["from_stage"])
    if snapshot(confirmed, seats) != plan["before"]:
        raise HTTPException(409, "Teams or panels changed after this plan was made. Make a new plan.")
    if any(r.get("problem") for r in plan["rows"]) or any(r["missing"] for r in plan["panel_rows"]):
        raise HTTPException(409, "This plan leaves a team or a panel without enough people. "
                                 "Add places or lecturers, then make a new plan.")
    reason = "Re-planned" + (f": {', '.join(plan['leaving_names'])} left" if plan["leaving"] else "")
    changes = []
    for row in plan["rows"]:
        pid = row["project_id"]
        s, c = plan["pairs"][pid]
        changes.append(("allocation", pid,
                        {"supervisor_id": s, "co_supervisor_id": c, "changed": True, "reason": reason},
                        " + ".join(confirmed[pid]), f"{s} + {c}", f"{reason}. {' '.join(row['why'])}"))
    for stage, rows in plan["panels"].items():
        for pid, change in rows.items():
            changes.append((f"panel {stage}", pid,
                            {"member_ids": change["new"], "changed": True, "reason": reason},
                            " + ".join(change["old"]), " + ".join(change["new"]), reason))
    settings = {}
    for l in service.lecturers:
        if l.id in plan["leaving"]:
            settings[l.id] = {**outside_work(l, store), "available": False}
    store.apply_repair(changes, settings, actor.get())
    return {"saved": True}


@router.get("/final-list")
def final_list():
    """Every confirmed team with its supervisors and panels, ready to export."""
    service, store = current()
    names = {l.id: l.name for l in service.lecturers}
    panels = {s: store.decisions(f"panel {s}") for s in data.STAGES}
    pairs, rows = store.decisions("allocation"), []
    for p in service.projects:
        if p.id not in pairs:
            continue
        d = pairs[p.id]
        row = {"Project": p.title, "Team": p.team, "Supervisor": names.get(d["supervisor_id"], "?"),
               "Co-supervisor": names.get(d["co_supervisor_id"], "?")}
        for s in data.STAGES:
            row[f"{s} time"] = p.slots.get(s, "")
            row[f"{s} panel"] = ", ".join(names.get(i, "?") for i in
                                          panels[s].get(p.id, {}).get("member_ids", []))
        rows.append(row)
    return rows


@router.get("/history")
def history():
    _, store = current()
    return store.history()
