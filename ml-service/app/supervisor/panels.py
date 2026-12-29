"""STEP 5 - EVALUATION PANELS, also decided for all projects together.

Rules: never the project's supervisor or co-supervisor, never someone who
wrote a paper with them, never two projects in one time slot, never when busy,
and never more than the lecturer's panel limit for the stage.
If possible, at least one member comes from outside the supervisor's department.
"""
import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

SEAT = 1000
LOAD_COST = 6
MIX_COST = 200         # cost of a panel with nobody from another department
SAME_PANEL_BONUS = 10  # small push to keep examiners who know the project


def solve(scores, allowed, slots, limits, size=2, previous=None, outside=None,
          bonus=SAME_PANEL_BONUS):
    """Return {project index: [lecturer indexes]}. Panels may be incomplete.

    size: one number, or one number for each project.
    outside: project x lecturer, True if from another department than the supervisor.
    """
    projects, lecturers = scores.shape
    previous = previous or {}
    seats = [(p, l) for p in range(projects) for l in range(lecturers) if allowed[p, l]]
    if not seats:
        return {p: [] for p in range(projects)}
    cost = [-(SEAT + scores[p, l] + bonus * (l in previous.get(p, ())))
            for p, l in seats]
    sizes = [size] * projects if np.isscalar(size) else size
    rules = []
    for p in range(projects):
        rules.append(([i for i, s in enumerate(seats) if s[0] == p], sizes[p]))
    for l in range(lecturers):
        mine = [i for i, s in enumerate(seats) if s[1] == l]
        for slot in {slots[p] for p in range(projects) if slots[p]}:
            rules.append(([i for i in mine if slots[seats[i][0]] == slot], 1))

    rows, cols, values, low, high = [], [], [], [], []
    for r, (members, maximum) in enumerate(rules):
        rows += [r] * len(members)
        cols += members
        values += [1] * len(members)
        low.append(0)
        high.append(maximum)
    for l in range(lecturers):  # rising cost for each extra panel
        r = len(low)
        for i, s in enumerate(seats):
            if s[1] == l:
                rows.append(r); cols.append(i); values.append(1)
        for k in range(int(limits[l])):
            rows.append(r); cols.append(len(cost)); values.append(-1)
            cost.append(LOAD_COST * (k + 1))
        low.append(0)
        high.append(0)

    if outside is not None:
        for p in range(projects):
            members = [i for i, (q, l) in enumerate(seats) if q == p and outside[p, l]]
            if members:  # one outside member, or pay the cost
                rows += [len(low)] * (len(members) + 1)
                cols += members + [len(cost)]
                values += [1] * (len(members) + 1)
                low.append(1)
                high.append(np.inf)
                cost.append(MIX_COST)

    integer = np.zeros(len(cost))
    integer[:len(seats)] = 1
    answer = milp(cost, integrality=integer, bounds=Bounds(0, 1),
                  constraints=LinearConstraint(
                      coo_matrix((values, (rows, cols)), shape=(len(low), len(cost))).tocsr(),
                      low, high),
                  options={"time_limit": 30, "mip_rel_gap": 1e-6})
    if answer.x is None:
        raise RuntimeError(f"The panels could not be solved: {answer.message}")
    result = {p: [] for p in range(projects)}
    for i, (p, l) in enumerate(seats):
        if answer.x[i] > 0.5:
            result[p].append(l)
    return {p: sorted(ls, key=lambda l: -scores[p, l]) for p, ls in result.items()}
