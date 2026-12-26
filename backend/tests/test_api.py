"""
Minimal but meaningful test suite. Run with: pytest -q
Covers the three things that make this project credible:
  1. Auth works and rejects bad credentials.
  2. RBAC blocks a rep from analytics (403).
  3. Row-level scope: a rep sees only their own customers.
  4. An analytics query returns a sane, structured result.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fastapi.testclient import TestClient
from main import app

c = TestClient(app)


def tok(email, pw="demo1234"):
    r = c.post("/auth/login", data={"username": email, "password": pw})
    return r.json()["access_token"]


def H(t):
    return {"Authorization": f"Bearer {t}"}


def test_login_ok():
    r = c.post("/auth/login", data={"username": "analyst@crm.io", "password": "demo1234"})
    assert r.status_code == 200
    assert r.json()["role"] == "analyst"


def test_login_bad_password():
    r = c.post("/auth/login", data={"username": "analyst@crm.io", "password": "wrong"})
    assert r.status_code == 401


def test_rep_blocked_from_analytics():
    r = c.get("/analytics/kpis", headers=H(tok("rep1@crm.io")))
    assert r.status_code == 403


def test_analyst_kpis_shape():
    r = c.get("/analytics/kpis", headers=H(tok("analyst@crm.io")))
    assert r.status_code == 200
    d = r.json()
    for key in ("revenue", "open_pipeline", "win_rate", "avg_deal_size",
                "deals_won", "deals_lost"):
        assert key in d
    assert 0 <= d["win_rate"] <= 100


def test_rep_row_scope():
    t = tok("rep1@crm.io")
    me = c.get("/auth/me", headers=H(t)).json()["id"]
    custs = c.get("/customers?limit=100", headers=H(t)).json()
    owners = {x["owner_id"] for x in custs}
    assert owners <= {me}   # rep sees only their own


def test_lead_source_conversion_ordered():
    r = c.get("/analytics/lead-sources", headers=H(tok("analyst@crm.io")))
    rows = r.json()
    convs = [x["conversion_pct"] for x in rows]
    assert convs == sorted(convs, reverse=True)   # returned high->low
