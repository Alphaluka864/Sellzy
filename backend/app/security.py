import base64, hashlib, hmac, os
from datetime import datetime, timedelta, timezone
import jwt
from .config import ACCESS_MINUTES, REFRESH_DAYS, SECRET_KEY

ISSUER = "sellzy"

def hash_password(pw: str) -> str:
    salt = os.urandom(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${base64.b64encode(salt).decode()}${base64.b64encode(h).decode()}"

def verify_password(pw: str, stored: str) -> bool:
    try:
        _, s, h = stored.split("$")
        calc = hashlib.scrypt(pw.encode(), salt=base64.b64decode(s), n=2**14, r=8, p=1)
        return hmac.compare_digest(calc, base64.b64decode(h))
    except Exception:
        return False

DUMMY_HASH = hash_password("not-a-real-password")  # verified when the email is unknown, so timing does not reveal accounts

def make_token(user_id: int, kind: str, version: int = 0) -> str:
    life = timedelta(minutes=ACCESS_MINUTES) if kind == "access" else timedelta(days=REFRESH_DAYS)
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": str(user_id), "type": kind, "tv": version, "iss": ISSUER, "iat": now, "exp": now + life}, SECRET_KEY, algorithm="HS256")

def read_token(token: str, kind: str) -> tuple[int, int] | None:
    """Returns (user_id, token_version) for a valid token of the given kind, else None."""
    try:
        p = jwt.decode(token, SECRET_KEY, algorithms=["HS256"], issuer=ISSUER, options={"require": ["exp", "sub", "iss"]})
        return (int(p["sub"]), int(p.get("tv", 0))) if p.get("type") == kind else None
    except Exception:
        return None

def keyed_hash(kind: str, value: str) -> str:
    return hmac.new(SECRET_KEY.encode(), f"{kind}:{value}".encode(), hashlib.sha256).hexdigest()
