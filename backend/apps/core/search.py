"""Global search (command palette). Each module registers a provider; results are always permission-scoped.

Matching uses Postgres trigram word similarity (indexed with ``gin_trgm_ops``) plus a plain substring match,
ranked by similarity.
"""

from dataclasses import dataclass
from typing import Callable

from django.contrib.postgres.search import TrigramWordSimilarity
from django.db import connection
from django.db.models import Q, Value
from django.db.models.functions import Greatest

from apps.rbac.engine import access_for


@dataclass(frozen=True)
class Provider:
    type: str
    label: str
    model: type
    fields: tuple[str, ...]
    to_result: Callable
    permission: str | None = None  # defaults to "<module>.view"
    limit: int = 5
    extra_q: Callable | None = None  # (q: str) -> Q, e.g. exact code matches
    base: Callable | None = None  # (qs) -> qs, e.g. select_related / active-only
    features: tuple[str, ...] = ()  # module feature flags; any one switched on for the user enables it


_PROVIDERS: list[Provider] = []


def register(provider: Provider) -> None:
    _PROVIDERS[:] = [p for p in _PROVIDERS if p.type != provider.type] + [provider]


def search(user, q: str, types: set[str] | None = None) -> list[dict]:
    acc = access_for(user)
    results = []
    for p in _PROVIDERS:
        if types and p.type not in types:
            continue
        code = p.permission or f"{p.model.scope_spec.module}.view"
        if not acc.has(code):
            continue
        if p.features:
            from .flags import is_enabled

            if not any(is_enabled(f, user) for f in p.features):
                continue
        qs = p.model._default_manager.all()
        if p.base:
            qs = p.base(qs)
        qs = acc.filter(qs, "view")
        fuzzy = connection.vendor == "postgresql"  # SQLite fallback: substring matching only
        match = Q()
        for f in p.fields:
            match |= Q(**{f"{f}__icontains": q})
            if fuzzy:
                match |= Q(**{f"{f}__trigram_word_similar": q})
        if p.extra_q:
            match |= p.extra_q(q)
        if fuzzy:
            sims = [TrigramWordSimilarity(Value(q), f) for f in p.fields]
            qs = qs.filter(match).annotate(_rank=Greatest(*sims) if len(sims) > 1 else sims[0]).order_by("-_rank")
        else:
            qs = qs.filter(match)
        for obj in qs[: p.limit]:
            results.append({"type": p.type, "group": p.label, "id": obj.pk, **p.to_result(obj)})
    return results
