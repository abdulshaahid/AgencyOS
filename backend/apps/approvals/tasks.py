from celery import shared_task


@shared_task
def refresh_delegates():
    from .engine import refresh_delegates as run

    return run()
