from rest_framework import serializers

from apps.rbac.engine import access_for

from .models import ClearanceItem, EmployeeProfile, PayrollRun, Payslip, Review, SalaryStructure, Separation, Shift

SALARY, BANK, IDENTITY = "people.salary", "people.bank_details", "people.id_documents"


def _person(u):
    if u is None:
        return None
    return {"id": u.pk, "name": u.full_name, "employee_code": u.employee_code, "job_title": u.job_title,
            "department": u.department.name if u.department_id else None}


def _can_see(ctx, key, user_id) -> bool:
    req = ctx.get("request")
    return bool(req) and access_for(req.user).can_view_field(key, subject_user_id=user_id)


class ShiftSerializer(serializers.ModelSerializer):
    class Meta:
        model = Shift
        fields = ["id", "name", "start_time", "end_time", "grace_minutes", "weekly_offs", "is_default", "is_active"]

    def validate_weekly_offs(self, v):
        if not isinstance(v, list) or any(not isinstance(d, int) or not 0 <= d <= 6 for d in v):
            raise serializers.ValidationError("Use weekday numbers 0 (Monday) to 6 (Sunday).")
        return sorted(set(v))


class EmployeeProfileSerializer(serializers.ModelSerializer):
    person = serializers.SerializerMethodField()
    shift = ShiftSerializer(read_only=True)
    shift_id = serializers.PrimaryKeyRelatedField(source="shift", queryset=Shift.objects.all(), required=False,
                                                  allow_null=True)
    pan = serializers.CharField(write_only=True, required=False, allow_blank=True)
    bank_account = serializers.CharField(write_only=True, required=False, allow_blank=True)
    joined_on = serializers.DateField(source="user.joined_on", read_only=True)
    can_edit = serializers.SerializerMethodField()

    IDENTITY_FIELDS = ("pan_last4", "uan", "esi_number")
    BANK_FIELDS = ("bank_name", "bank_account_last4", "bank_ifsc")
    SALARY_FIELDS = ("pt_state", "tax_regime")

    class Meta:
        model = EmployeeProfile
        fields = ["id", "person", "status", "joined_on", "date_of_birth", "gender", "personal_email", "address",
                  "emergency_contact", "shift", "shift_id", "probation_end", "confirmed_on", "notice_days",
                  "last_working_day", "pan", "pan_last4", "uan", "esi_number", "pt_state", "tax_regime", "bank_name",
                  "bank_account", "bank_account_last4", "bank_ifsc", "can_edit", "updated_at"]
        read_only_fields = ["status", "last_working_day", "pan_last4", "bank_account_last4"]

    def get_person(self, o):
        return _person(o.user)

    def get_can_edit(self, o):
        req = self.context.get("request")
        return bool(req) and access_for(req.user).can("edit", o)

    def to_representation(self, o):
        data = super().to_representation(o)
        for key, names in ((IDENTITY, self.IDENTITY_FIELDS), (BANK, self.BANK_FIELDS), (SALARY, self.SALARY_FIELDS)):
            if not _can_see(self.context, key, o.user_id):
                for n in names:
                    data[n] = None
        req = self.context.get("request")
        if req and req.user.pk != o.user_id and not access_for(req.user).can("edit", o):
            for n in ("date_of_birth", "personal_email", "address", "emergency_contact"):
                data[n] = None
        return data


class SalaryStructureSerializer(serializers.ModelSerializer):
    gross = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    annual_ctc = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    employee_id = serializers.IntegerField(source="employee.user_id", read_only=True)
    approval_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = SalaryStructure
        fields = ["id", "employee_id", "effective_from", "status", "basic", "hra", "special_allowance",
                  "other_allowances", "gross", "annual_ctc", "pf_enabled", "esi_enabled", "monthly_tds",
                  "other_deductions", "note", "approval_id", "created_at"]
        read_only_fields = ["status"]


class PayslipSerializer(serializers.ModelSerializer):
    person = serializers.SerializerMethodField()
    month = serializers.DateField(source="run.month", read_only=True)
    run_status = serializers.CharField(source="run.status", read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True, default=None)

    class Meta:
        model = Payslip
        fields = ["id", "number", "person", "month", "run", "run_status", "department_name", "days_in_month",
                  "lop_days", "paid_days", "basic", "hra", "special_allowance", "other_allowances", "gross",
                  "pf_employee", "esi_employee", "professional_tax", "tds", "other_deductions", "total_deductions",
                  "net_pay", "pf_employer", "esi_employer", "notes"]

    def get_person(self, o):
        return _person(o.employee.user)


class PayrollRunSerializer(serializers.ModelSerializer):
    approval_id = serializers.IntegerField(read_only=True)
    journal_number = serializers.CharField(source="journal.number", read_only=True, default=None)
    payment_journal_number = serializers.CharField(source="payment_journal.number", read_only=True, default=None)
    pay_from_name = serializers.CharField(source="pay_from.name", read_only=True, default=None)

    class Meta:
        model = PayrollRun
        fields = ["id", "month", "status", "employees", "gross", "deductions", "net", "employer_cost", "approval_id",
                  "journal", "journal_number", "payment_journal", "payment_journal_number", "paid_on", "pay_from",
                  "pay_from_name", "note", "created_at"]
        read_only_fields = fields


class ReviewSerializer(serializers.ModelSerializer):
    person = serializers.SerializerMethodField()
    reviewer = serializers.SerializerMethodField()
    employee_id = serializers.IntegerField(write_only=True)

    class Meta:
        model = Review
        fields = ["id", "person", "employee_id", "reviewer", "period", "period_start", "period_end", "rating",
                  "strengths", "improvements", "goals", "status", "shared_at", "acknowledged_at", "employee_comment",
                  "created_at"]
        read_only_fields = ["status", "shared_at", "acknowledged_at", "employee_comment"]

    def get_person(self, o):
        return _person(o.employee.user)

    def get_reviewer(self, o):
        return _person(o.reviewer)

    def validate(self, attrs):
        s, e = attrs.get("period_start", getattr(self.instance, "period_start", None)), \
            attrs.get("period_end", getattr(self.instance, "period_end", None))
        if s and e and e < s:
            raise serializers.ValidationError({"period_end": "Must be after the start."})
        r = attrs.get("rating")
        if r is not None and not 1 <= r <= 5:
            raise serializers.ValidationError({"rating": "Rate from 1 to 5."})
        return attrs


class ClearanceItemSerializer(serializers.ModelSerializer):
    done_by = serializers.CharField(source="done_by.full_name", read_only=True, default=None)

    class Meta:
        model = ClearanceItem
        fields = ["id", "area", "item", "done", "done_by", "done_at", "note"]


class SeparationSerializer(serializers.ModelSerializer):
    person = serializers.SerializerMethodField()
    clearance = ClearanceItemSerializer(many=True, read_only=True)
    accepted_by = serializers.CharField(source="accepted_by.full_name", read_only=True, default=None)
    can_manage = serializers.SerializerMethodField()

    class Meta:
        model = Separation
        fields = ["id", "person", "kind", "status", "notice_date", "last_working_day", "reason", "accepted_by",
                  "accepted_at", "exit_interview", "completed_at", "clearance", "can_manage", "created_at"]

    def get_person(self, o):
        return _person(o.employee.user)

    def get_can_manage(self, o):
        req = self.context.get("request")
        return bool(req) and req.user.pk != o.employee.user_id and access_for(req.user).can("edit", o)

    def to_representation(self, o):
        data = super().to_representation(o)
        req = self.context.get("request")
        if req and not access_for(req.user).can("edit", o):
            data["exit_interview"] = None
        return data
