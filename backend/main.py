"""
FastAPI entrypoint. Wires auth + CRUD + analytics routers, enables CORS
for the frontend, and exposes a health check.
"""
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from core.db import get_conn, init_db
from core.security import verify_pw, make_token
from core.deps import current_user
from models.schemas import LoginResp
from api.crud import router as crud_router
from api.analytics import router as analytics_router

app = FastAPI(title="CRM Sales Intelligence Platform", version="0.1.0")

app.add_middleware(
    CORSMiddleware, allow_origins=["*"],
    allow_methods=["*"], allow_headers=["*"],
)


@app.on_event("startup")
def _startup():
    init_db()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/auth/login", response_model=LoginResp)
def login(form: OAuth2PasswordRequestForm = Depends()):
    # OAuth2PasswordRequestForm uses 'username' -> we treat it as email
    conn = get_conn()
    row = conn.execute("SELECT * FROM users WHERE email=?", (form.username,)).fetchone()
    conn.close()
    if not row or not verify_pw(form.password, row["hashed_pw"]):
        raise HTTPException(401, "Bad credentials")
    token = make_token(row["id"], row["role"])
    return LoginResp(access_token=token, role=row["role"], full_name=row["full_name"])


@app.get("/auth/me")
def me(user=Depends(current_user)):
    return user


app.include_router(crud_router, tags=["crud"])
app.include_router(analytics_router, prefix="/analytics", tags=["analytics"])
