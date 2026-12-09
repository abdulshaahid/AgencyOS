"""The KPIs every install starts with (SRS §8): company building blocks, the five formulas, and the KPI list of
each of the eight divisions. Division KPIs mostly point at a company building block (``ref``); the scorecard
evaluates them for the division, so the same definition serves every level."""

# key, name, unit, source, aggregation, field, date_field, filters, flags, scorecard?
BLOCKS = (
    ("leads_new", "New leads", "COUNT", "leads", "distinct", "contact", "created_at", {}, [], True),
    ("leads_qualified", "Qualified leads", "COUNT", "leads", "distinct", "contact", "created_at", {}, ["qualified"], False),
    ("leads_converted", "Converted leads", "COUNT", "leads", "distinct", "contact", "converted_at", {"status": "WON"}, [],
     True),
    ("meetings_held", "Meetings held", "COUNT", "activities", "count", "", "completed_at", {"kind": "MEETING"}, ["done"],
     False),
    # A follow-up is any scheduled activity (call, WhatsApp, meeting, …): completion is measured on the follow-ups
    # that fell due in the period, so the rate can't pass 100 %.
    ("follow_ups_completed", "Follow-ups completed", "COUNT", "activities", "count", "", "due_at", {},
     ["due_by_now", "done"], False),
    ("follow_ups_due", "Follow-ups due", "COUNT", "activities", "count", "", "due_at", {}, ["due_by_now"], False),
    # Leads created in the period that were won: the numerator of the conversion rate (same group as qualified).
    ("leads_won_cohort", "Leads won (of those created)", "COUNT", "leads", "distinct", "contact", "created_at",
     {"status": "WON"}, [], False),
    ("proposals_sent", "Proposals sent", "COUNT", "quotations", "count", "", "sent_at", {}, ["sent"], False),
    ("income_credits", "Income booked", "MONEY", "income", "sum", "credit", "entry__date", {}, ["income"], False),
    ("income_debits", "Income reversed", "MONEY", "income", "sum", "debit", "entry__date", {}, ["income"], False),
    ("expense_debits", "Expenses booked", "MONEY", "income", "sum", "debit", "entry__date", {}, ["expense"], False),
    ("expense_credits", "Expenses reversed", "MONEY", "income", "sum", "credit", "entry__date", {}, ["expense"], False),
    ("collections", "Amount collected", "MONEY", "receipts", "sum", "amount", "date", {}, ["live"], True),
    ("amount_due", "Amount due", "MONEY", "invoices", "sum", "total", "due_date", {"kind": "INVOICE"}, ["issued"],
     False),
    ("tasks_completed", "Tasks completed", "COUNT", "tasks", "count", "", "completed_at", {}, ["done"], False),
    ("tasks_assigned", "Tasks due", "COUNT", "tasks", "count", "", "due_date", {}, ["assigned"], False),
    ("clients_active", "Active clients", "COUNT", "clients", "count", "", "", {"status": "ACTIVE"}, [], False),
    ("clients_paying_total", "Clients ever active", "COUNT", "clients", "count", "", "",
     {"status": ["ACTIVE", "PAUSED", "CHURNED"]}, [], False),
    ("clients_new_paying", "New paying clients", "COUNT", "clients", "count", "", "created_at", {"status": "ACTIVE"},
     [], False),
    ("student_feedback", "Student satisfaction", "RATING", "activities", "avg", "rating", "completed_at",
     {"kind": "FEEDBACK"}, ["done"], False),
    ("ticket_csat", "Client satisfaction", "RATING", "tickets", "avg", "csat", "resolved_at", {}, [], False),
    ("registrations", "Registrations", "COUNT", "enrolments", "count", "", "enrolled_on", {}, [], False),
    ("paid_admissions", "Paid admissions", "COUNT", "enrolments", "count", "", "admission_confirmed_at", {},
     ["paid_admission"], False),
    ("academy_fee_collection", "Fee collection", "MONEY", "academy_fees", "sum", "amount", "paid_on", {}, [], False),
    ("course_completions", "Course completions", "COUNT", "enrolments", "count", "", "completed_on",
     {"status": "COMPLETED"}, [], False),
    ("academy_active_enrolments", "Students in running batches", "COUNT", "enrolments", "count", "", "", {},
     ["active"], False),
    ("academy_seats", "Seats in running batches", "COUNT", "batches", "sum", "capacity", "", {}, ["running"], False),
    ("class_marked", "Class attendance marked", "COUNT", "student_attendance", "count", "", "session__date", {}, [],
     False),
    ("class_present", "Present in class", "COUNT", "student_attendance", "count", "", "session__date", {}, ["present"],
     False),
    ("academy_placed", "Students placed", "COUNT", "academy_placements", "count", "", "placed_on",
     {"status": "PLACED"}, [], False),
    ("projects_won", "Projects won", "COUNT", "quotations", "count", "", "decided_at", {"status": "ACCEPTED"}, [], False),
    ("projects_delivered", "Projects delivered", "COUNT", "projects", "count", "", "delivered_on", {}, ["delivered"],
     False),
    ("projects_on_time", "Projects delivered on time", "COUNT", "projects", "count", "", "delivered_on", {},
     ["on_time"], False),
    ("candidates_registered", "Candidate registrations", "COUNT", "candidates", "count", "", "registered_on", {}, [],
     False),
    ("candidates_verified", "Verified profiles", "COUNT", "candidates", "count", "", "verified_at", {}, ["verified"],
     False),
    ("employer_leads", "Employer leads", "COUNT", "employers", "count", "", "created_at", {}, [], False),
    ("vacancies_opened", "Vacancies", "COUNT", "vacancies", "count", "", "created_at", {}, [], False),
    ("vacancies_verified", "Verified vacancies", "COUNT", "vacancies", "count", "", "created_at", {}, ["verified"],
     False),
    ("employer_submissions", "Employer submissions", "COUNT", "job_applications", "count", "", "submitted_at", {},
     ["submitted"], False),
    ("interviews_held", "Interviews", "COUNT", "interviews", "count", "", "scheduled_at", {}, [], False),
    ("job_offers", "Offers", "COUNT", "job_applications", "count", "", "stage_changed_at", {}, ["offered"], False),
    ("placements_made", "Successful placements", "COUNT", "placements", "count", "", "created_at", {}, [], False),
    ("joinings", "Successful joinings", "COUNT", "placements", "count", "", "joined_on", {}, [], False),
    ("admission_applications", "Applications", "COUNT", "admission_applications", "count", "", "submitted_on", {},
     ["submitted"], False),
    ("admission_offers", "Offers", "COUNT", "admission_applications", "count", "", "offer_on", {}, ["offer"], False),
    ("visa_outcomes", "Visa outcomes", "COUNT", "student_visas", "count", "", "decision_on", {}, ["decided"], False),
    ("admissions_confirmed", "Confirmed admissions", "COUNT", "admission_applications", "count", "", "confirmed_on",
     {}, ["confirmed"], False),
    ("service_fee_collection", "Fee collections", "MONEY", "service_fees", "sum", "amount", "paid_on", {}, [], False),
)

# key, name, formula, unit, higher is better, scorecard?
FORMULAS = (
    ("revenue", "Revenue", "income_credits - income_debits", "MONEY", True, True),
    ("expenses", "Expenses", "expense_debits - expense_credits", "MONEY", False, True),
    ("lead_conversion_rate", "Lead conversion rate", "leads_won_cohort / leads_qualified * 100", "PERCENT", True, True),
    ("follow_up_completion", "Follow-up completion", "follow_ups_completed / follow_ups_due * 100", "PERCENT", True,
     True),
    ("collection_efficiency", "Collection efficiency", "collections / amount_due * 100", "PERCENT", True, True),
    ("task_completion", "Employee task completion", "tasks_completed / tasks_assigned * 100", "PERCENT", True, True),
    ("client_retention", "Client retention", "clients_active / clients_paying_total * 100", "PERCENT", True, False),
    ("batch_occupancy", "Batch occupancy", "academy_active_enrolments / academy_seats * 100", "PERCENT", True, False),
    ("class_attendance", "Attendance", "class_present / class_marked * 100", "PERCENT", True, False),
    ("on_time_delivery", "On-time delivery", "projects_on_time / projects_delivered * 100", "PERCENT", True, False),
)

# Division KPI lists (SRS §8): (department code, business unit code or None, [(key suffix, name, building block)])
DIVISIONS = (
    ("FAD", "FADAG", "agency", [("leads", "New business leads", "leads_new"),
                                ("qualified", "Qualified leads", "leads_qualified"),
                                ("meetings", "Client meetings", "meetings_held"),
                                ("proposals", "Proposals", "proposals_sent"),
                                ("new_clients", "New paying clients", "clients_new_paying"),
                                ("revenue", "Revenue", "revenue"),
                                ("retention", "Client retention", "client_retention")]),
    ("FAD", "FADAC", "fad_academy", [("enquiries", "Student enquiries", "leads_new"),
                                     ("counselling", "Counselling sessions", "meetings_held"),
                                     ("registrations", "Registrations", "registrations"),
                                     ("admissions", "Paid admissions", "paid_admissions"),
                                     ("fees", "Fee collection", "academy_fee_collection"),
                                     ("completion", "Course completion", "course_completions"),
                                     ("satisfaction", "Student satisfaction", "student_feedback")]),
    ("FT", "FTIT", "fyndtech", [("leads", "IT leads", "leads_new"),
                                ("meetings", "Technical meetings", "meetings_held"),
                                ("proposals", "Proposals", "proposals_sent"),
                                ("won", "Projects won", "projects_won"),
                                ("revenue", "Project revenue", "revenue"),
                                ("on_time", "On-time delivery", "on_time_delivery"),
                                ("satisfaction", "Client satisfaction", "ticket_csat")]),
    ("FT", "FTAC", "ft_academy", [("enquiries", "Student enquiries", "leads_new"),
                                  ("registrations", "Registrations", "registrations"),
                                  ("admissions", "Paid admissions", "paid_admissions"),
                                  ("occupancy", "Batch occupancy", "batch_occupancy"),
                                  ("attendance", "Attendance", "class_attendance"),
                                  ("completion", "Course completion", "course_completions"),
                                  ("satisfaction", "Student satisfaction", "student_feedback"),
                                  ("placement", "Placement assistance", "academy_placed")]),
    ("FJC", None, "jobs", [("registrations", "Candidate registrations", "candidates_registered"),
                           ("verified", "Verified profiles", "candidates_verified"),
                           ("employer_leads", "Employer leads", "employer_leads"),
                           ("vacancies", "Vacancies", "vacancies_opened"),
                           ("interviews", "Interviews", "interviews_held"),
                           ("placements", "Successful placements", "placements_made")]),
    ("FAJ", None, "abroad_jobs", [("registrations", "Candidate registrations", "candidates_registered"),
                                  ("verified", "Verified profiles", "candidates_verified"),
                                  ("vacancies", "Verified vacancies", "vacancies_verified"),
                                  ("submissions", "Employer submissions", "employer_submissions"),
                                  ("interviews", "Interviews", "interviews_held"),
                                  ("offers", "Offers", "job_offers"),
                                  ("joinings", "Successful joinings", "joinings")]),
    ("SAC", None, "study_abroad", [("enquiries", "Student enquiries", "leads_new"),
                                   ("counselling", "Counselling sessions", "meetings_held"),
                                   ("applications", "Applications", "admission_applications"),
                                   ("offers", "Offers", "admission_offers"),
                                   ("visas", "Visa outcomes", "visa_outcomes"),
                                   ("confirmed", "Confirmed admissions", "admissions_confirmed")]),
    ("IEC", None, "india_edu", [("enquiries", "Student enquiries", "leads_new"),
                                ("counselling", "Counselling sessions", "meetings_held"),
                                ("applications", "Applications", "admission_applications"),
                                ("confirmed", "Confirmed admissions", "admissions_confirmed"),
                                ("fees", "Fee collections", "service_fee_collection")]),
)


def ensure_kpis() -> int:
    """Create the seeded KPIs that don't exist yet (never overwrites an edited one). Division KPIs are created
    for the departments and units that exist, matched by code."""
    from apps.orgs.models import BusinessUnit, Department

    from .models import KPIDefinition as K

    n = 0
    for i, (key, name, unit, src, agg, fld, df, filters, flags, show) in enumerate(BLOCKS):
        _, c = K.objects.get_or_create(key=key, defaults=dict(
            name=name, unit=unit, kind=K.Kind.METRIC, source=src, aggregation=agg, field=fld, date_field=df,
            filters=filters, flags=flags, on_scorecard=show, is_system=True, position=100 + i))
        n += c
    for i, (key, name, formula, unit, better, show) in enumerate(FORMULAS):
        _, c = K.objects.get_or_create(key=key, defaults=dict(
            name=name, unit=unit, kind=K.Kind.FORMULA, formula=formula, higher_is_better=better, on_scorecard=show,
            is_system=True, position=i))
        n += c
    units = {u.code: u for u in BusinessUnit.objects.all()}
    depts = {d.code: d for d in Department.objects.all()}
    by_key = {k: (unit, better) for k, _, _, unit, better, _ in FORMULAS}
    by_key.update({b[0]: (b[2], True) for b in BLOCKS})
    for dept_code, bu_code, prefix, items in DIVISIONS:
        dept = depts.get(dept_code)
        if dept is None:
            continue
        bu = units.get(bu_code) if bu_code else None
        for i, (suffix, name, ref) in enumerate(items):
            unit, better = by_key[ref]
            _, c = K.objects.get_or_create(key=f"{prefix}_{suffix}", defaults=dict(
                name=name, unit=unit, kind=K.Kind.FORMULA, formula=ref, higher_is_better=better, department=dept,
                business_unit=bu, is_system=True, position=i))
            n += c
    return n
