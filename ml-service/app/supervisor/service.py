"""Joins all the steps together: match -> rules -> allocate -> explain."""
import re

import numpy as np
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer

from . import allocation, data, panels
from .matching import FEATURES, Document, Matcher
from .model import SuitabilityModel

# Words that appear in most projects and say nothing about the topic
GENERIC = set("""system systems using based use used student students project projects
data approach method methods model models study research analysis application applications
undergraduate undergraduates university final year new support like generate real help
machine learning work learned identify measure need needs show shows test tests early late
uses find finds build builds many ask semester better different provide provides paper people compare several clear useful users user""".split())

SIMILAR = 0.35  # projects above this similarity are shown as "very similar"

REASONS = {
    "closest_paper": "one paper is very close to this topic",
    "several_papers": "several papers are related to this topic",
    "topic_match": "the overall research area matches",
    "recent_work": "the related work is recent",
}


class Service:
    def __init__(self, source, lecturers, projects):
        self.source = source
        self.lecturers = lecturers
        self.projects = projects
        self.position = {l.id: i for i, l in enumerate(lecturers)}
        self.model = SuitabilityModel.load()
        self.matcher = Matcher(data.documents(lecturers), [l.id for l in lecturers])
        self.words = [{t for t in self.matcher.owner_terms(l.id)} for l in lecturers]
        self.shared = data.shared_papers(lecturers)
        self.declined = set()  # (project id, lecturer id) pairs

    # ---------- matching ----------
    def table(self, project):
        return self.matcher.features(project.title, project.text)

    def topics(self, project, limit=10):
        """Main single-word topics of a project with their importance."""
        terms = [(t, w) for t, w in self.matcher.term_weights(project.title, project.text)
                 if " " not in t and len(t) > 2 and t not in GENERIC]
        return terms[:limit]

    def covered(self, project, lecturer):
        return [t for t, _ in self.topics(project) if t in self.words[lecturer]]

    def gap_scores(self, project):
        """For each supervisor and co-supervisor pair: how much of what the
        supervisor does NOT cover does the co-supervisor cover? (0-100)"""
        topics = self.topics(project)
        if not topics:
            return np.zeros((len(self.lecturers),) * 2)
        weight = np.array([w for _, w in topics])
        knows = np.array([[t in words for t, _ in topics] for words in self.words], float)
        missing = (1 - knows) * weight
        total = missing.sum(axis=1, keepdims=True)
        return 100 * np.divide(missing @ knows.T, total,
                               out=np.zeros((len(knows), len(knows))), where=total > 0)

    def level(self, score):
        levels = self.model.info["author_score_levels"]
        for name, key in (("strong", "p50"), ("good", "p25"), ("possible", "p10")):
            if score >= levels[key]:
                return name
        return "weak"

    # ---------- rules ----------
    def blockers(self, project, lecturer, co=False):
        """Reasons why this lecturer cannot take this project."""
        l, why = self.lecturers[lecturer], []
        if not l.available:
            why.append("not available this semester")
        if (project.id, l.id) in self.declined:
            why.append("declined this project")
        if not co and not l.can_supervise:
            why.append("not allowed to be a main supervisor")
        if project.departments and l.department not in project.departments:
            why.append(f"the project only accepts {' or '.join(project.departments)}")
        used, limit = ((l.current_co_supervise, l.max_co_supervise) if co
                       else (l.current_supervise, l.max_supervise))
        if used >= limit and (co or l.can_supervise):
            why.append(f"full ({used} of {limit} {'co-supervision ' if co else ''}places used)")
        return why

    def inputs(self, projects, extra_room=None, student_choice=0.0):
        n = len(self.lecturers)
        get = lambda name: np.array([getattr(l, name) for l in self.lecturers])
        ok = lambda co: np.array([[not [w for w in self.blockers(p, i, co)
                                        if not w.startswith("full")] for i in range(n)]
                                  for p in projects]).reshape(len(projects), n)
        capacity, co_capacity = get("max_supervise"), get("max_co_supervise")
        room = np.maximum(capacity - get("current_supervise"), 0)
        if extra_room is not None:
            capacity[extra_room] += 1
            room[extra_room] += 1
        choices = [[self.position[i] for i in p.preferences if i in self.position]
                   for p in projects]
        scores = np.array([self.model.scores(self.table(p)) for p in projects])
        # A choice gives extra points, but never for a weak match: students
        # cannot get a lecturer who does not know the topic just by asking.
        bonus = np.zeros((len(projects), n))
        for i, wishes in enumerate(choices):
            for lecturer, share in zip(wishes, allocation.CHOICE_SHARE):
                if self.level(scores[i, lecturer]) != "weak":
                    bonus[i, lecturer] = student_choice * allocation.CHOICE_POINTS * share
        return allocation.Inputs(
            bonus=bonus, choices=choices,
            scores=scores,
            gap=np.array([self.gap_scores(p) for p in projects]),
            can_supervise=ok(False), can_co_supervise=ok(True),
            room=room, co_room=np.maximum(co_capacity - get("current_co_supervise"), 0),
            capacity=capacity, co_capacity=co_capacity)

    # ---------- explanations ----------
    def explain(self, project, lecturer):
        table = self.table(project)
        contributions = self.model.contributions(table)[lecturer]
        raw = self.model.raw(table) * self.model.points
        score = float(min(raw[lecturer], 100))
        documents = self.matcher.evidence(project.title, project.text,
                                          self.lecturers[lecturer].id)
        order = np.argsort(-contributions)
        return {
            "score": round(score, 1),
            "level": self.level(score),
            "average_score": round(float(raw.mean()), 1),
            "contributions": [{"feature": f, "points": round(float(c), 1)}
                              for f, c in zip(FEATURES, contributions)],
            "reasons": [REASONS[FEATURES[i]] for i in order
                        if contributions[i] >= 3][:3],
            "covered_topics": self.covered(project, lecturer),
            "papers": [{"title": d.title if d.kind == "paper" else f"Interests: {d.text}",
                        "year": d.year, "similarity": round(s, 2)} for d, s in documents],
            "warning": self.warning(project, lecturer, score),
        }

    def warning(self, project, lecturer, score):
        share, unknown = self.matcher.known_share(project.title, project.text)
        if share < 0.6:
            words = ", ".join([w for w in unknown if w not in GENERIC][:5])
            return f"Low confidence: no lecturer has written about {words}. Please check by hand."
        if score < self.model.info["author_score_levels"]["p10"]:
            return "Low confidence: no close match was found. Please check by hand."
        if len(self.lecturers[lecturer].papers) < 2:
            return "Low confidence: this lecturer has very little publication data."
        return None

    def person(self, lecturer):
        l = self.lecturers[lecturer]
        return {"id": l.id, "name": l.name, "role": l.role, "department": l.department}

    def matches(self, project):
        """Every lecturer, best first, with the reason if they are blocked."""
        scores = self.model.scores(self.table(project))
        return [{**self.person(i), "score": round(float(scores[i]), 1),
                 "level": self.level(scores[i]),
                 "covered_topics": self.covered(project, i),
                 "blocked_because": self.blockers(project, i)}
                for i in np.argsort(-scores, kind="stable")]

    # ---------- student help ----------
    def check_abstract(self, project):
        """Simple rules that warn a student when matching may not work well."""
        words = re.findall(r"[A-Za-z][A-Za-z-]+", project.abstract)
        share, unknown = self.matcher.known_share(project.title, project.text)
        unknown = [w for w in unknown if w not in GENERIC and len(w) > 3]
        best = max(self.model.scores(self.table(project)))
        advice = []
        if len(words) < 50:
            advice.append(f"Your abstract has {len(words)} words. Write at least 50 so the "
                          "system can understand your topic.")
        if not project.keywords.strip():
            advice.append("Add 3 to 5 keywords, such as your method and your subject area.")
        if len(self.topics(project)) < 5:
            advice.append("Use more specific words: name your method, your data and who will use it.")
        if share < 0.6 and unknown:
            advice.append("No lecturer has written about these words: "
                          f"{', '.join(unknown[:6])}. Check the spelling, or explain them with "
                          "more common words.")
        if self.level(best) == "weak":
            advice.append("No lecturer is a close match. Ask the coordinator for advice before "
                          "you send this topic.")
        return {"ready": not advice, "advice": advice,
                "topics": [t for t, _ in self.topics(project, 8)]}

    def similar_projects(self, project, limit=3):
        """Other projects with a very similar topic, most similar first."""
        others = [p for p in self.projects if p.id != project.id]
        if not others:
            return []
        texts = [Document("", p.title, p.text).full_text for p in [project] + others]
        vectors = TfidfVectorizer(stop_words=list(ENGLISH_STOP_WORDS | GENERIC),
                                  sublinear_tf=True).fit_transform(texts)
        sims = (vectors[1:] @ vectors[0].T).toarray().ravel()
        return [{"id": others[i].id, "title": others[i].title,
                 "similarity": round(float(sims[i]), 2)}
                for i in np.argsort(-sims)[:limit] if sims[i] >= SIMILAR]

    def suggest(self, project, free_wanted=5, most=8):
        """What a student sees: the best supervisors, each with co-supervisors.

        Exact workloads and scores are left out on purpose."""
        x = self.inputs([project])
        found, free = [], 0
        for s in np.argsort(-x.scores[0], kind="stable"):
            if free == free_wanted or len(found) == most:
                break
            if not x.can_supervise[0, s] or x.capacity[s] == 0:
                continue
            info = self.explain(project, s)
            if info["level"] == "weak" and free >= 3:
                break  # do not fill the list with weak matches
            has_place = bool(x.room[s] > 0)
            free += has_place
            mine = self.covered(project, s)
            partners = [c for c in range(len(self.lecturers))
                        if c != s and x.can_co_supervise[0, c] and x.co_room[c] > 0]
            partners.sort(key=lambda c: -allocation.pair_value(x, 0, s, c))
            found.append({
                **self.person(s), "level": info["level"], "reasons": info["reasons"],
                "covered_topics": mine, "warning": info["warning"], "has_place": has_place,
                "papers": [{"title": p["title"], "year": p["year"]} for p in info["papers"]],
                "co_supervisors": [{
                    **self.person(c), "level": self.level(x.scores[0, c]),
                    "adds": [t for t in self.covered(project, c) if t not in mine]}
                    for c in partners[:3]
                    # leave out people who neither know the topic nor add to it
                    if self.level(x.scores[0, c]) != "weak"
                    or set(self.covered(project, c)) - set(mine)]})
        return found

    # ---------- allocation ----------
    def allocate(self, projects, fairness=0.3, student_choice=0.5):
        if not projects:
            return {"fairness": fairness, "student_choice": student_choice,
                    "rows": [], "compare": {}}
        x = self.inputs(projects, student_choice=student_choice)
        together = allocation.solve(x, fairness)
        rows = []
        for i, project in enumerate(projects):
            row = {"project_id": project.id, "project_title": project.title,
                   "topics": [t for t, _ in self.topics(project)],
                   "team": project.team,
                   "choices": [{"id": self.lecturers[j].id, "name": self.lecturers[j].name}
                               for j in x.choices[i]]}
            if i in together:
                s, c = together[i]
                mine, theirs = self.covered(project, s), self.covered(project, c)
                fills = [t for t in theirs if t not in mine]
                row["supervisor"] = {**self.person(s), **self.explain(project, s)}
                row["co_supervisor"] = {
                    **self.person(c), **self.explain(project, c), "fills_gap": fills,
                    "gap_reason": (f"adds knowledge of {', '.join(fills)}" if fills
                                   else "has related experience, but adds no new topic"
                                   if self.level(x.scores[i, c]) != "weak"
                                   else "has a free place, but is a weak match for this topic")}
                row["choice_number"] = (x.choices[i].index(s) + 1 if s in x.choices[i] else None)
                row["better_matches"] = [
                    {**self.person(j), "score": round(float(x.scores[i, j]), 1)}
                    for j in np.argsort(-x.scores[i], kind="stable")
                    if x.scores[i, j] > x.scores[i, s] + 0.05][:3]
            else:
                row["problem"] = "No allowed supervisor and co-supervisor pair has free places."
            rows.append(row)
        compare = {"one_by_one": allocation.one_by_one_average(x),
                   "all_together": allocation.summary(x, together)}
        if any(x.choices) and student_choice > 0:
            ignored = self.inputs(projects)  # same projects, student choices not used
            compare["without_choices"] = allocation.summary(
                ignored, allocation.solve(ignored, fairness))
        return {"fairness": fairness, "student_choice": student_choice,
                "rows": rows, "compare": compare}

    def why_not(self, projects, project, lecturer_id, fairness, chosen_id,
                student_choice=0.5):
        """Why was this lecturer not chosen? The "what if" answer is found by
        really solving the allocation again with one extra place."""
        j, i = self.position[lecturer_id], projects.index(project)
        name = self.lecturers[j].name
        blockers = self.blockers(project, j)
        x = self.inputs(projects, student_choice=student_choice)
        score = round(float(x.scores[i, j]), 1)
        answer = {"lecturer": name, "score": score, "blocked_because": blockers}
        hard = [b for b in blockers if not b.startswith("full")]
        if lecturer_id == chosen_id:
            return {**answer, "text": f"{name} is the recommended supervisor."}
        if hard:
            return {**answer, "text": f"{name} cannot take this project: {'; '.join(hard)}."}

        now = allocation.solve(x, fairness)
        given = [projects[p].title for p, (s, _) in now.items() if s == j and p != i]
        after = allocation.solve(self.inputs(projects, j, student_choice), fairness)
        gets_it = after.get(i, (None,))[0] == j
        if blockers:
            text = f"{name} matches with a score of {score:g}, but is {blockers[0]}."
        elif len(given) >= x.room[j]:
            text = (f"{name} matches with a score of {score:g}, but the free places went to "
                    f"projects that gain more: {'; '.join(given)}.")
        elif self.position.get(chosen_id) is not None and score <= x.scores[i, self.position[chosen_id]]:
            text = f"{name} has a lower score ({score:g}) than the recommended supervisor."
        else:
            text = (f"{name} has a free place, but the whole plan is better with someone else "
                    "(because of workload fairness, student choices or the co-supervisor match).")
        if lecturer_id in project.preferences:
            text += f" This is the team's choice number {project.preferences.index(lecturer_id) + 1}."
        text += (f" With one more place, {name} WOULD be recommended." if gets_it
                 else f" Even with one more place, {name} would not be recommended.")
        return {**answer, "with_one_more_place": gets_it, "text": text}

    # ---------- panels ----------
    def panel_blockers(self, project, lecturer, team, slot):
        l, why = self.lecturers[lecturer], []
        if l.id in team:
            why.append("is the supervisor or co-supervisor")
        if not l.available:
            why.append("not available this semester")
        if slot and slot in l.busy_slots:
            why.append(f"busy at {slot}")
        for member in team:
            if (l.id, member) in self.shared:
                why.append(f"wrote a paper with {self.lecturers[self.position[member]].name}")
        return why

    def outside_department(self, items):
        """project x lecturer: is this person from another department?"""
        departments = [l.department for l in self.lecturers]
        return np.array([[bool(d) and d != departments[self.position[s]] for d in departments]
                         for _, s, _ in items])

    def make_panels(self, stage, items, size=2, previous=None, mix=True):
        """items: list of (project, supervisor id, co-supervisor id)."""
        if not items:
            return {"stage": stage, "size": size, "rows": []}
        n = len(self.lecturers)
        scores = np.array([self.model.scores(self.table(p)) for p, _, _ in items])
        slots = [p.slots.get(stage) for p, _, _ in items]
        why = [[self.panel_blockers(p, j, (s, c), slot) for j in range(n)]
               for (p, s, c), slot in zip(items, slots)]
        allowed = np.array([[not w for w in row] for row in why])
        before = {i: {self.position[l] for l in (previous or {}).get(p.id, ())
                      if l in self.position}
                  for i, (p, _, _) in enumerate(items)}
        outside = self.outside_department(items)
        chosen = panels.solve(scores, allowed, slots, [l.max_panels for l in self.lecturers],
                              size, before, outside if mix else None)
        rows = []
        for i, (p, s, c) in enumerate(items):
            members = []
            for j in chosen[i]:
                topics = self.covered(p, j)
                members.append({
                    **self.person(j), "score": round(float(scores[i, j]), 1),
                    "level": self.level(scores[i, j]), "covered_topics": topics,
                    "reason": (f"knows {', '.join(topics[:4])}" if topics
                               else "a free, independent examiner (not a topic expert)")
                              + ("; from another department" if mix and outside[i, j] else "")
                              + ("; examined this project before" if j in before[i] else "")})
            rows.append({
                "project_id": p.id, "project_title": p.title, "slot": slots[i],
                "members": members,
                "problem": (f"Only {len(members)} of {size} members found."
                            if len(members) < size else
                            "Nobody from another department was free for this panel."
                            if mix and not any(outside[i, j] for j in chosen[i]) else None),
                "excluded": [{"name": self.lecturers[j].name, "because": w}
                             for j, w in enumerate(why[i]) if w]})
        return {"stage": stage, "size": size, "rows": rows}
