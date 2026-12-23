"""People, teams, roles, sign-in, one-time links and machine tokens. Secrets are stored only as hashes."""
import hashlib
import hmac
import re
import secrets
import time

from .store import Conflict, update

ROLES = ("member", "manager", "admin")
SESSION_S = 14 * 86400
INVITE_S = 7 * 86400
CODE_S = 60 * 60
EMAIL_RE = re.compile(r"[^\s@<>\"'(),;:\\]{1,64}@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+")
NAME_RE = re.compile(r"[^\x00-\x1f\x7f<>]{1,60}")
MIN_PASSWORD = 12


class Problem(Exception):
    """A message that is safe to show to the person."""


def digest(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_password(pw, salt=None):
    salt = salt or secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode("utf-8"), salt=salt, n=2 ** 15, r=8, p=3, maxmem=64 * 1024 * 1024)
    return salt.hex() + "$" + h.hex()


def check_password(pw, stored):
    salt = bytes.fromhex(stored.split("$")[0])
    return hmac.compare_digest(hash_password(pw, salt), stored)


_DUMMY = "00" * 16 + "$" + "00" * 64


def clean_email(v):
    v = (v or "").strip().lower()
    if len(v) > 254 or not EMAIL_RE.fullmatch(v):
        raise Problem("That does not look like an email address.")
    return v


def clean_name(v, what="name"):
    v = " ".join((v or "").split())
    if not NAME_RE.fullmatch(v):
        raise Problem("Give a %s of 1 to 60 characters, without < or >." % what)
    return v


def clean_password(v):
    if not isinstance(v, str) or not MIN_PASSWORD <= len(v) <= 200:
        raise Problem("Use a password of at least %d characters." % MIN_PASSWORD)
    return v


# ------------------------------------------------------------------ teams

def teams(store):
    return sorted(({"id": t.sk, "name": t["name"]} for t in store.query("TEAMS")), key=lambda t: t["name"].lower())


def add_team(store, name):
    name = clean_name(name, "team name")
    if any(t["name"].lower() == name.lower() for t in teams(store)):
        raise Problem("There is already a team with that name.")
    tid = secrets.token_hex(6)
    store.put("TEAMS", tid, {"name": name}, version=0)
    return tid


def rename_team(store, tid, name):
    if store.get("TEAMS", tid) is None:
        raise Problem("That team does not exist.")
    store.put("TEAMS", tid, {"name": clean_name(name, "team name")})


def delete_team(store, tid):
    if any(u["team"] == tid for u in users(store)):
        raise Problem("Move the people out of this team first.")
    store.delete("TEAMS", tid)


def check_team(store, tid):
    if tid and (not re.fullmatch(r"[0-9a-f]{12}", tid) or store.get("TEAMS", tid) is None):
        raise Problem("That team does not exist.")
    return tid or ""


# ------------------------------------------------------------------ people

def _user(item):
    u = dict(item)
    u["id"] = item.sk
    return u


def users(store):
    return sorted((_user(u) for u in store.query("USERS")), key=lambda u: u["name"].lower())


def user(store, uid):
    if not re.fullmatch(r"[0-9a-f]{12}", uid or ""):
        return None
    u = store.get("USERS", uid)
    return _user(u) if u is not None else None


def user_by_email(store, email):
    e = store.get("EMAILS", email)
    return user(store, e["uid"]) if e else None


def create_user(store, email, name, role, team, password):
    email, name, pw = clean_email(email), clean_name(name), hash_password(clean_password(password))
    if role not in ROLES:
        raise Problem("Unknown role.")
    uid = secrets.token_hex(6)
    try:
        store.put("EMAILS", email, {"uid": uid}, version=0)
    except Conflict:
        raise Problem("There is already an account for that email.")
    store.put("USERS", uid, {"email": email, "name": name, "role": role, "team": team or "", "pw": pw,
                             "created": int(time.time()), "active": True, "seen": 0}, version=0)
    return user(store, uid)


def set_user(store, uid, **fields):
    def change(d):
        if not d:
            raise Problem("That person does not exist.")
        d.update(fields)
    update(store, "USERS", uid, change)


def last_admin(store, uid):
    return not any(u["role"] == "admin" and u["active"] and u["id"] != uid for u in users(store))


def change_access(store, uid, role, team, active):
    if role not in ROLES:
        raise Problem("Unknown role.")
    if role == "manager" and not team:
        raise Problem("A manager needs a team.")
    if (role != "admin" or not active) and last_admin(store, uid):
        raise Problem("This is the only admin. Make someone else an admin first.")
    set_user(store, uid, role=role, team=check_team(store, team), active=bool(active))
    if not active:
        sign_out_everywhere(store, uid)
        for t in tokens(store, uid):
            revoke_token(store, uid, t["id"])


def set_password(store, uid, password):
    set_user(store, uid, pw=hash_password(clean_password(password)))
    sign_out_everywhere(store, uid)


def erase_user(store, uid):
    """Remove the person and every number stored about them."""
    u = user(store, uid)
    if not u:
        raise Problem("That person does not exist.")
    if last_admin(store, uid) and u["role"] == "admin":
        raise Problem("This is the only admin. Make someone else an admin first.")
    change_access(store, uid, "member", u["team"], False)  # tokens and sessions stop first
    for pk in ("DAY#" + uid, "HYG#" + uid):
        for i in store.query(pk):
            store.delete(pk, i.sk)
    store.delete("USERS", uid)
    store.delete("EMAILS", u["email"])


# ------------------------------------------------------------------ one-time links and codes

def make_once(store, kind, seconds, **data):
    tok = secrets.token_urlsafe(24)
    while tok.startswith("-"):  # setup.py --code -x... would read the code as an option
        tok = secrets.token_urlsafe(24)
    exp = int(time.time()) + seconds
    store.put(kind, digest(tok), dict(data, exp=exp), version=0, ttl=exp)
    return tok


def peek_once(store, kind, tok):
    return store.get(kind, digest(tok)) if tok and len(tok) < 100 else None


def use_once(store, kind, tok):
    """The data for a valid token, and the token is gone. None when unknown, expired or used."""
    d = peek_once(store, kind, tok)
    return d if d is not None and store.delete(kind, digest(tok)) else None


def make_invite(store, by, email, name, role, team):
    email, name, team = clean_email(email), clean_name(name), check_team(store, team)
    if by["role"] != "admin":  # a manager can add plain members to the team they manage, nothing else
        role, team = "member", by["team"]
    if role not in ROLES:
        raise Problem("Unknown role.")
    if role == "manager" and not team:
        raise Problem("A manager needs a team.")
    if store.get("EMAILS", email):
        raise Problem("There is already an account for that email.")
    return make_once(store, "INVITES", INVITE_S, email=email, name=name, role=role, team=team)


# ------------------------------------------------------------------ browser sessions

def start_session(store, uid):
    tok = make_once(store, "SESSIONS", SESSION_S, uid=uid, csrf=secrets.token_urlsafe(18))
    store.put("SESSIONS#" + uid, digest(tok), {}, ttl=int(time.time()) + SESSION_S)
    return tok


def session(store, tok):
    """(user, csrf) or (None, None)."""
    s = peek_once(store, "SESSIONS", tok)
    u = user(store, s["uid"]) if s else None
    return (u, s["csrf"]) if u and u["active"] else (None, None)


def end_session(store, tok):
    store.delete("SESSIONS", digest(tok))


def sign_out_everywhere(store, uid):
    for i in store.query("SESSIONS#" + uid):
        store.delete("SESSIONS", i.sk)
        store.delete("SESSIONS#" + uid, i.sk)


def _count(store, key, limit, window):
    """Count one try. False once there were more than `limit` in the current window."""
    now = int(time.time())

    def change(d):
        if d.get("until", 0) <= now:
            d.clear()
            d.update({"n": 0, "until": now + window})
        d["n"] += 1
    try:
        d = update(store, "RATE", key, change, ttl=now + 2 * window)
    except Conflict:
        return False
    return d["n"] <= limit


def login(store, email, password, ip):
    email = (email or "").strip().lower()[:254]
    if not (_count(store, "ip#" + digest(ip), 40, 900) and _count(store, "login#" + digest(email + "|" + ip), 8, 900)
            and _count(store, "email#" + digest(email), 60, 900)):
        raise Problem("Too many tries. Wait 15 minutes and try again.")
    u = user_by_email(store, email)
    ok = check_password((password or "")[:200], u["pw"] if u else _DUMMY)  # same work for an unknown email
    if not (u and ok and u["active"]):
        raise Problem("The email or the password is not right.")
    return start_session(store, u["id"])


# ------------------------------------------------------------------ machine tokens

def enroll(store, code, os_name, ip):
    if not _count(store, "enroll#" + digest(ip), 30, 900):
        raise Problem("too many tries; wait 15 minutes")
    c = use_once(store, "CODES", code if isinstance(code, str) else "")
    u = user(store, c["uid"]) if c else None
    if not u or not u["active"]:
        raise Problem("this setup code is used or expired; open the Set up page and copy a new prompt")
    tok = "chu_" + secrets.token_urlsafe(32)
    os_name = os_name if os_name in ("Darwin", "Linux") else "other"
    store.put("TOKENS", digest(tok), {"uid": u["id"], "os": os_name, "created": int(time.time())}, version=0)
    store.put("TOKENS#" + u["id"], digest(tok), {})
    t = store.get("TEAMS", u["team"]) if u["team"] else None
    return {"token": tok, "name": u["name"], "email": u["email"], "team": tag(t["name"]) if t else ""}


def tag(name):
    """A team name in the letters that the tracking scripts accept."""
    return re.sub(r"[^A-Za-z0-9_.:@/-]+", "-", name).strip("-")[:100]


def tokens(store, uid):
    out = []
    for ref in store.query("TOKENS#" + uid):
        t = store.get("TOKENS", ref.sk)
        if t:
            out.append(dict(t, id=ref.sk))
        else:
            store.delete("TOKENS#" + uid, ref.sk)
    return sorted(out, key=lambda t: t["created"])


def revoke_token(store, uid, tid):
    t = store.get("TOKENS", tid) if re.fullmatch(r"[0-9a-f]{64}", tid or "") else None
    if t and t["uid"] == uid:
        store.delete("TOKENS", tid)
        store.delete("TOKENS#" + uid, tid)


def token_user(store, tok):
    t = store.get("TOKENS", digest(tok)) if tok.startswith("chu_") and len(tok) < 110 else None
    u = user(store, t["uid"]) if t else None
    return u if u and u["active"] else None


# ------------------------------------------------------------------ who may see what

def can_see_team(me, tid):
    return me["role"] == "admin" or (me["role"] == "manager" and bool(tid) and me["team"] == tid)


def can_see_user(me, other):
    return me["id"] == other["id"] or can_see_team(me, other["team"]) and bool(me["role"] == "admin" or other["team"])
