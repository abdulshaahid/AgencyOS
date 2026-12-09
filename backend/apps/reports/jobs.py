"""Background report generation: a job is queued, a worker builds the file, the requester downloads it."""

import logging

from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from apps.core.services import notify

from . import registry
from .export import WRITERS
from .models import ReportJob

log = logging.getLogger(__name__)


def execute(job_id: int) -> str:
    job = ReportJob.objects.select_related("user").filter(pk=job_id, status=ReportJob.Status.QUEUED).first()
    if job is None:
        return "skipped"
    ReportJob.objects.filter(pk=job.pk).update(status=ReportJob.Status.RUNNING, started_at=timezone.now())
    try:
        result = registry.run(job.report, job.user, registry.parse_params(job.params))
        write, _ = WRITERS[job.format]
        job.file.save(f"{job.report}-{job.params.get('from')}-{job.params.get('to')}.{job.format}",
                      ContentFile(write(result)), save=False)
        job.rows, job.status, job.finished_at = len(result["rows"]), ReportJob.Status.DONE, timezone.now()
        job.save(update_fields=["file", "rows", "status", "finished_at", "updated_at"])
        notify(job.user, kind="SYSTEM", link="/reports?tab=downloads", title=f"{result['label']} is ready to download",
               force_in_app=True)
    except Exception as e:  # noqa: BLE001 - the job records the failure for the requester
        log.exception("report job %s failed", job_id)
        detail = getattr(e, "detail", None)
        ReportJob.objects.filter(pk=job.pk).update(status=ReportJob.Status.FAILED, finished_at=timezone.now(),
                                                   error=str(detail or e)[:300])
        return "failed"
    return "done"


def enqueue(job: ReportJob) -> None:
    """Hand the job to a worker after the transaction commits; without a reachable broker (local development),
    build it in-process so it still completes."""
    from .tasks import run_report_job

    def go():
        try:
            run_report_job.apply_async((job.pk,), retry=False)
        except Exception:  # noqa: BLE001 - broker down: run it here
            log.warning("No task broker; building report job %s inline", job.pk)
            execute(job.pk)

    transaction.on_commit(go)
