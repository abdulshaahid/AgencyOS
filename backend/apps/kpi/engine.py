"""Evaluate KPIs for a period and a level of the organisation (company, department, business unit, team,
person).

* Metrics query their source through the paths in ``apps.kpi.sources``; nothing else is reachable.
* Leads are counted once per person (``distinct`` on the contact) so a person who enquired with two divisions is
  one lead in company figures (SRS §8: no double counting).
* Formulas are parsed with ``ast`` and may only use numbers, KPI keys, + - * / and parentheses; a division by
  zero gives "no value" rather than an error.
"""

import ast
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from django.db.models import Avg, Count, Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .models import KPIDefinition, KPIEntry
from .sources import AGGREGATIONS, SOURCES

ZERO = Decimal("0")


@dataclass(frozen=True)
class Scope:
    department_id: int | None = None
    business_unit_id: int | None = None
    team_id: int | None = None
    user_id: int | None = None

    @classmethod
    def of(cls, obj) -> "Scope":
        """The level a target or entry is set at: the most specific of person, team, unit, department."""
        if getattr(obj, "user_id", None):
            return cls(user_id=obj.user_id)
        if getattr(obj, "team_id", None):
            return cls(team_id=obj.team_id)
        if getattr(obj, "business_unit_id", None):
            return cls(business_unit_id=obj.business_unit_id)
        return cls(department_id=getattr(obj, "department_id", None))

    @property
    def level(self) -> str:
        for name in ("user", "team", "business_unit", "department"):
            if getattr(self, f"{name}_id"):
                return name
        return "company"


# ------------------------------------------------------------------ periods
def month_start(day: date) -> date:
    return day.replace(day=1)


def quarter_start(day: date) -> date:
    return day.replace(day=1, month=((day.month - 1) // 3) * 3 + 1)


def bounds(period: str, start: date) -> tuple[date, date]:
    months = 3 if period == "QUARTER" else 1
    y, m = start.year, start.month + months
    y, m = y + (m - 1) // 12, (m - 1) % 12 + 1
    return start, date(y, m, 1) - timedelta(days=1)


def previous(period: str, start: date) -> date:
    months = 3 if period == "QUARTER" else 1
    y, m = start.year, start.month - months
    while m < 1:
        y, m = y - 1, m + 12
    return date(y, m, 1)


# ------------------------------------------------------------------ validation (builder)
def validate_definition(d: dict) -> dict:
    """Check a KPI definition against the source catalogue; returns the cleaned values."""
    kind = d.get("kind") or KPIDefinition.Kind.METRIC
    if kind == KPIDefinition.Kind.FORMULA:
        formula = (d.get("formula") or "").strip()
        if not formula:
            raise ValidationError({"formula": "Write the formula, e.g. leads_converted / leads_qualified * 100."})
        names = formula_names(formula)
        known = set(KPIDefinition.objects.filter(key__in=names).values_list("key", flat=True))
        missing = sorted(names - known)
        if missing:
            raise ValidationError({"formula": f"Unknown KPI: {', '.join(missing)}."})
        if d.get("key") and d["key"] in names:
            raise ValidationError({"formula": "A KPI can't refer to itself."})
        return {"kind": kind, "formula": formula, "source": "", "field": "", "date_field": "", "filters": {},
                "flags": [], "aggregation": "count"}
    if kind == KPIDefinition.Kind.MANUAL:
        return {"kind": kind, "formula": "", "source": "", "field": "", "date_field": "", "filters": {}, "flags": [],
                "aggregation": d.get("aggregation") if d.get("aggregation") in ("sum", "avg") else "avg"}
    src = SOURCES.get(d.get("source") or "")
    if src is None:
        raise ValidationError({"source": "Choose what to measure."})
    agg = d.get("aggregation") or "count"
    if agg not in AGGREGATIONS:
        raise ValidationError({"aggregation": "Choose count, count distinct, sum or average."})
    fld = d.get("field") or ""
    if agg in ("sum", "avg") and fld not in src.numbers:
        raise ValidationError({"field": f"Choose a number field of {src.label.lower()}."})
    if agg == "distinct" and fld not in src.distinct:
        raise ValidationError({"field": "Choose what to count once."})
    if agg == "count":
        fld = ""
    date_field = d.get("date_field", next(iter(src.dates)))
    if date_field and date_field not in src.dates:
        raise ValidationError({"date_field": "Choose one of the source's dates."})
    filters = d.get("filters") or {}
    if not isinstance(filters, dict):
        raise ValidationError({"filters": "Use field: value pairs."})
    for k, v in filters.items():
        if k not in src.filters:
            raise ValidationError({"filters": f"{k} can't be filtered on."})
        if not isinstance(v, (str, int, list)) or (isinstance(v, list) and not all(isinstance(x, (str, int)) for x in v)):
            raise ValidationError({"filters": f"Use a value or a list of values for {k}."})
    flags = d.get("flags") or []
    if not isinstance(flags, list) or any(f not in src.flags for f in flags):
        raise ValidationError({"flags": "Unknown condition."})
    return {"kind": kind, "source": src.key, "aggregation": agg, "field": fld, "date_field": date_field or "",
            "filters": filters, "flags": flags, "formula": ""}


# ------------------------------------------------------------------ metrics
def _field(model, path: str):
    parts = path.split("__")
    for p in parts[:-1]:
        model = model._meta.get_field(p).related_model
    return model._meta.get_field(parts[-1])


def metric_queryset(kpi: KPIDefinition, start: date | None, end: date | None, scope: Scope | None):
    src = SOURCES[kpi.source]
    qs = src.queryset()
    for k, v in (kpi.filters or {}).items():
        qs = qs.filter(**({f"{k}__in": v} if isinstance(v, list) else {k: v}))
    for f in kpi.flags or []:
        qs = qs.filter(src.flags[f][1])
    if kpi.date_field and start and end:
        df = kpi.date_field
        if _field(qs.model, df).get_internal_type() == "DateTimeField":
            qs = qs.filter(**{f"{df}__date__gte": start, f"{df}__date__lte": end})
        else:
            qs = qs.filter(**{f"{df}__gte": start, f"{df}__lte": end})
    if scope is not None:
        for name in ("department", "business_unit", "team", "user"):
            v = getattr(scope, f"{name}_id")
            if v is None:
                continue
            path = src.scope.get(name)
            if path is None:
                return qs.none()
            qs = qs.filter(**{f"{path}_id" if "__" not in path else f"{path}__id": v})
    return qs


def _metric(kpi: KPIDefinition, start, end, scope) -> Decimal | None:
    qs = metric_queryset(kpi, start, end, scope)
    agg = kpi.aggregation
    if agg == "count":
        return Decimal(qs.count())
    if agg == "distinct":
        # Rows without the field (e.g. a lead with no contact) still count, once each.
        with_value = qs.exclude(**{f"{kpi.field}__isnull": True}).aggregate(n=Count(kpi.field, distinct=True))["n"]
        return Decimal(with_value + qs.filter(**{f"{kpi.field}__isnull": True}).count())
    if agg == "sum":
        return Decimal(qs.aggregate(v=Sum(kpi.field))["v"] or 0)
    v = qs.aggregate(v=Avg(kpi.field))["v"]
    return None if v is None else Decimal(str(round(v, 2)))


def _manual(kpi: KPIDefinition, start, end, scope: Scope | None) -> Decimal | None:
    qs = KPIEntry.objects.filter(kpi=kpi, period_start__gte=start, period_start__lte=end)
    s = scope or Scope()
    qs = qs.filter(department_id=s.department_id, business_unit_id=s.business_unit_id, team_id=s.team_id,
                   user_id=s.user_id)
    if not qs.exists():
        return None
    agg = qs.aggregate(s=Sum("value"), a=Avg("value"))
    return Decimal(agg["s"]) if kpi.aggregation == "sum" else Decimal(str(round(agg["a"], 2)))


# ------------------------------------------------------------------ formulas
_ALLOWED = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.USub, ast.UAdd,
            ast.Constant, ast.Name, ast.Load)


def _parse(formula: str) -> ast.Expression:
    if len(formula) > 300:
        raise ValidationError({"formula": "Keep the formula under 300 characters."})
    try:
        tree = ast.parse(formula, mode="eval")
    except SyntaxError:
        raise ValidationError({"formula": "This isn't a valid formula."})
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED):
            raise ValidationError({"formula": "Use KPI keys, numbers, + − × ÷ and brackets only."})
        if isinstance(node, ast.Constant) and not isinstance(node.value, (int, float)):
            raise ValidationError({"formula": "Use numbers only."})
    return tree


def formula_names(formula: str) -> set[str]:
    return {n.id for n in ast.walk(_parse(formula)) if isinstance(n, ast.Name)}


class _NoValue(Exception):
    pass


def _eval(node, names: dict[str, Decimal | None]) -> Decimal:
    if isinstance(node, ast.Expression):
        return _eval(node.body, names)
    if isinstance(node, ast.Constant):
        return Decimal(str(node.value))
    if isinstance(node, ast.Name):
        v = names.get(node.id)
        if v is None:
            raise _NoValue
        return v
    if isinstance(node, ast.UnaryOp):
        v = _eval(node.operand, names)
        return -v if isinstance(node.op, ast.USub) else v
    a, b = _eval(node.left, names), _eval(node.right, names)
    if isinstance(node.op, ast.Add):
        return a + b
    if isinstance(node.op, ast.Sub):
        return a - b
    if isinstance(node.op, ast.Mult):
        return a * b
    if b == 0:
        raise _NoValue
    return a / b


def evaluate_formula(formula: str, values: dict[str, Decimal | None]) -> Decimal | None:
    try:
        return _eval(_parse(formula), values).quantize(Decimal("0.01"))
    except (_NoValue, InvalidOperation):
        return None


# ------------------------------------------------------------------ public
def value(kpi: KPIDefinition, start: date, end: date, scope: Scope | None = None, *, _seen=None) -> Decimal | None:
    if kpi.kind == KPIDefinition.Kind.METRIC:
        if kpi.source not in SOURCES:
            return None
        return _metric(kpi, start, end, scope)
    if kpi.kind == KPIDefinition.Kind.MANUAL:
        return _manual(kpi, start, end, scope)
    seen = set(_seen or ()) | {kpi.key}
    names = formula_names(kpi.formula)
    if names & seen:
        return None  # a cycle
    refs = {k.key: k for k in KPIDefinition.objects.filter(key__in=names)}
    vals = {n: (value(refs[n], start, end, scope, _seen=seen) if n in refs else None) for n in names}
    return evaluate_formula(kpi.formula, vals)


def fmt(v: Decimal | None) -> str | None:
    if v is None:
        return None
    return str(v.quantize(Decimal("1"))) if v == v.to_integral_value() else str(v)


def scorecard(kpis, period: str, start: date, scope: Scope | None, targets: dict | None = None) -> list[dict]:
    """Each KPI's value this period and last, with the target set for exactly this level (if any)."""
    s, e = bounds(period, start)
    ps, pe = bounds(period, previous(period, start))
    today = timezone.localdate()
    elapsed = None
    if s <= today <= e:
        elapsed = round(((today - s).days + 1) * 100 / ((e - s).days + 1))
    out = []
    for k in kpis:
        v, prev = value(k, s, e, scope), value(k, ps, pe, scope)
        t = (targets or {}).get(k.pk)
        tv = t.target_value if t is not None else None
        out.append({"id": k.pk, "key": k.key, "name": k.name, "unit": k.unit, "kind": k.kind,
                    "higher_is_better": k.higher_is_better, "description": k.description,
                    "value": fmt(v), "previous": fmt(prev),
                    "target": None if tv is None else str(tv), "target_id": t.pk if t is not None else None,
                    "is_baseline": bool(t and t.is_baseline),
                    "achievement": (round(float(v) * 100 / float(tv), 1) if v is not None and tv else None),
                    "period_elapsed": elapsed})
    return out


def baseline(kpi: KPIDefinition, scope: Scope | None, days: int = 30) -> dict:
    """The last ``days`` days of actuals, scaled to a month: a starting point for a target (SRS §8)."""
    end = timezone.localdate()
    start = end - timedelta(days=days - 1)
    v = value(kpi, start, end, scope)
    monthly = None
    if v is not None:
        monthly = v if kpi.unit in (KPIDefinition.Unit.PERCENT, KPIDefinition.Unit.RATING) else \
            (v * Decimal(30) / Decimal(days)).quantize(Decimal("1"))
    return {"from": start, "to": end, "value": fmt(v),
            "suggested_monthly_target": None if monthly is None else str(monthly)}
