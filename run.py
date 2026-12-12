"""Run the full intranet governance review and write the reports."""
from __future__ import annotations

import base64
import io
import sys
from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
from intranet import analytics, duplicates, lifecycle, metadata, provisioning, requests  # noqa: E402

TODAY = date(2026, 12, 1)
COLORS = {"Active": "#2E7D32", "Inactive": "#F9A825", "Stale": "#C62828", "Empty": "#6D4C41"}


def _png(fig) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=120, bbox_inches="tight")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode()


def main(out: Path = ROOT / "reports") -> dict:
    out.mkdir(parents=True, exist_ok=True)
    d = ROOT / "data"
    sites, dirx, docs = pd.read_csv(d / "site_usage.csv"), pd.read_csv(d / "user_directory.csv"), pd.read_csv(d / "document_inventory.csv")
    views, search, reqs = pd.read_csv(d / "page_views.csv"), pd.read_csv(d / "search_log.csv"), pd.read_csv(d / "requests.csv")
    terms = metadata.load_terms(d / "term_store.json")

    life = lifecycle.classify(sites, dirx, TODAY)
    issues, compliance = metadata.audit(docs, terms)
    dups = duplicates.find(docs)
    pages = analytics.page_summary(views)
    gaps = analytics.search_gaps(search)
    req = requests.sla(reqs, TODAY)
    req_sum = requests.summary(req)
    scripts = provisioning.generate_all(ROOT / "templates" / "site_templates.json", terms, out / "site-scripts")

    decom = life[life.recommended_action.str.startswith("Decommission")]
    notices = "\n\n---\n\n".join(lifecycle.owner_notice(r) for _, r in decom.head(5).iterrows())
    (out / "owner_notices_sample.txt").write_text(notices, encoding="utf-8")
    issues[issues.auto_fixable].to_csv(out / "metadata_bulk_fix.csv", index=False)

    kpi = {
        "Sites reviewed": len(life),
        "Decommission candidates": len(decom),
        "Sites needing a new owner": int((life.orphaned & ~life.recommended_action.str.startswith("Decommission")).sum()),
        "Documents fully tagged": f"{100 * (1 - issues.drop_duplicates(['site_url', 'file_name']).shape[0] / len(docs)):.1f}%",
        "Metadata issues auto-fixable": f"{int(issues.auto_fixable.sum())} of {len(issues)}",
        "Duplicate storage reclaimable": f"{duplicates.reclaimable_mb(dups)} MB",
        "Search success rate": f"{analytics.search_success_rate(search)}%",
        "Requests within SLA": f"{100 * (1 - req.breached.mean()):.1f}%",
    }

    with pd.ExcelWriter(out / "Intranet_Governance_Review.xlsx", engine="openpyxl") as xw:
        pd.DataFrame(list(kpi.items()), columns=["Measure", "Value"]).to_excel(xw, sheet_name="Summary", index=False)
        life.to_excel(xw, sheet_name="Site lifecycle", index=False)
        issues.to_excel(xw, sheet_name="Metadata issues", index=False)
        compliance.to_excel(xw, sheet_name="Compliance by site", index=False)
        dups.to_excel(xw, sheet_name="Duplicates", index=False)
        pages.to_excel(xw, sheet_name="Page analytics", index=False)
        gaps.to_excel(xw, sheet_name="Search gaps", index=False)
        req_sum.to_excel(xw, sheet_name="Request SLA", index=False)
        for ws in xw.sheets.values():
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = min(60, max(len(str(c.value or "")) for c in col[:80]) + 2)

    # ---- charts for the HTML dashboard ----
    fig, ax = plt.subplots(figsize=(5.2, 3))
    vc = life.lifecycle_status.value_counts().reindex(["Active", "Inactive", "Stale", "Empty"]).fillna(0)
    ax.barh(vc.index, vc.values, color=[COLORS[k] for k in vc.index]); ax.invert_yaxis()
    ax.set_title("Sites by lifecycle status"); ax.spines[["top", "right"]].set_visible(False)
    c1 = _png(fig)
    fig, ax = plt.subplots(figsize=(5.2, 3))
    it = issues.groupby(["field", "issue"]).size().unstack(fill_value=0)
    it.plot.barh(stacked=True, ax=ax, color=["#C62828", "#1565C0", "#F9A825", "#6D4C41"][: it.shape[1]])
    ax.set_title("Metadata issues by field"); ax.set_ylabel(""); ax.spines[["top", "right"]].set_visible(False)
    c2 = _png(fig)
    fig, ax = plt.subplots(figsize=(5.2, 3))
    tp = pages.head(8).set_index("page").views_last_30d.sort_values()
    ax.barh(tp.index, tp.values, color="#1F4E78"); ax.set_title("Top pages, last 30 days"); ax.spines[["top", "right"]].set_visible(False)
    c3 = _png(fig)
    fig, ax = plt.subplots(figsize=(5.2, 3))
    g = gaps.set_index("query").searches.sort_values()
    ax.barh(g.index, g.values, color="#C62828"); ax.set_title("Searches with zero results"); ax.spines[["top", "right"]].set_visible(False)
    c4 = _png(fig)

    tiles = "".join(f"<div class='tile'><b>{v}</b><span>{k}</span></div>" for k, v in kpi.items())
    recs = [
        f"Archive {len(decom)} stale or empty sites after owner notice (sample notices in owner_notices_sample.txt); "
        f"{int(decom.external_sharing.sum())} have external sharing and need review first.",
        f"Apply the bulk metadata fix for {int(issues.auto_fixable.sum())} synonym/misspelt values (metadata_bulk_fix.csv); "
        f"ask owners to tag {int((issues.issue == 'missing').sum())} missing values.",
        f"Remove superseded duplicate copies to reclaim {duplicates.reclaimable_mb(dups)} MB and reduce search clutter.",
        "Publish or tag content for the top zero-result searches: " + ", ".join(gaps['query'].head(3)) + ".",
        "Rising pages: " + ", ".join(pages[pages.trend == 'Rising'].page) + "; falling: " + ", ".join(pages[pages.trend == 'Falling'].page) + ".",
        "Create new sites only from the governed templates (site-scripts/) so required metadata is set from day one.",
    ]
    html = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Intranet governance review</title><style>
body{{font-family:system-ui,Segoe UI,sans-serif;margin:0;background:#f5f6f8;color:#1d2433}}header{{background:#1F4E78;color:#fff;padding:18px 28px}}
h1{{margin:0;font-size:1.3rem}}header p{{margin:4px 0 0;opacity:.85}}main{{max-width:1100px;margin:0 auto;padding:20px}}
.tiles{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}}.tile{{background:#fff;border:1px solid #e2e5ea;border-radius:8px;padding:12px}}
.tile b{{display:block;font-size:1.35rem}}.tile span{{color:#5d6676;font-size:.85rem}}.grid{{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:14px}}
.card{{background:#fff;border:1px solid #e2e5ea;border-radius:8px;padding:12px}}img{{max-width:100%}}li{{margin:6px 0}}
@media(max-width:800px){{.tiles,.grid{{grid-template-columns:1fr 1fr}}}}</style></head><body>
<header><h1>Intranet governance review</h1><p>Northbridge Advisory (fictional) &middot; data as of {TODAY:%d %b %Y} &middot; synthetic data</p></header>
<main><div class="tiles">{tiles}</div>
<div class="grid"><div class="card"><img alt="Sites by lifecycle status" src="data:image/png;base64,{c1}"></div>
<div class="card"><img alt="Metadata issues by field" src="data:image/png;base64,{c2}"></div>
<div class="card"><img alt="Top pages" src="data:image/png;base64,{c3}"></div>
<div class="card"><img alt="Zero-result searches" src="data:image/png;base64,{c4}"></div></div>
<div class="card" style="margin-top:14px"><h2 style="font-size:1rem;margin:0 0 6px">Recommendations</h2><ol>{''.join(f'<li>{r}</li>' for r in recs)}</ol></div>
</main></body></html>"""
    (out / "dashboard.html").write_text(html, encoding="utf-8")

    md = ["# Intranet governance review (synthetic data)", ""] + [f"- **{k}:** {v}" for k, v in kpi.items()] + ["", "## Recommendations", ""] \
        + [f"{i}. {r}" for i, r in enumerate(recs, 1)] + ["", "## Request SLA", "", req_sum.to_markdown(index=False),
                                                         "", "## Site lifecycle", "", life.lifecycle_status.value_counts().to_frame("sites").to_markdown()]
    (out / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md[:12]))
    return {"life": life, "issues": issues, "dups": dups, "pages": pages, "gaps": gaps, "req": req, "scripts": scripts, "kpi": kpi}


if __name__ == "__main__":
    main()
