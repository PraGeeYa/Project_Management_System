"""Saves settings, projects, recommendations and decisions.

PostgreSQL is used when ml-service/.env has the DB_ settings (run
scripts/setup_database.py to create them). Otherwise a small SQLite file is used.

In PostgreSQL all tables are inside their own schema (supervisor_real or
supervisor_sample), so they cannot clash with the tables of the Spring Boot backend.
"""
import atexit
import json
import os
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from . import data
from .data import DATA, SETTINGS, Lecturer, Project

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

TABLES = """
CREATE TABLE IF NOT EXISTS settings (lecturer_id TEXT PRIMARY KEY, value JSON_TYPE NOT NULL);
CREATE TABLE IF NOT EXISTS projects (id TEXT PRIMARY KEY, value JSON_TYPE NOT NULL);
CREATE TABLE IF NOT EXISTS interests (lecturer_id TEXT PRIMARY KEY, value JSON_TYPE NOT NULL);
CREATE TABLE IF NOT EXISTS codes (lecturer_id TEXT PRIMARY KEY, value JSON_TYPE NOT NULL);
CREATE TABLE IF NOT EXISTS ratings (lecturer_id TEXT PRIMARY KEY, value JSON_TYPE NOT NULL);
CREATE TABLE IF NOT EXISTS answers (id TEXT PRIMARY KEY, value JSON_TYPE NOT NULL);
CREATE TABLE IF NOT EXISTS proposals (kind TEXT PRIMARY KEY, value JSON_TYPE NOT NULL);
CREATE TABLE IF NOT EXISTS decisions (kind TEXT, project_id TEXT, value JSON_TYPE NOT NULL,
                                      PRIMARY KEY (kind, project_id));
CREATE TABLE IF NOT EXISTS users (username TEXT PRIMARY KEY, value JSON_TYPE NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, value JSON_TYPE NOT NULL);
CREATE TABLE IF NOT EXISTS history (id ID_TYPE, time TEXT NOT NULL,
    action TEXT, project_id TEXT, recommended TEXT, final TEXT, reason TEXT, decided_by TEXT);
CREATE TABLE IF NOT EXISTS lecturers (id TEXT PRIMARY KEY, name TEXT, role TEXT, department TEXT);
CREATE TABLE IF NOT EXISTS lecturer_profiles (lecturer_id TEXT PRIMARY KEY, interests TEXT NOT NULL,
    settings JSON_TYPE NOT NULL, details JSON_TYPE NOT NULL);
CREATE TABLE IF NOT EXISTS papers (lecturer_id TEXT NOT NULL, number INTEGER NOT NULL, title TEXT NOT NULL,
    year INTEGER, abstract TEXT, type TEXT, topic TEXT, doi TEXT, author_match TEXT,
    PRIMARY KEY (lecturer_id, number));
CREATE TABLE IF NOT EXISTS sample_projects (id TEXT PRIMARY KEY, value JSON_TYPE NOT NULL);
CREATE TABLE IF NOT EXISTS rating_topics (id TEXT PRIMARY KEY, value JSON_TYPE NOT NULL);
CREATE TABLE IF NOT EXISTS imports (name TEXT PRIMARY KEY, value JSON_TYPE NOT NULL);
CREATE TABLE IF NOT EXISTS messages (id TEXT PRIMARY KEY, value JSON_TYPE NOT NULL);
CREATE TABLE IF NOT EXISTS emails (email TEXT PRIMARY KEY, value JSON_TYPE NOT NULL);
"""
# Easy to read in pgAdmin, and easy for the team's other components to use
VIEWS = """
CREATE OR REPLACE VIEW confirmed_teams AS
SELECT d.project_id, p.value->>'title' AS project, p.value->>'team' AS team,
       s.id AS supervisor_id, s.name AS supervisor,
       c.id AS co_supervisor_id, c.name AS co_supervisor, d.value->>'reason' AS reason
FROM decisions d
LEFT JOIN projects p ON p.id = d.project_id
LEFT JOIN lecturers s ON s.id = d.value->>'supervisor_id'
LEFT JOIN lecturers c ON c.id = d.value->>'co_supervisor_id'
WHERE d.kind = 'allocation';
CREATE OR REPLACE VIEW confirmed_panels AS
SELECT substr(d.kind, 7) AS stage, d.project_id, p.value->>'title' AS project,
       l.id AS lecturer_id, l.name AS lecturer
FROM decisions d
CROSS JOIN LATERAL jsonb_array_elements_text(d.value->'member_ids') AS m(id)
LEFT JOIN projects p ON p.id = d.project_id
LEFT JOIN lecturers l ON l.id = m.id
WHERE d.kind LIKE 'panel %';
"""
KEYS = {"settings": "lecturer_id", "interests": "lecturer_id", "codes": "lecturer_id",
        "ratings": "lecturer_id", "answers": "id", "projects": "id", "proposals": "kind",
        "users": "username", "sessions": "id",
        "sample_projects": "id", "rating_topics": "id", "imports": "name", "emails": "email",
        "messages": "id"}


PAPER = ["title", "year", "abstract", "type", "topic", "doi", "author_match"]
SAVE_DECISION = ("INSERT INTO decisions (kind, project_id, value) VALUES (?, ?, ?) "
                 "ON CONFLICT (kind, project_id) DO UPDATE SET value = excluded.value")
HISTORY = ["id", "time", "action", "project_id", "recommended", "final", "reason", "decided_by"]


class _Postgres:
    """Lets the same SQL run on both databases ("?" becomes "%s")."""

    def __init__(self, db):
        self.db = db

    def execute(self, sql, values=()):
        return self.db.execute(sql.replace("?", "%s"), values)


class DatabaseProblem(Exception):
    """The database cannot be reached. The message is safe to show."""


def database_settings():
    """The DB_ settings from ml-service/.env, or None to use SQLite."""
    if os.environ.get("SUPERVISOR_DB_DIR"):  # the automatic tests always use SQLite
        return None
    found = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
            name, mark, value = line.partition("=")
            if mark and name.strip().startswith("DB_"):
                found[name.strip()] = value.strip()
    found.update({k: v for k, v in os.environ.items() if k.startswith("DB_")})
    if not found.get("DB_NAME"):
        return None
    return {"host": found.get("DB_HOST", "localhost"), "port": found.get("DB_PORT", "5432"),
            "dbname": found["DB_NAME"], "user": found.get("DB_USER", "postgres"),
            "password": found.get("DB_PASSWORD", ""), "connect_timeout": 5}


class Store:
    def __init__(self, source):
        self.postgres = database_settings()
        if self.postgres:
            self._open_postgres(f"supervisor_{source}")
        else:
            # sample and real decisions are kept in separate files
            folder = os.environ.get("SUPERVISOR_DB_DIR", str(DATA))
            self.path = os.path.join(folder, f"supervisor_{source}.db")
            with self.connect() as db:
                db.executescript(TABLES.replace("JSON_TYPE", "TEXT")
                                 .replace("ID_TYPE", "INTEGER PRIMARY KEY"))
        self.name = "PostgreSQL" if self.postgres else "SQLite"

    def _open_postgres(self, schema):
        try:
            import psycopg
            from psycopg_pool import ConnectionPool
        except ImportError:
            raise DatabaseProblem("The PostgreSQL package is missing. Run: pip install -r "
                                  "requirements-supervisor.txt") from None
        self.lost = (psycopg.OperationalError,)
        try:
            with psycopg.connect(**self.postgres) as db:
                db.execute("SELECT pg_advisory_xact_lock(4010)")  # one setup at a time
                db.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
                db.execute(f"SET LOCAL search_path TO {schema}")
                db.execute(TABLES.replace("JSON_TYPE", "JSONB").replace(
                    "ID_TYPE", "BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY"))
                db.execute(VIEWS)
        except psycopg.OperationalError:
            raise DatabaseProblem("Cannot connect to PostgreSQL. Check that it is running, then run "
                                  "scripts/setup_database.py again.") from None
        self.pool = ConnectionPool(
            kwargs={**self.postgres, "options": f"-c search_path={schema}"},
            open=True, min_size=1, max_size=5, timeout=10, check=ConnectionPool.check_connection)
        atexit.register(self.close)  # so the program stops quickly

    def close(self):
        if self.postgres:
            self.pool.close()

    @contextmanager
    def connect(self):
        """One transaction: everything inside is saved together, or nothing is."""
        if self.postgres:
            try:
                with self.pool.connection() as db:
                    yield _Postgres(db)
            except self.lost:  # also covers a pool that cannot get a connection
                raise DatabaseProblem("The connection to PostgreSQL was lost. "
                                      "Check that it is running.") from None
            return
        db = sqlite3.connect(self.path)
        try:
            with db:
                yield db
        finally:
            db.close()

    # ---------- lecturers, papers and topics ----------
    def import_dataset(self, source):
        """Copy the lecturer files into the database when they are new or changed."""
        mark = data.fingerprint(source)
        if self.get("imports", "dataset") == mark:
            return False
        lecturers, projects = data.load_files(source)
        with self.connect() as db:
            for table in ("lecturers", "lecturer_profiles", "papers", "sample_projects",
                          "rating_topics"):
                db.execute(f"DELETE FROM {table}")
            for l in lecturers:
                db.execute("INSERT INTO lecturers VALUES (?, ?, ?, ?)",
                           (l.id, l.name, l.role, l.department))
                settings = {k: getattr(l, k) for k in SETTINGS + ["settings_confirmed"]}
                db.execute("INSERT INTO lecturer_profiles VALUES (?, ?, ?, ?)",
                           (l.id, l.interests, json.dumps(settings), json.dumps(l.profile)))
                for number, p in enumerate(l.papers):
                    db.execute(f"INSERT INTO papers (lecturer_id, number, {', '.join(PAPER)}) "
                               f"VALUES (?, ?{', ?' * len(PAPER)})",
                               (l.id, number, *(p.get(k) for k in PAPER)))
            for p in projects:
                db.execute("INSERT INTO sample_projects VALUES (?, ?)", (p.id, json.dumps(asdict(p))))
            for t in data.load_topics():
                db.execute("INSERT INTO rating_topics VALUES (?, ?)", (t["id"], json.dumps(t)))
            db.execute("INSERT INTO imports VALUES (?, ?) ON CONFLICT (name) DO UPDATE "
                       "SET value = excluded.value", ("dataset", json.dumps(mark)))
        return True

    def dataset(self):
        """(lecturers, sample projects) from the database."""
        with self.connect() as db:
            people = db.execute(
                "SELECT l.id, l.name, l.role, l.department, p.interests, "
                "CAST(p.settings AS TEXT), CAST(p.details AS TEXT) FROM lecturers l "
                "JOIN lecturer_profiles p ON p.lecturer_id = l.id ORDER BY l.id").fetchall()
            papers = db.execute(f"SELECT lecturer_id, {', '.join(PAPER)} FROM papers "
                                "ORDER BY lecturer_id, number").fetchall()
        lecturers = {i: Lecturer(i, name, role, department, interests, profile=json.loads(details),
                                 **json.loads(settings))
                     for i, name, role, department, interests, settings, details in people}
        for i, *values in papers:
            lecturers[i].papers.append(dict(zip(PAPER, values)))
        return (list(lecturers.values()),
                [Project(**p) for p in self.all("sample_projects").values()])

    def topics(self):
        return [Project(**t) for t in self.all("rating_topics").values()]

    # ---------- accounts ----------
    def add_user(self, username, email, user):
        """Save a new account. Returns "username" or "email" if that is already used."""
        with self.connect() as db:
            new = "INSERT INTO {} VALUES (?, ?) ON CONFLICT DO NOTHING"
            if not db.execute(new.format("users"), (username, json.dumps(user))).rowcount:
                return "username"
            if not db.execute(new.format("emails"), (email, json.dumps(username))).rowcount:
                db.execute("DELETE FROM users WHERE username = ?", (username,))
                return "email"
        return None

    def set_email(self, username, email):
        """Give an older account an email. Returns False if someone else uses it."""
        with self.connect() as db:
            if not db.execute("INSERT INTO emails VALUES (?, ?) ON CONFLICT DO NOTHING",
                              (email, json.dumps(username))).rowcount:
                return False
            user = json.loads(db.execute("SELECT CAST(value AS TEXT) FROM users WHERE username = ?",
                                         (username,)).fetchone()[0])
            db.execute("UPDATE users SET value = ? WHERE username = ?",
                       (json.dumps({**user, "email": email}), username))
        return True

    def put(self, table, key, value):
        column = KEYS[table]
        with self.connect() as db:
            db.execute(f"INSERT INTO {table} ({column}, value) VALUES (?, ?) "
                       f"ON CONFLICT ({column}) DO UPDATE SET value = excluded.value",
                       (key, json.dumps(value)))

    def all(self, table):
        if table not in KEYS:
            raise ValueError(table)
        with self.connect() as db:
            return {k: json.loads(v) for k, v in db.execute(
                f"SELECT {KEYS[table]}, CAST(value AS TEXT) FROM {table} ORDER BY 1")}

    def get(self, table, key):
        """One saved value, or None."""
        with self.connect() as db:
            row = db.execute(f"SELECT CAST(value AS TEXT) FROM {table} WHERE {KEYS[table]} = ?",
                             (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def add(self, table, key, value):
        """Save only if the key is new. Returns False if it already exists."""
        with self.connect() as db:
            return db.execute(f"INSERT INTO {table} ({KEYS[table]}, value) VALUES (?, ?) "
                              f"ON CONFLICT ({KEYS[table]}) DO NOTHING",
                              (key, json.dumps(value))).rowcount == 1

    def remove(self, table, key):
        with self.connect() as db:
            db.execute(f"DELETE FROM {table} WHERE {KEYS[table]} = ?", (key,))

    def decisions(self, kind):
        with self.connect() as db:
            return {p: json.loads(v) for p, v in db.execute(
                "SELECT project_id, CAST(value AS TEXT) FROM decisions "
                "WHERE kind = ? ORDER BY 1", (kind,))}

    def decide(self, kind, project_id, value, recommended, final, reason, by):
        with self.connect() as db:
            db.execute(SAVE_DECISION,
                       (kind, project_id, json.dumps(value)))
            self._log(db, "changed" if recommended != final else "accepted",
                      kind, project_id, recommended, final, reason, by)

    def apply_repair(self, changes, settings, by):
        """Save every change of a repair plan in one transaction: all or nothing."""
        with self.connect() as db:
            for kind, project_id, value, old, new, reason in changes:
                db.execute(SAVE_DECISION,
                           (kind, project_id, json.dumps(value)))
                self._log(db, "re-planned", kind, project_id, old, new, reason, by)
            for lecturer_id, value in settings.items():
                db.execute("INSERT INTO settings (lecturer_id, value) VALUES (?, ?) "
                           "ON CONFLICT (lecturer_id) DO UPDATE SET value = excluded.value",
                           (lecturer_id, json.dumps(value)))
            db.execute("DELETE FROM proposals WHERE kind = 'repair'")

    def undo(self, kind, project_id, by):
        with self.connect() as db:
            found = db.execute("DELETE FROM decisions WHERE kind = ? AND project_id = ?",
                               (kind, project_id)).rowcount
            if found:
                if kind == "allocation":
                    # old "yes" and "waiting" answers end; a "no" is remembered
                    for key, value in db.execute("SELECT id, CAST(value AS TEXT) FROM answers").fetchall():
                        if (key.split("|")[0] == project_id
                                and json.loads(value)["answer"] != "declined"):
                            db.execute("DELETE FROM answers WHERE id = ?", (key,))
                self._log(db, "undone", kind, project_id, "", "", "", by)
        return bool(found)

    def log(self, action, project_id, reason, by):
        with self.connect() as db:
            db.execute("INSERT INTO history (time, action, project_id, recommended, final, "
                       "reason, decided_by) VALUES (?, ?, ?, '', '', ?, ?)",
                       (datetime.now(timezone.utc).isoformat(timespec="seconds"),
                        action, project_id, reason, by))

    @staticmethod
    def _log(db, action, kind, project_id, recommended, final, reason, by):
        db.execute("INSERT INTO history (time, action, project_id, recommended, final, "
                   "reason, decided_by) VALUES (?, ?, ?, ?, ?, ?, ?)",
                   (datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    f"{kind}: {action}", project_id, recommended, final, reason, by))

    def history(self):
        with self.connect() as db:
            rows = db.execute(f"SELECT {', '.join(HISTORY)} FROM history ORDER BY id DESC")
            return [dict(zip(HISTORY, row)) for row in rows]
