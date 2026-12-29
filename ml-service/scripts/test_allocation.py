"""Experiment 3: is deciding all projects together better than one by one?

Uses the same real researchers as train_model.py. Their hidden papers act as
student projects, and places are limited (each researcher can take 2).
  python scripts/test_allocation.py --gold gold
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from app.supervisor import allocation  # noqa: E402
from app.supervisor.data import Lecturer, Project  # noqa: E402
from app.supervisor.model import MODEL_PATH  # noqa: E402
from app.supervisor.service import Service  # noqa: E402
from train_model import load_authorship  # noqa: E402

TRIALS, PROJECTS, PLACES = 10, 70, 2

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--gold", type=Path, required=True)
    documents, queries, _ = load_authorship(parser.parse_args().gold)
    people = {}
    for d in documents:
        people.setdefault(d.owner, Lecturer(d.owner, d.owner, max_supervise=PLACES,
                                            max_co_supervise=PLACES)).papers.append(
            {"title": d.title, "abstract": d.text, "year": d.year})
    projects = [Project(str(i), q["title"], q["abstract"]) for i, (_, q) in enumerate(queries)]
    service = Service("research", list(people.values()), projects)

    rng, rows = np.random.default_rng(0), []
    for trial in range(TRIALS):
        x = service.inputs([projects[i] for i in rng.choice(len(projects), PROJECTS, False)])
        rows.append({"method": "one by one", **allocation.one_by_one_average(x)})
        for fairness in (0, 0.3, 1):
            rows.append({"method": f"together, fairness {fairness}",
                         **allocation.summary(x, allocation.solve(x, fairness))})
        print(f"trial {trial + 1} of {TRIALS} done")
    table = pd.DataFrame(rows).groupby("method").mean().round(3)
    print(table.T.to_string())
    saved = json.loads(MODEL_PATH.read_text())
    saved["info"]["allocation_test"] = {"trials": TRIALS, "projects": PROJECTS,
                                        "researchers": len(people), "places_each": PLACES,
                                        "results": table.T.to_dict()}
    MODEL_PATH.write_text(json.dumps(saved, indent=2))
