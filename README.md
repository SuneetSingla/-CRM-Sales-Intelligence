# CRM Sales Intelligence Platform — MVP Slice

Turns raw CRM data (customers, leads, deals, activities) into the analytics a
sales **manager** and **analyst** actually use: revenue, pipeline health, funnel
conversion, lead-source ROI, rep performance, at-risk deals and customers.

This is Phase 1–3 (working vertical slice). It runs end to end: seeded database
→ FastAPI backend with auth + RBAC → analytics API → dashboard.

## What's here

```
crm/
├── backend/
│   ├── main.py            # app entry: auth + routers + CORS + health
│   ├── core/
│   │   ├── db.py          # schema + SQLite connection (Postgres-portable shape)
│   │   ├── security.py    # bcrypt hashing + JWT
│   │   └── deps.py        # current_user, require_roles, row-level scope
│   ├── api/
│   │   ├── crud.py        # CRUD for every entity (paginated + owner-scoped)
│   │   └── analytics.py   # the BI layer — one endpoint per business question
│   ├── models/schemas.py  # Pydantic request/response models
│   ├── seed/seed.py       # deterministic, correlated synthetic data
│   └── tests/test_api.py  # auth, RBAC, row-scope, analytics shape
├── frontend/index.html    # single-file dashboard (KPIs + charts + tables)
├── run.sh                 # seed + start API + serve dashboard
└── requirements.txt
```

## Run it

```bash
pip install -r backend/requirements.txt
./run.sh
# open http://127.0.0.1:5500/index.html
# API docs: http://127.0.0.1:8000/docs
```

Demo logins (password `demo1234` for all):
`analyst@crm.io` · `manager1@crm.io` · `rep1@crm.io` · `admin@crm.io`

## The parts that matter for a BA / analyst story

**1. The data tells a story (not random noise).** The seed bakes in real
correlations, so the dashboard has signal to find:
- Referral leads convert ~24%, Cold Outreach ~6% → *which channel to fund*.
- Finance/SaaS carry the biggest deals → *where to focus*.
- Some reps clearly outperform; one region under-performs.
- ~90 deals are stalled >60 days → *revenue at risk*.

**2. Role-based access is enforced, not decorative.**
- A **rep** is blocked from analytics (HTTP 403) and, through the CRUD API, can
  only ever see their *own* customers/leads/deals (row-level scope).
- A **manager** sees their team; an **analyst/admin** sees everything.
- The dashboard's persona switcher demonstrates this live.

**3. Analytics = real SQL, not SELECT *.** Each endpoint answers one question
using JOINs, GROUP BY, CASE, CTEs and a RANK() window function
(`/analytics/rep-leaderboard`). See `api/analytics.py`.

## Analytics endpoints (business question → query)

| Endpoint | Business question |
|---|---|
| `/analytics/kpis` | Health in six numbers: revenue, pipeline, win rate, avg deal |
| `/analytics/revenue-by-month` | Revenue trend over time |
| `/analytics/funnel` | Where do leads drop out? |
| `/analytics/lead-sources` | Which channel converts best? |
| `/analytics/rep-leaderboard` | Who's performing, ranked by revenue |
| `/analytics/pipeline-by-stage` | Open pipeline value by stage |
| `/analytics/stale-deals` | Which deals are stalling (revenue at risk)? |
| `/analytics/at-risk-customers` | Which customers are going quiet? |
| `/analytics/industry-value` | Which segments produce the most value? |

## Design decisions (short version)

- **SQLite now, Postgres later.** The schema shape is Postgres-portable; SQLite
  keeps the slice zero-setup. Swapping is a Phase-2 config change, not a rewrite.
- **Layered monolith.** api → service/deps → repository (SQL) → db. Clean
  boundaries now; those boundaries are where services would split later *if*
  scale required it — without the microservice tax up front.
- **Role column, not a roles table (yet).** Deliberate simplification for the
  MVP; normalising into roles/permissions tables is a documented later step.

## Tests

```bash
cd backend && pytest -q      # 6 passing: auth, RBAC 403, row-scope, analytics
```

## Next phases

Materialized views / aggregation tables for expensive KPIs · Redis caching where
justified · background jobs · read replica · Postgres migration · richer
customer-intelligence (CLV, cohorts) · React frontend if resume polish matters.
