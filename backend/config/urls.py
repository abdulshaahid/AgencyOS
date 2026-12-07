from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.accounts import views as accounts
from apps.attendance import views as attendance
from apps.clients.views import ClientViewSet
from apps.core import views as core
from apps.projects import views as projects
from apps.timesheets import views as timesheets

router = DefaultRouter(trailing_slash=False)
router.register("users", accounts.UserViewSet, basename="user")
router.register("departments", accounts.DepartmentViewSet, basename="department")
router.register("clients", ClientViewSet, basename="client")
router.register("projects", projects.ProjectViewSet, basename="project")
router.register("tasks", projects.TaskViewSet, basename="task")
router.register("checklist", projects.ChecklistItemViewSet, basename="checklist")
router.register("comments", projects.CommentViewSet, basename="comment")
router.register("time-entries", timesheets.TimeEntryViewSet, basename="time-entry")
router.register("timesheets", timesheets.TimesheetViewSet, basename="timesheet")
router.register("attendance", attendance.AttendanceViewSet, basename="attendance")
router.register("leave", attendance.LeaveRequestViewSet, basename="leave")
router.register("notifications", core.NotificationViewSet, basename="notification")
router.register("audit-log", core.ActivityLogViewSet, basename="audit-log")

api = [
    path("auth/csrf", accounts.CsrfView.as_view()),
    path("auth/login", accounts.LoginView.as_view()),
    path("auth/logout", accounts.LogoutView.as_view()),
    path("auth/me", accounts.MeView.as_view()),
    path("auth/password", accounts.ChangePasswordView.as_view()),
    path("dashboard", core.DashboardView.as_view()),
    path("search", core.SearchView.as_view()),
    path("reports/<str:report>", core.ReportsView.as_view()),
    path("health", lambda r: JsonResponse({"status": "ok"})),
    path("", include(router.urls)),
]

urlpatterns = [
    path("api/", include(api)),
    path("admin/", admin.site.urls),
]
