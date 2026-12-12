"""BAU request queue (mailbox, ServiceNow, intake form): SLA performance, backlog and peer-QA coverage."""
from __future__ import annotations

from datetime import date

import pandas as pd

SLA_HOURS = {"P1": 4, "P2": 24, "P3": 72}


def sla(reqs: pd.DataFrame, today: date) -> pd.DataFrame:
    r = reqs.copy()
    r["opened"] = pd.to_datetime(r.opened)
    r["resolved"] = pd.to_datetime(r.resolved)
    end = r.resolved.fillna(pd.Timestamp(today))
    r["hours"] = ((end - r.opened).dt.total_seconds() / 3600).round(1)
    r["sla_hours"] = r.priority.map(SLA_HOURS)
    r["is_open"] = r.resolved.isna()
    r["breached"] = r.hours > r.sla_hours
    return r


def summary(r: pd.DataFrame) -> pd.DataFrame:
    g = r.groupby("priority").agg(requests=("request_id", "size"), open=("is_open", "sum"), breached=("breached", "sum"),
                                  median_hours=("hours", "median"), peer_qa=("peer_qa_done", "mean"))
    g["sla_met_pct"] = (100 * (1 - g.breached / g.requests)).round(1)
    g["peer_qa_pct"] = (100 * g.peer_qa).round(1)
    return g.drop(columns="peer_qa").reset_index()
