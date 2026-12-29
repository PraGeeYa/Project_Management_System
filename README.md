# Project_Management_System

Intelligent Undergraduate Research Project Management and Collaboration System (J26-IT-344)

| Folder | What it is |
|---|---|
| `frontend` | Website and pages (React, TypeScript) |
| `ml-service` | Machine learning service (Python, FastAPI) |
| `backend` | Spring Boot backend (Java 21) |

## Run it on Windows

Terminal 1:

    cd ml-service
    python -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt -r requirements-supervisor.txt
    python -m uvicorn app.main:app --reload --port 8000

Terminal 2:

    cd frontend
    npm install
    npm run dev

Open http://localhost:5173/

A new copy uses invented sample lecturers and a local SQLite file, so PostgreSQL is not needed to start.

- Team members: read [CONTRIBUTING.md](CONTRIBUTING.md) before you change anything.
- Supervisor and panel part: [ml-service/SUPERVISOR_README.md](ml-service/SUPERVISOR_README.md)
