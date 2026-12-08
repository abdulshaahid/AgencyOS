from django.apps import AppConfig
from django.contrib.auth.signals import user_logged_in


def _on_login(sender, request, user, **kwargs):
    from .security import track_web_session

    if request is not None and hasattr(request, "session"):
        track_web_session(request, user)


class AccountsConfig(AppConfig):
    name = "apps.accounts"
    label = "accounts"

    def ready(self):
        # Django's default handler stamps last_login; ours records the browser session.
        user_logged_in.connect(_on_login, dispatch_uid="fb360-track-session")
        from apps.core import entities, search

        from .models import User

        entities.register("accounts.user", User, label="Person", href="/people/{id}")
        search.register(search.Provider(
            type="person", label="People", model=User, fields=("first_name", "last_name", "email"),
            base=lambda qs: qs.filter(is_active=True),
            to_result=lambda u: {"title": u.full_name, "subtitle": u.job_title, "href": f"/people/{u.pk}"},
        ))
