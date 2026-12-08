from django.apps import AppConfig
from django.db.models.signals import post_migrate


def _sync(sender, **kwargs):
    from .seeds import sync_current

    sync_current()


class RbacConfig(AppConfig):
    name = "apps.rbac"
    label = "rbac"
    verbose_name = "Roles & access"

    def ready(self):
        post_migrate.connect(_sync, sender=self, dispatch_uid="rbac-sync-catalogue")
