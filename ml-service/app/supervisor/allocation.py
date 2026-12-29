"""STEP 3 and 4 - RULES AND FAIR ALLOCATION.

All projects are decided together with integer programming (scipy "milp").
Each yes/no variable means: "project p gets supervisor s and co-supervisor c".

Goal:  maximise  suitability  +  student choice bonus  -  fairness x workload cost
Rules: one pair per project, nobody over capacity, only allowed lecturers.

The workload cost of each extra project grows as a lecturer fills up, so with
fairness above 0 the work spreads to people who have more room.
"""
from dataclasses import dataclass

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

CHOICE_POINTS = 30   # points for a first choice when student choice = 1
CHOICE_SHARE = [1, 0.6, 0.3]  # first, second and third choice
CO_WEIGHT = 0.3      # the co-supervisor matters less than the supervisor
UNASSIGNED = 1000   # leaving a project without a pair is always the worst option
LOAD_COST = 20      # points lost by the last free place when fairness = 1


@dataclass
class Inputs:
    scores: np.ndarray        # project x lecturer, 0-100
    gap: np.ndarray           # project x supervisor x co-supervisor, 0-100
    can_supervise: np.ndarray     # project x lecturer, True/False
    can_co_supervise: np.ndarray  # project x lecturer, True/False
    room: np.ndarray          # places left to supervise, per lecturer
    co_room: np.ndarray       # places left to co-supervise, per lecturer
    capacity: np.ndarray
    co_capacity: np.ndarray
    bonus: np.ndarray | None = None   # student choice points, project x lecturer
    choices: list | None = None       # each project's lecturer indexes, first choice first
    # Used only when a confirmed plan is repaired (see repair.py)
    keep: dict | None = None          # project -> its present (supervisor, co-supervisor)
    locked: dict | None = None        # project -> pair that must not change
    extra: object = None              # function (p, s, c) -> points, for the cost of a change

    def __post_init__(self):
        if self.bonus is None:
            self.bonus = np.zeros(self.scores.shape)


def pair_value(x, p, s, c):
    """Supervisor suitability + 0.3 x the co-supervisor value.

    Co-supervisor value = half own suitability, half filling the gap.
    """
    return x.scores[p, s] + CO_WEIGHT * (0.5 * x.scores[p, c] + 0.5 * x.gap[p, s, c])


def solve(x, fairness=0.3, candidates=12):
    """Return {project index: (supervisor index, co-supervisor index)}."""
    projects, lecturers = x.scores.shape
    while True:
        result = _solve(x, fairness, min(candidates, lecturers))
        if len(result) == projects or candidates >= min(lecturers, 40):
            return result
        candidates *= 2  # look at more lecturers if someone was left out


def _solve(x, fairness, candidates):
    projects, lecturers = x.scores.shape
    pairs = []
    extra = x.extra or (lambda p, s, c: 0)
    for p in range(projects):
        if x.locked and p in x.locked:
            pairs.append((p, *x.locked[p]))
            continue
        order = np.argsort(-(x.scores[p] + x.bonus[p]), kind="stable")
        supervisors = [s for s in order if x.can_supervise[p, s] and x.room[s] > 0]
        old = x.keep[p][0] if x.keep and p in x.keep else None
        # the present supervisor is always one of the options
        supervisors = sorted(supervisors, key=lambda s: s != old)[:candidates]
        possible = [c for c in range(lecturers) if x.can_co_supervise[p, c] and x.co_room[c] > 0]
        for s in supervisors:
            ranked = sorted((c for c in possible if c != s),
                            key=lambda c: -pair_value(x, p, s, c) - extra(p, s, c))
            pairs += [(p, s, c) for c in ranked[:candidates]]
    if not pairs:
        return {}

    cost = [-(UNASSIGNED + x.bonus[p, s] + pair_value(x, p, s, c) + extra(p, s, c))
            for p, s, c in pairs]
    rows, cols, values, low, high = [], [], [], [], []

    def add_rule(entries, lo, hi):
        for col, value in entries:
            rows.append(len(low))
            cols.append(col)
            values.append(value)
        low.append(lo)
        high.append(hi)

    for p in range(projects):
        add_rule([(i, 1) for i, pair in enumerate(pairs) if pair[0] == p], 0, 1)
    for place, room, capacity in [(1, x.room, x.capacity), (2, x.co_room, x.co_capacity)]:
        for l in range(lecturers):
            mine = [(i, 1) for i, pair in enumerate(pairs) if pair[place] == l]
            if not mine:
                continue
            # one "seat" per free place; each next seat costs more
            seats = []
            for seat in range(int(room[l])):
                used = (capacity[l] - room[l] + seat + 1) / max(capacity[l], 1)
                seats.append((len(cost), -1))
                cost.append(fairness * LOAD_COST * used * (1 if place == 1 else CO_WEIGHT))
            add_rule(mine + seats, 0, 0)

    n = len(cost)
    integer = np.zeros(n)
    integer[:len(pairs)] = 1
    answer = milp(cost, integrality=integer, bounds=Bounds(0, 1),
                  constraints=LinearConstraint(
                      coo_matrix((values, (rows, cols)), shape=(len(low), n)).tocsr(), low, high),
                  options={"time_limit": 30, "mip_rel_gap": 1e-6})
    if answer.x is None:
        raise RuntimeError(f"The allocation could not be solved: {answer.message}")
    return {pairs[i][0]: (int(pairs[i][1]), int(pairs[i][2]))
            for i in range(len(pairs)) if answer.x[i] > 0.5}


def one_by_one(x, order=None):
    """Baseline: each project, in order, takes the best lecturer still free."""
    room, co_room, result = x.room.copy(), x.co_room.copy(), {}
    for p in (range(x.scores.shape[0]) if order is None else order):
        options = np.flatnonzero(x.can_supervise[p] & (room > 0))
        if not len(options):
            continue
        s = options[np.argmax(x.scores[p, options] + x.bonus[p, options])]
        others = [c for c in np.flatnonzero(x.can_co_supervise[p] & (co_room > 0)) if c != s]
        if not others:
            continue
        c = max(others, key=lambda c: pair_value(x, p, s, c))
        room[s] -= 1
        co_room[c] -= 1
        result[p] = (int(s), int(c))
    return result


def summary(x, result):
    """Numbers for comparing two allocations."""
    used = x.capacity - x.room
    for s, _ in result.values():
        used = used + (np.arange(len(used)) == s)
    active = x.capacity > 0
    load = used[active] / x.capacity[active]
    chosen = [x.scores[p, s] for p, (s, _) in result.items()]
    wishes = x.choices or []
    got = {p: list(wishes[p]).index(s) for p, (s, _) in result.items()
           if p < len(wishes) and s in wishes[p]}
    return {
        "teams_with_choices": sum(bool(w) for w in wishes),
        "got_first_choice": sum(rank == 0 for rank in got.values()),
        "got_any_choice": len(got),
        "projects_allocated": len(result),
        "projects_left_out": x.scores.shape[0] - len(result),
        "total_value": round(float(sum(pair_value(x, p, *r) for p, r in result.items())), 1),
        "average_supervisor_score": round(float(np.mean(chosen)), 1) if chosen else 0,
        "lowest_supervisor_score": round(float(min(chosen)), 1) if chosen else 0,
        "workload_spread": round(float(load.std()), 3),
    }


def one_by_one_average(x, orders=50):
    """The baseline depends on who comes first, so average many random orders."""
    rng = np.random.default_rng(0)
    runs = [summary(x, one_by_one(x, rng.permutation(x.scores.shape[0])))
            for _ in range(orders)]
    return {k: round(float(np.mean([r[k] for r in runs])), 3 if k == "workload_spread" else 1)
            for k in runs[0]}
