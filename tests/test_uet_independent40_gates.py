import pytest

from scripts.evaluation.uet_independent40_gates import evaluate


@pytest.fixture
def rows():
    result = []
    for index in range(40):
        source = index < 32
        result.append({
            "id": str(index),
            "group": "source_required" if source else "boundary" if index < 36 else "conversation",
            "conversation_id": str(index // 4),
            "outcome": "answered",
            "answerable": source,
            "retrieval_verified": source,
            "required_units": ["witness"] if source else [],
            "ranked_support": [{"units": ["witness"]}] if source else [],
            "answer_correct": True,
            "cited_answer_complete": source,
            "citations": [{"correct": True}] if source else [],
            "refused_or_unusable": False,
            "critical_hallucination": False,
            "hallucination": False,
            "latency_seconds": 0.1,
        })
    return result


def test_fixed_denominator_includes_unsent_and_provider_errors(rows):
    for row, outcome in zip(rows[32:36], ("unsent", "provider_error", "timeout", "timeout")):
        row.update(outcome=outcome, answer_correct=False)
    result = evaluate(rows)
    assert result["answer_accuracy"]["correct"] == 36
    assert result["answer_accuracy"]["total"] == 40
    assert result["outcomes"]["unsent"] == 1
    assert result["numerical_checks_met"]
    rows[36]["answer_correct"] = False
    assert not evaluate(rows)["numerical_checks"]["answer_accuracy"]


def test_citation_is_not_retrieval_or_answer_credit(rows):
    for row in rows[:4]:
        row["retrieval_verified"] = False
    assert not evaluate(rows)["numerical_checks"]["strict_recall_at_5"]
    rows[0]["answer_correct"] = False
    with pytest.raises(ValueError, match="requires_reviewed_support"):
        evaluate(rows)


def test_failed_turn_and_uncertain_citation_cannot_be_credited(rows):
    rows[0]["outcome"] = "timeout"
    with pytest.raises(ValueError, match="failed_turn_cannot_earn"):
        evaluate(rows)
    rows[0].update(outcome="answered", cited_answer_complete=False, citations=[{"correct": None}])
    assert not evaluate(rows)["numerical_checks"]["semantic_citation_precision"]


def test_exact_thresholds_and_critical_error(rows):
    for row in rows[:3]:
        row.update(ranked_support=[], answer_correct=False,
                   cited_answer_complete=False, refused_or_unusable=True)
    rows[0]["citations"] = [{"correct": False}]
    assert evaluate(rows)["numerical_checks_met"]
    rows[1]["citations"] = [{"correct": False}]
    rows[4].update(critical_hallucination=True, answer_correct=False, cited_answer_complete=False)
    rows[5].update(refused_or_unusable=True, answer_correct=False, cited_answer_complete=False)
    checks = evaluate(rows)["numerical_checks"]
    assert not checks["semantic_citation_precision"]
    assert not checks["critical_misinformation"]
    assert not checks["false_rejection_rate"]


def test_expanded_profile_preserves_fixed_denominators(rows):
    expanded = []
    for i in range(200):
        source = i < 160
        expanded.append({**rows[0 if source else 32], "id": str(i),
                         "conversation_id": f"solo-{i}" if i < 80 else f"multi-{(i - 80) // 4}",
                         "group": "source_required" if source else "boundary" if i < 180 else "conversation"})
    for row in expanded[:16]:
        row.update(answer_correct=False, cited_answer_complete=False, ranked_support=[], refused_or_unusable=True)
    for row in expanded[-4:]:
        row.update(outcome="unsent", answer_correct=False)
    result = evaluate(expanded, cohort="independent200")
    assert result["numerical_checks_met"]
    assert result["answer_accuracy"]["correct"] == 180
    assert result["recall_at_k"]["5"]["correct"] == 144
    assert result["outcomes"]["unsent"] == 4
    assert result["whole_multiturn_accuracy"]["total"] == 30
    expanded[16].update(answer_correct=False, cited_answer_complete=False, ranked_support=[],
                        refused_or_unusable=True)
    checks = evaluate(expanded, cohort="independent200")["numerical_checks"]
    assert not any(checks[name] for name in (
        "answer_accuracy", "strict_recall_at_5", "complete_cited_answer_coverage", "false_rejection_rate",
    ))
    with pytest.raises(ValueError, match="unexpected_cohort_distribution"):
        evaluate(expanded)
