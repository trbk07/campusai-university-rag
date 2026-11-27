import copy
import hashlib

import pytest

from scripts.evaluation.score_saved_bank import score


def inputs():
    chunk=dict(chunk_id='source_chunk',doc_id='source',page=1,content='The deadline is seven days.')
    records=[dict(id='one',turn=1,conversation_id='fresh',elapsed_seconds=1.,
        request=dict(question='What is the deadline?'),response=dict(answer=dict(answer='Service unavailable',citations=[])),
        events=[dict(event='pre_generation_retrieval',results=[chunk])])]
    questions=[dict(id='one',turn=1,conversation_id='fresh',question='What is the deadline?')]
    gold=[dict(id='one',answerable=True,group='FACT',reference_answer='Seven days.')]
    reviews=[dict(id='one',answer_correct=False,answerable=True,group='FACT',conversation_id='fresh',
        retrieval_verified=True,required_units=['deadline'],ranked_support=[dict(chunk_id='source_chunk',units=['deadline'],
            content_sha256=hashlib.sha256(chunk['content'].encode()).hexdigest())],
        citations=[],refused_or_unusable=True)]
    return records,questions,gold,reviews


def test_saved_final_is_not_passed_because_http_or_retrieval_succeeded():
    metrics,rows=score(*inputs())
    assert metrics['answer_accuracy']['percent']==0
    assert metrics['recall_at_k']['5']['percent']==100
    assert metrics['conditional_generation_accuracy']['percent']==0
    assert rows[0]['ActualFinalAnswer']=='Service unavailable'
    assert rows[0]['ExpectedAnswer']=='Seven days.'


def test_a_changed_question_cannot_be_scored_as_the_original_turn():
    records,questions,gold,reviews=inputs();records[0]['request']['question']='A different question'
    with pytest.raises(ValueError,match='question_or_session_changed'):score(records,questions,gold,reviews)


def test_historical_evidence_arrays_cannot_replace_pre_generation_rank():
    records,questions,gold,reviews=inputs();records[0]['events']=[]
    records[0]['trace']=dict(retrieval_after_answer_not_rank_evidence=[dict(chunk_id='source_chunk')])
    with pytest.raises(ValueError,match='reviewed_rank_order_mismatch'):score(records,questions,gold,reviews)


def test_reversed_rank_labels_cannot_be_applied_to_a_different_order():
    records,questions,gold,reviews=inputs()
    second=copy.deepcopy(records[0]['events'][0]['results'][0]);second['chunk_id']='another'
    records[0]['events'][0]['results'].insert(0,second)
    reviews[0]['ranked_support'].append(dict(chunk_id='another',units=[]))
    with pytest.raises(ValueError,match='reviewed_rank_order_mismatch'):score(records,questions,gold,reviews)


def test_citation_scores_must_match_actual_emitted_citations():
    records,questions,gold,reviews=inputs();reviews[0]['citations']=[dict(correct=True)]
    with pytest.raises(ValueError,match='citation_review_count_mismatch'):score(records,questions,gold,reviews)


def test_missing_observation_cannot_be_labeled_as_verified_no_retrieval():
    records,questions,gold,reviews=inputs();records[0]['events']=[]
    reviews[0]['ranked_support']=[]
    with pytest.raises(ValueError,match='missing_pre_generation_rank_evidence'):score(records,questions,gold,reviews)


def test_an_old_chunk_id_cannot_reuse_a_witness_after_content_changed():
    records,questions,gold,reviews=inputs()
    records[0]['events'][0]['results'][0]['content']='The unrelated tuition clause.'
    with pytest.raises(ValueError,match='reviewed_witness_content_changed'):score(records,questions,gold,reviews)
