"""Scheduled runs of the platform.

`scip_daily` refreshes data, the migration rehearsal, the warehouse and reports.
`scip_weekly` refits the forecast, price and allocation models.

Tasks run with the project's own virtual environment so that Airflow's
dependencies and dbt's never have to agree with each other.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

PROJECT = Path(os.environ.get("SCIP_HOME", Path(__file__).resolve().parents[2]))
PYTHON = os.environ.get("SCIP_PYTHON", str(PROJECT / ".venv" / "bin" / "python"))
DBT = str(Path(PYTHON).with_name("dbt"))

DEFAULTS = {"retries": 1, "retry_delay": timedelta(minutes=5)}


def task(task_id: str, command: str, **kwargs) -> BashOperator:
    return BashOperator(task_id=task_id, bash_command=f'cd "{PROJECT}" && {command}', **kwargs)


def module(task_id: str, name: str, args: str = "", **kwargs) -> BashOperator:
    return task(task_id, f'"{PYTHON}" -m {name} {args}', **kwargs)


with DAG(
    "scip_daily",
    description="Extract, check, migrate, model and report",
    schedule="0 5 * * *",
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    max_active_tasks=2,  # the heavy steps each use several cores
    default_args=DEFAULTS,
    tags=["scip"],
) as daily:
    extract = module("extract_adventureworks", "pipeline.extract_aw")
    legacy = module("build_legacy_extract", "pipeline.legacy")
    inject = module("inject_demo_errors", "pipeline.inject")
    plan = module("plan_documents", "pipeline.docs_plan")
    score = module("score_quality_rules", "pipeline.score", "--seeds 20")
    migrate = module("mock_loads", "pipeline.migrate")
    # Stops the run if any source row or control total is unaccounted for.
    gate = module("reconciliation_gate", "pipeline.gates", retries=0)
    warehouse = module("load_warehouse", "pipeline.load_warehouse")
    models = task("dbt_build", f'cd dbt && DBT_PROFILES_DIR=. "{DBT}" build')
    dictionary = module("data_dictionary", "pipeline.data_dictionary")
    analysis = module("sql_analysis", "pipeline.analysis")
    edi = task("edi_documents", f'"{PYTHON}" -m pipeline.edi_export && node edi/run.js')
    mrp = module("material_planning", "pipeline.mrp")
    # The reports need forecast results. On a new install the weekly models have
    # never run, so run them once here; afterwards this task does nothing. The check
    # is for the forecast itself, which is not committed, unlike the summaries.
    first_models = task(
        "models_if_never_run",
        f'{{ test -f outputs/forecast/forecast_holdout.parquet || {{ "{PYTHON}" -m pipeline.forecast '
        f'&& "{PYTHON}" -m pipeline.allocate; }}; }} && '
        f'{{ test -f outputs/elasticity/summary.json || "{PYTHON}" -m pipeline.elasticity; }}',
        execution_timeout=timedelta(hours=1),
    )
    extracts = module("bi_extracts", "pipeline.bi_extracts")
    sorter = module("request_sorter", "triage.model")
    governance = module("governance", "pipeline.governance")
    excel = module("excel_reports", "pipeline.reports_excel")
    dashboards = module("dashboards", "pipeline.dashboard")
    site = module("live_site", "pipeline.live_site")
    documents = module("result_documents", "pipeline.report_docs")
    memo = module("findings_memo", "pipeline.findings")

    extract >> legacy >> [plan, inject, sorter]
    inject >> [score, migrate]
    migrate >> gate >> [warehouse, mrp]
    warehouse >> models >> [dictionary, analysis, edi, first_models]
    first_models >> extracts
    [edi, extracts] >> governance
    [score, gate] >> excel
    [excel, governance, mrp, sorter] >> dashboards >> site >> documents >> memo


with DAG(
    "scip_weekly",
    description="Refit forecast, price sensitivity and allocation",
    schedule="0 6 * * 1",
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    max_active_tasks=1,
    default_args=DEFAULTS,
    tags=["scip"],
) as weekly:
    forecast = module("forecast_demand", "pipeline.forecast", execution_timeout=timedelta(hours=1))
    elasticity = module("price_sensitivity", "pipeline.elasticity")
    allocate = module("allocate_stock", "pipeline.allocate")
    extracts = module("bi_extracts", "pipeline.bi_extracts")
    refresh = module("refresh_dashboards", "pipeline.dashboard")
    site = module("live_site", "pipeline.live_site")
    documents = module("result_documents", "pipeline.report_docs")
    memo = module("findings_memo", "pipeline.findings")

    forecast >> allocate >> [extracts, refresh]
    elasticity >> refresh
    refresh >> site >> documents >> memo
