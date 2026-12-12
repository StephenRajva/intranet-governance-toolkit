"""Generate SYNTHETIC intranet exports for a fictional professional-services firm ("Northbridge Advisory").

The files mimic what an intranet admin can export: a site usage report, a document inventory,
page-view analytics, a search log and a request queue. Problems are planted on purpose
(stale sites, departed owners, messy metadata, duplicate files, failed searches) so the toolkit
has something real to find. Run:  python data/generate_data.py
"""
from __future__ import annotations

import hashlib
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 21
OUT = Path(__file__).resolve().parent
TODAY = date(2026, 12, 1)
rng = np.random.default_rng(SEED)

DEPTS = ["Audit", "Tax", "Advisory", "Risk Consulting", "Deal Advisory", "People", "Finance", "IT", "Marketing", "Legal"]
SITE_KINDS = ["Team", "Team", "Team", "Project", "Communication"]
DOC_TYPES_MESSY = {  # canonical -> variants people actually type
    "Policy": ["Policy", "policy", "Policies", "Polcy"],
    "Procedure": ["Procedure", "procedure", "Procedures", "SOP"],
    "Template": ["Template", "template", "Templates", "Tmplate"],
    "Report": ["Report", "report", "Reports"],
    "Proposal": ["Proposal", "proposal", "Pitch"],
    "Guide": ["Guide", "guide", "How-to", "Guidelines"],
}
CONF = ["Public", "Internal", "Confidential", "Highly Confidential"]
TOPICS = ["onboarding", "travel", "expenses", "leave", "audit methodology", "tax update", "client acceptance",
          "data protection", "brand", "IT security", "timesheets", "learning", "engagement letter", "risk assessment"]


def sites(n=180):
    rows = []
    for i in range(1, n + 1):
        dept = rng.choice(DEPTS)
        kind = rng.choice(SITE_KINDS)
        created = TODAY - timedelta(days=int(rng.integers(60, 2200)))
        # activity: most active, some stale, a few empty
        r = rng.random()
        if r < 0.62:
            last = TODAY - timedelta(days=int(rng.integers(0, 60)))
        elif r < 0.80:
            last = TODAY - timedelta(days=int(rng.integers(91, 179)))
        else:
            last = TODAY - timedelta(days=int(rng.integers(181, 900)))
        last = max(last, created)
        files = int(rng.integers(0, 4) if r > 0.95 else rng.lognormal(4.2, 1.1))
        rows.append({
            "site_url": f"https://northbridge.sharepoint.example/sites/{dept.lower().replace(' ', '-')}-{kind.lower()}-{i:03d}",
            "site_name": f"{dept} {kind} {i:03d}", "department": dept, "template": kind,
            "owner": f"owner{int(rng.integers(1, 120)):03d}@northbridge.example",
            "created": created.isoformat(), "last_activity": last.isoformat(),
            "files": files, "storage_mb": round(files * rng.uniform(0.3, 4.5), 1),
            "page_views_90d": int(max(0, rng.normal(600, 500))) if r < 0.62 else int(rng.integers(0, 40)),
            "members": int(rng.integers(2, 250)),
            "external_sharing": bool(rng.random() < 0.08),
        })
    return pd.DataFrame(rows)


def directory(s):
    owners = sorted(set(s.owner))
    left = set(rng.choice(owners, size=int(len(owners) * 0.12), replace=False))
    return pd.DataFrame({"email": owners, "status": ["Left firm" if o in left else "Active" for o in owners]})


def documents(s, n=6000):
    rows = []
    site_pick = s.sample(n, replace=True, weights=s.files + 1, random_state=SEED)
    for k, site in enumerate(site_pick.itertuples(), 1):
        canon = rng.choice(list(DOC_TYPES_MESSY))
        doc_type = rng.choice(DOC_TYPES_MESSY[canon]) if rng.random() < 0.35 else canon
        if rng.random() < 0.10:
            doc_type = ""
        topic = rng.choice(TOPICS)
        base = f"{topic.title()} {canon}"
        suffix = rng.choice(["", "", "", " v2", " - Copy", " FINAL", " (1)"], p=[.55, .1, .1, .08, .07, .05, .05])
        content_key = f"{base}-{k if rng.random() > 0.07 else int(hashlib.md5(base.encode()).hexdigest(), 16) % 9}"  # ~7% share content with another file
        modified = TODAY - timedelta(days=int(rng.integers(0, 1500)))
        rows.append({
            "site_url": site.site_url, "library": "Documents", "file_name": f"{base}{suffix}.docx",
            "doc_type": doc_type, "department": site.department if rng.random() > 0.08 else "",
            "confidentiality": rng.choice(CONF, p=[.15, .55, .25, .05]) if rng.random() > 0.12 else "",
            "modified": modified.isoformat(), "size_kb": int(rng.integers(20, 4000)),
            "content_hash": hashlib.sha1(content_key.encode()).hexdigest()[:12],
        })
    return pd.DataFrame(rows)


def page_views(days=90):
    pages = ["Home", "News", "Policies hub", "Onboarding", "IT help", "Travel & expenses", "Learning", "Leave",
             "Brand centre", "Timesheets", "Client acceptance", "Data protection", "Org chart", "Events", "Wellbeing"]
    base = dict(zip(pages, [2400, 900, 520, 300, 610, 450, 380, 260, 120, 700, 150, 90, 330, 110, 60]))
    rows = []
    for d in range(days):
        day = TODAY - timedelta(days=days - d)
        weekday = day.weekday() < 5
        for p in pages:
            trend = 1 + (0.004 * d if p in {"IT help", "Learning"} else -0.004 * d if p in {"Brand centre", "Events"} else 0)
            v = rng.poisson(base[p] * (1 if weekday else 0.15) * trend)
            rows.append({"date": day.isoformat(), "page": p, "views": int(v), "unique_visitors": int(v * rng.uniform(0.55, 0.8))})
    return pd.DataFrame(rows)


def search_log():
    found = {"leave policy": 340, "expense claim": 290, "timesheet": 410, "org chart": 220, "brand template": 130,
             "vpn": 260, "onboarding checklist": 150, "audit methodology": 120}
    zero = {"wfh policy": 180, "hybrid working": 150, "per diem rates": 95, "laptop refresh": 70,
            "parental leave": 65, "mentoring": 40, "gst update": 38}
    rows = [{"query": q, "searches": n, "results": int(rng.integers(5, 60)), "clicks": int(n * rng.uniform(0.4, 0.8))} for q, n in found.items()]
    rows += [{"query": q, "searches": n, "results": 0, "clicks": 0} for q, n in zero.items()]
    return pd.DataFrame(rows)


def requests_queue(n=260):
    types = ["Access request", "Page update", "New site request", "Metadata fix", "Decommission request", "Broken link"]
    rows = []
    for i in range(1, n + 1):
        t = rng.choice(types, p=[.32, .24, .1, .14, .06, .14])
        pr = rng.choice(["P1", "P2", "P3"], p=[.1, .35, .55])
        opened = pd.Timestamp(TODAY) - pd.Timedelta(hours=int(rng.integers(1, 24 * 60)))
        hours = float(rng.gamma(2, {"P1": 2.5, "P2": 9, "P3": 22}[pr]))
        closed = opened + pd.Timedelta(hours=hours)
        open_now = closed > pd.Timestamp(TODAY) or rng.random() < 0.06
        rows.append({"request_id": f"REQ{i:05d}", "channel": rng.choice(["Mailbox", "ServiceNow", "Intake form"]),
                     "type": t, "priority": pr, "opened": opened.isoformat(),
                     "resolved": None if open_now else closed.isoformat(), "peer_qa_done": bool(rng.random() < 0.85)})
    return pd.DataFrame(rows)


def main():
    s = sites()
    s.to_csv(OUT / "site_usage.csv", index=False)
    directory(s).to_csv(OUT / "user_directory.csv", index=False)
    documents(s).to_csv(OUT / "document_inventory.csv", index=False)
    page_views().to_csv(OUT / "page_views.csv", index=False)
    search_log().to_csv(OUT / "search_log.csv", index=False)
    requests_queue().to_csv(OUT / "requests.csv", index=False)
    print("synthetic intranet exports written to", OUT)


if __name__ == "__main__":
    main()
