# How our team works on GitHub

Rule: nobody pushes to `main`. Everyone works on a branch and opens a pull request.

## 1. First time only

1. Accept the invitation (email, or https://github.com/notifications).
2. Install [Git](https://git-scm.com), [Node.js](https://nodejs.org) and [Python 3.12 or newer](https://www.python.org).
   The backend also needs Java 21.
3. Copy the project to your computer. The green **Code** button on GitHub shows the address:

       git clone ADDRESS
       cd Project_Management_System

4. Tell Git who you are, with the email of your GitHub account:

       git config --global user.name "Your Name"
       git config --global user.email "you@example.com"

5. Start the project as shown in `README.md`.

## 2. Every time you work

    git switch main
    git pull
    git switch -c team-formation/skill-form

Name the branch `your-part/what-you-do`. Then change the code and save it:

    git status
    git add .
    git commit -m "Add the skill form"
    git push -u origin HEAD

Read `git status` before `git add .`, so you know which files you send.

## 3. Pull request

1. Open the project on GitHub and press **Compare & pull request**.
2. Write what you changed and how to test it.
3. Ask one team member to review it.
4. After the review, press **Merge pull request**.
5. Everyone runs `git switch main` and `git pull`.

If GitHub shows a conflict, run `git pull origin main` on your branch, choose the correct lines in
VS Code, commit and push again. Ask the other person if you are not sure.

## 4. Where to put your part

| Part | Member | Branch starts with | Website address |
|---|---|---|---|
| Teams and tasks | E. T. Kavindhya | `team-formation/` | `/team-formation` |
| Supervisors and panels | W. M. P. K. Weerasekara | `supervisor/` | `/supervisor-matching` |
| Research workspace | H. S. H. Mendis | `workspace/` | `/research-workspace` |
| Contribution and wellbeing | N. A. Batagalla | `contribution/` | `/contribution-wellbeing` |

- Screens: your own folder in `frontend/src/features/`.
- Python: your own folder in `ml-service/app/`.
- Put every page inside `<Frame>` (`features/site/Frame.tsx`). It adds the navigation bar and footer.
- When your part is ready, set `open` in `frontend/src/features/site/components.ts`.

Many people need these files, so change only your own lines: `ml-service/app/main.py`,
`frontend/vite.config.ts`, `frontend/src/features/site/components.ts`, `backend/pom.xml`.

## 5. Check before you push

    cd frontend
    npm run lint
    npm run build

    cd ml-service
    python -m pytest

## 6. Never upload

- Passwords, keys or `.env` files. If one is uploaded by mistake, change that password at once,
  because deleting the file does not remove it from the history.
- Databases, real student information, or the collected lecturer data in `ml-service/data/processed`.
- `node_modules`, `.venv` and `target`.

The `.gitignore` files already leave these out. Do not use `git add -f`.
