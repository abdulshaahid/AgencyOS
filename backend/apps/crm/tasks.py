from celery import shared_task


@shared_task
def run_import(job_id: int, user_id: int):
    from apps.accounts.models import User

    from .imports import run
    from .models import ImportJob

    job = ImportJob.objects.filter(pk=job_id, status=ImportJob.Status.UPLOADED).first()
    user = User.objects.filter(pk=user_id).first()
    if job is None or user is None:
        return None
    return run(job, user).status
