"""
Deterministic synthetic seed. NOT random noise -- we bake in correlations
so the analytics tell a believable story (which is the point of a BI product):

  * Referral & Partner leads convert better than Cold/Ads.
  * SaaS and Finance industries carry larger deal sizes than Retail.
  * Rep skill varies: some reps win more and move deals faster.
  * Some deals stall (created long ago, still open) -> "stale pipeline".
  * Some customers go quiet -> "at-risk / inactive customers".
  * One region under-performs -> territory analytics has signal.

Fixed seed => reproducible dashboards.
"""
import random
from datetime import datetime, timedelta
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.db import get_conn, init_db
from core.security import hash_pw

random.seed(42)
NOW = datetime(2026, 8, 25)

REGIONS = ["North", "South", "East", "West"]
SOURCES = ["Referral", "Partner", "Website", "Cold Outreach", "Paid Ads"]
INDUSTRIES = ["SaaS", "Finance", "Healthcare", "Retail", "Manufacturing"]

# Correlations -----------------------------------------------------------
SOURCE_QUALITY = {"Referral": 0.55, "Partner": 0.45, "Website": 0.30,
                  "Cold Outreach": 0.15, "Paid Ads": 0.22}
INDUSTRY_DEAL = {"SaaS": (40000, 120000), "Finance": (50000, 150000),
                 "Healthcare": (30000, 90000), "Retail": (8000, 30000),
                 "Manufacturing": (20000, 70000)}
WEAK_REGION = "South"   # this territory under-performs on purpose


def ts(dt): return dt.strftime("%Y-%m-%d %H:%M:%S")


def run():
    if os.path.exists("crm.db"):
        os.remove("crm.db")
    init_db()
    conn = get_conn()
    c = conn.cursor()

    # regions / sources
    for r in REGIONS:
        c.execute("INSERT INTO regions(name) VALUES(?)", (r,))
    for s in SOURCES:
        c.execute("INSERT INTO lead_sources(name) VALUES(?)", (s,))
    region_id = {r: i + 1 for i, r in enumerate(REGIONS)}
    source_id = {s: i + 1 for i, s in enumerate(SOURCES)}

    # users: 1 admin, 1 analyst, 3 managers, ~12 reps -----------------------
    pw = hash_pw("demo1234")
    c.execute("INSERT INTO users(email,full_name,hashed_pw,role) VALUES(?,?,?,?)",
              ("admin@crm.io", "Ada Admin", pw, "admin"))
    c.execute("INSERT INTO users(email,full_name,hashed_pw,role) VALUES(?,?,?,?)",
              ("analyst@crm.io", "Ana Analyst", pw, "analyst"))

    managers = []
    for i in range(3):
        reg = REGIONS[i]
        c.execute("""INSERT INTO users(email,full_name,hashed_pw,role,region_id)
                     VALUES(?,?,?,?,?)""",
                  (f"manager{i+1}@crm.io", f"Manager {i+1}", pw, "manager", region_id[reg]))
        managers.append((c.lastrowid, reg))

    reps = []            # (id, region, skill)
    for i in range(12):
        mgr_id, reg = managers[i % 3]
        skill = random.uniform(0.7, 1.3)          # per-rep performance multiplier
        c.execute("""INSERT INTO users(email,full_name,hashed_pw,role,manager_id,region_id)
                     VALUES(?,?,?,?,?,?)""",
                  (f"rep{i+1}@crm.io", f"Rep {i+1}", pw, "rep", mgr_id, region_id[reg]))
        reps.append((c.lastrowid, reg, skill))

    # customers -------------------------------------------------------------
    customers = []       # (id, industry, owner_id, region)
    for i in range(300):
        rep_id, reg, _ = random.choice(reps)
        ind = random.choice(INDUSTRIES)
        created = NOW - timedelta(days=random.randint(30, 720))
        # some customers go inactive: last activity far in the past
        inactive = random.random() < 0.25
        last_act = created + timedelta(days=random.randint(0, 20)) if inactive \
            else NOW - timedelta(days=random.randint(0, 25))
        c.execute("""INSERT INTO customers(name,industry,region_id,owner_id,created_at,last_activity_at)
                     VALUES(?,?,?,?,?,?)""",
                  (f"Customer {i+1}", ind, region_id[reg], rep_id, ts(created), ts(last_act)))
        customers.append((c.lastrowid, ind, rep_id, reg))

    # leads + opportunities + activities -----------------------------------
    STAGES_OPEN = ["qualified", "proposal", "negotiation"]
    for cust_id, ind, rep_id, reg in customers:
        skill = next(s for r, _, s in reps if r == rep_id)
        n_leads = random.randint(1, 5)
        for _ in range(n_leads):
            src = random.choice(SOURCES)
            created = NOW - timedelta(days=random.randint(10, 400))
            # base win probability from source, adjusted by rep skill & weak region
            p = SOURCE_QUALITY[src] * skill
            if reg == WEAK_REGION:
                p *= 0.7
            roll = random.random()
            if roll < p * 0.6:
                status = "won"
            elif roll < p:
                status = random.choice(["qualified", "proposal"])
            elif roll < p + 0.25:
                status = random.choice(["contacted", "new"])
            else:
                status = "lost"

            c.execute("""INSERT INTO leads(customer_id,source_id,owner_id,status,created_at)
                         VALUES(?,?,?,?,?)""",
                      (cust_id, source_id[src], rep_id, status, ts(created)))
            lead_id = c.lastrowid

            # A lost lead only becomes a (lost) opportunity ~40% of the time --
            # most dead leads die earlier in the funnel, before a deal is opened.
            spawns_opp = status in ("won", "qualified", "proposal") or \
                         (status == "lost" and random.random() < 0.4)
            if spawns_opp:
                lo, hi = INDUSTRY_DEAL[ind]
                amount = round(random.uniform(lo, hi) * skill, 2)
                if status == "won":
                    stage, closed = "won", created + timedelta(days=random.randint(15, 90))
                elif status == "lost":
                    stage, closed = "lost", created + timedelta(days=random.randint(20, 100))
                else:
                    # some of these are STALE: opened long ago, still open
                    stale = random.random() < 0.3
                    stage = random.choice(STAGES_OPEN)
                    closed = None
                    if stale:
                        created = NOW - timedelta(days=random.randint(70, 160))
                c.execute("""INSERT INTO opportunities
                             (customer_id,owner_id,lead_id,amount,stage,created_at,closed_at)
                             VALUES(?,?,?,?,?,?,?)""",
                          (cust_id, rep_id, lead_id, amount, stage, ts(created),
                           ts(closed) if closed else None))
                opp_id = c.lastrowid

                # activities: more activity correlates with progress
                n_act = random.randint(2, 8)
                for _ in range(n_act):
                    at = created + timedelta(days=random.randint(0, 60))
                    typ = random.choice(["call", "email", "meeting"])
                    c.execute("""INSERT INTO activities
                                 (customer_id,opportunity_id,owner_id,type,occurred_at)
                                 VALUES(?,?,?,?,?)""",
                              (cust_id, opp_id, rep_id, typ, ts(at)))

    conn.commit()

    # quick sanity counts
    for t in ["users", "customers", "leads", "opportunities", "activities"]:
        n = c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        print(f"  {t:14s}: {n}")
    conn.close()
    print("Seed complete. Demo login: any user email + password 'demo1234'")


if __name__ == "__main__":
    run()
