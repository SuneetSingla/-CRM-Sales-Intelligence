"""
Request-time auth: extract the JWT, resolve the current user, and expose
role-based helpers. This is where 'a rep sees only their data' is enforced.
"""
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from core.security import decode_token
from core.db import get_conn

oauth2 = OAuth2PasswordBearer(tokenUrl="/auth/login")


def current_user(token: str = Depends(oauth2)) -> dict:
    payload = decode_token(token)
    if not payload:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    conn = get_conn()
    row = conn.execute("SELECT id,email,full_name,role,manager_id,region_id "
                       "FROM users WHERE id=?", (payload["sub"],)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found")
    return dict(row)


def require_roles(*roles):
    """Dependency factory: gate an endpoint to specific personas."""
    def checker(user: dict = Depends(current_user)) -> dict:
        if user["role"] not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN,
                                f"Requires role in {roles}")
        return user
    return checker


def visible_owner_ids(user: dict, conn) -> list[int] | None:
    """
    Row-level scope. Returns the set of user_ids whose data this user may see,
    or None meaning 'no restriction' (analyst/admin see everything).

      rep      -> just themselves
      manager  -> themselves + their direct reports
      analyst  -> all (None)
      admin    -> all (None)
    """
    if user["role"] in ("analyst", "admin"):
        return None
    if user["role"] == "rep":
        return [user["id"]]
    # manager
    reps = conn.execute("SELECT id FROM users WHERE manager_id=?",
                        (user["id"],)).fetchall()
    return [user["id"]] + [r["id"] for r in reps]
