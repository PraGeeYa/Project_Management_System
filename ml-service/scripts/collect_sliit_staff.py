"""Collect SLIIT Faculty of Computing lecturer data from the public staff pages.

Install:  pip install requests beautifulsoup4
Test:     python scripts/collect_sliit_staff.py --limit 5
Full run: python scripts/collect_sliit_staff.py
Next:     python scripts/add_abstracts.py

Creates, in data/raw/:
  lecturers.csv     one row per lecturer
  publications.csv  one row per lecturer per publication

Emails, phone numbers and photos are deliberately NOT collected.
"""
import argparse
import csv
import re
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BASE = "https://www.sliit.lk"
LIST_URL = BASE + "/academic/academic-staff"
COMPUTING_FACULTY_ID = 130
# These roles are skipped. Confirm with your coordinator who may supervise.
SKIP_ROLES = {"instructor", "assistant lecturer", "research assistant"}
DELAY_SECONDS = 1  # be polite to the university server
OUT_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"

LECTURER_FIELDS = ["lecturer_id", "name", "role", "department", "faculty",
                   "short_summary", "career_summary", "qualifications",
                   "honours_and_awards", "research_interests", "memberships",
                   "research_areas", "research_clusters", "ongoing_research",
                   "publication_count", "profile_url"]
SUMMARY_WORDS = 60
PUBLICATION_FIELDS = ["lecturer_id", "title", "year", "type", "details", "link"]

session = requests.Session()
session.headers["User-Agent"] = "SLIIT-IT4010-student-research-project"


def clean(text):
    return re.sub(r"\s+", " ", text or "").strip()


def block_text(box):
    """Text of a page section, with "; " between its lines and list items."""
    box = BeautifulSoup(str(box).replace("\n", " "), "html.parser")
    for tag in box.find_all(["p", "li", "ul", "ol", "br", "div", "tr", "h3", "h4"]):
        tag.insert_before("\n")
        tag.insert_after("\n")
    text = "; ".join(filter(None, map(clean, box.get_text().split("\n"))))
    # remove contact details if someone typed them into their summary
    text = re.sub(r"\S+@\S+", "", text)
    return re.sub(r"(?:\+94|\b0)[\s-]?\d{2}[\s-]?\d{3}[\s-]?\d{4}\b", "", text)


def get_page(url, **params):
    """Download one page, trying up to 3 times."""
    for attempt in range(3):
        try:
            response = session.get(url, params=params, timeout=30)
            response.raise_for_status()
            time.sleep(DELAY_SECONDS)
            return BeautifulSoup(response.text, "html.parser")
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(5)


def last_page(soup):
    """Find the biggest page number in the pagination links."""
    numbers = [int(n) for a in soup.select('a[href*="page="]')
               for n in re.findall(r"[?&]page=(\d+)", a["href"])]
    return max(numbers, default=1)


def parse_list(soup):
    """Return {lecturer_id: role} from one page of the staff list."""
    staff = {}
    for card in soup.select("a.shortLinkCard"):
        role = card.select_one(".desig")
        lecturer_id = card["href"].split("?")[0].rstrip("/").split("/")[-1]
        staff[lecturer_id] = clean(role.get_text()) if role else ""
    return staff


def parse_profile(soup, lecturer_id):
    row = dict.fromkeys(LECTURER_FIELDS, "")
    row["lecturer_id"] = lecturer_id
    row["profile_url"] = f"{LIST_URL}/{lecturer_id}"

    # The heading is the name; the line below is "Role | Department | Faculty"
    for heading in soup.find_all("h2"):
        line = heading.find_next_sibling("p")
        if line and "|" in line.get_text():
            row["name"] = clean(heading.get_text())
            roles = []
            for part in map(clean, line.get_text().split("|")):
                if part.startswith("Department of"):
                    row["department"] = part.replace("Department of ", "")
                elif part.startswith("Faculty of"):
                    row["faculty"] = part
                else:
                    roles.append(part)
            row["role"] = " | ".join(roles)
            break

    sections = {"career summary": "career_summary",
                "academic qualifications": "qualifications",
                "honours and awards": "honours_and_awards",
                "research areas": "research_areas",
                "ongoing research": "ongoing_research",
                "research interests": "research_interests",
                "memberships": "memberships"}
    for heading in soup.select(".staff-details-sec__content__sec h2, "
                               ".staff-details-sec__content__sec h3"):
        field = sections.get(clean(heading.get_text()).lower())
        box = heading.find_next_sibling()
        if field and box:
            row[field] = block_text(box)
    words = row["career_summary"].split()
    row["short_summary"] = " ".join(words[:SUMMARY_WORDS])
    if len(words) > SUMMARY_WORDS:
        row["short_summary"] += "..."

    # "cluser" is the website's own spelling
    row["research_clusters"] = "; ".join(
        clean(h.get_text()) for h in soup.select(".research-cluser h4"))
    return row


def parse_publications(soup, lecturer_id):
    rows = []
    for item in soup.select(".publicationslist > li"):
        title = item.select_one(".publi-title")
        if not title:
            continue
        date = item.select_one(".pub-date")
        year = re.search(r"(19|20)\d{2}", date.get_text() if date else "")
        kind = item.select_one(".pub-catergory")  # the website's own spelling
        details = item.find("p")
        link = title.find("a", href=True)
        rows.append({
            "lecturer_id": lecturer_id,
            "title": clean(title.get_text()),
            "year": year.group() if year else "",
            "type": clean(kind.get_text()) if kind else "",
            "details": clean(details.get_text(" ")) if details else "",
            "link": link["href"] if link else "",
        })
    return rows


def save(filename, fields, rows):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    # utf-8-sig lets Excel show special characters correctly
    with open(OUT_DIR / filename, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, help="only collect this many lecturers")
    args = parser.parse_args()

    print("Reading the staff list...")
    first = get_page(LIST_URL, faculty_id=COMPUTING_FACULTY_ID, page=1)
    staff = parse_list(first)
    for page in range(2, last_page(first) + 1):
        staff.update(parse_list(
            get_page(LIST_URL, faculty_id=COMPUTING_FACULTY_ID, page=page)))
    ids = [i for i, role in staff.items() if role.lower() not in SKIP_ROLES]
    print(f"Found {len(staff)} staff, {len(ids)} after skipping junior roles.")
    if not ids:
        raise SystemExit("No staff found: the website layout may have changed.")

    lecturers, publications, failed = [], [], []
    ids = ids[:args.limit]
    for number, lecturer_id in enumerate(ids, 1):
        url = f"{LIST_URL}/{lecturer_id}"
        try:
            soup = get_page(url)
            lecturer = parse_profile(soup, lecturer_id)
            papers = parse_publications(soup, lecturer_id)
            for page in range(2, last_page(soup) + 1):
                papers += parse_publications(get_page(url, page=page), lecturer_id)
        except requests.RequestException as error:
            failed.append(lecturer_id)
            print(f"  FAILED {lecturer_id}: {error}")
            continue
        # the same paper is sometimes listed twice
        papers = list({(p["title"].lower(), p["year"]): p for p in papers}.values())
        lecturer["publication_count"] = len(papers)
        lecturers.append(lecturer)
        publications += papers
        print(f"[{number}/{len(ids)}] {lecturer['name']}: {len(papers)} publications")

    save("lecturers.csv", LECTURER_FIELDS, lecturers)
    save("publications.csv", PUBLICATION_FIELDS, publications)
    print(f"\nSaved {len(lecturers)} lecturers and {len(publications)} "
          f"publications in {OUT_DIR}")
    if failed:
        print("Could not read:", ", ".join(failed))


if __name__ == "__main__":
    main()
