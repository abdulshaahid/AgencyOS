from django.apps import AppConfig
from django.db.models.signals import post_migrate


def _defaults(sender, **kwargs):
    from .flags import ensure_defaults

    ensure_defaults()


class CoreConfig(AppConfig):
    name = "apps.core"
    label = "core"

    def ready(self):
        post_migrate.connect(_defaults, sender=self, dispatch_uid="core-default-flags")
