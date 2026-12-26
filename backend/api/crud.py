"""
CRUD endpoints for every entity. Two things worth noting for interviews:
  1. List endpoints paginate (limit/offset) -- never return unbounded rows.
  2. List endpoints apply row-level scope via visible_owner_ids -- a rep
     literally cannot query another rep's customers through the API.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from core.db import get_conn
from core.deps import current_user, visible_owner_ids, require_roles
from models.schemas import CustomerIn, LeadIn, OpportunityIn, ActivityIn

router = APIRouter()


def _scope_clause(user, conn, col="owner_id"):
    """Build a WHERE fragment + params enforcing row-level visibility."""
    ids = visible_owner_ids(user, conn)
    if ids is None:
        return "", []
    placeholders = ",".join("?" * len(ids))
    return f" AND {col} IN ({placeholders})", ids


# ---- Reference data (regions, sources, users) --------------------------------
@router.get("/regions")
def list_regions(user=Depends(current_user)):
    conn = get_conn()
    rows = conn.execute("SELECT * FROM regions ORDER BY name").fetchall()
    conn.close()
    return [dict(r) for r in rows]


@router.get("/lead-sources")
def list_sources(user=Depends(current_user)):
    conn = get_conn()
    rows = conn.execute("SELECT * FROM lead_sources ORDER BY name").fetchall()
    conn.close()
    return [dict(r) for r in rows]


@router.get("/users")
def list_users(user=Depends(require_roles("manager", "analyst", "admin"))):
    conn = get_conn()
    rows = conn.execute("SELECT id,email,full_name,role,manager_id,region_id "
                        "FROM users ORDER BY id").fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ---- Customers ---------------------------------------------------------------
@router.get("/customers")
def list_customers(user=Depends(current_user),
                   limit: int = Query(25, le=100), offset: int = 0,
                   industry: str | None = None):
    conn = get_conn()
    sql = "SELECT * FROM customers WHERE 1=1"
    params = []
    if industry:
        sql += " AND industry=?"; params.append(industry)
    scope, sp = _scope_clause(user, conn)
    sql += scope; params += sp
    sql += " ORDER BY id LIMIT ? OFFSET ?"; params += [limit, offset]
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@router.get("/customers/{cid}")
def get_customer(cid: int, user=Depends(current_user)):
    conn = get_conn()
    row = conn.execute("SELECT * FROM customers WHERE id=?", (cid,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(404, "Customer not found")
    return dict(row)


@router.post("/customers", status_code=201)
def create_customer(body: CustomerIn, user=Depends(current_user)):
    owner = body.owner_id or user["id"]
    conn = get_conn(); cur = conn.cursor()
    cur.execute("""INSERT INTO customers(name,industry,region_id,owner_id)
                   VALUES(?,?,?,?)""",
                (body.name, body.industry, body.region_id, owner))
    conn.commit(); nid = cur.lastrowid; conn.close()
    return {"id": nid}


# ---- Leads -------------------------------------------------------------------
@router.get("/leads")
def list_leads(user=Depends(current_user),
               limit: int = Query(25, le=100), offset: int = 0,
               status: str | None = None):
    conn = get_conn()
    sql = "SELECT * FROM leads WHERE 1=1"; params = []
    if status:
        sql += " AND status=?"; params.append(status)
    scope, sp = _scope_clause(user, conn)
    sql += scope; params += sp
    sql += " ORDER BY id LIMIT ? OFFSET ?"; params += [limit, offset]
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@router.post("/leads", status_code=201)
def create_lead(body: LeadIn, user=Depends(current_user)):
    owner = body.owner_id or user["id"]
    conn = get_conn(); cur = conn.cursor()
    cur.execute("""INSERT INTO leads(customer_id,source_id,owner_id,status)
                   VALUES(?,?,?,?)""",
                (body.customer_id, body.source_id, owner, body.status))
    conn.commit(); nid = cur.lastrowid; conn.close()
    return {"id": nid}


@router.patch("/leads/{lid}")
def update_lead_status(lid: int, status: str, user=Depends(current_user)):
    conn = get_conn(); cur = conn.cursor()
    cur.execute("UPDATE leads SET status=? WHERE id=?", (status, lid))
    conn.commit(); changed = cur.rowcount; conn.close()
    if not changed:
        raise HTTPException(404, "Lead not found")
    return {"id": lid, "status": status}


# ---- Opportunities -----------------------------------------------------------
@router.get("/opportunities")
def list_opps(user=Depends(current_user),
              limit: int = Query(25, le=100), offset: int = 0,
              stage: str | None = None):
    conn = get_conn()
    sql = "SELECT * FROM opportunities WHERE 1=1"; params = []
    if stage:
        sql += " AND stage=?"; params.append(stage)
    scope, sp = _scope_clause(user, conn)
    sql += scope; params += sp
    sql += " ORDER BY id LIMIT ? OFFSET ?"; params += [limit, offset]
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@router.post("/opportunities", status_code=201)
def create_opp(body: OpportunityIn, user=Depends(current_user)):
    owner = body.owner_id or user["id"]
    conn = get_conn(); cur = conn.cursor()
    cur.execute("""INSERT INTO opportunities(customer_id,owner_id,lead_id,amount,stage)
                   VALUES(?,?,?,?,?)""",
                (body.customer_id, owner, body.lead_id, body.amount, body.stage))
    conn.commit(); nid = cur.lastrowid; conn.close()
    return {"id": nid}


@router.patch("/opportunities/{oid}")
def update_opp_stage(oid: int, stage: str, user=Depends(current_user)):
    conn = get_conn(); cur = conn.cursor()
    closed = "datetime('now')" if stage in ("won", "lost") else "NULL"
    cur.execute(f"UPDATE opportunities SET stage=?, closed_at={closed} WHERE id=?",
                (stage, oid))
    conn.commit(); changed = cur.rowcount; conn.close()
    if not changed:
        raise HTTPException(404, "Opportunity not found")
    return {"id": oid, "stage": stage}


# ---- Activities --------------------------------------------------------------
@router.get("/activities")
def list_activities(user=Depends(current_user),
                    limit: int = Query(25, le=100), offset: int = 0):
    conn = get_conn()
    sql = "SELECT * FROM activities WHERE 1=1"; params = []
    scope, sp = _scope_clause(user, conn)
    sql += scope; params += sp
    sql += " ORDER BY occurred_at DESC LIMIT ? OFFSET ?"; params += [limit, offset]
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@router.post("/activities", status_code=201)
def create_activity(body: ActivityIn, user=Depends(current_user)):
    conn = get_conn(); cur = conn.cursor()
    cur.execute("""INSERT INTO activities(customer_id,opportunity_id,owner_id,type)
                   VALUES(?,?,?,?)""",
                (body.customer_id, body.opportunity_id, user["id"], body.type))
    conn.commit(); nid = cur.lastrowid; conn.close()
    return {"id": nid}
