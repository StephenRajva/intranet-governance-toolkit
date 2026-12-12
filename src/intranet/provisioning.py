"""Turn simple site-template definitions into SharePoint Online site scripts (JSON), so every new site gets the same
libraries, required metadata columns and navigation. Choice columns take their values from the term store, so
templates and the metadata audit use the same controlled vocabulary.

Deploying the generated JSON needs a SharePoint Online tenant (see docs/deploy-site-scripts.ps1); this module
generates and validates the scripts only.
"""
from __future__ import annotations

import json
import uuid
from html import escape
from pathlib import Path

SCHEMA = "https://developer.microsoft.com/json-schemas/sp/site-design-script-actions.schema.json"
SIMPLE_TYPES = {"Text", "Note", "Number", "Boolean", "User", "DateTime"}
ALLOWED_VERBS = {"createSPList", "setDescription", "addSPField", "addSPFieldXml", "addNavLink", "applyTheme", "setRegionalSettings"}
MAX_ACTIONS = 300  # SharePoint limit on cumulative actions in one site script


def _choice_xml(field: dict, choices: list[str]) -> str:
    fid = uuid.uuid5(uuid.NAMESPACE_URL, f"northbridge/{field['name']}")
    opts = "".join(f"<CHOICE>{escape(c)}</CHOICE>" for c in choices)
    req = "TRUE" if field.get("required") else "FALSE"
    return (f'<Field ID="{{{fid}}}" Type="Choice" Name="{field["name"]}" StaticName="{field["name"]}" '
            f'DisplayName="{escape(field["display"])}" Required="{req}" Format="Dropdown"><CHOICES>{opts}</CHOICES></Field>')


def _field_action(field: dict, terms: dict) -> dict:
    if field["type"] == "choice":
        return {"verb": "addSPFieldXml", "schemaXml": _choice_xml(field, list(terms[field["term_set"]]["terms"]))}
    if field["type"] not in SIMPLE_TYPES:
        raise ValueError(f"Unsupported field type {field['type']}")
    return {"verb": "addSPField", "fieldType": field["type"], "displayName": field["display"],
            "internalName": field["name"], "isRequired": bool(field.get("required")), "addToDefaultView": True}


def build_site_script(template: dict, terms: dict) -> dict:
    actions = []
    for kind, template_type in (("libraries", 101), ("lists", 100)):  # 101 = document library, 100 = custom list
        for lst in template.get(kind, []):
            sub = [{"verb": "setDescription", "description": lst["description"]}]
            sub += [_field_action(f, terms) for f in lst["fields"]]
            actions.append({"verb": "createSPList", "listName": lst["name"], "templateType": template_type, "subactions": sub})
    for name in template.get("nav_links", []):
        actions.append({"verb": "addNavLink", "url": f"/{'Lists/' if any(l['name'] == name for l in template.get('lists', [])) else ''}{name.replace(' ', '%20')}",
                        "displayName": name, "isWebRelative": True})
    actions.append({"verb": "setRegionalSettings", "timeZone": 23, "locale": 16393, "sortOrder": 25, "hourFormat": "24"})  # India
    actions.append({"verb": "applyTheme", "themeName": template["theme"]})
    return {"$schema": SCHEMA, "actions": actions, "bindata": {}, "version": 1}


def count_actions(script: dict) -> int:
    return sum(1 + len(a.get("subactions", [])) for a in script["actions"])


def validate(script: dict) -> list[str]:
    errors = []
    if script.get("$schema") != SCHEMA:
        errors.append("missing or wrong $schema")
    for a in script["actions"]:
        for x in [a, *a.get("subactions", [])]:
            if x["verb"] not in ALLOWED_VERBS:
                errors.append(f"unsupported verb {x['verb']}")
    if count_actions(script) > MAX_ACTIONS:
        errors.append(f"more than {MAX_ACTIONS} actions")
    names = [a["listName"] for a in script["actions"] if a["verb"] == "createSPList"]
    if len(names) != len(set(names)):
        errors.append("duplicate list names")
    return errors


def generate_all(templates_path: Path, terms: dict, out_dir: Path) -> dict[str, dict]:
    templates = json.loads(Path(templates_path).read_text(encoding="utf-8"))
    out_dir.mkdir(parents=True, exist_ok=True)
    scripts = {}
    for name, tpl in templates.items():
        script = build_site_script(tpl, terms)
        errs = validate(script)
        if errs:
            raise ValueError(f"{name}: {errs}")
        (out_dir / f"{name}.site-script.json").write_text(json.dumps(script, indent=2), encoding="utf-8")
        scripts[name] = script
    return scripts
