from celery import shared_task


@shared_task
def run_report_job(job_id: int):
    from .jobs import execute

    return execute(job_id)
