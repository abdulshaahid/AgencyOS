from django.apps import AppConfig


class HrConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.hr"
    label = "hr"
    verbose_name = "HR & payroll"

    def ready(self):
        from apps.approvals import engine as approvals
        from apps.approvals.models import Kind
        from apps.core import entities
        from apps.documents import services as docs
        from apps.documents.views import identity_guard

        from . import payroll, services
        from .models import EmployeeDocument, PayrollRun, SalaryStructure, Separation

        approvals.register(Kind.SALARY, on_approved=services.structure_approved,
                           on_rejected=services.structure_rejected, model=SalaryStructure)
        approvals.register(Kind.SALARY, on_approved=payroll.run_approved, on_rejected=payroll.run_rejected,
                           model=PayrollRun)
        entities.register("hr.payroll_run", PayrollRun, label="Payroll run", href="/payroll/{id}")
        entities.register("hr.salary", SalaryStructure, label="Salary structure", href="/hr/{employee_user_id}?tab=salary")
        entities.register("hr.document", EmployeeDocument, label="Employee document",
                          href="/hr/{employee_user_id}?tab=documents", department_field=None,
                          guard=identity_guard("people.id_documents"))
        entities.register("hr.separation", Separation, label="Separation", href="/hr/separations")
        docs.register(EmployeeDocument, "employee", lambda d: {
            "assignee": d.employee.user.manager or d.employee.user, "department": d.employee.user.department,
            "business_unit": d.employee.user.business_unit, "person": d.employee.user.full_name,
            "link": f"/hr/{d.employee.user_id}?tab=documents"})
