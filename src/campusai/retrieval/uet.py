"""Retrieve reviewed evidence within the requested admissions season."""

import re

from .fusion import reciprocal_rank_fusion


_PROGRAMME_CODE = re.compile(r"\bCN\d+\b", re.IGNORECASE | re.ASCII)


def programme_codes(text, topic):
    # Explicit programme identifiers apply across topics; regex topic hints
    # must not allow unrelated programme rows to crowd out the requested one.
    return {value.upper() for value in _PROGRAMME_CODE.findall(text)}


def retrieve_uet(query, bm25, dense, *, year=None, years=None, topic=None, top_k=8):
    items = bm25.items if dense is None else dense.items
    if bm25.items != items:
        raise ValueError("UET indexes were built from different evidence")
    target_years = {int(y) for y in years} if years else ({year} if year is not None else set())
    by_id = {
        item["chunk_id"]: item
        for item in items
        if (item["metadata"]["status"] == "official"
            or ((year is not None or bool(years)) and topic == "hsa_exam"
                and item["metadata"]["topic"] == "hsa_exam"
                and item["metadata"]["status"] == "provisional")
        )
    }
    if not target_years:
        seasons = [item["metadata"]["admission_year"] for item in by_id.values()
                   if topic is None or item["metadata"]["topic"] == topic]
        chosen = max(seasons or [item["metadata"]["admission_year"]
                                 for item in by_id.values()], default=None)
        if chosen is not None:
            target_years = {chosen}
    codes = programme_codes(query, topic)
    eligible = {
        key for key, item in by_id.items()
        if item["metadata"]["admission_year"] in target_years
        and (not codes or topic is None or item["metadata"]["topic"] == topic)
        # A programme and a subject together provide a specific row scope.
        # Topic alone must not hide cross-section evidence (e.g. eligibility).
        # Code-free shared conditions remain eligible within that scope.
        and (not codes or not programme_codes(item["content"], topic)
             or codes.intersection(programme_codes(item["content"], topic)))
    }
    if not eligible:
        return []
    ranking = reciprocal_rank_fusion([
        bm25.search(query, top_k, eligible_ids=eligible),
        dense.search(query, top_k, eligible_ids=eligible) if dense is not None else [],
    ], top_k=top_k)
    return [by_id[key] for key, _ in ranking]
