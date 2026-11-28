"""Retrieve reviewed evidence within the requested admissions season."""

import re

from .fusion import reciprocal_rank_fusion


_PROGRAMME_CODE = re.compile(r"\bCN\d+\b", re.IGNORECASE | re.ASCII)


def programme_codes(text, topic):
    if topic not in {"cutoff", "tuition", "entry_threshold"}:
        return set()
    return {value.upper() for value in _PROGRAMME_CODE.findall(text)}


def retrieve_uet(query, bm25, dense, *, year=None, topic=None, top_k=8):
    if bm25.items != dense.items:
        raise ValueError("UET indexes were built from different evidence")
    by_id = {
        item["chunk_id"]: item
        for item in dense.items
        if (topic is None or item["metadata"]["topic"] == topic)
        and (
            item["metadata"]["status"] == "official"
            or (year is not None and topic == "hsa_exam"
                and item["metadata"]["status"] == "provisional")
        )
    }
    if year is None:
        year = max((item["metadata"]["admission_year"] for item in by_id.values()), default=None)
    codes = programme_codes(query, topic)
    eligible = {
        key for key, item in by_id.items()
        if item["metadata"]["admission_year"] == year
        and (not codes or codes.intersection(programme_codes(item["content"], topic)))
    }
    if not eligible:
        return []
    ranking = reciprocal_rank_fusion([
        bm25.search(query, top_k, eligible_ids=eligible),
        dense.search(query, top_k, eligible_ids=eligible),
    ], top_k=top_k)
    return [by_id[key] for key, _ in ranking]
