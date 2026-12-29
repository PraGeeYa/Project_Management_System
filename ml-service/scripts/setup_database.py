"""Connect this component to PostgreSQL. Run it once, in ml-service:

  python scripts/setup_database.py

It asks for your PostgreSQL password, creates the database and the tables, saves
the settings in ml-service/.env and copies your present SQLite data.
It is safe to run again: it never deletes or replaces data in PostgreSQL.
"""
import getpass
import os
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
try:
    import psycopg
    from psycopg import sql
except ImportError:
    raise SystemExit("First run: pip install -r requirements-supervisor.txt")
from app.supervisor.data import DATA  # noqa: E402
from app.supervisor.store import ENV_FILE, KEYS, Store, database_settings  # noqa: E402


def ask():
    print("Press Enter to accept the value in [brackets].")
    def question(text, default):
        return input(f"{text} [{default}]: ").strip() or default
    found = {"DB_HOST": question("PostgreSQL computer", "localhost"),
             "DB_PORT": question("Port", "5432"),
             "DB_NAME": question("Database name", "research_pms"),
             "DB_USER": question("User name", "postgres")}
    found["DB_PASSWORD"] = getpass.getpass("Password (nothing appears while you type): ")
    return found


def create_database(settings):
    """Connect to the default database first, because ours may not exist yet."""
    with psycopg.connect(**{**settings, "dbname": "postgres"}, autocommit=True) as db:
        name = settings["dbname"]
        if db.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone():
            print(f'Database "{name}" already exists.')
        else:
            db.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
            print(f'Created database "{name}".')


def save_settings(found):
    """Add the DB_ lines to .env and keep every other line."""
    lines = ENV_FILE.read_text(encoding="utf-8-sig").splitlines() if ENV_FILE.exists() else []
    lines = [l for l in lines if not l.strip().startswith("DB_")]
    ENV_FILE.write_text("\n".join(lines + [f"{k}={v}" for k, v in found.items()]) + "\n",
                        encoding="utf-8")


def copy_sqlite(source, store):
    path = DATA / f"supervisor_{source}.db"
    if not path.exists():
        return
    old = sqlite3.connect(path)
    tables = {n for (n,) in old.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    with store.connect() as new:
        used = any(new.execute(f"SELECT 1 FROM {t} LIMIT 1").fetchone()
                   for t in ["settings", "projects", "proposals", "codes", "ratings", "users",
                             "decisions", "history"])
        if used:
            print(f"{source}: PostgreSQL already has data, so nothing was copied.")
        else:
            count = 0
            # lecturers, papers and topics are imported from their files when the service starts
            from_files = {"imports", "sample_projects", "rating_topics"}
            columns = {**{t: (k, "value") for t, k in KEYS.items() if t not in from_files},
                       "decisions": ("kind", "project_id", "value"),
                       "history": ("time", "action", "project_id", "recommended", "final",
                                   "reason", "decided_by")}
            for table, names in columns.items():
                if table not in tables:
                    continue
                order = " ORDER BY id" if table == "history" else ""
                for row in old.execute(f"SELECT {', '.join(names)} FROM {table}{order}"):
                    new.execute(f"INSERT INTO {table} ({', '.join(names)}) "
                                f"VALUES ({', '.join('?' * len(names))})", row)
                    count += 1
            print(f"{source}: copied {count} records from SQLite.")
    old.close()


def main():
    if os.environ.get("SUPERVISOR_DB_DIR"):
        raise SystemExit("Remove the SUPERVISOR_DB_DIR setting first. It forces SQLite.")
    settings, found = database_settings(), None
    if settings:
        print("Using the DB_ settings in .env.")
    else:
        found = ask()
        settings = {"host": found["DB_HOST"], "port": found["DB_PORT"], "dbname": found["DB_NAME"],
                    "user": found["DB_USER"], "password": found["DB_PASSWORD"], "connect_timeout": 5}
    try:
        create_database(settings)
    except psycopg.OperationalError as error:
        text = str(error).strip()
        print("\nCould not connect:", text)
        if "password" in text:
            print("The user name or password is wrong. Run this again.")
        else:
            print("Check that the PostgreSQL service is running and the port is correct.")
        if not found:
            print("The settings came from ml-service/.env. Correct the DB_ lines there.")
        raise SystemExit(1)
    if found:
        save_settings(found)
        print("Saved the settings in ml-service/.env. Do not upload that file to GitHub.")
    for source in ("real", "sample"):
        store = Store(source)
        copy_sqlite(source, store)
        store.close()
    print("\nReady. Restart the ML service. The admin page will show: Database: PostgreSQL")


if __name__ == "__main__":
    main()
