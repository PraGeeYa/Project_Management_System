"""Lecturer ratings: the test of the system with real SLIIT lecturers.

Each lecturer rates topics from 1 to 5 WITHOUT seeing the system's score, so
the system cannot influence the answer. The topics are chosen to be fair: some
the model scores high for this lecturer, some in the middle and some low.
"""
import random

import numpy as np


PER_LECTURER = 12


def score_tables(service, topics):
    """(our scores, closest-paper baseline), each topic x lecturer."""
    tables = [service.table(t) for t in topics]
    # raw values, not capped at 100, so that the order is never lost
    return (np.array([service.model.raw(t) for t in tables]),
            np.array([t[:, 0] for t in tables]))


def choose_topics(service, topics, lecturer_id):
    """A mix of high, middle and low scoring topics, in random order."""
    j = service.position[lecturer_id]
    scores = score_tables(service, topics)[0][:, j]
    rng = random.Random(f"ratings-{lecturer_id}")
    order = list(np.argsort(-scores, kind="stable"))
    third, each = len(order) // 3, PER_LECTURER // 3
    groups = order[:third], order[third:2 * third], order[2 * third:]
    chosen = [i for g in groups for i in rng.sample(g, min(each, len(g)))]
    rng.shuffle(chosen)
    return [topics[i].id for i in chosen]


def order_error(ratings, scores):
    """Weighted share of topic pairs in the wrong order (0 best, 0.5 = guessing).

    ratings: {lecturer: {topic: 1-5}}, scores: {lecturer: {topic: number}}.
    The same measure as Experiment 2 in scripts/train_model.py.
    """
    wrong = total = pairs = 0
    for person, given in ratings:
        items = list(given.items())
        for n, (a, x) in enumerate(items):
            for b, y in items[n + 1:]:
                gap = x - y
                if gap == 0:
                    continue
                order = (scores[person][a] - scores[person][b]) * gap
                wrong += abs(gap) * (0.5 if order == 0 else order < 0)
                total += abs(gap)
                pairs += 1
    return (wrong / total if total else None), pairs


def results(service, topics, ratings):
    """Compare the system with the ratings collected so far."""
    ratings = {k: v for k, v in ratings.items() if v and k in service.position}
    row = {t.id: i for i, t in enumerate(topics)}
    ratings = {k: {t: r for t, r in v.items() if t in row} for k, v in ratings.items()}
    out = {"lecturers": len(ratings), "ratings": sum(map(len, ratings.values())),
           "pairs": 0, "methods": [], "by_rating": [], "rows": []}
    if not out["ratings"]:
        return out
    tables = dict(zip(("Our model", 'Only "closest paper"'), score_tables(service, topics)))
    people = list(ratings.items())
    rng = np.random.default_rng(0)
    for name, table in tables.items():
        scores = {p: {t: table[row[t], service.position[p]] for t in given} for p, given in people}
        error, out["pairs"] = order_error(people, scores)
        if error is None:
            continue
        method = {"name": name, "error": round(float(error), 3), "low": None, "high": None}
        if len(people) >= 5:  # a range from fewer people would mean very little
            sample = [order_error([people[i] for i in rng.integers(0, len(people), len(people))],
                                  scores)[0] for _ in range(500)]
            sample = [s for s in sample if s is not None]
            method["low"], method["high"] = (round(float(v), 3)
                                             for v in np.percentile(sample, [2.5, 97.5]))
        out["methods"].append(method)

    shown = np.array([service.model.scores(service.table(t)) for t in topics])
    for number, (person, given) in enumerate(sorted(people), 1):
        for topic, rating in given.items():  # no names, so it is safe to export
            j = service.position[person]
            out["rows"].append({"lecturer": f"L{number:02d}", "topic": topic, "rating": rating,
                                "system_score": round(float(shown[row[topic], j]), 1),
                                "closest_paper": round(float(
                                    tables['Only "closest paper"'][row[topic], j]), 4)})
    for level in range(1, 6):
        values = [r["system_score"] for r in out["rows"] if r["rating"] == level]
        out["by_rating"].append({"rating": level, "count": len(values),
                                 "average_score": round(float(np.mean(values)), 1) if values else None})
    return out
