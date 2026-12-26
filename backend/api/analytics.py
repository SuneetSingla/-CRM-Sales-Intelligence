"""
Analytics endpoints -- the 'intelligence' half of the product.
Each endpoint = one business question a manager/analyst actually asks.
These are gated to manager/analyst/admin (reps get their own lighter view).
"""
from fastapi import APIRouter, Depends
from core.db import get_conn
from core.deps import require_roles

router = APIRouter()
BI = require_roles("manager", "analyst", "admin")


@router.get("/kpis")
def kpis(user=Depends(BI)):
    """Executive summary cards: revenue, pipeline, win rate, avg deal, counts."""
    conn = get_conn()
    q = conn.execute("""
        SELECT
          (SELECT COALESCE(SUM(amount),0) FROM opportunities WHERE stage='won')       AS revenue,
          (SELECT COALESCE(SUM(amount),0) FROM opportunities
             WHERE stage IN ('qualified','proposal','negotiation'))                   AS open_pipeline,
          (SELECT COUNT(*) FROM opportunities WHERE stage='won')                      AS deals_won,
          (SELECT COUNT(*) FROM opportunities WHERE stage='lost')                     AS deals_lost,
          (SELECT COUNT(*) FROM leads WHERE status='new')                             AS new_leads
    """).fetchone()
    d = dict(q)
    won, lost = d["deals_won"], d["deals_lost"]
    d["win_rate"] = round(won / (won + lost) * 100, 1) if (won + lost) else 0
    d["avg_deal_size"] = round(d["revenue"] / won, 2) if won else 0
    conn.close()
    return d


@router.get("/revenue-by-month")
def revenue_by_month(user=Depends(BI)):
    """Revenue trend. Uses date functions + GROUP BY on closed won deals."""
    conn = get_conn()
    rows = conn.execute("""
        SELECT strftime('%Y-%m', closed_at) AS month,
               SUM(amount)                   AS revenue,
               COUNT(*)                      AS deals
        FROM opportunities
        WHERE stage='won' AND closed_at IS NOT NULL
        GROUP BY month ORDER BY month
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@router.get("/funnel")
def funnel(user=Depends(BI)):
    """
    Sales funnel: count leads at each stage. CASE buckets statuses into an
    ordered funnel so we can compute stage-to-stage conversion.
    """
    conn = get_conn()
    rows = conn.execute("""
        SELECT status, COUNT(*) AS n FROM leads GROUP BY status
    """).fetchall()
    counts = {r["status"]: r["n"] for r in rows}
    # ordered funnel: new -> contacted -> qualified -> proposal -> won
    order = ["new", "contacted", "qualified", "proposal", "won"]
    # cumulative: a 'won' lead also passed through earlier stages conceptually.
    # For the slice we report raw stage counts + won as the terminal metric.
    conn.close()
    return [{"stage": s, "count": counts.get(s, 0)} for s in order] + \
           [{"stage": "lost", "count": counts.get("lost", 0)}]


@router.get("/lead-sources")
def lead_source_perf(user=Depends(BI)):
    """
    Lead-source intelligence: volume, won count, and CONVERSION RATE per source.
    JOIN leads->lead_sources, conditional aggregation with CASE.
    This is the query that tells you which channel to fund.
    """
    conn = get_conn()
    rows = conn.execute("""
        SELECT ls.name                                            AS source,
               COUNT(*)                                           AS total_leads,
               SUM(CASE WHEN l.status='won' THEN 1 ELSE 0 END)    AS won,
               ROUND(100.0 * SUM(CASE WHEN l.status='won' THEN 1 ELSE 0 END)
                     / COUNT(*), 1)                               AS conversion_pct
        FROM leads l
        JOIN lead_sources ls ON ls.id = l.source_id
        GROUP BY ls.name
        ORDER BY conversion_pct DESC
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@router.get("/rep-leaderboard")
def rep_leaderboard(user=Depends(BI)):
    """
    Rep performance leaderboard with a RANK() window function.
    Revenue, deals won, win rate per rep -- the manager's core screen.
    """
    conn = get_conn()
    rows = conn.execute("""
        WITH rep_stats AS (
          SELECT u.id, u.full_name,
                 COALESCE(SUM(CASE WHEN o.stage='won' THEN o.amount END),0) AS revenue,
                 SUM(CASE WHEN o.stage='won'  THEN 1 ELSE 0 END)           AS won,
                 SUM(CASE WHEN o.stage='lost' THEN 1 ELSE 0 END)           AS lost
          FROM users u
          LEFT JOIN opportunities o ON o.owner_id = u.id
          WHERE u.role='rep'
          GROUP BY u.id, u.full_name
        )
        SELECT full_name, revenue, won, lost,
               CASE WHEN (won+lost)>0
                    THEN ROUND(100.0*won/(won+lost),1) ELSE 0 END AS win_rate,
               RANK() OVER (ORDER BY revenue DESC)                AS rank
        FROM rep_stats
        ORDER BY revenue DESC
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@router.get("/pipeline-by-stage")
def pipeline_by_stage(user=Depends(BI)):
    """Open pipeline value grouped by stage -- the kanban health view."""
    conn = get_conn()
    rows = conn.execute("""
        SELECT stage, COUNT(*) AS deals, SUM(amount) AS value
        FROM opportunities
        WHERE stage IN ('qualified','proposal','negotiation')
        GROUP BY stage
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@router.get("/stale-deals")
def stale_deals(user=Depends(BI), days: int = 60):
    """
    At-risk pipeline: open deals with no movement for > `days`.
    julianday() date math -- the 'why is revenue at risk' query.
    """
    conn = get_conn()
    rows = conn.execute("""
        SELECT o.id, c.name AS customer, u.full_name AS rep, o.amount, o.stage,
               CAST(julianday('now') - julianday(o.created_at) AS INT) AS age_days
        FROM opportunities o
        JOIN customers c ON c.id = o.customer_id
        JOIN users u ON u.id = o.owner_id
        WHERE o.stage IN ('qualified','proposal','negotiation')
          AND julianday('now') - julianday(o.created_at) > ?
        ORDER BY o.amount DESC
    """, (days,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@router.get("/at-risk-customers")
def at_risk_customers(user=Depends(BI), inactive_days: int = 60):
    """Customers with no activity for a while -- churn/retention signal."""
    conn = get_conn()
    rows = conn.execute("""
        SELECT id, name, industry,
               CAST(julianday('now') - julianday(last_activity_at) AS INT) AS days_since_activity
        FROM customers
        WHERE last_activity_at IS NOT NULL
          AND julianday('now') - julianday(last_activity_at) > ?
        ORDER BY days_since_activity DESC
        LIMIT 50
    """, (inactive_days,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@router.get("/industry-value")
def industry_value(user=Depends(BI)):
    """Which industries produce the most revenue + biggest avg deals."""
    conn = get_conn()
    rows = conn.execute("""
        SELECT c.industry,
               COUNT(o.id)          AS won_deals,
               SUM(o.amount)        AS revenue,
               ROUND(AVG(o.amount),0) AS avg_deal
        FROM opportunities o
        JOIN customers c ON c.id = o.customer_id
        WHERE o.stage='won'
        GROUP BY c.industry
        ORDER BY revenue DESC
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]
