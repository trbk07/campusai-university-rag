import copy

import pytest

from scripts.evaluation.score_uet_ablation import score_mode


def inputs():
    row=dict(id='a',modes={'serving_hybrid8':dict(ranked_ids=['row','condition'],
        packed_ids=['row'],elapsed_seconds=.1)})
    review=dict(id='a',answerable=True,group='scores',required_units=['value','conditions'],
        judgments={'row':dict(grade=2,units=['value']), 'condition':dict(grade=2,units=['conditions'])})
    return [row], {'a':review}


def test_missing_condition_is_not_complete_recall_or_packing():
    scored=score_mode(*inputs(),'serving_hybrid8')
    assert scored['strict_recall_at_k']['1']==dict(passed=0,total=1)
    assert scored['strict_recall_at_k']['5']==dict(passed=1,total=1)
    assert scored['packed_complete']==dict(passed=0,total=1)


def test_partial_context_does_not_replace_required_condition():
    rows,reviews=inputs()
    reviews['a']['judgments']['condition']=dict(grade=1,units=[])
    scored=score_mode(rows,reviews,'serving_hybrid8')
    assert scored['strict_recall_at_k']['5']['passed']==0


def test_unjudged_output_cannot_silently_get_zero_relevance():
    rows,reviews=inputs()
    rows[0]['modes']['serving_hybrid8']['ranked_ids'].append('unreviewed')
    with pytest.raises(ValueError,match='unjudged_retrieved_chunk'):
        score_mode(rows,reviews,'serving_hybrid8')


def test_source_units_cannot_be_attached_to_partial_evidence():
    rows,reviews=inputs()
    reviews['a']['judgments']['condition']['grade']=1
    with pytest.raises(ValueError,match='invalid_source_witness_units'):
        score_mode(rows,reviews,'serving_hybrid8')


def test_absence_does_not_inflate_evidence_recall():
    rows,reviews=inputs()
    absent=copy.deepcopy(rows[0]);absent['id']='absent'
    rows.append(absent)
    reviews['absent']=dict(answerable=False,required_units=[],judgments={
        'row':dict(grade=0,units=[]),'condition':dict(grade=0,units=[])})
    scored=score_mode(rows,reviews,'serving_hybrid8')
    assert scored['answerable_turns']==1 and scored['timing']['observed']==2
