# Supervisor, co-supervisor and panel recommendation

Weerasekara W. M. P. K. (IT23393134)

## Run it

Python 3.12 or newer and Node.js are needed. Use two terminals.

Terminal 1, in `ml-service`:

    python -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt -r requirements-supervisor.txt
    python -m uvicorn app.main:app --reload --port 8000

Terminal 2, in `frontend`:

    npm install
    npm run dev

**Start here: http://localhost:5173/**

Sign-in page: http://localhost:5173/login.html

Coordinator page: http://localhost:5173/supervisor.html
Student page: http://localhost:5173/student.html
Lecturer page: http://localhost:5173/lecturer.html
API page: http://localhost:8000/docs

Tests: `python -m pytest` in `ml-service`.

## Website

The public website is in `frontend/src/features/site`: Home, About, Help, Contact, Privacy and one
page for each part of the system. `App.tsx` only shows it.

**Team members:** the page about your part is only an introduction. When your part is ready, open
`features/site/components.ts` and set `open` to its address, for example `open: '/teams.html'`.
The menu, home page and footer then lead to it. A new `.html` page must also
be added to the list in `vite.config.ts`, or `npm run build` leaves it out.

Put every new page inside `<Frame>` (`features/site/Frame.tsx`), so it gets the same navigation bar
and footer as all other pages.

The Contact form saves messages in the database (`contact.py`). Admins read them on the Messages
page. One address can send 5 messages in an hour. The system does not send emails, so
"Reply by email" opens the admin's own email program.

A real web server must send `index.html` for addresses such as `/about`. The Vite development
server already does this.

## Login

- The first time, the login page asks you to create the admin account. This works once, and only
  on the computer that runs the ML service.
- Everyone signs in with an email and a password. Students create their own account with their
  student ID and email. Each account sends one request.
- Accounts from before emails were used sign in once with the old ID or username, then add an email.
- An admin can reset a password or add another admin on the Accounts page.
- Lecturers still open their page with a code from the coordinator.

The logic is in `app/supervisor/auth.py`. Passwords are saved only as salted scrypt hashes. The
session is in an HttpOnly cookie, ends after 8 hours, and the server checks the role on every
request. After 5 wrong passwords an account waits one minute.

Limits: the system does not send emails, so an email or student ID is not proved to belong to the person. The
coordinator should compare the names. Use HTTPS before other computers can reach the system.

## Database

SQLite files in `data/` are used until PostgreSQL is set up. To use PostgreSQL:

1. Install PostgreSQL and remember the password of the `postgres` user.
2. In `ml-service`: `pip install -r requirements-supervisor.txt`
3. `python scripts/setup_database.py` asks for the password, creates the database `research_pms`
   and the tables, and copies the SQLite data. It writes the settings to `ml-service/.env`,
   which must never be uploaded to GitHub.
4. Restart the ML service. The coordinator page shows "Database: PostgreSQL".

The tables are in the schemas `supervisor_real` and `supervisor_sample`, separate from the tables of
the Spring Boot backend in `public`. Other components can read the views `confirmed_teams` and
`confirmed_panels`, for example `SELECT * FROM supervisor_real.confirmed_teams`.

The lecturers, papers and rating topics are also in the database. The files in `data/processed`,
`data/sample` and `data/rating` are only imported: when they change, restart the ML service and it
imports them again. Decisions, accounts and ratings are never changed by an import. The trained
model stays in `models/`, because it is part of the program.

To go back to SQLite, remove the DB_ lines from `.env`. The automatic tests always use SQLite.

## Workflow

1. Load lecturers, papers and projects (`data.py`).
2. Compare each project with every lecturer's papers (`matching.py`).
3. The trained model turns the comparison into a score (`model.py`).
4. Remove lecturers who are unavailable, full or not allowed (`service.py`).
5. Choose supervisors and co-supervisors for all projects together (`allocation.py`).
6. Explain every choice, and answer "why not?" (`service.py`).
7. The coordinator confirms or changes it. A change needs a reason (`routes.py`, `store.py`).
8. Choose independent panels for TAF, Proposal, PP1, PP2 and Final Viva (`panels.py`).

9. Repair the plan when someone leaves or declines (`repair.py`).
10. Download the final list as a CSV file from the Allocation tab.

Rules the coordinator can set in the Projects tab: which departments may supervise a project, and
the time of each evaluation. Panels try to include one member from another department.

## The novelty: repairing a confirmed plan

One change can spread. When a supervisor leaves, the new supervisor may already be an examiner of
the same team, or a co-author of one, so confirmed panels break too. `repair.py` repairs
supervisors, co-supervisors and panels together:

- every broken role gets a new person;
- a healthy team moves only if the whole plan improves by more than the cost of the move;
- that cost includes the examiners who would be lost;
- every optional move is checked by solving the plan again with that team staying where it is, and
  the difference is shown as the reason.

`scripts/test_repair.py` compares this with simpler ways. The costs at the top of `repair.py` are
design choices: test other values in the report.

## Student requests

1. A team enters its topic, keywords and abstract. The page checks the text, warns if a very
   similar project exists, and suggests supervisors with co-supervisors.
2. The team ranks up to 3 supervisors, sends the request.
3. The coordinator sees it in the Requests tab and can send it back with a comment.
4. The Allocation tab uses the team's choices. A first choice adds up to 30 points, a second 18
   and a third 9, multiplied by the "Student choice" slider. A weak match never gets points.
5. The team follows its request after signing in: Submitted, Under review, Confirmed, Accepted.

The student API is in `student_routes.py`. It never sends other teams' projects, exact
workloads, scores or the history. The similarity limit (0.35) and the 50-word advice are design
choices, so check them with real SLIIT abstracts.

## Lecturer page and ratings

1. The coordinator opens the Lecturers tab, clicks "Get code" and gives it to that lecturer only.
2. The lecturer accepts or declines teams, updates interests and places, and rates 12 topics.
3. If a lecturer declines, open the Repair tab and make a plan. The system will not suggest that
   lecturer for that project again.
4. "Test results" compares the ratings with the system's scores.

Ratings are a blind test: lecturers never see the system's score before rating. Each one gets 4
topics with a high score, 4 in the middle and 4 low, in random order. The error is the weighted
share of topic pairs in the wrong order, the same measure as Experiment 2. Get ethical approval
before you collect ratings from real lecturers.

The topics in `data/rating/topics.json` are invented. Replace them with past SLIIT topics if you
get permission, but only before the ratings start.

## Folders

| Place | What it is |
|---|---|
| `ml-service/app/supervisor/` | All the logic above |
| `ml-service/models/suitability_model.json` | Trained weights and test results |
| `ml-service/data/sample/` | Invented lecturers and projects for demos |
| `ml-service/data/processed/` | Real lecturers, made by the two collection scripts |
| `ml-service/scripts/` | Collect data, train the model, run the experiments |
| `ml-service/tests/` | Automatic tests |
| `frontend/src/features/supervisor/` | The React screens |

Shared files changed: `app/main.py` (adds these routes and lets the React app call them)
and `ml-service/.gitignore` (keeps the database and lecturer data out of GitHub).

## The model

Four features: closest paper, average of the five closest papers, research area (TF-IDF + SVD)
and recent work. A learning-to-rank model (listwise softmax, weights of zero or more) learns
their weights. It is linear, so its explanations are exact SHAP values, not estimates.

The training data is "A Gold Standard Dataset for the Reviewer Assignment Problem"
(Stelmakh et al., TMLR 2025), mostly computer science researchers. Cite it in the report.
To repeat the training, follow the top of `scripts/train_model.py`, then run
`scripts/test_allocation.py` and `scripts/test_repair.py`.

These values are design choices, not learned: co-supervisor weight 0.3, workload cost 20,
panel load cost 6, and the bonus of 10 for keeping the same panel. Explain or test them.

## Limits

- The model has not been tested on SLIIT projects until enough lecturers have rated topics.
- A score is for comparing lecturers. It is not a probability.
- Workload is not on the SLIIT website, so real lecturers start with default limits.
- Real mode starts with no projects. Add them in the Projects tab.
- Panels check clashes only when the evaluation times are set in the Projects tab. Later these
  times should come from the team's evaluation scheduling component.
