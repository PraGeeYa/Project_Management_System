"""Experiment 4: what is the best way to repair a plan when lecturers leave?

Uses the same real researchers as train_model.py. A full plan is made
(supervisors, co-supervisors and examiners), then 3 busy supervisors leave.
  python scripts/test_repair.py --gold gold
"""
import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from app.supervisor import allocation  # noqa: E402
from app.supervisor.data import Lecturer, Project  # noqa: E402
from app.supervisor.model import MODEL_PATH  # noqa: E402
from app.supervisor.repair import Repair  # noqa: E402
from app.supervisor.service import Service  # noqa: E402
from train_model import load_authorship  # noqa: E402

TRIALS, PROJECTS, PLACES, LEAVE = 20, 70, 2, 3
STAGES = ["Proposal", "PP1", "PP2", "Final Viva"]

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--gold", type=Path, required=True)
    documents, queries, _ = load_authorship(parser.parse_args().gold)
    people = {}
    for d in documents:
        people.setdefault(d.owner, Lecturer(d.owner, d.owner, max_supervise=PLACES,
                                            max_co_supervise=PLACES)).papers.append(
            {"title": d.title, "abstract": d.text, "year": d.year})
    everything = [Project(str(i), q["title"], q["abstract"]) for i, (_, q) in enumerate(queries)]
    service = Service("research", list(people.values()), everything)
    everyone = service.lecturers

    rng, rows = np.random.default_rng(0), []
    for trial in range(TRIALS):
        projects = [everything[i] for i in rng.choice(len(everything), PROJECTS, False)]
        service.lecturers, service.projects = everyone, projects
        plan = allocation.solve(service.inputs(projects), 0.3)
        name = [l.id for l in everyone]
        confirmed = {projects[i].id: (name[s], name[c]) for i, (s, c) in plan.items()}
        items = [(p, *confirmed[p.id]) for p in projects if p.id in confirmed]
        panel = {r["project_id"]: [m["id"] for m in r["members"]]
                 for r in service.make_panels("PP1", items, 2, mix=False)["rows"]}
        busy = sorted(sorted({s for s, _ in confirmed.values()}),
                      key=lambda n: -sum(s == n for s, _ in confirmed.values()))
        leaving = set(rng.choice(busy[:len(busy) // 2], LEAVE, False))
        service.lecturers = [replace(l, available=l.id not in leaving) for l in everyone]
        repair = Repair(service, confirmed, {stage: panel for stage in STAGES})
        for method, result in [
                ("only broken teams change", repair.solve_patch_only()),
                ("only broken teams change, panels seen", repair.solve_patch_only(0.5, True)),
                ("our repair", repair.solve(0.5)),
                ("our repair, panels ignored", repair.solve(0.5, see_panels=False)),
                ("allocate everything again", repair.solve_from_zero())]:
            rows.append({"method": method, "broken_teams": len(repair.broken),
                         **repair.summary(result)})
        print(f"trial {trial + 1} of {TRIALS} done")
    frame = pd.DataFrame(rows)
    table = frame.groupby("method", sort=False).mean().round(2)
    print(table.T.to_string())
    ours = frame[frame.method == "our repair"].reset_index(drop=True)
    for other in ("only broken teams change", "only broken teams change, panels seen",
                  "our repair, panels ignored"):
        theirs = frame[frame.method == other].reset_index(drop=True)
        for column in ("broken_teams_score", "examiners_lost", "total_value"):
            gap = (ours[column] - theirs[column]).to_numpy()
            boot = [rng.choice(gap, len(gap)).mean() for _ in range(2000)]
            print(f"ours - {other}: {column} {gap.mean():+.2f} "
                  f"(95% range {np.percentile(boot, 2.5):+.2f} to {np.percentile(boot, 97.5):+.2f})")
    saved = json.loads(MODEL_PATH.read_text())
    saved["info"]["repair_test"] = {"trials": TRIALS, "projects": PROJECTS, "leaving": LEAVE,
                                    "researchers": len(people), "results": table.T.to_dict()}
    MODEL_PATH.write_text(json.dumps(saved, indent=2))
