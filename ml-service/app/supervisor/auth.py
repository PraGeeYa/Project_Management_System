"""Accounts and login for students and admins (the FYP coordinator).

- Passwords are never saved. Only a salted scrypt hash is saved.
- After login the browser holds a random session code in an HttpOnly cookie, which
  page scripts cannot read. The database holds only a hash of that code.
- The role is checked here, on the server, for every request.
"""
import hashlib
import re
import secrets
import threading
import time
from contextvars import ContextVar

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

SESSION_HOURS = 8
MAX_TRIES, WAIT_SECONDS = 5, 60
COOKIE = "pms_session"
STUDENT_ID = re.compile(r"[A-Z]{2}\d{8}")
EMAIL = re.compile(r"[a-z0-9._%+-]+@[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}")

router = APIRouter(prefix="/api/auth", tags=["Login"])
actor = ContextVar("actor", default="FYP coordinator")  # who is doing this, for the history
_failed = {}                      # username -> [number of wrong tries, time of the last one]
_lock = threading.Lock()


class LoginIn(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


class NewAccountIn(BaseModel):
    email: str = Field(max_length=200)
    student_id: str = Field("", max_length=20)
    name: str = Field(min_length=2, max_length=100)
    password: str = Field(min_length=8, max_length=200)


class NewAdminIn(BaseModel):
    email: str = Field(max_length=200)
    name: str = Field(min_length=2, max_length=100)


class EmailIn(BaseModel):
    email: str = Field(max_length=200)


class PasswordIn(BaseModel):
    old: str = Field(max_length=200)
    new: str = Field(min_length=8, max_length=200)


def get_store():
    from .routes import current  # here, because routes.py also needs this file
    return current()[1]


# ---------- passwords and sessions ----------
def hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}${key.hex()}"


def password_is_right(password, saved):
    salt = bytes.fromhex(saved.split("$")[0])
    return secrets.compare_digest(hash_password(password, salt), saved)


_NOBODY = hash_password(secrets.token_hex(8))


def session_key(token):
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(store, username, request, response):
    now = time.time()
    for key, s in store.all("sessions").items():
        if s["until"] < now:
            store.remove("sessions", key)
    token = secrets.token_urlsafe(32)
    store.put("sessions", session_key(token),
              {"username": username, "until": now + SESSION_HOURS * 3600})
    response.set_cookie(COOKIE, token, max_age=SESSION_HOURS * 3600, httponly=True,
                        samesite="lax", secure=request.url.scheme == "https", path="/")


def end_sessions(store, username):
    for key, s in store.all("sessions").items():
        if s["username"] == username:
            store.remove("sessions", key)


def find_user(store, token):
    session = store.get("sessions", session_key(token)) if token else None
    if not session or session["until"] < time.time():
        return None
    user = store.get("users", session["username"])
    return {"username": session["username"], **user} if user else None


def signed_in(pms_session: str | None = Cookie(None)):
    user = find_user(get_store(), pms_session)
    if not user:
        raise HTTPException(401, "Please sign in.")
    return user


def require(role):
    """Use as a dependency: only this role may continue."""
    def check(user=Depends(signed_in)):
        if user["role"] != role:
            raise HTTPException(403, "Your account cannot open this page.")
        if user.get("must_change"):
            raise HTTPException(403, "Change your temporary password first.")
        if not user.get("email"):
            raise HTTPException(403, "Add your email address first.")
        return user

    async def remember(user=Depends(check)):  # async, so the name reaches the endpoint
        actor.set(user["name"])
        return user
    return remember


def public(user):
    return {"username": user["username"], "name": user["name"], "role": user["role"],
            "email": user.get("email", ""), "must_change": bool(user.get("must_change"))}


def clean_email(email):
    email = email.strip().lower()
    if not EMAIL.fullmatch(email):
        raise HTTPException(422, "Enter a full email address, such as name@my.sliit.lk.")
    return email


EMAIL_USED = "This email already has an account. Sign in, or ask the coordinator to reset the password."


def on_this_computer(request):
    return bool(request.client) and request.client.host in ("127.0.0.1", "::1")


def has_admin(store):
    return any(u["role"] == "admin" for u in store.all("users").values())


# ---------- endpoints ----------
@router.get("/me")
def me(request: Request, pms_session: str | None = Cookie(None)):
    store = get_store()
    user = find_user(store, pms_session)
    return {"user": public(user) if user else None,
            "needs_admin": on_this_computer(request) and not has_admin(store)}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response):
    store, email = get_store(), body.email.strip().lower()
    with _lock:
        tries, last = _failed.get(email, (0, 0))
        if tries >= MAX_TRIES and time.time() - last < WAIT_SECONDS:
            raise HTTPException(429, "Too many wrong tries. Wait one minute, then try again.")
        if tries >= MAX_TRIES:
            tries = 0
        # count first and clear on success, so parallel guesses are counted too
        _failed[email] = (tries + 1, time.time())
        if len(_failed) > 10_000:
            _failed.clear()
    username = store.get("emails", email)
    if not username and "@" not in email:  # accounts from before emails were used
        old = store.get("users", email.upper())
        username = email.upper() if old and not old.get("email") else None
    user = store.get("users", username) if username else None
    # a missing user takes the same time, so names cannot be guessed
    right = password_is_right(body.password, user["password"] if user else _NOBODY)
    if not user or not right:
        raise HTTPException(401, "The email or password is not correct.")
    with _lock:
        _failed.pop(email, None)
    start_session(store, username, request, response)
    return public({"username": username, **user})


@router.post("/register", status_code=201)
def register(body: NewAccountIn, request: Request, response: Response):
    """Students make their own account with their student ID."""
    store = get_store()
    username, email = body.student_id.strip().upper(), clean_email(body.email)
    if not STUDENT_ID.fullmatch(username):
        raise HTTPException(422, "Enter your student ID, two letters and 8 numbers, such as IT12345678.")
    user = {"name": body.name.strip(), "role": "student", "email": email,
            "password": hash_password(body.password)}
    used = store.add_user(username, email, user)
    if used == "email":
        raise HTTPException(409, EMAIL_USED)
    if used:
        raise HTTPException(409, "This student ID already has an account. Sign in, or ask the "
                                 "coordinator to reset the password.")
    start_session(store, username, request, response)
    return public({"username": username, **user})


@router.post("/first-admin", status_code=201)
def first_admin(body: NewAccountIn, request: Request, response: Response):
    """Make the first admin. Works once, and only on the computer that runs this service."""
    store = get_store()
    email = clean_email(body.email)
    username = email.upper()
    with _lock:
        if not on_this_computer(request) or has_admin(store):
            raise HTTPException(403, "An admin already exists. Ask them to add you.")
        user = {"name": body.name.strip(), "role": "admin", "email": email,
                "password": hash_password(body.password)}
        if store.add_user(username, email, user):
            raise HTTPException(409, EMAIL_USED)
    start_session(store, username, request, response)
    return public({"username": username, **user})


@router.post("/logout")
def logout(response: Response, pms_session: str | None = Cookie(None)):
    if pms_session:
        get_store().remove("sessions", session_key(pms_session))
    response.delete_cookie(COOKIE, path="/")
    return {"signed_out": True}


@router.post("/password")
def change_password(body: PasswordIn, request: Request, response: Response,
                    user=Depends(signed_in)):
    store = get_store()
    if not password_is_right(body.old, user["password"]):
        raise HTTPException(403, "The present password is not correct.")
    if body.old == body.new:
        raise HTTPException(422, "Choose a new password that is different.")
    username = user.pop("username")
    user.pop("must_change", None)
    store.put("users", username, {**user, "password": hash_password(body.new)})
    end_sessions(store, username)  # other browsers are signed out
    start_session(store, username, request, response)
    return public({"username": username, **user})


@router.post("/email")
def add_email(body: EmailIn, user=Depends(signed_in)):
    """For accounts made before emails were used. Works once."""
    if user.get("email"):
        raise HTTPException(409, "Your account already has an email.")
    email = clean_email(body.email)
    if not get_store().set_email(user["username"], email):
        raise HTTPException(409, "This email is used by another account.")
    return public({**user, "email": email})


@router.get("/users")
def users(_=Depends(require("admin"))):
    store = get_store()
    teams = {p.get("owner"): p.get("team") for p in store.all("projects").values()}
    return [{**public({"username": k, **u}), "team": teams.get(k, "")}
            for k, u in store.all("users").items()]


@router.post("/admins", status_code=201)
def add_admin(body: NewAdminIn, _=Depends(require("admin"))):
    email = clean_email(body.email)
    username = email.upper()
    password = secrets.token_urlsafe(9)
    store = get_store()
    if store.add_user(username, email, {"name": body.name.strip(), "role": "admin", "email": email,
                                        "password": hash_password(password), "must_change": True}):
        raise HTTPException(409, EMAIL_USED)
    store.log("account: admin added", "", email, actor.get())
    return {"email": email, "password": password}


@router.post("/users/{username}/reset")
def reset_password(username: str, admin=Depends(require("admin"))):
    """Give a user a temporary password, which they must change at the next login."""
    store = get_store()
    user = store.get("users", username)
    if not user:
        raise HTTPException(404, "Account not found")
    if username == admin["username"]:
        raise HTTPException(409, "Change your own password from the account menu.")
    password = secrets.token_urlsafe(9)
    store.put("users", username, {**user, "password": hash_password(password), "must_change": True})
    end_sessions(store, username)
    store.log("account: password reset", "", user.get("email") or username, actor.get())
    return {"email": user.get("email") or username, "password": password}
