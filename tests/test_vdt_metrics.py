import pytest

from scripts.evaluation.metrics import complete_recall,rank_scores,summarize


def row(identity,correct,**changes):
    return dict(id=identity,answer_correct=correct,answerable=True,retrieval_verified=True,
        required_units=['rule','exception'],ranked_support=[dict(units=['rule','exception'])],
        citations=[],refused_or_unusable=False,latency_seconds=1.,group='FACT',
        conversation_id=identity,hallucination=False,critical_hallucination=False,**changes)


def test_cross_source_partial_hit_is_not_complete_recall():
    support=[dict(units=['school_a']),dict(units=['school_a']),dict(units=[]),dict(units=['school_b'])]
    assert not complete_recall(['school_a','school_b'],support,3)
    assert complete_recall(['school_a','school_b'],support,5)


def test_provider_failure_remains_in_answer_and_rejection_denominators():
    rows=[row('answered',True),row('provider_error',False)]
    rows[1].update(refused_or_unusable=True,latency_seconds=30.)
    result=summarize(rows)
    assert result['answer_accuracy']['percent']==50
    assert result['false_rejection_rate']['percent']==50
    assert result['latency']['p95_seconds']==30
    assert result['conditional_generation_accuracy']['percent']==50


def test_missing_rank_observation_is_not_inferred_from_final_citations():
    rows=[row('known',True),row('unknown_ranking',True)]
    rows[1].update(retrieval_verified=False,citations=[dict(correct=True)])
    result=summarize(rows)
    assert result['recall_at_k']['5']==dict(correct=1,total=2,unknown=1,status='NOT_VERIFIED',percent=None)
    assert result['semantic_citation_precision']['percent']==100


def test_unknown_answer_and_zero_citations_never_become_verified_success():
    result=summarize([row('ungraded',None)])
    assert result['answer_accuracy']['status']=='NOT_VERIFIED'
    assert result['semantic_citation_precision']['status']=='NOT_VERIFIED'


def test_whole_multiturn_requires_every_turn_to_pass():
    rows=[row('turn1',True),row('turn2',False),row('other',True)]
    rows[0]['conversation_id']=rows[1]['conversation_id']='session'
    result=summarize(rows)
    assert result['whole_multiturn_accuracy']['percent']==0
    assert result['answer_accuracy']['correct']==2


def test_duplicate_retrieved_chunk_does_not_gain_extra_relevance_credit():
    result=rank_scores(['partial','partial','irrelevant'],{'partial':1,'complete':2,'irrelevant':0})
    assert result['reciprocal_rank_at_k']==1
    assert result['ndcg_at_k']==pytest.approx(1/(3+1/1.584962500721156))


def test_unjudged_chunk_is_not_silently_assigned_irrelevant():
    with pytest.raises(ValueError,match='unjudged_retrieved_chunk'):
        rank_scores(['not_reviewed'],{'other':0})


def test_nearest_rank_p95_keeps_all_observed_timings():
    rows=[row(str(i),True) for i in range(20)];rows[-1]['latency_seconds']=100.
    result=summarize(rows)
    assert result['latency']['p95_seconds']==1.


def test_unreviewed_hallucinations_and_coverage_are_not_reported_as_zero_error():
    record=row('not_reviewed',True);record['hallucination']=None
    result=summarize([record])
    assert result['hallucination']['status']=='NOT_VERIFIED'
    assert result['complete_cited_answer_coverage']['status']=='NOT_VERIFIED'


def test_string_judgments_cannot_be_counted_as_verified_non_failures():
    record=row('malformed',True);record['refused_or_unusable']='N'
    with pytest.raises(ValueError,match='review_judgment_must_be_boolean_or_unknown'):
        summarize([record])


def test_unknown_retrieval_membership_prevents_a_verified_conditional_score():
    rows=[row('known',True),row('unknown',False)]
    rows[1]['retrieval_verified']=False
    result=summarize(rows)
    assert result['conditional_generation_accuracy']['status']=='NOT_VERIFIED'
    assert result['conditional_generation_accuracy']['percent'] is None
    assert result['conditional_generation_accuracy']['known_eligible_subset']['percent']==100
