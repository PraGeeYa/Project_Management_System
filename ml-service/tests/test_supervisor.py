"""Run with:  python -m pytest"""
import numpy as np
import pytest
from fastapi.testclient import TestClient

URL = "/api/supervisor"


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("SUPERVISOR_DATA", "sample")
    monkeypatch.setenv("SUPERVISOR_DB_DIR", str(tmp_path))
    from app.main import app
    from app.supervisor import auth, contact
    from app.supervisor.routes import base, with_interests
    base.cache_clear()
    with_interests.cache_clear()
    auth._failed.clear()
    contact._sent.clear()

    def person(path, username, name="Test Person"):
        client = TestClient(app, client=("127.0.0.1", 50000))
        r = client.post(f"/api/auth/{path}", json={
            "email": f"{username}@my.sliit.lk", "student_id": username, "name": name,
            "password": "correct horse"})
        assert r.status_code == 201, r.text
        return client
    admin = person("first-admin", "coordinator", "Ms. Coordinator")
    numbers = iter(range(10000000, 99999999))
    admin.new_student = lambda: person("register", f"it{next(numbers)}")
    admin.student = admin.new_student()
    yield admin
    base.cache_clear()
    with_interests.cache_clear()


def rows(api, fairness=0.3):
    return api.post(f"{URL}/allocation/run", json={"fairness": fairness}).json()["rows"]


def confirm_all(api):
    for r in rows(api):
        body = {"supervisor_id": r["supervisor"]["id"], "co_supervisor_id": r["co_supervisor"]["id"]}
        assert api.post(f"{URL}/projects/{r['project_id']}/decision", json=body).status_code == 200


def test_allocation_follows_every_rule(api):
    people = {l["id"]: l for l in api.get(f"{URL}/lecturers").json()}
    result = rows(api)
    assert len(result) == 12
    for role, used, limit in [("supervisor", "current_supervise", "max_supervise"),
                              ("co_supervisor", "current_co_supervise", "max_co_supervise")]:
        chosen = [r[role]["id"] for r in result]
        for i in set(chosen):
            assert people[i]["available"]
            assert people[i][used] + chosen.count(i) <= people[i][limit]
    for r in result:
        assert r["supervisor"]["id"] != r["co_supervisor"]["id"]
        assert people[r["supervisor"]["id"]]["can_supervise"]
    p11 = next(r for r in result if r["project_id"] == "P11")
    assert p11["supervisor"]["department"] in ("Software Engineering", "Information Technology")


def test_explanation_adds_up_to_the_score(api):
    for lecturer in ("S02", "S04", "S13"):
        e = api.get(f"{URL}/projects/P06/explain/{lecturer}").json()
        total = e["average_score"] + sum(c["points"] for c in e["contributions"])
        assert min(total, 100) == pytest.approx(e["score"], abs=0.4)


def test_unknown_topic_gives_low_confidence(api):
    p12 = next(r for r in rows(api) if r["project_id"] == "P12")
    assert "quantum" in p12["supervisor"]["warning"]
    assert p12["supervisor"]["level"] == "weak"


def test_why_not_is_true_when_checked(api):
    before = next(r for r in rows(api) if r["project_id"] == "P06")
    assert before["supervisor"]["id"] != "S07"
    answer = api.get(f"{URL}/projects/P06/why-not/S07").json()
    assert "full" in answer["text"] and answer["with_one_more_place"]
    # really give the extra place: the recommendation must change as promised
    s07 = next(l for l in api.get(f"{URL}/lecturers").json() if l["id"] == "S07")
    s07["max_supervise"] += 1
    assert api.put(f"{URL}/lecturers/S07/settings", json=s07).status_code == 200
    after = next(r for r in rows(api) if r["project_id"] == "P06")
    assert after["supervisor"]["id"] == "S07"


def test_decisions(api):
    r = rows(api)[0]
    url = f"{URL}/projects/{r['project_id']}/decision"
    good = {"supervisor_id": r["supervisor"]["id"], "co_supervisor_id": r["co_supervisor"]["id"]}
    assert api.post(url, json={**good, "co_supervisor_id": good["supervisor_id"]}).status_code == 422
    # Dr. Mike is not available, Prof. Golf is full, changing needs a reason
    assert api.post(url, json={**good, "supervisor_id": "S13", "reason": "x"}).status_code == 409
    assert api.post(url, json={**good, "supervisor_id": "S07", "reason": "x"}).status_code == 409
    assert api.post(url, json={**good, "co_supervisor_id": "S14"}).status_code == 422
    assert api.post(url, json={**good, "co_supervisor_id": "S14", "reason": "Asked for it"}).status_code == 200
    assert api.post(url, json=good).status_code == 409
    assert api.get(f"{URL}/history").json()[0]["reason"] == "Asked for it"
    assert r["project_id"] not in [x["project_id"] for x in rows(api)]
    assert api.delete(url).status_code == 200
    assert len(rows(api)) == 12


@pytest.mark.parametrize("stage", ["TAF", "Final Viva"])
def test_panels_follow_every_rule(api, stage):
    confirm_all(api)
    pairs = api.get(f"{URL}/allocation").json()["decisions"]
    panels = api.post(f"{URL}/panels/{stage}/run", json={"size": 2}).json()["rows"]
    assert len(panels) == 12
    booked = set()
    for p in panels:
        members = {m["id"] for m in p["members"]}
        team = {pairs[p["project_id"]][k] for k in ("supervisor_id", "co_supervisor_id")}
        assert len(members) == 2 and not members & team
        assert "S13" not in members
        # S01 and S02 wrote a paper together
        for a, b in (("S01", "S02"), ("S02", "S01")):
            assert not (a in team and b in members)
        for m in members:
            assert (m, p["slot"]) not in booked
            booked.add((m, p["slot"]))
        if p["slot"] == "TAF-1":
            assert "S05" not in members
    p = panels[0]
    url = f"{URL}/panels/{stage}/{p['project_id']}/decision"
    supervisor = pairs[p["project_id"]]["supervisor_id"]
    assert api.post(url, json={"member_ids": [supervisor], "reason": "x"}).status_code == 409
    assert api.post(url, json={"member_ids": [m["id"] for m in p["members"]]}).status_code == 200
    assert len(api.post(f"{URL}/panels/{stage}/run", json={"size": 2}).json()["rows"]) == 11


def test_new_project_and_bad_input(api):
    assert api.post(f"{URL}/projects", json={"title": "x", "abstract": "short"}).status_code == 422
    new = api.post(f"{URL}/projects", json={
        "title": "Detecting phishing emails", "keywords": "cybersecurity",
        "abstract": "A classifier detects phishing emails using text and URL features."}).json()
    best = api.get(f"{URL}/projects/{new['id']}/matches").json()[0]
    assert best["id"] == "S07" and "full" in best["blocked_because"][0]
    assert api.get(f"{URL}/projects/NOPE/matches").status_code == 404
    assert api.post(f"{URL}/panels/Wrong/run", json={}).status_code == 404


def test_no_free_places_is_reported(api):
    for l in api.get(f"{URL}/lecturers").json():
        api.put(f"{URL}/lecturers/{l['id']}/settings", json={**l, "available": False})
    result = rows(api)
    assert len(result) == 12 and all("problem" in r for r in result)


def test_together_beats_or_equals_one_by_one():
    from app.supervisor import allocation
    rng = np.random.default_rng(0)
    for _ in range(20):
        n, m = 6, 5
        x = allocation.Inputs(rng.uniform(0, 100, (n, m)), rng.uniform(0, 100, (n, m, m)),
                              rng.random((n, m)) > .2, rng.random((n, m)) > .1,
                              np.full(m, 2), np.full(m, 2), np.full(m, 3), np.full(m, 3))
        best, base = allocation.solve(x, 0), allocation.one_by_one(x)
        key = lambda r: (r["projects_allocated"], r["total_value"])
        assert key(allocation.summary(x, best)) >= key(allocation.summary(x, base))


STUDENT = "/api/student"
TOPIC = {"title": "Recommending courses to undergraduates with explainable AI",
         "keywords": "recommender systems, explainable AI, education",
         "abstract": "University students find it hard to choose elective courses. This project "
                     "builds a machine learning recommender that suggests courses using past "
                     "results and interests. Explainable AI shows the reasons for every "
                     "recommendation. We test it with a user study to measure trust, usability "
                     "and how well the recommendations match what students finally choose."}


def send(api, team="Team A", choices=("S02",), client=None, **changes):
    return (client or api.new_student()).post(
        f"{STUDENT}/request", json={**TOPIC, "team": team, "preferences": list(choices), **changes})


def test_student_sees_good_matches_but_no_private_data(api):
    r = api.student.post(f"{STUDENT}/matches", json=TOPIC)
    found = r.json()["supervisors"]
    assert found[0]["id"] == "S01" and "S02" in [f["id"] for f in found[:3]]
    assert r.json()["check"]["ready"] and r.json()["similar_exists"]
    assert 3 <= sum(s["has_place"] for s in found) <= 5
    for s in found:
        assert s["id"] not in ("S13", "S14")
        assert s["id"] not in [c["id"] for c in s["co_supervisors"]] 
    assert found[0]["co_supervisors"]
    for private in ("max_supervise", "current_supervise", "score", "P01", "code"):
        assert f'"{private}"' not in r.text


def test_abstract_checker(api):
    r = api.student.post(f"{STUDENT}/matches", json={
        "title": "Quantum circuit noise", "abstract": "Qubits decohere in cryogenic lattices."}).json()
    text = " ".join(r["check"]["advice"])
    assert "at least 50" in text and "keywords" in text and "qubits" in text
    assert not r["similar_exists"] or "quantum" in text


def test_similar_projects(api):
    different = {**TOPIC, "title": "Drone mapping of coral reefs", "keywords": "drones, marine",
                 "abstract": "Drones take pictures of coral reefs, and the pictures are joined into maps."}
    assert not api.student.post(f"{STUDENT}/matches", json=different).json()["similar_exists"]


def test_request_workflow(api):
    me, url = api.student, f"{STUDENT}/request"
    assert me.get(url).json() is None
    assert send(api, client=me).status_code == 201
    assert me.get(url).json()["status"] == "submitted"
    assert send(api, client=me, team="Again").status_code == 409          # one per account
    assert send(api, team="team a").status_code == 409                    # one per team
    assert send(api, team="Team B", choices=["S07"]).status_code == 409   # full
    assert send(api, team="Team B", choices=["S02", "S02"]).status_code == 422
    assert api.new_student().get(url).json() is None                      # others see nothing
    n = next(p for p in api.get(f"{URL}/projects").json() if p["team"])
    assert n["choices"] == ["Dr. Bravo (sample)"] and n["similar"][0]["id"] == "P01"

    assert api.post(f"{URL}/projects/{n['id']}/return", json={"comment": "Too similar"}).status_code == 200
    assert me.get(url).json()["comment"] == "Too similar"
    assert api.get(f"{URL}/history").json()[0]["decided_by"] == "Ms. Coordinator"
    assert n["id"] not in [r["project_id"] for r in rows(api)]
    body = {**TOPIC, "team": "Team A", "preferences": ["S08", "S02"]}
    assert me.put(url, json=body).status_code == 200
    assert me.get(url).json()["status"] == "submitted"
    row = next(r for r in rows(api) if r["project_id"] == n["id"])
    assert [c["id"] for c in row["choices"]] == ["S08", "S02"]
    assert me.get(url).json()["status"] == "review"

    done = {"supervisor_id": row["supervisor"]["id"], "co_supervisor_id": row["co_supervisor"]["id"]}
    assert api.post(f"{URL}/projects/{n['id']}/decision", json=done).status_code == 200
    seen = me.get(url).json()
    assert seen["status"] == "confirmed" and seen["supervisor"] == row["supervisor"]["name"]
    assert me.put(url, json=body).status_code == 409
    assert api.post(f"{URL}/projects/{n['id']}/return", json={"comment": "Too late"}).status_code == 409


def test_student_choice_helps_but_does_not_beat_expertise(api):
    send(api, choices=["S08"])               # close enough in expertise
    send(api, team="Team B", choices=["S09"],  # blockchain expert for a leaf project
         title="Finding rice leaf disease with deep learning", keywords="computer vision",
         abstract="Convolutional neural networks classify plant leaf disease from mobile images.")
    def chosen(weight):
        r = api.post(f"{URL}/allocation/run", json={"student_choice": weight}).json()
        return r, {x["team"]: x for x in r["rows"] if x["team"]}
    ignored, _ = chosen(0)
    used, _ = chosen(1)
    assert "without_choices" not in ignored["compare"]
    after, before = used["compare"]["all_together"], used["compare"]["without_choices"]
    assert after["teams_with_choices"] == 2
    assert after["got_any_choice"] >= before["got_any_choice"]
    # the good match got extra points, the weak match got none
    from app.supervisor.routes import current
    service, _ = current()
    x = service.inputs([p for p in service.projects if p.team], student_choice=1)
    assert x.bonus[0, service.position["S08"]] == 30
    assert x.bonus[1].sum() == 0


def lecturer(api, i):
    return "/api/lecturer/" + api.post(f"{URL}/lecturers/{i}/code").json()["code"]


def test_lecturer_page_is_private(api):
    first = lecturer(api, "S01")
    mine = api.get(first)
    assert mine.json()["name"] == "Prof. Alpha (sample)"
    assert "score" not in mine.text and "Bravo" not in mine.text
    second = lecturer(api, "S01")              # a new code replaces the old one
    assert api.get(first).status_code == 404 and api.get(second).status_code == 200
    assert api.get("/api/lecturer/WRONG").status_code == 404


def test_accept_and_decline(api):
    r = next(x for x in rows(api) if x["project_id"] == "P03")
    s, c = r["supervisor"]["id"], r["co_supervisor"]["id"]
    decision = f"{URL}/projects/P03/decision"
    body = {"supervisor_id": s, "co_supervisor_id": c}
    assert api.post(decision, json=body).status_code == 200
    a, b = lecturer(api, s), lecturer(api, c)
    assert [t["project_id"] for t in api.get(a).json()["teams"]] == ["P03"]
    assert api.put(f"{a}/teams/P01", json={"accept": True}).status_code == 404
    assert api.put(f"{a}/teams/P03", json={"accept": False}).status_code == 422
    assert api.put(f"{b}/teams/P03", json={"accept": True}).status_code == 200
    assert api.put(f"{a}/teams/P03", json={"accept": False, "reason": "On leave"}).status_code == 200
    seen = api.get(f"{URL}/allocation").json()["decisions"]["P03"]["answers"]
    assert [x["answer"] for x in seen] == ["declined", "accepted"]
    assert api.delete(decision).status_code == 200
    again = next(x for x in rows(api) if x["project_id"] == "P03")
    assert s not in (again["supervisor"]["id"], again["co_supervisor"]["id"])
    assert api.post(decision, json={**body, "reason": "x"}).status_code == 409


def test_lecturer_interests_change_the_matching(api):
    new = {"title": "Coral reef mapping", "keywords": "coral, marine",
           "abstract": "Underwater photos are joined to map coral reefs and marine life."}
    assert api.student.post(f"{STUDENT}/matches", json=new).json()["supervisors"][0]["id"] != "S09"
    confirm_all(api)
    url = lecturer(api, "S09")
    before = next(l for l in api.get(f"{URL}/lecturers").json() if l["id"] == "S09")
    assert api.put(f"{url}/profile", json={
        "interests": "coral reefs; marine mapping; underwater photos", "available": True,
        "max_supervise": 5, "max_co_supervise": 4}).status_code == 200
    after = next(l for l in api.get(f"{URL}/lecturers").json() if l["id"] == "S09")
    assert after["max_supervise"] == 5
    assert after["current_supervise"] == before["current_supervise"]  # not counted twice
    assert api.student.post(f"{STUDENT}/matches", json=new).json()["supervisors"][0]["id"] == "S09"


def test_ratings(api):
    url = lecturer(api, "S03")
    topics = api.get(url).json()["topics"]
    assert len(topics) == 12 and api.get(url).json()["topics"] == topics
    first = f"{url}/ratings/{topics[0]['id']}"
    assert api.put(first, json={"rating": 3}).status_code == 409   # must agree first
    assert api.post(f"{url}/agree").status_code == 200
    assert api.put(first, json={"rating": 6}).status_code == 422
    assert api.put(f"{url}/ratings/T99", json={"rating": 3}).status_code == 404
    assert api.get(f"{URL}/ratings").json()["ratings"] == 0

    # a lecturer who agrees with the system gives 0 error, the opposite gives 1
    from app.supervisor.ratings import score_tables
    from app.supervisor.routes import current
    service, store = current()
    everything = store.topics()
    score = dict(zip([t.id for t in everything],
                     score_tables(service, everything)[0][:, service.position["S03"]]))
    order = sorted((t["id"] for t in topics), key=score.get)
    for best, expected in ((5, 0), (1, 1)):
        api.put(f"{url}/ratings/{order[-1]}", json={"rating": best})
        api.put(f"{url}/ratings/{order[0]}", json={"rating": 6 - best})
        found = api.get(f"{URL}/ratings").json()
        assert found["methods"][0]["error"] == expected and found["lecturers"] == 1
    assert "S03" not in str(found["rows"])
    assert api.delete(f"{url}/ratings").status_code == 200
    assert api.get(f"{URL}/ratings").json()["ratings"] == 0


def confirm_panels(api, stage):
    for p in api.post(f"{URL}/panels/{stage}/run", json={"size": 2}).json()["rows"]:
        body = {"member_ids": [m["id"] for m in p["members"]]}
        assert api.post(f"{URL}/panels/{stage}/{p['project_id']}/decision", json=body).status_code == 200


def check_everything(api, stages):
    """No confirmed team or panel breaks a rule."""
    people = {l["id"]: l for l in api.get(f"{URL}/lecturers").json()}
    pairs = api.get(f"{URL}/allocation").json()["decisions"]
    for l in people.values():
        assert l["current_supervise"] <= max(l["max_supervise"], 0) or not l["confirmed_here"]
        assert l["current_co_supervise"] <= l["max_co_supervise"]
    slots = {p["id"]: p["slots"] for p in api.get(f"{URL}/projects").json()}
    for stage in stages:
        booked = set()
        for pid, d in api.get(f"{URL}/panels/{stage}").json()["decisions"].items():
            team = {pairs[pid]["supervisor_id"], pairs[pid]["co_supervisor_id"]}
            assert len(d["member_ids"]) == 2 and not set(d["member_ids"]) & team
            assert not ("S01" in team and "S02" in d["member_ids"])
            assert not ("S02" in team and "S01" in d["member_ids"])
            for m in d["member_ids"]:
                assert people[m]["available"] and (m, slots[pid].get(stage)) not in booked
                booked.add((m, slots[pid].get(stage)))
    for pid, d in pairs.items():
        assert people[d["supervisor_id"]]["available"] and people[d["co_supervisor_id"]]["available"]
    return pairs


@pytest.mark.parametrize("leaving", [["S05"], ["S01"], ["S06", "S11"]])
def test_repair_fixes_everything_after_a_lecturer_leaves(api, leaving):
    confirm_all(api)
    for stage in ("TAF", "Final Viva"):
        confirm_panels(api, stage)
    before = check_everything(api, ["TAF", "Final Viva"])
    old_taf = api.get(f"{URL}/panels/TAF").json()["decisions"]
    plan = api.post(f"{URL}/repair/run", json={"leaving": leaving, "from_stage": "PP1"}).json()
    broken = {k for k, d in before.items() if {d["supervisor_id"], d["co_supervisor_id"]} & set(leaving)}
    assert {r["project_id"] for r in plan["rows"] if r["forced"]} == broken
    assert api.get(f"{URL}/allocation").json()["decisions"] == before   # nothing changed yet
    applied = api.post(f"{URL}/repair/apply")
    if any(r.get("problem") for r in plan["rows"]) or any(r["missing"] for r in plan["panel_rows"]):
        assert applied.status_code == 409
        return
    assert applied.status_code == 200
    after = check_everything(api, ["Final Viva"])
    changed = {k for k in before if [before[k][x] for x in ("supervisor_id", "co_supervisor_id")]
               != [after[k][x] for x in ("supervisor_id", "co_supervisor_id")]}
    assert changed == {r["project_id"] for r in plan["rows"]}
    assert api.get(f"{URL}/panels/TAF").json()["decisions"] == old_taf  # finished stage untouched
    assert api.post(f"{URL}/repair/apply").status_code == 409
    assert api.get(f"{URL}/overview").json()["broken"] == 0


def test_repair_reasons_are_true(api):
    """Every optional move must really be worth its cost."""
    from app.supervisor.routes import current, make_repair
    confirm_all(api)
    service, store = current()
    seen = 0
    for l in ("S01", "S02", "S05", "S06", "S12"):
        repair, _, _ = make_repair(service, store, [l])
        for stability in (0, 0.1, 0.5):
            for row in repair.run(stability)["rows"]:
                if not row["forced"]:
                    seen += 1
                    assert row["gain"] >= -0.05 or row["left_out_if_stays"] > 0
        # no other team moves when moving costs the most
        assert len(repair.moved(repair.solve(1))) <= len(repair.moved(repair.solve(0)))
    assert seen


def test_repair_after_a_decline_and_a_stale_plan(api):
    confirm_all(api)
    pairs = api.get(f"{URL}/allocation").json()["decisions"]
    s = pairs["P03"]["supervisor_id"]
    api.put(f"{lecturer(api, s)}/teams/P03", json={"accept": False, "reason": "Too busy"})
    assert api.get(f"{URL}/overview").json()["broken"] == 1
    plan = api.post(f"{URL}/repair/run", json={}).json()
    row = next(r for r in plan["rows"] if r["project_id"] == "P03")
    assert row["forced"] and "declined" in row["why"][0] and row["new"][0]["id"] != s
    assert api.delete(f"{URL}/projects/P05/decision").status_code == 200
    assert api.post(f"{URL}/repair/apply").status_code == 409   # the plan is out of date
    assert api.post(f"{URL}/repair/run", json={"leaving": ["XX"]}).status_code == 404


def test_rules_slots_and_final_list(api):
    url = f"{URL}/projects/P01/rules"
    assert api.put(url, json={"departments": ["Nope"]}).status_code == 422
    assert api.put(url, json={"departments": ["Software Engineering"],
                              "slots": {"PP1": "Monday 9:00"}}).status_code == 200
    projects = api.get(f"{URL}/projects").json()
    assert len(projects) == 12 and projects[0]["slots"] == {"PP1": "Monday 9:00"}
    row = next(r for r in rows(api) if r["project_id"] == "P01")
    assert row["supervisor"]["department"] == "Software Engineering"
    confirm_all(api)
    confirm_panels(api, "PP1")
    assert api.put(url, json={"departments": ["Software Engineering"],
                              "slots": {"PP1": "Later"}}).status_code == 409
    final = api.get(f"{URL}/final-list").json()
    assert len(final) == 12 and final[0]["PP1 time"] == "Monday 9:00" and final[0]["PP1 panel"]
    assert send(api).status_code == 201   # new ids still work after sample projects were edited


def test_panels_mix_departments(api):
    confirm_all(api)
    people = {l["id"]: l["department"] for l in api.get(f"{URL}/lecturers").json()}
    pairs = api.get(f"{URL}/allocation").json()["decisions"]
    for p in api.post(f"{URL}/panels/PP2/run", json={"size": 2}).json()["rows"]:
        home = people[pairs[p["project_id"]]["supervisor_id"]]
        assert any(m["department"] != home for m in p["members"]) or p["problem"]


AUTH = "/api/auth"


def visitor(api):
    return TestClient(api.app, client=("127.0.0.1", 50001))


def test_every_page_needs_the_right_role(api):
    """Every admin and student address is closed to everyone else."""
    checked = 0
    for path, methods in api.app.openapi()["paths"].items():
        if path.startswith("/api/supervisor") or path.startswith("/api/site/messages") \
                or path == f"{AUTH}/users" or path == f"{AUTH}/admins":
            allowed, wrong = "admin", api.student
        elif path.startswith("/api/student"):
            allowed, wrong = "student", api
        else:
            continue
        for method in methods:
            address = path.replace("{", "").replace("}", "")
            assert visitor(api).request(method, address, json={}).status_code == 401, address
            assert wrong.request(method, address, json={}).status_code == 403, (allowed, address)
            checked += 1
    assert checked > 25


def test_accounts(api):
    new = {"email": "It23393134@My.Sliit.lk", "student_id": "it23393134", "name": "A Student",
           "password": "long enough"}
    a = visitor(api)
    assert a.post(f"{AUTH}/register", json={**new, "student_id": "123"}).status_code == 422
    for bad in ("nobody", "a@b", "a b@c.lk", "@my.sliit.lk", ""):
        assert a.post(f"{AUTH}/register", json={**new, "email": bad}).status_code == 422
    assert a.post(f"{AUTH}/register", json={**new, "password": "short"}).status_code == 422
    r = a.post(f"{AUTH}/register", json=new)
    assert r.status_code == 201 and r.json()["role"] == "student"
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    # nobody can take over an account, by student ID or by email
    b = visitor(api)
    assert b.post(f"{AUTH}/register", json={**new, "email": "x@y.lk"}).status_code == 409
    assert b.post(f"{AUTH}/register", json={**new, "student_id": "it99999999"}).status_code == 409
    assert "IT99999999" not in api.get(f"{AUTH}/users").text
    assert b.post(f"{AUTH}/first-admin", json={**new, "email": "boss@sliit.lk"}).status_code == 403
    login = lambda e, p: b.post(f"{AUTH}/login", json={"email": e, "password": p}).status_code
    assert login("it23393134@my.sliit.lk", "another one") == 401
    assert login("it23393134", "long enough") == 401        # the email is needed
    assert login("x@y.lk", "long enough") == 401
    assert login(" IT23393134@my.sliit.lk ", "long enough") == 200
    assert b.get(f"{AUTH}/me").json()["user"]["name"] == "A Student"
    assert "password" not in api.get(f"{AUTH}/users").text
    # change the password: the other browser is signed out
    assert b.post(f"{AUTH}/password", json={"old": "wrong", "new": "brand new one"}).status_code == 403
    assert b.post(f"{AUTH}/password", json={"old": "long enough", "new": "brand new one"}).status_code == 200
    assert a.get(f"{AUTH}/me").json()["user"] is None and b.get(f"{AUTH}/me").json()["user"]
    assert b.post(f"{AUTH}/logout").status_code == 200
    assert b.get(f"{STUDENT}/request").status_code == 401


def test_older_account_adds_an_email(api):
    from app.supervisor import auth
    from app.supervisor.routes import current
    store = current()[1]
    store.put("users", "BOSS", {"name": "Old Boss", "role": "admin",
                                "password": auth.hash_password("long enough")})
    v = visitor(api)
    assert v.post(f"{AUTH}/login", json={"email": "boss", "password": "long enough"}).status_code == 200
    assert v.get(f"{URL}/overview").status_code == 403
    assert v.post(f"{AUTH}/email", json={"email": "coordinator@my.sliit.lk"}).status_code == 409
    assert v.post(f"{AUTH}/email", json={"email": "boss@sliit.lk"}).status_code == 200
    assert v.get(f"{URL}/overview").status_code == 200
    assert v.post(f"{AUTH}/email", json={"email": "second@sliit.lk"}).status_code == 409
    w = visitor(api)
    assert w.post(f"{AUTH}/login", json={"email": "boss", "password": "long enough"}).status_code == 401
    assert w.post(f"{AUTH}/login", json={"email": "boss@sliit.lk", "password": "long enough"}).status_code == 200


def test_everything_is_read_from_the_database(api):
    from app.supervisor import data
    from app.supervisor.routes import current
    service, store = current()
    files, projects = data.load_files("sample")
    lecturers, saved = store.dataset()
    assert [(l.id, l.name, l.interests, len(l.papers), l.max_supervise, l.busy_slots) for l in lecturers] == [
        (l.id, l.name, l.interests, len(l.papers), l.max_supervise, l.busy_slots) for l in files]
    assert lecturers[0].papers[0]["abstract"] == files[0].papers[0]["abstract"]
    assert saved == projects and len(store.topics()) == 24
    assert store.import_dataset("sample") is False      # not imported twice
    store.put("imports", "dataset", "old files")
    assert store.import_dataset("sample") is True
    assert len(store.dataset()[0]) == len(files)


def test_first_admin_only_on_this_computer(api):
    from app.supervisor.routes import current
    store = current()[1]
    store.remove("users", "COORDINATOR@MY.SLIIT.LK")
    body = {"email": "boss@sliit.lk", "name": "Boss", "password": "long enough"}
    far = TestClient(api.app, client=("10.0.0.5", 5000))
    assert not far.get(f"{AUTH}/me").json()["needs_admin"]
    assert far.post(f"{AUTH}/first-admin", json=body).status_code == 403
    assert visitor(api).get(f"{AUTH}/me").json()["needs_admin"]
    assert visitor(api).post(f"{AUTH}/first-admin", json=body).status_code == 201


def test_wrong_passwords_are_limited_and_sessions_end(api):
    from app.supervisor import auth
    from app.supervisor.routes import current
    v = visitor(api)
    codes = [v.post(f"{AUTH}/login", json={"email": "coordinator@my.sliit.lk", "password": "x"}).status_code
             for _ in range(6)]
    assert codes == [401] * 5 + [429]
    good = {"email": "coordinator@my.sliit.lk", "password": "correct horse"}
    assert v.post(f"{AUTH}/login", json=good).status_code == 429
    auth._failed["coordinator@my.sliit.lk"] = (5, 0)
    assert v.post(f"{AUTH}/login", json=good).status_code == 200
    store = current()[1]
    for key, s in store.all("sessions").items():
        store.put("sessions", key, {**s, "until": 0})
    assert v.get(f"{URL}/overview").status_code == 401


def test_reset_and_new_admin_must_change_password(api):
    name = api.student.get(f"{AUTH}/me").json()["user"]["username"]
    given = api.post(f"{AUTH}/users/{name}/reset").json()
    assert api.student.get(f"{AUTH}/me").json()["user"] is None
    admin = api.post(f"{AUTH}/admins", json={"email": "second@sliit.lk", "name": "Second"}).json()
    for account, url in ((given, f"{STUDENT}/request"), (admin, f"{URL}/overview")):
        v = visitor(api)
        assert v.post(f"{AUTH}/login", json=account).json()["must_change"]
        assert v.get(url).status_code == 403
        assert v.post(f"{AUTH}/password", json={"old": account["password"], "new": "my own password"}).status_code == 200
        assert v.get(url).status_code == 200


def test_contact_messages(api):
    v, url = visitor(api), "/api/site/contact"
    body = {"name": "A Visitor", "email": "Visitor@Example.com", "about": "Question", "text": "How do I send my topic?"}
    for bad in ({"email": "nobody"}, {"about": "Spam"}, {"text": "short"}, {"name": " "}):
        assert v.post(url, json={**body, **bad}).status_code == 422
    assert [v.post(url, json=body).status_code for _ in range(6)] == [201] * 5 + [429]
    inbox = api.get("/api/site/messages").json()
    assert len(inbox) == 5 and inbox[0]["email"] == "visitor@example.com"
    assert api.get(f"{URL}/overview").json()["messages"] == 5
    one = f"/api/site/messages/{inbox[0]['id']}"
    assert api.put(f"{one}/done").status_code == 200
    assert api.get(f"{URL}/overview").json()["messages"] == 4
    assert api.delete(one).status_code == 200 and api.put(f"{one}/done").status_code == 404
    assert len(api.get("/api/site/messages").json()) == 4
