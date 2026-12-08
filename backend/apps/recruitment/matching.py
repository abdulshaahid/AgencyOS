"""Scored candidate–vacancy matching (SRS Module 6: vacancy requirements and candidate-vacancy matching).

Each criterion has a weight and a ratio from 0 to 1; the score is the weighted average as a percentage. A
candidate is *eligible* when every mandatory criterion is fully met. Criteria come from the vacancy itself
(experience, qualification, location, category, salary) and from its requirement rows (skills, languages,
certificates). Weights for the built-in criteria are configurable in the ``recruitment.match_weights``
setting.
"""

from decimal import Decimal

from apps.core.models import SystemSetting

from .models import QUALIFICATION_RANK, Candidate, SalaryPeriod, Vacancy, VacancyRequirement

DEFAULT_WEIGHTS = {"experience": 4, "qualification": 3, "location": 2, "category": 2, "salary": 1}


def weights() -> dict:
    w = dict(DEFAULT_WEIGHTS)
    w.update({k: int(v) for k, v in (SystemSetting.get("recruitment.match_weights", {}) or {}).items()
              if k in DEFAULT_WEIGHTS})
    return w


def _yearly(amount, period) -> Decimal | None:
    if amount is None:
        return None
    return Decimal(amount) * (12 if period == SalaryPeriod.MONTH else 1)


def _norm(s: str) -> str:
    return (s or "").strip().lower()


def score(c: Candidate, v: Vacancy, *, requirements=None, w: dict | None = None) -> dict:
    w = w or weights()
    items: list[dict] = []

    def add(key, label, weight, ratio, *, mandatory=False, detail=""):
        if weight <= 0:
            return
        ratio = max(0.0, min(1.0, float(ratio)))
        items.append({"key": key, "label": label, "weight": weight, "ratio": round(ratio, 2), "met": ratio >= 1,
                      "mandatory": mandatory, "detail": detail})

    exp = Decimal(c.experience_years or 0)
    if v.experience_min:
        need = Decimal(v.experience_min)
        add("experience", f"{need:g}+ years' experience", w["experience"], exp / need if need else 1, mandatory=True,
            detail=f"{exp:g} years")
        if v.experience_max is not None and exp > Decimal(v.experience_max):
            items[-1].update(ratio=0.7, met=True, detail=f"{exp:g} years (above the {v.experience_max:g}-year range)")
    if v.qualification_min:
        have, need = QUALIFICATION_RANK.get(c.highest_qualification, 0), QUALIFICATION_RANK[v.qualification_min]
        ratio = 1 if have >= need else 0.5 if have == need - 1 else 0
        add("qualification", f"At least {v.get_qualification_min_display()}", w["qualification"], ratio,
            mandatory=True, detail=c.get_highest_qualification_display())
    places = [_norm(p) for p in (c.preferred_locations or [])]
    targets = [t for t in (_norm(v.location), _norm(v.country)) if t]
    if targets:
        hit = any(t in p or p in t for t in targets for p in places if p)
        ratio = 1 if hit else 0.7 if c.willing_to_relocate else 0
        add("location", f"Works in {v.location or v.country}" + (f", {v.country}" if v.location else ""),
            w["location"], ratio, detail="Preferred" if hit else "Will relocate" if c.willing_to_relocate else
            "Not a preferred location")
    if v.category_id:
        cats = {cat.pk for cat in c.categories.all()}
        add("category", f"Category: {v.category.name}", w["category"], 1 if v.category_id in cats else 0)
    vmax = _yearly(v.salary_max, v.salary_period)
    if c.expected_salary and vmax and v.salary_currency == "INR":
        exp_sal = Decimal(c.expected_salary)
        ratio = 1 if exp_sal <= vmax else 0.5 if exp_sal <= vmax * Decimal("1.15") else 0
        add("salary", "Salary expectation within range", w["salary"], ratio,
            detail=f"Expects ₹{exp_sal:,.0f} a year")

    skills = {s.pk for s in c.skills.all()}
    langs = {_norm(lang) for lang in (c.languages or [])}
    quals = " ".join(_norm(f"{q.title} {q.institution}") for q in c.qualifications.all()) + " " + _norm(c.headline)
    reqs = requirements if requirements is not None else list(v.requirements.all())  # prefetch requirements__skill
    for r in reqs:
        if r.kind == VacancyRequirement.Kind.SKILL:
            met = r.skill_id in skills
        elif r.kind == VacancyRequirement.Kind.LANGUAGE:
            met = _norm(r.value) in langs
        else:
            met = bool(r.value) and _norm(r.value) in quals
        add(f"req:{r.pk}", r.label, r.weight, 1 if met else 0, mandatory=r.is_mandatory)

    total_w = sum(i["weight"] for i in items)
    pct = round(100 * sum(i["weight"] * i["ratio"] for i in items) / total_w) if total_w else 100
    missing = [i["label"] for i in items if i["mandatory"] and not i["met"]]
    return {"score": pct, "eligible": not missing, "missing": missing, "criteria": items}


def rank_candidates(vacancy: Vacancy, candidates, *, limit: int = 50, min_score: int = 0) -> list[dict]:
    reqs = list(vacancy.requirements.select_related("skill"))
    w = weights()
    out = []
    for c in candidates:
        s = score(c, vacancy, requirements=reqs, w=w)
        if s["score"] >= min_score:
            out.append((c, s))
    out.sort(key=lambda cs: (not cs[1]["eligible"], -cs[1]["score"], cs[0].pk))
    return out[:limit]


def rank_vacancies(candidate: Candidate, vacancies, *, limit: int = 50, min_score: int = 0) -> list:
    w = weights()
    out = []
    for v in vacancies:
        s = score(candidate, v, w=w)
        if s["score"] >= min_score:
            out.append((v, s))
    out.sort(key=lambda vs: (not vs[1]["eligible"], -vs[1]["score"], vs[0].pk))
    return out[:limit]
