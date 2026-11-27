"""Accounting must retain missing/provider failures and require every source."""
import copy
import pytest

from scripts.release.score_unseen_holdout import score


def fixture():
    gold={'candidate':'frozen','review_kind':'test','source_aliases':{'a':'a'*64,'b':'b'*64},'cases':[
        {'id':'one','group':'CROSS','turns':[{'question':'Compare rules','source_groups':[
            {'doc':'a','fact':'a_rule'},{'doc':'b','fact':'b_rule'}]}]},
        {'id':'missing','group':'FACT','turns':[{'question':'Another rule','source_groups':[{'doc':'a','fact':'rule'}]}]}]}
    records=[{'case_id':'one','turn':1,'http_status':200,'request':{'question':'Compare rules'},
        'response':{'answer':{'answer':'Both rules','citations':[{'page':1}]}},
        'trace':{'events':[{'event':'pre_generation_retrieval','monotonic_ns':1,'results':[
            {'doc_id':'a'*64,'chunk_id':'a1','effective_rank':1},
            {'doc_id':'b'*64,'chunk_id':'b1','effective_rank':2}]},
            {'event':'generation_request','monotonic_ns':2}]}}]
    reviews=[{'case_id':'one','turn':1,'answer_correct':True,'semantic_citation':True,
        'critical_hallucinations':0,'citation_support':[True],'failure_stage':'','notes':'Reviewed','source_groups':[
            {'doc':'a','fact':'a_rule','doc_id':'a'*64,'support_sets':[['a1']]},
            {'doc':'b','fact':'b_rule','doc_id':'b'*64,'support_sets':[['b1']]}]},
        {'case_id':'missing','turn':1,'answer_correct':False,'semantic_citation':False,
        'critical_hallucinations':0,'citation_support':[],'failure_stage':'MISSING','notes':'Never observed','source_groups':[
            {'doc':'a','fact':'rule','doc_id':'a'*64,'support_sets':[]}]}]
    return gold,records,reviews


def test_missing_stays_in_denominator_and_cross_source_requires_both():
    rows,m=score(*fixture())
    assert m['answer_accuracy']['denominator']==2 and m['answer_accuracy']['correct']==1
    assert m['recall']['1']['correct']==0 and m['recall']['3']['correct']==1
    assert m['recall']['5']['denominator']==2
    assert m['conditional_generation_accuracy']['denominator']==1
    assert m['semantic_citation_coverage']['denominator']==2
    assert rows[1]['final_answer'] is None


@pytest.mark.parametrize('bad',['provider_error','missing_pass','citation_without_binding','unobserved_chunk','duplicate','changed_fact','rank','late_retrieval'])
def test_cannot_inflate_score_with_invalid_receipts(bad):
    gold,records,reviews=copy.deepcopy(fixture())
    if bad=='provider_error':records[0]['response']['provider_status']={'error_code':'provider_unavailable'}
    if bad=='missing_pass':reviews[1]['answer_correct']=True
    if bad=='citation_without_binding':records[0]['response']['answer']['citations']=[]
    if bad=='unobserved_chunk':reviews[0]['source_groups'][0]['support_sets']=[['invented']]
    if bad=='duplicate':records.append(records[0])
    if bad=='changed_fact':reviews[0]['source_groups'][0]['fact']='different'
    if bad=='rank':records[0]['trace']['events'][0]['results'][1]['effective_rank']=5
    if bad=='late_retrieval':records[0]['trace']['events'][0]['monotonic_ns']=3
    with pytest.raises(ValueError):score(gold,records,reviews)
