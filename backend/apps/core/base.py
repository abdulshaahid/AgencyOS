"""Abstract base models shared by every module (SRS §6.4).

New modules inherit ``OrgOwnedModel`` and declare a ``scope_spec``; the RBAC engine then scopes their
querysets automatically (see ``apps.rbac.scoping``).
"""

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.rbac.scoping import ScopedQuerySet


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class AuditedModel(TimeStampedModel):
    """Who created/changed the row, plus a ``version`` counter for optimistic concurrency."""

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    version = models.PositiveIntegerField(default=1)

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if self.pk and not kwargs.get("update_fields"):
            self.version = (self.version or 0) + 1
        super().save(*args, **kwargs)


def default_organisation_id():
    from apps.orgs.models import _default_org as default

    return default()


class OrgOwnedModel(AuditedModel):
    """Data owned by the organisation and placed in its structure."""

    organisation = models.ForeignKey("orgs.Organisation", on_delete=models.PROTECT, related_name="+",
                                     default=default_organisation_id)
    department = models.ForeignKey("orgs.Department", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    business_unit = models.ForeignKey("orgs.BusinessUnit", null=True, blank=True, on_delete=models.PROTECT,
                                      related_name="+")
    team = models.ForeignKey("orgs.Team", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                              related_name="+")
    custom_data = models.JSONField(default=dict, blank=True)

    objects = ScopedQuerySet.as_manager()

    class Meta:
        abstract = True


class SoftDeleteQuerySet(ScopedQuerySet):
    def alive(self):
        return self.filter(deleted_at__isnull=True)


class SoftDeleteModel(models.Model):
    """Opt-in soft delete, for records that must be recoverable or legally retained."""

    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")

    class Meta:
        abstract = True

    def soft_delete(self, user=None):
        self.deleted_at, self.deleted_by = timezone.now(), user
        self.save(update_fields=["deleted_at", "deleted_by"])
