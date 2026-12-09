from celery import shared_task


@shared_task
def send_payment_reminders():
    from . import dunning

    return dunning.run()
