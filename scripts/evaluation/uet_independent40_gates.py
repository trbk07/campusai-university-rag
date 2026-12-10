"""Apply the proposed UET closeout rubric to normalized, reviewed observations.

This arithmetic layer does not authenticate reviews or certify a release.
The collection and review receipts must establish identity and provenance.
"""

from collections import Counter

from scripts.evaluation.metrics import summarize


def evaluate(rows):
    rows = list(rows)
    if Counter(row["group"] for row in rows) != {
        "source_required": 32, "boundary": 4, "conversation": 4,
    }:
        raise ValueError("unexpected_cohort_distribution")
    if sorted(Counter(row["conversation_id"] for row in rows).values()) != [4] * 10:
        raise ValueError("expected_ten_four_turn_conversations")

    outcomes = {"answered", "provider_error", "timeout", "unsent"}
    for row in rows:
        outcome = row["outcome"]
        if outcome not in outcomes or row["answerable"] is not (row["group"] == "source_required"):
            raise ValueError("invalid_observation_scope")
        if outcome != "answered" and (
            row["answer_correct"] is not False
            or row["cited_answer_complete"] is not False
        ):
            raise ValueError("unsent_or_failed_turn_cannot_earn_answer_credit")
        if outcome == "unsent" and (row["retrieval_verified"] or row["citations"]):
            raise ValueError("unsent_turn_cannot_have_delivery_evidence")
        if row["cited_answer_complete"] and (
            row["answer_correct"] is not True
            or not any(citation["correct"] is True for citation in row["citations"])
        ):
            raise ValueError("complete_cited_answer_requires_reviewed_support")
        if row["answer_correct"] is True and (
            row["refused_or_unusable"] is True or row["critical_hallucination"] is True
        ):
            raise ValueError("correct_answer_cannot_be_unusable_or_critically_wrong")

    result = summarize(rows)
    result["outcomes"] = dict(Counter(row["outcome"] for row in rows))
    accuracy = result["answer_accuracy"]
    recall = result["recall_at_k"]["5"]
    coverage = result["complete_cited_answer_coverage"]
    precision = result["semantic_citation_precision"]
    rejection = result["false_rejection_rate"]
    critical = result["critical_hallucination"]
    checks = {
        "answer_accuracy": accuracy["correct"] >= 36,
        "strict_recall_at_5": recall["correct"] >= 29,
        "complete_cited_answer_coverage": coverage["correct"] >= 29,
        "semantic_citation_precision": (
            precision["total"] > 0 and not precision["unknown"]
            and 100 * precision["correct"] >= 95 * precision["total"]
        ),
        "false_rejection_rate": rejection["correct"] + rejection["unknown"] <= 3,
        "critical_misinformation": critical["count"] == critical["unknown"] == 0,
    }
    result["numerical_checks"] = checks
    result["numerical_checks_met"] = all(checks.values())
    return result
