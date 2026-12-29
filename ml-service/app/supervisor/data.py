"""Lecturers, papers and projects.

The files below are only imported. While the system runs, everything is read from the
database (see Store.import_dataset).

Real data is used when data/processed/lecturer_profiles.csv exists (made by
scripts/collect_sliit_staff.py and scripts/add_abstracts.py). Otherwise the
invented sample data is used. The API always says which one is active.
"""
import csv
import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from .matching import Document

DATA = Path(__file__).resolve().parents[2] / "data"
STAGES = ["TAF", "Proposal", "PP1", "PP2", "Final Viva"]
SETTINGS = ["available", "can_supervise", "max_supervise", "current_supervise",
            "max_co_supervise", "current_co_supervise", "max_panels", "busy_slots"]


@dataclass
class Lecturer:
    id: str
    name: str
    role: str = ""
    department: str = ""
    interests: str = ""
    papers: list = field(default_factory=list)
    available: bool = True
    can_supervise: bool = True
    # Real workloads are not on the website: the coordinator must set these
    max_supervise: int = 3
    current_supervise: int = 0
    max_co_supervise: int = 3
    current_co_supervise: int = 0
    max_panels: int = 4
    busy_slots: list = field(default_factory=list)
    settings_confirmed: bool = False
    profile: dict = field(default_factory=dict)  # career summary, awards and so on


@dataclass
class Project:
    id: str
    title: str
    abstract: str = ""
    keywords: str = ""
    departments: list = field(default_factory=list)  # empty = any department
    slots: dict = field(default_factory=dict)        # stage -> time slot
    # Filled in when a student team sends the project
    team: str = ""
    preferences: list = field(default_factory=list)  # lecturer ids, first choice first
    status: str = "open"                             # "open" or "returned"
    comment: str = ""                                # why it was sent back
    code: str = ""                                   # used before accounts existed
    owner: str = ""                                  # student ID of the account that sent it

    @property
    def text(self):
        return f"{self.keywords}. {self.abstract}"


def _rows(path):
    csv.field_size_limit(10_000_000)
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


PROFILES = DATA / "processed" / "lecturer_profiles.csv"
PAPERS = DATA / "processed" / "lecturer_papers.csv"
SAMPLE = DATA / "sample" / "sample_data.json"
TOPICS = DATA / "rating" / "topics.json"
PROFILE_FIELDS = ["career_summary", "qualifications", "honours_and_awards", "memberships",
                  "research_clusters", "ongoing_research", "profile_url"]


def sample_wanted():
    return os.environ.get("SUPERVISOR_DATA") == "sample"


def has_csv():
    return PROFILES.exists() and PAPERS.exists()


def fingerprint(source):
    """Changes when the files change, so the database knows when to import again."""
    digest = hashlib.sha256()
    for path in ([PROFILES, PAPERS] if source == "real" else [SAMPLE]) + [TOPICS]:
        digest.update(path.read_bytes())
    return digest.hexdigest()


def load_topics():
    return json.loads(TOPICS.read_text(encoding="utf-8"))["topics"]


def load_files(source):
    """Read (lecturers, sample projects) from the files. Used only for the import."""
    if source == "real":
        profiles, papers_file = PROFILES, PAPERS
        lecturers = {}
        for r in _rows(profiles):
            interests = [r.get("research_interests"), r.get("research_areas")]
            lecturers[r["lecturer_id"]] = Lecturer(
                r["lecturer_id"], r["name"], r.get("role", ""), r.get("department", ""),
                "; ".join(filter(None, interests)),
                profile={k: r[k] for k in PROFILE_FIELDS if r.get(k)})
        for r in _rows(papers_file):
            if r["lecturer_id"] in lecturers:
                lecturers[r["lecturer_id"]].papers.append({
                    "title": r["title"], "abstract": r["abstract"],
                    "year": int(r["year"]) if r["year"].isdigit() else None,
                    **{k: r.get(k) or "" for k in ("type", "topic", "doi", "author_match")}})
        return list(lecturers.values()), []

    sample = json.loads(SAMPLE.read_text(encoding="utf-8"))
    return ([Lecturer(**x, settings_confirmed=True) for x in sample["lecturers"]],
            [Project(**x) for x in sample["projects"]])


def documents(lecturers):
    docs = []
    for l in lecturers:
        if l.interests.strip():
            docs.append(Document(l.id, "Research interests", l.interests, kind="interests"))
        docs += [Document(l.id, p["title"], p["abstract"], p["year"]) for p in l.papers]
    return docs


def shared_papers(lecturers):
    """{(lecturer, lecturer): [titles]} for pairs who wrote a paper together."""
    owners = {}
    for l in lecturers:
        for p in l.papers:
            key = "".join(c for c in p["title"].lower() if c.isalnum())
            if len(key) > 20:
                owners.setdefault(key, (p["title"], set()))[1].add(l.id)
    pairs = {}
    for title, ids in owners.values():
        for a in ids:
            for b in ids - {a}:
                pairs.setdefault((a, b), []).append(title)
    return pairs
