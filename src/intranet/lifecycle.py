"""Site lifecycle review: which sites are active, stale, orphaned or empty, and what to do about each."""
from __future__ import annotations

from datetime import date

import pandas as pd

INACTIVE_DAYS, STALE_DAYS = 90, 180


def classify(sites: pd.DataFrame, directory: pd.DataFrame, today: date) -> pd.DataFrame:
    s = sites.merge(directory.rename(columns={"email": "owner", "status": "owner_status"}), on="owner", how="left")
    s["owner_status"] = s["owner_status"].fillna("Unknown")
    s["days_inactive"] = (pd.Timestamp(today) - pd.to_datetime(s["last_activity"])).dt.days

    def status(r):
        if r.files <= 3 and r.days_inactive > INACTIVE_DAYS:
            return "Empty"
        if r.days_inactive > STALE_DAYS:
            return "Stale"
        if r.days_inactive > INACTIVE_DAYS:
            return "Inactive"
        return "Active"

    s["lifecycle_status"] = s.apply(status, axis=1)
    s["orphaned"] = s["owner_status"] != "Active"

    def action(r):
        if r.lifecycle_status in {"Stale", "Empty"} and r.external_sharing:
            return "Decommission - review external sharing first"
        if r.lifecycle_status in {"Stale", "Empty"}:
            return "Decommission candidate - notify owner, 30-day grace, archive, delete"
        if r.orphaned:
            return "Assign a new owner (current owner has left)"
        if r.lifecycle_status == "Inactive":
            return "Ask owner to confirm the site is still needed"
        return "No action"

    s["recommended_action"] = s.apply(action, axis=1)
    return s.sort_values(["lifecycle_status", "days_inactive"], ascending=[True, False]).reset_index(drop=True)


def owner_notice(site) -> str:
    """Draft notice to a site owner before decommissioning (sent by the admin after review)."""
    return (f"Subject: Action needed: {site['site_name']} will be archived\n\n"
            f"Hello,\n\nYou are listed as the owner of {site['site_name']} ({site['site_url']}). The site has had no "
            f"activity for {site['days_inactive']} days, so under the intranet lifecycle policy it will be archived in 30 days "
            f"and deleted 90 days after that.\n\nIf the site is still needed, reply to this email or raise a request through the "
            f"intake form before the archive date.\n\nThank you,\nIntranet Team")
