import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
from intranet import analytics, duplicates, lifecycle, metadata, provisioning, requests  # noqa: E402

TERMS = metadata.load_terms(ROOT / "data" / "term_store.json")
DOC_TYPES = TERMS["doc_type"]["terms"]


@pytest.mark.parametrize("value,kind,canon", [
    ("Policy", "exact", "Policy"), ("policy", "synonym", "Policy"), ("SOP", "synonym", "Procedure"),
    ("Polcy", "fuzzy", "Policy"), ("Tmplate", "fuzzy", "Template"), ("", "missing", None),
    (float("nan"), "missing", None), ("Banana", "unknown", None),
])
def test_resolve_term(value, kind, canon):
    assert metadata.resolve(value, DOC_TYPES) == (kind, canon)


def test_audit_flags_every_non_exact_value_and_per_site_compliance():
    docs = pd.DataFrame({"site_url": ["a", "a", "b"], "file_name": ["1", "2", "3"],
                         "doc_type": ["Policy", "Polcy", ""], "department": ["Audit", "Audit", "Tax"],
                         "confidentiality": ["Internal", "Internal", "Restricted"]})
    issues, per_site = metadata.audit(docs, TERMS)
    assert len(issues) == 3  # Polcy (fuzzy), "" (missing), Restricted (synonym of Highly Confidential)
    assert per_site.set_index("site_url").loc["a", "compliance_pct"] == 50.0
    assert issues.set_index("current_value").loc["Restricted", "suggested_value"] == "Highly Confidential"


def test_lifecycle_rules():
    sites = pd.DataFrame([
        dict(site_url="s1", site_name="S1", owner="a@x", last_activity="2026-11-20", files=50, external_sharing=False),
        dict(site_url="s2", site_name="S2", owner="a@x", last_activity="2026-07-01", files=50, external_sharing=False),
        dict(site_url="s3", site_name="S3", owner="a@x", last_activity="2025-01-01", files=50, external_sharing=True),
        dict(site_url="s4", site_name="S4", owner="b@x", last_activity="2026-11-01", files=50, external_sharing=False),
        dict(site_url="s5", site_name="S5", owner="a@x", last_activity="2026-08-01", files=1, external_sharing=False),
    ])
    dirx = pd.DataFrame({"email": ["a@x", "b@x"], "status": ["Active", "Left firm"]})
    out = lifecycle.classify(sites, dirx, date(2026, 12, 1)).set_index("site_url")
    assert out.loc["s1", "lifecycle_status"] == "Active"
    assert out.loc["s2", "lifecycle_status"] == "Inactive"
    assert out.loc["s3", "recommended_action"].startswith("Decommission - review external sharing")
    assert out.loc["s4", "recommended_action"].startswith("Assign a new owner")
    assert out.loc["s5", "lifecycle_status"] == "Empty"
    assert "archived in 30 days" in lifecycle.owner_notice(out.reset_index().iloc[0])


@pytest.mark.parametrize("name,norm", [
    ("Travel Policy - Copy.docx", "travel policy.docx"), ("Travel Policy (1).docx", "travel policy.docx"),
    ("Travel Policy v2.docx", "travel policy.docx"), ("Travel Policy FINAL.docx", "travel policy.docx"),
    ("Final Report.docx", "final report.docx"),
])
def test_normalise_name(name, norm):
    assert duplicates.normalise_name(name) == norm


def test_duplicates_keep_newest_copy():
    docs = pd.DataFrame({"site_url": ["a", "b"], "file_name": ["x.docx", "x.docx"], "content_hash": ["h", "h"],
                         "modified": ["2026-01-01", "2026-06-01"], "size_kb": [2048, 2048]})
    d = duplicates.find(docs)
    assert bool(d.loc[d.modified == "2026-06-01", "keep"].item())
    assert not bool(d.loc[d.modified == "2026-01-01", "keep"].item())
    assert duplicates.reclaimable_mb(d) == 2.0


def test_sla_breach_and_open_requests():
    reqs = pd.DataFrame({"request_id": ["1", "2", "3"], "priority": ["P1", "P1", "P3"],
                         "opened": ["2026-11-30T08:00:00", "2026-11-30T08:00:00", "2026-11-25T00:00:00"],
                         "resolved": ["2026-11-30T10:00:00", "2026-11-30T14:00:00", None], "peer_qa_done": [True, False, True]})
    r = requests.sla(reqs, date(2026, 12, 1)).set_index("request_id")
    assert not r.loc["1", "breached"] and r.loc["2", "breached"]
    assert r.loc["3", "is_open"] and r.loc["3", "breached"]  # open for 6 days > 72 h


def test_search_success_rate():
    log = pd.DataFrame({"query": ["a", "b"], "searches": [75, 25], "results": [10, 0], "clicks": [50, 0]})
    assert analytics.search_success_rate(log) == 75.0
    assert list(analytics.search_gaps(log)["query"]) == ["b"]


def test_site_scripts_are_valid_and_use_term_store():
    scripts = provisioning.generate_all(ROOT / "templates" / "site_templates.json", TERMS, ROOT / "reports" / "site-scripts")
    for s in scripts.values():
        assert provisioning.validate(s) == []
        json.dumps(s)
    xml = scripts["department_team_site"]["actions"][0]["subactions"][1]["schemaXml"]
    assert all(f"<CHOICE>{t}</CHOICE>" in xml for t in DOC_TYPES)


def test_validator_catches_bad_script():
    bad = {"$schema": provisioning.SCHEMA, "actions": [{"verb": "deleteEverything"}], "version": 1}
    assert "unsupported verb deleteEverything" in provisioning.validate(bad)


def test_end_to_end(tmp_path):
    import run
    res = run.main(out=tmp_path)
    assert (tmp_path / "dashboard.html").exists() and (tmp_path / "Intranet_Governance_Review.xlsx").exists()
    assert res["kpi"]["Sites reviewed"] == 180
    assert set(pd.read_excel(tmp_path / "Intranet_Governance_Review.xlsx", sheet_name=None)) >= {"Summary", "Site lifecycle", "Metadata issues"}
