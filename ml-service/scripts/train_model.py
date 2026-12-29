"""Train and evaluate the suitability model on real researchers.

Data: "A Gold Standard Dataset for the Reviewer Assignment Problem"
(Stelmakh et al., TMLR 2025). Download it first (it is large, about 2.7 GB):
  git clone --depth 1 https://github.com/niharshah/goldstandard-reviewer-paper-match gold
  python scripts/train_model.py --gold gold

Experiment 1 (find the author): hide some papers of each researcher, then ask
  the model who wrote them. Tested with 5-fold cross-validation, so a
  researcher's hidden papers are never used to train the model that is tested on them.
Experiment 2 (expert ratings): compare the model's order with researchers' own
  expertise ratings, using the dataset's official error (lower is better).
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.supervisor.matching import FEATURES, Document, Matcher  # noqa: E402
from app.supervisor.model import SuitabilityModel  # noqa: E402

HIDDEN_PER_RESEARCHER = 6
PROFILE_SIZE = 20


def load_authorship(gold, seed=42):
    """Split each researcher's papers into a visible profile and hidden papers."""
    rng = np.random.default_rng(seed)
    papers = {}
    for path in (gold / "data" / "papers").glob("*.json"):
        p = json.loads(path.read_text(encoding="utf-8"))
        if p.get("title") and p.get("abstract"):
            papers[path.stem] = p
    owned = {}
    for path in sorted((gold / "data" / "participants").glob("*.json")):
        person = json.loads(path.read_text(encoding="utf-8"))
        ids = sorted({p["paperId"] for p in person["papers"]} & set(papers))
        if len(ids) >= HIDDEN_PER_RESEARCHER + 5:
            owned[path.stem] = list(rng.permutation(ids))
    hidden = {i for ids in owned.values() for i in ids[:HIDDEN_PER_RESEARCHER]}
    # a hidden paper is removed from EVERY profile, including co-authors'
    documents = [
        Document(person, papers[i]["title"], papers[i]["abstract"], papers[i].get("year"))
        for person, ids in owned.items()
        for i in [i for i in ids if i not in hidden][:PROFILE_SIZE]]
    queries = [(person, papers[i]) for person, ids in owned.items()
               for i in ids[:HIDDEN_PER_RESEARCHER]]
    authors = [{p for p, ids in owned.items() if any(papers[i] is q for i in ids)}
               for _, q in queries]
    return documents, queries, authors


def ranking_metrics(scores, labels):
    rows = []
    for s, y in zip(scores, labels):
        order = np.argsort(-s, kind="stable")
        hits = np.asarray(y)[order]
        first = int(np.argmax(hits))
        ideal = sum(1 / np.log2(i + 2) for i in range(min(5, hits.sum())))
        rows.append({"Top-1": first == 0, "Top-3": first < 3, "MRR": 1 / (first + 1),
                     "nDCG@5": sum(h / np.log2(i + 2)
                                   for i, h in enumerate(hits[:5])) / ideal})
    return pd.DataFrame(rows).mean().round(3).to_dict()


def experiment_1(gold):
    documents, queries, authors = load_authorship(gold)
    matcher = Matcher(documents)
    print(f"{len(matcher.owners)} researchers, {len(documents)} profile papers, "
          f"{len(queries)} hidden papers")
    tables = [matcher.features(q["title"], q["abstract"]) for _, q in queries]
    labels = [np.array([o in a for o in matcher.owners]) for a in authors]

    people = np.array([p for p, _ in queries])
    folds = np.array_split(np.random.default_rng(0).permutation(matcher.owners), 5)
    ours, boosted = [None] * len(queries), [None] * len(queries)
    for fold in folds:
        test = np.flatnonzero(np.isin(people, fold))
        # also drop papers that a test researcher co-wrote
        train = [i for i in range(len(queries)) if not authors[i] & set(fold)]
        model = SuitabilityModel.train([tables[i] for i in train], [labels[i] for i in train])
        tree = HistGradientBoostingClassifier(max_iter=80, max_leaf_nodes=8, random_state=0,
                                              class_weight="balanced")
        tree.fit(np.vstack([tables[i] for i in train]),
                 np.concatenate([labels[i] for i in train]))
        for i in test:
            ours[i] = model.raw(tables[i])
            boosted[i] = tree.predict_proba(tables[i])[:, 1]

    rng = np.random.default_rng(1)
    results = {"Random order": ranking_metrics([rng.random(len(y)) for y in labels], labels)}
    for j, name in enumerate(FEATURES):
        results[f"Only {name}"] = ranking_metrics([t[:, j] for t in tables], labels)
    results["Gradient boosting"] = ranking_metrics(boosted, labels)
    results["Our model"] = ranking_metrics(ours, labels)
    print("\nEXPERIMENT 1: who wrote this hidden paper? (higher is better)")
    print(pd.DataFrame(results).T.to_string())

    final = SuitabilityModel.train(tables, labels)
    # typical scores of real authors: used to label matches strong / good / weak
    real = np.concatenate([final.raw(t)[y] for t, y in zip(tables, labels)])
    final.info["reference"] = float(np.percentile(real, 90))
    real = real * final.points
    levels = {f"p{p}": round(float(np.percentile(real, p)), 1) for p in (10, 25, 50)}
    return final, results, {"researchers": len(matcher.owners),
                            "hidden_papers": len(queries), "author_score_levels": levels}


def rating_error(predictions, ratings, people):
    """The dataset's official metric: weighted share of wrongly ordered pairs."""
    wrong = total = 0
    for person in people:
        items = list(ratings[person].items())
        for i, (a, true_a) in enumerate(items):
            for b, true_b in items[i + 1:]:
                gap = true_a - true_b
                order = (predictions[person][a] - predictions[person][b]) * gap
                total += abs(gap)
                wrong += abs(gap) * (0.5 if order == 0 else order < 0)
    return wrong / total


def experiment_2(gold, model):
    frame = pd.read_csv(gold / "data" / "evaluations.csv", sep="\t", dtype=str)
    ratings = {}
    for _, row in frame.iterrows():
        ratings[row["ParticipantID"]] = {
            row[f"Paper{i}"]: float(row[f"Expertise{i}"])
            for i in range(1, 11) if isinstance(row[f"Paper{i}"], str)}
    rated = {p for r in ratings.values() for p in r}

    methods = {name: [] for name in ["Only closest_paper", "Our model"]}
    for n in range(1, 11):
        folder = gold / "evaluation_datasets" / f"d_20_{n}"
        documents = []
        for path in (folder / "archives").glob("*.jsonl"):
            for line in path.read_text(encoding="utf-8").splitlines():
                p = json.loads(line)
                info = json.loads((gold / "data" / "papers" / f"{p['id']}.json").read_text(encoding="utf-8"))
                documents.append(Document(path.stem.lstrip("~"),
                                          p["content"]["title"] or "", p["content"]["abstract"] or "",
                                          info.get("year")))
        matcher = Matcher(documents)
        papers = json.loads((folder / "submissions.json").read_text(encoding="utf-8"))
        out = {name: {o: {} for o in matcher.owners} for name in methods}
        for paper in rated:
            c = papers[paper]["content"]
            table = matcher.features(c["title"] or "", c["abstract"] or "")
            for name, values in [("Only closest_paper", table[:, 0]),
                                 ("Our model", model.raw(table))]:
                for owner, value in zip(matcher.owners, values):
                    out[name][owner][paper] = float(value)
        for name in methods:
            methods[name].append(out[name])
    for label, code in [("TPMS (published)", "tpms"), ("SPECTER (published)", "specter"),
                        ("SPECTER2 (published)", "spector2")]:
        methods[label] = [json.loads((gold / "predictions" / f"{code}_d_20_{n}_ta.json").read_text())
                          for n in range(1, 11)]

    people = list(ratings)
    rng = np.random.default_rng(0)
    pools = [rng.choice(people, len(people)) for _ in range(200)]
    results = {}
    for name, runs in methods.items():
        error = np.mean([rating_error(r, ratings, people) for r in runs])
        boot = [np.mean([rating_error(r, ratings, pool) for r in runs[:3]]) for pool in pools]
        results[name] = {"error": round(float(error), 3),
                         "low": round(float(np.percentile(boot, 2.5)), 3),
                         "high": round(float(np.percentile(boot, 97.5)), 3)}
    print("\nEXPERIMENT 2: agreement with researchers' ratings (lower error is better)")
    print(pd.DataFrame(results).T.to_string())
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--gold", type=Path, required=True)
    gold = parser.parse_args().gold
    model, first, size = experiment_1(gold)
    print("\nLearned weights:", dict(zip(FEATURES, model.weights.round(2).tolist())))
    second = experiment_2(gold, model)
    model.info = {"reference": model.info["reference"], "trained_on": "Gold Standard Reviewer Assignment dataset (authorship)",
                  **size, "find_the_author": first, "expert_ratings_error": second}
    model.save()
    print("\nSaved models/suitability_model.json")


if __name__ == "__main__":
    main()
