"""STEP 7 - REPAIRING A CONFIRMED PLAN (the main novelty of this component).

During the semester a lecturer may go on leave, decline a team or lose places.
One change can spread: a new supervisor may already be an examiner of the same
team, or may have written papers with one, so panels break too.

This step repairs supervisors, co-supervisors and panels together:
  1. Every broken role gets a new person.
  2. A team that is NOT broken moves only if the whole plan improves by more
     than the cost of the move. "Stability" sets that cost.
  3. The cost includes the examiners that would be lost (the knock-on effect).
  4. Every optional move is checked: the plan is solved again with that team
     staying where it is. The difference is the reason shown to the coordinator.
"""
import numpy as np

from . import allocation, panels

CHANGE_POINTS = 100   # cost of changing a supervisor when stability = 1
CO_SHARE = 0.5        # changing a co-supervisor costs half of that
SEAT_SHARE = 0.3      # losing one confirmed examiner costs 30% of that
KEEP_EXAMINER = 500   # valid examiners stay


class Repair:
    """service.lecturers must hold only the work from OUTSIDE this system."""

    def __init__(self, service, confirmed, seats, fairness=0.3, student_choice=0.5):
        """confirmed: {project id: (supervisor id, co-supervisor id)}
        seats: {stage: {project id: [lecturer ids]}} for stages still to come."""
        self.service, self.seats, self.fairness = service, seats, fairness
        self.projects = [p for p in service.projects if p.id in confirmed]
        at = service.position
        self.old = {i: (at[confirmed[p.id][0]], at[confirmed[p.id][1]])
                    for i, p in enumerate(self.projects)}
        self.x = service.inputs(self.projects, student_choice=student_choice)
        self.x.keep = self.old
        self.broken = self._find_broken()

    def _find_broken(self):
        """{project index: {"supervisor": [reasons], "co_supervisor": [reasons]}}"""
        broken = {}
        for i, pair in self.old.items():
            for role, person in zip(("supervisor", "co_supervisor"), pair):
                why = [w for w in self.service.blockers(
                           self.projects[i], person, co=role == "co_supervisor")
                       if not w.startswith("full")]
                if why:
                    broken.setdefault(i, {})[role] = why
        # someone may now have more teams than places
        for place, role, room in ((0, "supervisor", self.x.room),
                                  (1, "co_supervisor", self.x.co_room)):
            for person in {pair[place] for pair in self.old.values()}:
                mine = [i for i, pair in self.old.items()
                        if pair[place] == person and role not in broken.get(i, {})]
                too_many = len(mine) - int(room[person])
                if too_many > 0:  # the weakest matches lose their place
                    for i in sorted(mine, key=lambda i: self.x.scores[i, person])[:too_many]:
                        broken.setdefault(i, {})[role] = ["has no place left for this team"]
        return broken

    def lost_seats(self, i, s, c):
        """Confirmed examiners who may not stay if s and c lead this team."""
        shared, people = self.service.shared, self.service.lecturers
        team = {people[s].id, people[c].id}
        return [(stage, m) for stage, panel in self.seats.items()
                for m in panel.get(self.projects[i].id, ())
                if people[self.service.position[m]].available
                and (m in team or any((m, t) in shared for t in team))]

    def solve(self, stability, see_panels=True, locked=None):
        cost = stability * CHANGE_POINTS
        lost = {}

        def extra(i, s, c):
            if (i, s, c) not in lost:
                lost[i, s, c] = len(self.lost_seats(i, s, c)) if see_panels else 0
            before = self.old[i]
            return -cost * ((s != before[0]) + CO_SHARE * (c != before[1])
                            + SEAT_SHARE * lost[i, s, c])
        self.x.extra, self.x.locked = extra, locked
        try:
            return allocation.solve(self.x, self.fairness)
        finally:
            self.x.extra = self.x.locked = None

    def solve_patch_only(self, stability=0, see_panels=False):
        """Baseline 1: only the broken teams may change."""
        return self.solve(stability, see_panels,
                          {i: p for i, p in self.old.items() if i not in self.broken})

    def solve_from_zero(self):
        """Baseline 2: forget the old plan and allocate everything again."""
        return self.solve(0, see_panels=False)

    def plan_points(self, result, stability):
        """Points of a whole plan, including what its changes cost."""
        cost = stability * CHANGE_POINTS
        total = 0.0
        for i, (s, c) in result.items():
            total += (allocation.pair_value(self.x, i, s, c) + self.x.bonus[i, s]
                      - cost * ((s != self.old[i][0]) + CO_SHARE * (c != self.old[i][1])
                                + SEAT_SHARE * len(self.lost_seats(i, s, c))))
        for place, room, capacity, weight in ((0, self.x.room, self.x.capacity, 1),
                                              (1, self.x.co_room, self.x.co_capacity,
                                               allocation.CO_WEIGHT)):
            for person in range(len(room)):
                number = sum(pair[place] == person for pair in result.values())
                total -= sum(self.fairness * allocation.LOAD_COST * weight
                             * (capacity[person] - room[person] + k + 1) / max(capacity[person], 1)
                             for k in range(number))
        return total

    def moved(self, result):
        """Teams that change although nothing was wrong with them."""
        return [i for i, pair in result.items() if i not in self.broken and pair != self.old[i]]

    def summary(self, result):
        fixed = [self.x.scores[i, result[i][0]] for i in self.broken if i in result]
        return {
            "teams_left_out": len(self.projects) - len(result),
            "other_teams_moved": len(self.moved(result)),
            "examiners_lost": sum(len(self.lost_seats(i, *pair)) for i, pair in result.items()
                                  if pair != self.old[i]),
            "broken_teams_score": round(float(np.mean(fixed)), 1) if fixed else 0,
            "total_value": round(float(sum(allocation.pair_value(self.x, i, *pair)
                                           for i, pair in result.items())), 1)}

    def repair_panels(self, pairs):
        """{stage: {project id: (old members, new members)}} for panels that change."""
        service, changes = self.service, {}
        at = service.position
        for stage, panel in self.seats.items():
            items = [(p, *(service.lecturers[j].id for j in pairs[i]))
                     for i, p in enumerate(self.projects) if p.id in panel and i in pairs]
            if not items:
                continue
            slots = [p.slots.get(stage) for p, _, _ in items]
            allowed = np.array([[not service.panel_blockers(p, j, (s, c), slot)
                                 for j in range(len(service.lecturers))]
                                for (p, s, c), slot in zip(items, slots)])
            chosen = panels.solve(
                np.array([service.model.scores(service.table(p)) for p, _, _ in items]),
                allowed, slots, [l.max_panels for l in service.lecturers],
                [len(panel[p.id]) for p, _, _ in items],
                {k: {at[m] for m in panel[p.id]} for k, (p, _, _) in enumerate(items)},
                service.outside_department(items), KEEP_EXAMINER)
            for k, (p, _, _) in enumerate(items):
                new = [service.lecturers[j].id for j in chosen[k]]
                if set(new) != set(panel[p.id]):
                    changes.setdefault(stage, {})[p.id] = (panel[p.id], new)
        return changes

    def explain(self, result, stability):
        """One row for every team that changes, with a checked reason."""
        service, people = self.service, self.service.lecturers
        best, rows = self.plan_points(result, stability), []
        for i, project in enumerate(self.projects):
            if i in result and result[i] == self.old[i]:
                continue
            row = {"project_id": project.id, "project_title": project.title, "team": project.team,
                   "forced": i in self.broken,
                   "old": [service.person(j) for j in self.old[i]], "new": None}
            if i in self.broken:
                row["why"] = [f"{people[self.old[i][k]].name}: {'; '.join(self.broken[i][role])}"
                              for k, role in enumerate(("supervisor", "co_supervisor"))
                              if role in self.broken[i]]
            if i not in result:
                row["problem"] = "No allowed supervisor and co-supervisor pair has free places."
                rows.append(row)
                continue
            s, c = result[i]
            why_s = service.explain(project, s)
            mine = service.covered(project, s)
            fills = [t for t in service.covered(project, c) if t not in mine]
            row["new"] = [{**service.person(s), "score": why_s["score"], "level": why_s["level"],
                           "old_score": round(float(self.x.scores[i, self.old[i][0]]), 1),
                           "reasons": why_s["reasons"], "warning": why_s["warning"]},
                          {**service.person(c), "score": round(float(self.x.scores[i, c]), 1),
                           "level": service.level(self.x.scores[i, c]), "adds": fills}]
            row["examiners_lost"] = [people[service.position[m]].name + f" ({stage})"
                                     for stage, m in self.lost_seats(i, s, c)]
            if i not in self.broken:
                # the check: solve again with this team staying where it is
                stay = self.solve(stability, locked={i: self.old[i]})
                helped = [self.projects[k].title for k in result
                          if k != i and stay.get(k) != result[k]]
                row["gain"] = round(best - self.plan_points(stay, stability), 1)
                row["left_out_if_stays"] = len(result) - len(stay)
                row["why"] = [
                    (f"If this team stayed, {len(result) - len(stay)} team(s) would have no "
                     "supervisor." if len(stay) < len(result) else
                     f"If this team stayed, the whole plan would be {row['gain']:g} points worse, "
                     "even after counting the cost of moving it.")
                    + (f" Moving it helps: {'; '.join(helped[:3])}." if helped else "")]
            rows.append(row)
        return rows

    def run(self, stability=0.5):
        result = self.solve(stability)
        return {
            "stability": stability, "broken": len(self.broken), "teams": len(self.projects),
            "rows": self.explain(result, stability),
            "panels": {stage: {pid: {"old": old, "new": new} for pid, (old, new) in rows.items()}
                       for stage, rows in self.repair_panels(result).items()},
            "pairs": {self.projects[i].id: [self.service.lecturers[j].id for j in pair]
                      for i, pair in result.items()},
            "compare": {"patch_only": self.summary(self.solve_patch_only()),
                        "ours": self.summary(result),
                        "from_zero": self.summary(self.solve_from_zero())}}
