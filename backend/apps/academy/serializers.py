from rest_framework import serializers

from apps.accounts.models import User
from apps.accounts.serializers import UserMiniSerializer
from apps.rbac.drf import FieldPermissionMixin
from apps.rbac.engine import access_for

from .models import (Academy, AcademyExpense, Assessment, Batch, Certificate, Course,
                     CourseCategory, CourseModule, Enrolment, FeeInstallment, FeePayment, Placement, Refund, Session,
                     Student, Trainer)

FEES = "academy.fees"


class AcademySerializer(serializers.ModelSerializer):
    business_unit = serializers.SerializerMethodField()
    department = serializers.SerializerMethodField()
    counts = serializers.SerializerMethodField()

    class Meta:
        model = Academy
        fields = ["id", "name", "code", "description", "business_unit", "department", "certificate_signatory",
                  "certificate_signatory_title", "is_active", "counts"]
        read_only_fields = ["code"]

    def get_business_unit(self, o):
        return {"id": o.business_unit_id, "name": o.business_unit.name}

    def get_department(self, o):
        return {"id": o.department_id, "name": o.department.name}

    def get_counts(self, o):
        return {"courses": o.courses.filter(is_active=True).count(),
                "batches": o.batches.filter(status__in=["PLANNED", "ONGOING"]).count(),
                "students": o.students.filter(status="ACTIVE").count()}


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = CourseCategory
        fields = ["id", "academy", "name"]


class ModuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = CourseModule
        fields = ["id", "title", "description", "hours", "position"]


class CourseSerializer(serializers.ModelSerializer):
    academy_id = serializers.PrimaryKeyRelatedField(source="academy", queryset=Academy.objects.all())
    category_id = serializers.PrimaryKeyRelatedField(source="category", queryset=CourseCategory.objects.all(),
                                                     required=False, allow_null=True)
    category = serializers.CharField(source="category.name", default=None, read_only=True)
    academy = serializers.CharField(source="academy.name", read_only=True)
    modules = ModuleSerializer(many=True, read_only=True)
    active_batches = serializers.IntegerField(read_only=True, default=0)
    active_students = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Course
        fields = ["id", "academy_id", "academy", "category_id", "category", "code", "name", "description", "fee",
                  "duration_weeks", "duration_hours", "mode", "pass_percentage", "is_active", "modules",
                  "active_batches", "active_students", "version"]
        read_only_fields = ["version"]

    def validate(self, attrs):
        a = attrs.get("academy", getattr(self.instance, "academy", None))
        c = attrs.get("category")
        if c is not None and c.academy_id != a.pk:
            raise serializers.ValidationError({"category_id": "That category belongs to another academy."})
        if self.instance is not None and "academy" in attrs and attrs["academy"] != self.instance.academy:
            raise serializers.ValidationError({"academy_id": "A course can't move to another academy."})
        if not 0 <= attrs.get("pass_percentage", 40) <= 100:
            raise serializers.ValidationError({"pass_percentage": "Use 0–100."})
        return attrs


class TrainerSerializer(serializers.ModelSerializer):
    user = UserMiniSerializer(read_only=True)
    user_id = serializers.PrimaryKeyRelatedField(source="user", queryset=User.objects.filter(is_active=True),
                                                 write_only=True)

    class Meta:
        model = Trainer
        fields = ["id", "academy", "user", "user_id", "expertise", "bio", "is_active"]


class BatchSerializer(serializers.ModelSerializer):
    course_id = serializers.PrimaryKeyRelatedField(source="course", queryset=Course.objects.filter(is_active=True))
    course = serializers.SerializerMethodField()
    academy = serializers.CharField(source="academy.name", read_only=True)
    academy_id = serializers.IntegerField(read_only=True)
    trainer = UserMiniSerializer(read_only=True)
    trainer_id = serializers.PrimaryKeyRelatedField(source="trainer", queryset=User.objects.filter(is_active=True),
                                                    required=False, allow_null=True, write_only=True)
    enrolled = serializers.IntegerField(read_only=True, default=0)
    can_edit = serializers.SerializerMethodField()

    class Meta:
        model = Batch
        fields = ["id", "code", "name", "academy", "academy_id", "course_id", "course", "trainer", "trainer_id",
                  "start_date", "end_date", "days", "start_time", "end_time", "capacity", "mode", "location", "status",
                  "enrolled", "can_edit", "version"]
        read_only_fields = ["version", "code"]

    def get_course(self, o):
        return {"id": o.course_id, "name": o.course.name, "code": o.course.code}

    def get_can_edit(self, o):
        return access_for(self.context["request"].user).can("edit", o)

    def validate(self, attrs):
        s = attrs.get("start_date", getattr(self.instance, "start_date", None))
        e = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if s and e and e < s:
            raise serializers.ValidationError({"end_date": "The end date is before the start date."})
        days = attrs.get("days")
        if days is not None and (not isinstance(days, list) or set(days) - {"mon", "tue", "wed", "thu", "fri", "sat",
                                                                            "sun"}):
            raise serializers.ValidationError({"days": "Use mon…sun."})
        if self.instance is not None and "course" in attrs and attrs["course"] != self.instance.course \
                and self.instance.enrolments.exists():
            raise serializers.ValidationError({"course_id": "Students are enrolled; the course can't change."})
        return attrs


class InstallmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = FeeInstallment
        fields = ["id", "number", "due_date", "amount", "paid_amount", "status"]


class PaymentSerializer(serializers.ModelSerializer):
    received_by = UserMiniSerializer(read_only=True)

    class Meta:
        model = FeePayment
        fields = ["id", "receipt_no", "amount", "paid_on", "mode", "reference", "notes", "received_by", "created_at"]


class RefundSerializer(serializers.ModelSerializer):
    requested_by = UserMiniSerializer(read_only=True)

    class Meta:
        model = Refund
        fields = ["id", "amount", "reason", "status", "requested_by", "paid_on", "mode", "reference", "created_at"]


class CertificateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Certificate
        fields = ["id", "number", "verification_code", "issued_on", "grade", "revoked_at", "revoked_reason"]


class EnrolmentSerializer(FieldPermissionMixin, serializers.ModelSerializer):
    course = serializers.SerializerMethodField()
    batch = serializers.SerializerMethodField()
    owner = UserMiniSerializer(read_only=True)
    net_fee = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    paid = serializers.SerializerMethodField()
    balance = serializers.SerializerMethodField()
    installments = InstallmentSerializer(many=True, read_only=True)
    payments = PaymentSerializer(many=True, read_only=True)
    refunds = RefundSerializer(many=True, read_only=True)
    certificate = serializers.SerializerMethodField()
    attendance_rate = serializers.SerializerMethodField()
    current_score = serializers.SerializerMethodField()
    can_collect = serializers.SerializerMethodField()

    sensitive_fields = {f: FEES for f in ("fee", "discount", "requested_discount", "net_fee", "paid", "balance",
                                          "installments", "payments", "refunds")}

    class Meta:
        model = Enrolment
        fields = ["id", "course", "batch", "status", "enrolled_on", "owner", "fee", "discount", "requested_discount",
                  "discount_reason", "discount_status", "net_fee", "paid", "balance", "installments", "payments",
                  "refunds", "admission_confirmed_at", "completed_on", "final_score", "current_score",
                  "attendance_rate", "certificate", "can_collect"]

    def get_course(self, o):
        return {"id": o.course_id, "name": o.course.name, "code": o.course.code,
                "pass_percentage": o.course.pass_percentage}

    def get_batch(self, o):
        return {"id": o.batch_id, "code": o.batch.code, "name": o.batch.name, "status": o.batch.status} \
            if o.batch_id else None

    def get_paid(self, o):
        return str(o.paid_total())

    def get_balance(self, o):
        return str(o.balance())

    def get_certificate(self, o):
        c = getattr(o, "certificate", None)
        return CertificateSerializer(c).data if c else None

    def get_attendance_rate(self, o):
        from .services import attendance_rate

        return attendance_rate(o)

    def get_current_score(self, o):
        from .services import score

        s = score(o)
        return str(s) if s is not None else None

    def get_can_collect(self, o):
        from .views import can_collect

        return can_collect(self.context["request"].user, o)


class StudentListSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="contact.name", read_only=True)
    phone = serializers.CharField(source="contact.phone", read_only=True)
    email = serializers.CharField(source="contact.email", read_only=True)
    academy = serializers.CharField(source="academy.name", read_only=True)
    owner = UserMiniSerializer(read_only=True)
    courses = serializers.SerializerMethodField()

    class Meta:
        model = Student
        fields = ["id", "code", "name", "phone", "email", "academy", "status", "owner", "registered_on", "courses"]

    def get_courses(self, o):
        return [{"enrolment_id": e.id, "id": e.course_id, "name": e.course.name, "status": e.status}
                for e in o.enrolments.all()]


class PlacementSerializer(serializers.ModelSerializer):
    student_id = serializers.PrimaryKeyRelatedField(source="student", queryset=Student.objects.all())
    student = serializers.CharField(source="student.contact.name", read_only=True)

    class Meta:
        model = Placement
        fields = ["id", "student_id", "student", "status", "company", "role_title", "annual_package", "placed_on",
                  "notes", "created_at"]


class StudentSerializer(StudentListSerializer):
    contact_id = serializers.IntegerField(source="contact.pk", read_only=True)
    enrolments = serializers.SerializerMethodField()
    placements = PlacementSerializer(many=True, read_only=True)
    lead = serializers.SerializerMethodField()
    can_edit = serializers.SerializerMethodField()
    owner_id = serializers.PrimaryKeyRelatedField(source="owner", queryset=User.objects.filter(is_active=True),
                                                  required=False, write_only=True)

    class Meta(StudentListSerializer.Meta):
        fields = StudentListSerializer.Meta.fields + [
            "contact_id", "qualification", "institution", "guardian_name", "guardian_phone", "placement_opt_in",
            "notes", "enrolments", "placements", "lead", "can_edit", "owner_id", "version"]
        read_only_fields = ["code", "registered_on", "version"]

    def get_enrolments(self, o):
        qs = o.enrolments.select_related("course", "batch", "owner").prefetch_related(
            "installments", "payments__received_by", "refunds__requested_by")
        return EnrolmentSerializer(qs, many=True, context=self.context).data

    def get_lead(self, o):
        return {"id": o.lead_id, "code": o.lead.code} if o.lead_id else None

    def get_can_edit(self, o):
        return access_for(self.context["request"].user).can("edit", o)


class SessionSerializer(serializers.ModelSerializer):
    module = serializers.CharField(source="module.title", default=None, read_only=True)
    trainer = UserMiniSerializer(read_only=True)
    present = serializers.IntegerField(read_only=True, default=None)

    class Meta:
        model = Session
        fields = ["id", "date", "start_time", "end_time", "topic", "module", "trainer", "is_cancelled",
                  "attendance_taken", "present"]


class AssessmentSerializer(serializers.ModelSerializer):
    graded = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Assessment
        fields = ["id", "batch", "title", "kind", "max_marks", "weight", "due_date", "description", "graded"]
        read_only_fields = ["batch"]


class ExpenseSerializer(serializers.ModelSerializer):
    academy_id = serializers.PrimaryKeyRelatedField(source="academy", queryset=Academy.objects.all())
    batch_id = serializers.PrimaryKeyRelatedField(source="batch", queryset=Batch.objects.all(), required=False,
                                                  allow_null=True)
    owner = UserMiniSerializer(read_only=True)

    class Meta:
        model = AcademyExpense
        fields = ["id", "academy_id", "batch_id", "date", "category", "amount", "description", "owner", "created_at"]

    def validate(self, attrs):
        b = attrs.get("batch")
        if b is not None and b.academy_id != attrs.get("academy", getattr(self.instance, "academy", None)).pk:
            raise serializers.ValidationError({"batch_id": "That batch belongs to another academy."})
        if attrs.get("amount") is not None and attrs["amount"] <= 0:
            raise serializers.ValidationError({"amount": "Enter an amount above zero."})
        return attrs
