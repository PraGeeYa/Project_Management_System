"""Add paper abstracts from OpenAlex and build the final dataset.

Run collect_sliit_staff.py first. Without a key this still works, but it uses
only the paper titles from the SLIIT website. To add abstracts:
  1. Make a free account at https://openalex.org
  2. Copy your key from https://openalex.org/settings/api
  3. Put this line in ml-service/.env (never upload that file to GitHub):
         OPENALEX_API_KEY=your_key
  4. python scripts/add_abstracts.py

Creates, in data/processed/:
  lecturer_profiles.csv  one row per lecturer, with all details and paper titles
  lecturer_papers.csv    one row per lecturer per paper, with the abstract
"""
import csv
import os
import re
import time
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"
SLIIT_ID = "I192365124"  # SLIIT's id in OpenAlex
WORKS_URL = "https://api.openalex.org/works"

# Many people share these surnames, so initials alone cannot identify them.
COMMON_SURNAMES = {"perera", "silva", "fernando", "gamage", "jayawardena",
                   "rathnayake", "ratnayake", "dissanayake", "dissanayaka",
                   "kumari", "liyanage", "weerasinghe", "rajapaksha",
                   "jayasinghearachchi", "gunathilake", "premarathne"}

PAPER_FIELDS = ["lecturer_id", "lecturer_name", "title", "year", "type", "topic",
                "abstract", "doi", "source", "author_match"]


def load_key():
    key = os.environ.get("OPENALEX_API_KEY", "")
    env_file = ROOT / ".env"
    if not key and env_file.exists():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            if line.strip().startswith("OPENALEX_API_KEY="):
                key = line.split("=", 1)[1].strip().strip("\"'")
    return key


def download_works(key):
    """Download every SLIIT paper in OpenAlex, 100 at a time."""
    works, cursor = [], "*"
    while cursor:
        for attempt in range(3):
            response = requests.get(
                WORKS_URL, timeout=60, headers={"Authorization": f"Bearer {key}"},
                params={"filter": f"authorships.institutions.lineage:{SLIIT_ID}",
                        "per_page": 100, "cursor": cursor,
                        "select": "id,doi,title,publication_year,type,"
                                  "primary_topic,abstract_inverted_index,authorships"})
            if response.status_code in (429, 500, 502, 503) and attempt < 2:
                time.sleep(5)
                continue
            break
        if response.status_code in (401, 403):
            raise SystemExit("OpenAlex did not accept the key. Check your .env file.")
        response.raise_for_status()
        data = response.json()
        if not data["results"]:
            break
        works += data["results"]
        cursor = data["meta"].get("next_cursor")
        print(f"  {len(works)} of {data['meta']['count']} papers")
    return works


def rebuild_abstract(index):
    """OpenAlex stores abstracts as {word: [positions]}. Put them in order."""
    words = [(pos, word) for word, places in (index or {}).items() for pos in places]
    return " ".join(word for _, word in sorted(words))


def title_key(title):
    return re.sub(r"[^a-z0-9]", "", (title or "").lower())


def name_parts(name):
    name = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode()
    name = re.sub(r"^(prof|dr|mr|mrs|ms|eng)\.?\s+", "", name.strip().lower())
    return re.findall(r"[a-z]+", name)


def match_author(author, lecturer):
    """Return 'full_name', 'initials' or None."""
    a, b = name_parts(author), name_parts(lecturer)
    if len(a) < 2 or len(b) < 2 or a[-1] != b[-1]:
        return None
    given = [p for p in b[:-1] if len(p) > 1 and p != "de"]
    if any(p in a[:-1] for p in given):
        return "full_name"
    author_given = [p for p in a[:-1] if p != "de"]
    lecturer_initials = {p[0] for p in b[:-1] if p != "de"}
    if (author_given and all(len(p) == 1 for p in author_given)
            and lecturer_initials & set(author_given)
            and b[-1] not in COMMON_SURNAMES):
        return "initials"
    return None


def find_lecturers(work, lecturers):
    """Return {lecturer_id: match type} for one paper."""
    found = {}
    for authorship in work["authorships"]:
        if not any(SLIIT_ID in i["id"] for i in authorship["institutions"]):
            continue
        author = authorship["author"]["display_name"]
        matches = {l["lecturer_id"]: match_author(author, l["name"]) for l in lecturers}
        matches = {k: v for k, v in matches.items() if v}
        full = {k: v for k, v in matches.items() if v == "full_name"}
        matches = full or matches
        if len(matches) == 1:  # skip an author who could be two lecturers
            found.update(matches)
    return found


def read(name):
    path = RAW / name
    if not path.exists():
        raise SystemExit("Run collect_sliit_staff.py first.")
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def save(name, fields, rows):
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / name, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def build(lecturers, publications, works):
    names = {l["lecturer_id"]: l["name"] for l in lecturers}
    papers = {}

    # 1. Papers listed on the SLIIT website
    for p in publications:
        papers[p["lecturer_id"], title_key(p["title"])] = {
            "lecturer_id": p["lecturer_id"], "lecturer_name": names[p["lecturer_id"]],
            "title": p["title"], "year": p["year"], "type": p["type"], "topic": "",
            "abstract": "", "doi": "", "source": "website",
            "author_match": "sliit_profile"}
    website_owners = defaultdict(set)
    for lecturer_id, key in papers:
        website_owners[key].add(lecturer_id)

    # 2. Add abstracts to those papers, and add papers the website is missing
    for work in works:
        key = title_key(work["title"])
        if not key:
            continue
        owners = find_lecturers(work, lecturers)
        if len(key) > 20:  # very short titles are not unique enough
            for lecturer_id in website_owners.get(key, ()):
                owners[lecturer_id] = "sliit_profile"
        abstract = rebuild_abstract(work["abstract_inverted_index"])
        for lecturer_id, match in owners.items():
            old = papers.get((lecturer_id, key))
            if old and old["abstract"]:
                continue  # a second copy of a paper we already have
            papers[lecturer_id, key] = {
                "lecturer_id": lecturer_id, "lecturer_name": names[lecturer_id],
                "title": work["title"], "year": work["publication_year"],
                "type": work["type"],
                "topic": (work.get("primary_topic") or {}).get("display_name", ""),
                "abstract": abstract or "", "doi": work["doi"] or "",
                "source": "website+openalex" if old and "website" in old["source"]
                          else "openalex",
                "author_match": "sliit_profile" if old and "website" in old["source"]
                                else match}
    return sorted(papers.values(), key=lambda p: (p["lecturer_id"], -int(p["year"] or 0)))


def main():
    lecturers, publications = read("lecturers.csv"), read("publications.csv")
    key = load_key()
    if key:
        print("Downloading SLIIT papers from OpenAlex...")
        works = download_works(key)
    else:
        print("No OpenAlex key found: using paper titles only, without abstracts.")
        print("You can add a key later and run this again. See the top of this file.")
        works = []
    papers = build(lecturers, publications, works)

    by_lecturer = defaultdict(list)
    for p in papers:
        by_lecturer[p["lecturer_id"]].append(p)
    for l in lecturers:
        mine = by_lecturer[l["lecturer_id"]]
        l["publication_count"] = len(mine)
        l["abstract_count"] = sum(bool(p["abstract"]) for p in mine)
        l["publications"] = " || ".join(p["title"] for p in mine)

    save("lecturer_papers.csv", PAPER_FIELDS, papers)
    save("lecturer_profiles.csv", list(lecturers[0]), lecturers)

    print(f"\nSaved in {OUT}")
    print(f"Lecturers: {len(lecturers)}")
    print(f"  with at least one abstract: {sum(l['abstract_count'] > 0 for l in lecturers)}")
    print(f"Lecturer-paper rows: {len(papers)}")
    print(f"  with an abstract: {sum(bool(p['abstract']) for p in papers)}")
    print("How papers were matched:", dict(Counter(p["author_match"] for p in papers)))


if __name__ == "__main__":
    main()
