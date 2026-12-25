"""Generate the planning documents that must stay in step with the code."""
from __future__ import annotations

import csv

from . import mapping
from .config import DOCS
from .dq_rules import RULES

PLAN = DOCS / "01_plan"

# (epic, summary, description, story points, priority)
BACKLOG: dict[str, list[tuple[str, str, int, str]]] = {
    "Plan the migration": [
        ("Write requirements and scope", "Objectives, scope, stakeholders, risks with sign-off roles.", 3, "High"),
        ("Map source to target", "Field-level mapping for every SAP-style table, with transform rules.", 5, "High"),
        ("Draw process flows", "Migration, procure to pay, plan to produce and order to cash.", 2, "Medium"),
        ("Agree data quality rules", "Rule list with severity and owner.", 3, "High"),
    ],
    "Migrate and reconcile": [
        ("Extract legacy data", "Typed extract that fails on unreadable values.", 3, "High"),
        ("Build error injection and ledger", "Known errors with an answer key for measuring the rules.", 5, "Medium"),
        ("Run mock load 1", "Load as is and publish rejects.", 3, "High"),
        ("Add cleansing rules and run mock load 2", "Merge duplicates, derive units and costs.", 8, "High"),
        ("Steward corrections and mock load 3", "Correct flagged records and count high-value stock.", 5, "High"),
        ("Reconcile and prepare cutover checklist", "Row balance, value bridge, sign-off workbook.", 5, "High"),
    ],
    "Warehouse": [
        ("Model staging and marts in dbt", "Separate manufacturing and retail schemas.", 8, "High"),
        ("Add dbt tests", "Keys, relationships and business rules.", 3, "High"),
        ("Schedule with Airflow", "Daily DAG with a reconciliation gate.", 3, "Medium"),
    ],
    "Integration": [
        ("Generate EDI 850, 856 and 810", "X12 004010 from open purchase orders.", 5, "Medium"),
        ("Validate EDI and three-way match", "Envelope, segment and business checks.", 5, "Medium"),
    ],
    "Prediction": [
        ("Forecast demand", "28-day item-store forecast with baselines and WRMSSE.", 8, "High"),
        ("Estimate price sensitivity", "Elasticity with confidence intervals.", 5, "Medium"),
        ("Allocate stock across stores", "Split limited weekly supply to maximise expected revenue.", 5, "Medium"),
    ],
    "Reporting": [
        ("Build executive dashboard", "Headline measures, trends and map.", 5, "High"),
        ("Build self-service explorer", "Filter and export by category, store and time.", 3, "Medium"),
        ("Prepare Power BI and Looker Studio pack", "Star schema exports, measures and build guide.", 3, "Low"),
    ],
    "Governance and AI": [
        ("Publish data inventory", "Tables, columns, owners, classification and lineage.", 3, "Medium"),
        ("Publish quality scorecard", "Pass rate by dimension and mock load.", 2, "Medium"),
        ("Build request triage tool", "Sort requests into AI, automation or analytics.", 5, "Medium"),
        ("Draft ServiceNow integration", "Script include, business rule and import mapping.", 3, "Low"),
    ],
}


def jira_csv() -> str:
    path = PLAN / "jira_backlog.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        out = csv.writer(handle)
        out.writerow(["Issue Id", "Parent", "Issue Type", "Summary", "Description", "Priority",
                      "Story Points", "Labels"])
        next_id = 1
        for epic, stories in BACKLOG.items():
            epic_id = next_id
            out.writerow([epic_id, "", "Epic", epic, f"Epic: {epic}", "High", "", "erp-migration"])
            next_id += 1
            for summary, description, points, priority in stories:
                out.writerow([next_id, epic_id, "Story", summary, description, priority, points, "erp-migration"])
                next_id += 1
    return str(path)


def mapping_docs() -> str:
    with (PLAN / "source_to_target_mapping.csv").open("w", newline="", encoding="utf-8") as handle:
        out = csv.writer(handle)
        out.writerow(["target_table", "target_field", "type", "length", "mandatory", "source", "rule"])
        for t in mapping.TABLES:
            for f in t.fields:
                out.writerow([t.name, f.name, f.sql_type, f.length or "", "Y" if f.mandatory else "N",
                              f.source, f.rule])
    lines = [
        "# Source-to-target mapping",
        "",
        "Generated from `pipeline/mapping.py`, which also builds the load. Do not edit by hand.",
        "",
        "Tables are a simplified subset of their SAP namesakes.",
        "",
        "| Table | Holds | Key |",
        "|---|---|---|",
        *[f"| [{t.name}](#{t.name.lower()}) | {t.description} | {', '.join(t.keys)} |" for t in mapping.TABLES],
    ]
    for t in mapping.TABLES:
        lines += ["", f"## {t.name}", "", t.description + ".", "",
                  "| Field | Type | Length | Mandatory | Source | Rule |", "|---|---|---|---|---|---|"]
        lines += [f"| {f.name} | {f.sql_type} | {f.length or ''} | {'Yes' if f.mandatory else ''} | "
                  f"{f.source} | {f.rule} |" for f in t.fields]
    path = PLAN / "source_to_target_mapping.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


def rules_doc() -> str:
    lines = [
        "# Data quality rules",
        "",
        "Generated from `pipeline/dq_rules.py`, which runs them. Do not edit by hand.",
        "",
        "**reject**: the record cannot be loaded. **warn**: it loads and a person reviews it.",
        "",
        "| ID | Table | Rule | Dimension | Severity | Fields |",
        "|---|---|---|---|---|---|",
    ]
    lines += [f"| {r.id} | {r.table} | {r.name} | {r.dimension} | {r.severity} | {', '.join(r.fields)} |"
              for r in sorted(RULES, key=lambda r: r.id)]
    path = PLAN / "data_quality_rules.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


def build() -> list[str]:
    PLAN.mkdir(parents=True, exist_ok=True)
    return [jira_csv(), mapping_docs(), rules_doc()]


if __name__ == "__main__":
    for item in build():
        print(item)
