"""The permission catalogue and the seeded roles.

This module is pure data. ``apps.rbac.seeds`` syncs it into the database after every migration: new permissions
and fields appear in the role editor, and seeded roles receive the default grants for anything newly added. Grants
an administrator has changed are never overwritten.

Scopes are ordered: ``own < team < business_unit < department < all``.
"""

from dataclasses import dataclass, field

OWN, TEAM, BUSINESS_UNIT, DEPARTMENT, ALL = 1, 2, 3, 4, 5
SCOPES = {OWN: "own", TEAM: "team", BUSINESS_UNIT: "business_unit", DEPARTMENT: "department", ALL: "all"}
SCOPE_BY_NAME = {v: k for k, v in SCOPES.items()}
SCOPE_LABELS = {OWN: "Own records", TEAM: "Team", BUSINESS_UNIT: "Business unit", DEPARTMENT: "Department",
                ALL: "Whole company"}

ACTION_LABELS = {
    "view": "View", "create": "Create", "edit": "Edit", "delete": "Delete", "export": "Export",
    "approve": "Approve", "assign": "Assign", "import": "Import", "transfer": "Transfer data",
}
# Actions that are yes/no rather than scoped to a set of records.
UNSCOPED_ACTIONS = {"create", "import"}


@dataclass(frozen=True)
class Module:
    key: str
    label: str
    actions: tuple[str, ...]
    stage: int = 0
    group: str = "Platform"
    description: str = ""


@dataclass(frozen=True)
class SensitiveField:
    key: str  # "<module>.<field>"
    label: str
    category: str  # salary | financial | bank | identity | contact
    self_visible: bool = False  # always visible to the person the record describes
    stage: int = 0


V, C, E, D, X, AP, AS, IM, TR = "view", "create", "edit", "delete", "export", "approve", "assign", "import", "transfer"

MODULES: tuple[Module, ...] = (
    # --- Platform (Stage 0) ---
    Module("org", "Organisation structure", (V, C, E, D), group="Platform",
           description="Departments, business units and teams. View scope = department visibility."),
    Module("people", "People", (V, C, E, D, X, TR), group="Platform",
           description="Employee directory and accounts. View scope = employee visibility."),
    Module("rbac", "Roles & access", (V, E), group="Platform",
           description="Roles, permissions, department access and record sharing."),
    Module("settings", "System settings", (V, E), group="Platform",
           description="Feature flags, custom fields and system settings."),
    Module("audit", "Audit log", (V, X), group="Platform"),
    Module("reports", "Reports", (V, X), group="Platform", description="Report visibility."),
    # --- Existing modules (migrated in Stage 0) ---
    Module("clients", "Clients", (V, C, E, D, X, AS), group="Operations"),
    Module("projects", "Projects & tasks", (V, C, E, D, X, AS), group="Operations"),
    Module("timesheets", "Time & timesheets", (V, C, AP, X), group="Operations"),
    Module("attendance", "Attendance", (V, E, X), group="People"),
    Module("leave", "Leave", (V, AP), group="People"),
    # --- Later stages: registered now so roles can be configured up front ---
    Module("leads", "Leads", (V, C, E, D, X, AS, IM, TR), stage=1, group="CRM"),
    Module("pipelines", "Pipelines & deals", (V, C, E, D, X, AS), stage=1, group="CRM"),
    Module("contacts", "Contacts & accounts", (V, C, E, D, X, IM, TR), stage=1, group="CRM"),
    Module("activities", "Follow-ups & activities", (V, C, E, D, X), stage=1, group="CRM"),
    Module("marketing", "Central sales & marketing", (V, C, E, D, X, AS), stage=1, group="CRM"),
    Module("academy", "Academy", (V, C, E, D, X, AS), stage=1, group="Divisions"),
    Module("approvals", "Approvals", (V, AP, E), stage=1, group="Platform"),
    Module("automation", "Automation rules", (V, E), stage=1, group="Platform"),
    Module("sales", "Quotations & contracts", (V, C, E, D, X, AP), stage=2, group="CRM",
           description="Quotations, revisions and client contracts (development, maintenance, support)."),
    Module("support", "Support tickets", (V, C, E, D, X, AS), stage=2, group="Operations",
           description="Client support tickets with SLA timers, and SLA policies."),
    Module("recruitment", "Recruitment", (V, C, E, D, X, AS), stage=3, group="Divisions",
           description="Job Consultancy and Abroad Jobs: candidates, employers, vacancies, interviews, placements, visas."),
    Module("admissions", "Education admissions", (V, C, E, D, X, AS), stage=3, group="Divisions",
           description="Study Abroad and India Education: students, institutions, applications, visas, service fees."),
    Module("hr", "HR records", (V, C, E, D, X), stage=4, group="People"),
    Module("payroll", "Payroll", (V, C, E, AP, X), stage=4, group="People"),
    Module("finance", "Finance & accounts", (V, C, E, D, X, AP), stage=4, group="Finance"),
    Module("kpi", "KPIs & targets", (V, C, E, X), stage=1, group="CRM",
           description="Sales targets per department, unit, team and person."),
    Module("dashboards", "Management dashboards", (V,), stage=1, group="Platform",
           description="CEO, COO and department dashboards. Scope decides how much is consolidated."),
    Module("integrations", "Integrations", (V, E), stage=5, group="Platform"),
    Module("privacy", "Privacy & data protection", (V, E), stage=6, group="Platform",
           description="DPDP: data-principal requests, erasure, retention schedules, breach log and privacy notice."),
)
MODULE_KEYS = {m.key for m in MODULES}

FIELDS: tuple[SensitiveField, ...] = (
    SensitiveField("people.hourly_cost", "Hourly cost", "salary", self_visible=True),
    SensitiveField("people.salary", "Salary structure", "salary", self_visible=True, stage=4),
    SensitiveField("people.bank_details", "Bank details", "bank", self_visible=True, stage=4),
    SensitiveField("people.id_documents", "ID documents", "identity", self_visible=True, stage=4),
    SensitiveField("clients.monthly_retainer", "Monthly retainer", "financial"),
    SensitiveField("projects.revenue", "Project revenue & profitability", "financial", stage=2),
    SensitiveField("leads.expected_revenue", "Expected revenue", "financial", stage=1),
    SensitiveField("academy.fees", "Student fees", "financial", stage=1),
    SensitiveField("recruitment.fees", "Candidate registration fees", "financial", stage=3),
    SensitiveField("recruitment.id_documents", "Passport & ID documents", "identity", stage=3),
    SensitiveField("admissions.fees", "Education service fees & commissions", "financial", stage=3),
    SensitiveField("admissions.id_documents", "Student passport & ID documents", "identity", stage=3),
)
FIELD_KEYS = {f.key for f in FIELDS}
FIELD_CATEGORIES = {"salary": "Salary", "financial": "Financial", "bank": "Bank details", "identity": "Identity documents",
                    "contact": "Contact details"}


def permission_codes() -> list[str]:
    return [f"{m.key}.{a}" for m in MODULES for a in m.actions]


# --- Legacy capability map --------------------------------------------------------------------------
# The UI has always read a flat capability map from /api/auth/me. Each key is now derived from grants:
# (permission code, minimum scope).
CAPABILITIES: dict[str, tuple[str, int]] = {
    "manage_users": ("people.edit", OWN),
    "manage_departments": ("org.edit", OWN),
    "view_clients": ("clients.view", OWN),
    "manage_clients": ("clients.create", OWN),
    "view_projects": ("projects.view", OWN),
    "create_projects": ("projects.create", OWN),
    "review_tasks": ("projects.edit", OWN),
    "log_time": ("timesheets.create", OWN),
    "approve_timesheets": ("timesheets.approve", OWN),
    "approve_leave": ("leave.approve", OWN),
    "view_team_attendance": ("attendance.view", TEAM),
    "edit_attendance": ("attendance.edit", OWN),
    "view_reports": ("reports.view", OWN),
    "view_audit_log": ("audit.view", OWN),
    "manage_roles": ("rbac.edit", OWN),
    "view_roles": ("rbac.view", OWN),
    "manage_settings": ("settings.edit", OWN),
    "view_org": ("org.view", OWN),
    # Stage 1
    "view_leads": ("leads.view", OWN),
    "create_leads": ("leads.create", OWN),
    "import_leads": ("leads.import", OWN),
    "view_pipelines": ("pipelines.view", OWN),
    "manage_pipelines": ("pipelines.edit", DEPARTMENT),
    "view_contacts": ("contacts.view", OWN),
    "view_activities": ("activities.view", OWN),
    "view_academy": ("academy.view", OWN),
    "view_marketing": ("marketing.view", OWN),
    "view_targets": ("kpi.view", OWN),
    "view_approvals": ("approvals.view", OWN),
    "manage_approval_policies": ("approvals.edit", ALL),
    "manage_automation": ("automation.edit", OWN),
    "view_department_dashboard": ("dashboards.view", TEAM),
    # Stage 2
    "view_sales": ("sales.view", OWN),
    "view_support": ("support.view", OWN),
    # Stage 3
    "view_recruitment": ("recruitment.view", OWN),
    "view_admissions": ("admissions.view", OWN),
    # Stage 4
    "view_finance": ("finance.view", OWN),
    "view_finance_company": ("finance.view", ALL),
    "approve_finance": ("finance.approve", OWN),
    "view_hr": ("hr.view", TEAM),
    "manage_hr": ("hr.edit", DEPARTMENT),
    "view_payroll": ("payroll.view", ALL),
    "run_payroll": ("payroll.create", ALL),
    "view_kpi": ("kpi.view", OWN),
    "manage_kpi": ("kpi.edit", DEPARTMENT),
    "view_company_dashboard": ("dashboards.view", ALL),
    # Stage 6
    "view_privacy": ("privacy.view", OWN),
    "manage_privacy": ("privacy.edit", OWN),
}


# --- Seeded roles -----------------------------------------------------------------------------------
class Level:
    """Management levels (SRS §2.1). Lower is more senior."""

    EXECUTIVE = 10  # CEO
    COO = 20
    DIRECTOR = 30
    CENTRAL_HEAD = 40
    DEPARTMENT_HEAD = 50
    TEAM_LEADER = 60
    EMPLOYEE = 70

    CHOICES = [(10, "CEO / Managing Director"), (20, "COO / Executive Director"), (30, "Director / Shareholder"),
               (40, "Central department head"), (50, "Department head"), (60, "Team leader"),
               (70, "Employee / Executive")]


@dataclass(frozen=True)
class RoleSeed:
    code: str
    name: str
    level: int
    description: str
    grants: dict[str, str] = field(default_factory=dict)  # "module.action" or "module.*" -> scope name
    fields: dict[str, str] = field(default_factory=dict)  # field key or "category:<cat>" -> "view" | "edit"
    privileged: bool = False


def _all(*modules: str, scope: str = "all") -> dict[str, str]:
    return {f"{m}.*": scope for m in modules}


OPERATIONAL = ("clients", "projects", "timesheets", "attendance", "leave", "leads", "pipelines", "contacts",
               "activities", "marketing", "academy", "recruitment", "admissions", "approvals", "sales", "support")
SELF_SERVICE = {"people.view": "all", "org.view": "all", "timesheets.create": "own", "timesheets.view": "own",
                "attendance.view": "own", "leave.view": "own", "activities.view": "own", "activities.create": "own",
                "activities.edit": "own", "kpi.view": "own", "approvals.view": "own"}

ROLE_SEEDS: tuple[RoleSeed, ...] = (
    RoleSeed("administrator", "Administrator", Level.EXECUTIVE,
             "System administrator. Full access to every module, including roles and settings.",
             grants={f"{m.key}.*": "all" for m in MODULES}, fields={"category:*": "edit"}, privileged=True),
    RoleSeed("ceo", "CEO", Level.EXECUTIVE, "Full company-wide management.",
             grants={**{f"{m.key}.*": "all" for m in MODULES if m.key not in ("rbac", "settings", "integrations", "privacy")},
                     "rbac.view": "all", "settings.view": "all", "privacy.view": "all"},
             fields={"category:*": "view"}, privileged=True),
    RoleSeed("coo", "COO", Level.COO, "All operational departments.",
             grants={**_all(*OPERATIONAL), **_all("org", "people", "reports", "dashboards", "kpi", "hr"),
                     "audit.view": "all", "rbac.view": "all", "finance.view": "all"},
             fields={"category:financial": "view"}, privileged=True),
    RoleSeed("director", "Director / Shareholder", Level.DIRECTOR,
             "Only explicitly authorised reports and records (grant them per director, or share records).",
             grants={"org.view": "all", "people.view": "all"}, privileged=True),
    RoleSeed("central_sales_head", "Central Sales Head", Level.CENTRAL_HEAD,
             "Central sales and marketing, plus the leads assigned to it.",
             grants={**SELF_SERVICE, **_all("marketing"), "leads.*": "department", "contacts.*": "department",
                     "pipelines.*": "department", "activities.*": "department", "sales.*": "department", "reports.view": "department",
                     "reports.export": "department", "dashboards.view": "department", "kpi.view": "department",
                     "attendance.view": "team", "leave.*": "team", "timesheets.approve": "team"},
             fields={"leads.expected_revenue": "view"}, privileged=True),
    RoleSeed("finance_head", "Finance Head", Level.CENTRAL_HEAD, "Finance, accounts and authorised reports.",
             grants={**SELF_SERVICE, **_all("finance", "payroll"), "reports.*": "all", "dashboards.view": "all",
                     "approvals.*": "all", "clients.view": "all", "academy.view": "all", "kpi.view": "all", "sales.view": "all",
                     "projects.view": "all", "recruitment.view": "all", "admissions.view": "all",
                     "attendance.view": "team", "leave.*": "team"},
             fields={"category:financial": "edit", "category:salary": "view", "category:bank": "view"},
             privileged=True),
    RoleSeed("department_head", "Department Head", Level.DEPARTMENT_HEAD,
             "Own department and its sub-units. Anchor the role on the department.",
             grants={**SELF_SERVICE, **{f"{m}.*": "department" for m in OPERATIONAL},
                     "people.view": "all", "reports.*": "department", "dashboards.view": "department",
                     "kpi.*": "department", "attendance.view": "department", "leave.*": "department",
                     "timesheets.*": "department", "audit.view": "department", "finance.view": "department",
                     "hr.view": "department"},
             fields={"category:financial": "view", "projects.revenue": "edit", "recruitment.fees": "edit",
                     "admissions.fees": "edit", "recruitment.id_documents": "edit", "admissions.id_documents": "edit"},
             privileged=True),
    RoleSeed("business_unit_head", "Business Unit Head", Level.DEPARTMENT_HEAD,
             "One business unit (e.g. an academy). Anchor the role on the unit.",
             grants={**SELF_SERVICE, **{f"{m}.*": "business_unit" for m in OPERATIONAL},
                     "people.view": "all", "reports.*": "business_unit", "dashboards.view": "business_unit",
                     "kpi.*": "business_unit", "attendance.view": "business_unit", "leave.*": "business_unit",
                     "timesheets.*": "business_unit"},
             fields={"category:financial": "view"}, privileged=True),
    RoleSeed("team_leader", "Team Leader", Level.TEAM_LEADER, "Assigned team.",
             grants={**SELF_SERVICE, "projects.view": "own", "timesheets.view": "team", "timesheets.approve": "team",
                     "leave.view": "team", "leave.approve": "team", "attendance.view": "team",
                     "reports.view": "team", "reports.export": "team", "leads.view": "team", "leads.assign": "team", "leads.edit": "team",
                     "activities.view": "team", "pipelines.view": "team", "dashboards.view": "team",
                     "contacts.view": "team", "kpi.view": "team", "academy.view": "team", "approvals.view": "team",
                     "sales.view": "team", "support.view": "team", "recruitment.view": "team",
                     "admissions.view": "team", "hr.view": "team"}),
    RoleSeed("sales_executive", "Sales Executive", Level.EMPLOYEE, "Assigned leads and sales activities.",
             grants={**SELF_SERVICE, "leads.view": "own", "leads.create": "own", "leads.edit": "own",
                     "sales.view": "own", "sales.create": "own", "sales.edit": "own",
                     "contacts.view": "own", "contacts.create": "own", "contacts.edit": "own",
                     "pipelines.view": "own", "pipelines.edit": "own"},
             fields={"leads.expected_revenue": "edit"}),
    RoleSeed("counsellor", "Counsellor", Level.EMPLOYEE, "Assigned student enquiries.",
             grants={**SELF_SERVICE, "leads.view": "own", "leads.create": "own", "leads.edit": "own",
                     "contacts.view": "own", "contacts.create": "own", "contacts.edit": "own", "academy.view": "own",
                     "academy.create": "own",
                     "academy.edit": "own", "pipelines.view": "own", "pipelines.edit": "own",
                     "admissions.view": "own", "admissions.create": "own", "admissions.edit": "own"},
             fields={"academy.fees": "view", "admissions.fees": "edit", "admissions.id_documents": "edit"}),
    RoleSeed("recruitment_executive", "Recruitment Executive", Level.EMPLOYEE, "Assigned candidates and vacancies.",
             grants={**SELF_SERVICE, "recruitment.view": "own", "recruitment.create": "own", "recruitment.edit": "own",
                     "leads.view": "own", "leads.create": "own", "leads.edit": "own", "contacts.view": "own",
                     "pipelines.view": "own", "pipelines.edit": "own"},
             fields={"recruitment.fees": "edit", "recruitment.id_documents": "edit"}),
    RoleSeed("trainer", "Trainer", Level.EMPLOYEE, "Assigned courses and batches.",
             grants={**SELF_SERVICE, "academy.view": "own", "academy.edit": "own"}),
    RoleSeed("project_manager", "Project Manager", Level.TEAM_LEADER, "Assigned IT projects.",
             grants={**SELF_SERVICE, "projects.view": "own", "projects.create": "own", "projects.edit": "own",
                     "projects.export": "own", "clients.view": "own", "clients.create": "own", "clients.edit": "own",
                     "timesheets.view": "team", "reports.view": "own", "reports.export": "own",
                     "sales.view": "own", "sales.create": "own", "sales.edit": "own",
                     "support.view": "own", "support.create": "own", "support.edit": "own", "support.assign": "own"},
             fields={"clients.monthly_retainer": "view", "projects.revenue": "view"}),
    RoleSeed("developer", "Developer / Technical Staff", Level.EMPLOYEE, "Assigned technical projects and tasks.",
             grants={**SELF_SERVICE, "projects.view": "own", "support.view": "own", "support.create": "own",
                     "support.edit": "own"}),
    RoleSeed("hr_executive", "HR Executive", Level.EMPLOYEE, "Employee and HR records.",
             grants={"org.*": "all", "people.*": "all", "attendance.*": "all", "leave.*": "all",
                     "timesheets.view": "all", "reports.*": "all", "hr.*": "all",
                     "payroll.view": "all", "payroll.create": "all", "payroll.edit": "all", "payroll.export": "all"},
             fields={"category:salary": "edit", "category:identity": "edit", "category:bank": "edit"},
             privileged=True),
    RoleSeed("accounts_executive", "Accounts Executive", Level.EMPLOYEE, "Assigned finance transactions.",
             grants={**SELF_SERVICE, "finance.view": "own", "finance.create": "own", "finance.edit": "own",
                     "academy.view": "all", "sales.view": "all", "projects.view": "all", "recruitment.view": "all",
                     "admissions.view": "all"},
             fields={"category:financial": "view"}, privileged=True),
    RoleSeed("employee", "Employee", Level.EMPLOYEE, "Personal dashboard, attendance and assigned tasks.",
             grants={**SELF_SERVICE, "projects.view": "own"}),
)

# How the four Agency OS roles map onto seeded roles (used by the data migration and by
# ``User.objects.create_user(role=...)``).
LEGACY_ROLE_MAP: dict[str, tuple[str, ...]] = {
    "ADMIN": ("administrator",),
    "HR": ("hr_executive",),
    "MANAGER": ("team_leader", "project_manager"),
    "EMPLOYEE": ("employee",),
}


def expand_grants(seed: RoleSeed) -> dict[str, int]:
    """``{"projects.*": "all"}`` → ``{"projects.view": 5, …}``, keeping only actions the module supports."""
    out: dict[str, int] = {}
    by_key = {m.key: m for m in MODULES}
    for pattern, scope in seed.grants.items():
        module, _, action = pattern.partition(".")
        mod = by_key.get(module)
        if mod is None:
            raise ValueError(f"Unknown module in seed {seed.code}: {pattern}")
        actions = mod.actions if action == "*" else (action,)
        for a in actions:
            if a not in mod.actions:
                raise ValueError(f"Module {module} has no action {a} (seed {seed.code})")
            code = f"{module}.{a}"
            out[code] = max(out.get(code, 0), SCOPE_BY_NAME[scope])
    return out


def expand_fields(seed: RoleSeed) -> dict[str, str]:
    out: dict[str, str] = {}
    rank = {"view": 1, "edit": 2}
    for pattern, mode in seed.fields.items():
        if pattern.startswith("category:"):
            cat = pattern.split(":", 1)[1]
            keys = [f.key for f in FIELDS if cat == "*" or f.category == cat]
        else:
            if pattern not in FIELD_KEYS:
                raise ValueError(f"Unknown field {pattern} in seed {seed.code}")
            keys = [pattern]
        for k in keys:
            if rank[mode] > rank.get(out.get(k, ""), 0):
                out[k] = mode
    return out
