"""Monthly Autopilot DAG: rebuild memory from the month's reviews (Spark), retrain the account model (SageMaker
training job), recertify every firm's and dossier's threshold on the unbiased label pool, then publish the control
centre's coverage table to Redshift. Each task is idempotent for its run date."""

from __future__ import annotations

from datetime import datetime

from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.providers.amazon.aws.operators.emr import EmrAddStepsOperator
from airflow.providers.amazon.aws.operators.sagemaker import SageMakerTrainingOperator
from airflow.providers.common.sql.operators.sql import SQLExecuteQueryOperator

from bae.core import pipeline, settings

BUCKET = "s3://bae-autopilot"

with DAG(dag_id="autopilot_monthly", start_date=datetime(2026, 1, 1), schedule="@monthly", catchup=False, max_active_runs=1,
         tags=["embedded-ai", "autopilot"]) as dag:
    memory = EmrAddStepsOperator(
        task_id="memory_snapshot", job_flow_id="{{ var.value.emr_cluster }}",
        steps=[{"Name": "memory_snapshot", "ActionOnFailure": "CONTINUE",
                "HadoopJarStep": {"Jar": "command-runner.jar", "Args": ["spark-submit", f"{BUCKET}/code/memory_snapshot.py",
                                                                        f"{BUCKET}/reviews/{{{{ ds }}}}/", f"{BUCKET}/memory/{{{{ ds }}}}/"]}}])
    retrain = SageMakerTrainingOperator(task_id="retrain_account_model", config="{{ var.json.account_model_training }}", wait_for_completion=True)
    recertify = PythonOperator(task_id="recertify_gates", python_callable=pipeline.recertify,
                               op_kwargs={"labels_path": f"{BUCKET}/labels/{{{{ ds }}}}.parquet", "out_path": "/tmp/gates.json",
                                          "cfg": settings.engine()["gate"]})
    publish = SQLExecuteQueryOperator(task_id="publish_coverage", conn_id="redshift", sql="sql/coverage_by_dossier.sql")

    memory >> retrain >> recertify >> publish
