"""Portal success measures: page traffic and trend, and what people search for but cannot find."""
from __future__ import annotations

import numpy as np
import pandas as pd


def page_summary(views: pd.DataFrame) -> pd.DataFrame:
    v = views.assign(date=pd.to_datetime(views.date))
    last30 = v[v.date > v.date.max() - pd.Timedelta(days=30)]
    prev30 = v[(v.date <= v.date.max() - pd.Timedelta(days=30)) & (v.date > v.date.max() - pd.Timedelta(days=60))]
    out = pd.DataFrame({"views_last_30d": last30.groupby("page").views.sum(),
                        "views_prev_30d": prev30.groupby("page").views.sum(),
                        "unique_last_30d": last30.groupby("page").unique_visitors.sum()})
    out["change_pct"] = (100 * (out.views_last_30d - out.views_prev_30d) / out.views_prev_30d.replace(0, np.nan)).round(1)
    out["trend"] = np.select([out.change_pct >= 10, out.change_pct <= -10], ["Rising", "Falling"], "Stable")
    return out.reset_index().sort_values("views_last_30d", ascending=False)


def search_gaps(log: pd.DataFrame) -> pd.DataFrame:
    s = log.copy()
    s["click_through_pct"] = (100 * s.clicks / s.searches).round(1)
    gaps = s[s.results == 0].sort_values("searches", ascending=False).copy()
    gaps["recommendation"] = "Create or tag content for this term, or add it as a search synonym / promoted result"
    return gaps


def search_success_rate(log: pd.DataFrame) -> float:
    return round(100 * log.loc[log.results > 0, "searches"].sum() / log.searches.sum(), 1)
