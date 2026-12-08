from django.core.management import call_command
from django.test import TestCase

from apps.accounts.models import User
from apps.orgs.models import BusinessUnit, Department
from apps.projects.models import Project
from apps.rbac.engine import access_for


class SeedDemoTests(TestCase):
    def test_seed_builds_fyndbiz_structure_and_scoped_roles(self):
        call_command("seed_demo", reset=True, stdout=open("/dev/null", "w"))
        self.assertEqual(Department.objects.count(), 9)
        self.assertEqual(set(BusinessUnit.objects.filter(department__code="FAD").values_list("name", flat=True)),
                         {"FyndAds Agency", "FyndAds Academy"})
        sara = User.objects.get(email="sara@agencyos.dev")
        visible = access_for(sara).filter(Project.objects.all())
        self.assertTrue(visible.exists())
        self.assertFalse(visible.exclude(department__code="FAD").exclude(manager=sara).exists())
        self.assertTrue(all(u.role_assignments.exists() for u in User.objects.all()))
        # Re-seeding resets cleanly, including the append-only audit log
        call_command("seed_demo", reset=True, stdout=open("/dev/null", "w"))
        self.assertEqual(Department.objects.count(), 9)
