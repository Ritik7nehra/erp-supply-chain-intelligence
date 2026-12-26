PY := .venv/bin/python
AIRFLOW_ENV := AIRFLOW_HOME="$(CURDIR)/.airflow" AIRFLOW__CORE__DAGS_FOLDER="$(CURDIR)/orchestration/dags" AIRFLOW__CORE__LOAD_EXAMPLES=False

.PHONY: setup data all prepare warehouse models reports test airflow-test snowflake-deps snowflake-setup snowflake

setup:  ## create both Python environments (needs uv and Node)
	uv venv --python 3.12 .venv
	uv pip install --python .venv/bin/python -r requirements.txt
	uv venv --python 3.12 .venv-airflow
	uv pip install --python .venv-airflow/bin/python "apache-airflow==3.4.1" -c airflow-constraints.txt

data:  ## download and verify the two datasets (about 70 MB)
	$(PY) -m pipeline.fetch_data

all: prepare warehouse models reports test  ## everything, in order (about 15 minutes)

prepare:  ## steps 1 and 2: extract, damage, check, migrate
	$(PY) -m pipeline.extract_aw
	$(PY) -m pipeline.legacy
	$(PY) -m pipeline.docs_plan
	$(PY) -m pipeline.inject
	$(PY) -m pipeline.score --seeds 20
	$(PY) -m pipeline.migrate
	$(PY) -m pipeline.gates

warehouse:  ## steps 3 and 4: warehouse, tests, EDI
	$(PY) -m pipeline.load_warehouse
	cd dbt && DBT_PROFILES_DIR=. ../.venv/bin/dbt build
	$(PY) -m pipeline.edi_export
	node edi/run.js
	$(PY) -m pipeline.mrp

models:  ## step 5: forecast, price sensitivity, allocation
	$(PY) -m pipeline.forecast
	$(PY) -m pipeline.elasticity
	$(PY) -m pipeline.allocate

reports:  ## steps 6 and 7
	$(PY) -m pipeline.bi_extracts
	$(PY) -m triage.model
	$(PY) -m pipeline.governance
	$(PY) -m pipeline.reports_excel
	$(PY) -m pipeline.dashboard
	$(PY) -m pipeline.live_site
	$(PY) -m pipeline.report_docs

test:
	node --test edi/test/*.test.js triage/test/*.test.js web/test/*.test.js
	$(PY) -m pytest tests -q

airflow-test:  ## run both DAGs once through Airflow
	$(AIRFLOW_ENV) .venv-airflow/bin/airflow db migrate
	$(AIRFLOW_ENV) .venv-airflow/bin/airflow dags test scip_daily
	$(AIRFLOW_ENV) .venv-airflow/bin/airflow dags test scip_weekly

snowflake-deps:
	uv pip install --python .venv/bin/python -r requirements-snowflake.txt -c requirements.txt

snowflake-setup:  ## once: make a key pair and the SQL to paste into Snowflake
	$(PY) -m pipeline.snowflake_setup

snowflake:  ## load Snowflake, build the dbt project there, compare with the local warehouse
	$(PY) -m pipeline.load_snowflake
