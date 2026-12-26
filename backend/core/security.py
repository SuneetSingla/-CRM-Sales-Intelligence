"""
Security primitives: password hashing (bcrypt) and JWT tokens.
Kept tiny for the MVP; real secret management comes in the security phase.
"""
from datetime import datetime, timedelta, timezone
import bcrypt
from jose import jwt, JWTError

# In production this is an env var / secret manager. Hardcoded here for the slice.
SECRET_KEY = "dev-secret-change-me"
ALGORITHM = "HS256"
TOKEN_TTL_MIN = 60


def hash_pw(plain: str) -> str:
    return bcrypt.hashpw(plain.encode(), bcrypt.gensalt()).decode()


def verify_pw(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode(), hashed.encode())


def make_token(user_id: int, role: str) -> str:
    payload = {
        "sub": str(user_id),
        "role": role,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=TOKEN_TTL_MIN),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return None
