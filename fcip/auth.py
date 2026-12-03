"""PBKDF2 password hashing, HMAC-signed expiring tokens, role checks."""
import os, hmac, hashlib, secrets, time, base64
from . import db
SECRET = (os.environ.get("FCIP_SECRET") or secrets.token_hex(32)).encode()
ROLES = ("analyst", "senior_investigator", "admin")
def _hash(pw, salt): return hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 200_000).hex()
def create_user(name, pw, role):
    assert role in ROLES; salt = secrets.token_hex(16)
    db.x("INSERT OR REPLACE INTO users(username,pw_hash,salt,role) VALUES(?,?,?,?)", (name, _hash(pw, salt), salt, role))
def bootstrap():
    """Seed users from env FCIP_<NAME>_PASSWORD; otherwise a random password is generated and printed once."""
    for name, role in (("admin", "admin"), ("senior", "senior_investigator"), ("analyst", "analyst")):
        if db.q("SELECT 1 FROM users WHERE username=?", (name,)): continue
        pw = os.environ.get(f"FCIP_{name.upper()}_PASSWORD")
        if not pw: pw = secrets.token_urlsafe(9); print(f"[bootstrap] user '{name}' password: {pw}  (set FCIP_{name.upper()}_PASSWORD to choose your own)")
        create_user(name, pw, role)
def login(name, pw):
    r = db.q("SELECT * FROM users WHERE username=?", (name,))
    if not r or not hmac.compare_digest(_hash(pw, r[0]["salt"]), r[0]["pw_hash"]): db.audit(name, "login_failed"); return None
    db.audit(name, "login"); return token(name, r[0]["role"])
def token(user, role, ttl=8 * 3600):
    p = f"{user}|{role}|{int(time.time()) + ttl}"; sig = hmac.new(SECRET, p.encode(), hashlib.sha256).hexdigest()
    return base64.urlsafe_b64encode(f"{p}|{sig}".encode()).decode()
def verify(tok):
    try:
        u, r, e, sig = base64.urlsafe_b64decode(tok.encode()).decode().split("|")
        ok = hmac.compare_digest(hmac.new(SECRET, f"{u}|{r}|{e}".encode(), hashlib.sha256).hexdigest(), sig)
        return {"user": u, "role": r} if ok and int(e) > time.time() else None
    except Exception: return None
