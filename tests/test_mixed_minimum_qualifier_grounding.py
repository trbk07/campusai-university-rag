"""Recognize printed mixed-accent lower bounds without inventing operators."""
import copy,json
from dataclasses import fields
from pathlib import Path
import pytest
from campusai.rag.claims import Claim,align_claims
from campusai.rag.evidence import EvidenceRegistry
from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.retrieval.hybrid import RetrievalResult


def row(text,**metadata):
    return RetrievalResult('rule','manual',3,text,'text',1.,'fixture',{'source_name':'rules.pdf',**metadata})


def aligned(text,claim='Cần hoàn thành ít nhất 7 tín chỉ.',**metadata):
    return align_claims([Claim('requirement',claim,citation_ids=('rule',))],EvidenceRegistry([row(text,**metadata)]),{})[0]


@pytest.mark.parametrize('phrase',['ít nhất','it nhất','ít nhat','it nhat','tối thiểu','toi thiểu','tối thieu','toi thieu'])
def test_canonical_and_ascii_words_can_mix_without_changing_the_operator(phrase):
    text=f'Cần hoàn thành {phrase} 7 tín chỉ.'
    assert aligned(text).status=='supported'


@pytest.mark.parametrize('phrase',['ít nhát','it nhật','tối thiếu','tỏi thiểu'])
def test_other_accented_words_are_not_silently_normalized_into_a_minimum(phrase):
    assert aligned(f'Cần hoàn thành {phrase} 7 tín chỉ.').status!='supported'


@pytest.mark.parametrize('source,claim',[
    ('Cần hoàn thành it nhất 8 tín chỉ.','Cần hoàn thành ít nhất 7 tín chỉ.'),
    ('Cần hoàn thành it nhất 7 tín chỉ.','Cần hoàn thành không quá 7 tín chỉ.'),
    ('Cần hoàn thành không quá 7 tín chỉ.','Cần hoàn thành ít nhất 7 tín chỉ.'),
    ('Cần hoàn thành it nhất 7 tín chỉ.','Cần hoàn thành đúng 7 tín chỉ.'),
])
def test_changed_values_flipped_bounds_and_invented_exactness_still_fail(source,claim):
    assert aligned(source,claim).status!='supported'


@pytest.mark.parametrize('phrase',['ít nhất','it nhất','minimum'])
def test_metadata_cannot_supply_a_missing_source_operator(phrase):
    assert aligned('Cần hoàn thành 7 tín chỉ.',program=phrase).status!='supported'


def test_other_cited_metadata_cannot_supply_the_operator_during_evidence_combination():
    rows=[row('Cần hoàn thành 7 tín chỉ.'),RetrievalResult('other','manual',4,'Thủ tục hoàn thành được công bố.',
        'text',1.,'fixture',{'program':'minimum'})]
    claim=Claim('requirement','Cần hoàn thành ít nhất 7 tín chỉ.',citation_ids=('rule','other'))
    assert align_claims([claim],EvidenceRegistry(rows),{})[0].status!='supported'


@pytest.mark.parametrize('operator',['không quá','đúng'])
def test_other_bound_types_cannot_be_invented_by_metadata(operator):
    assert aligned('Cần hoàn thành 7 tín chỉ.',f'Cần hoàn thành {operator} 7 tín chỉ.',program=operator).status!='supported'


@pytest.mark.parametrize('operator',['không quá','đúng'])
def test_the_same_other_operator_printed_in_the_source_remains_supported(operator):
    text=f'Cần hoàn thành {operator} 7 tín chỉ.'
    assert aligned(text,text).status=='supported'


@pytest.mark.parametrize('phrase',['it\nnhất','i\u0301t nha\u0302\u0301t'])
def test_source_line_wraps_and_decomposed_unicode_do_not_rewrite_the_rule(phrase):
    assert aligned(f'Cần hoàn thành {phrase} 7 tín chỉ.').status=='supported'


def test_words_in_separate_sentences_cannot_create_a_minimum_phrase():
    assert aligned('Cần hoàn thành it. Nhất 7 tín chỉ.').status!='supported'


def test_saved_real_draft_with_a_mixed_accent_quote_is_not_falsely_rejected():
    path=Path(__file__).resolve().parents[1]/'evaluation/campusai-development-hutech-udn-20261119/native/trace.jsonl'
    record=next(r for r in map(json.loads,path.read_text(encoding='utf8').splitlines()) if r['case_id']=='H04')
    pre=next(e for e in record['trace']['events'] if e['event']=='pre_generation_retrieval')
    draft=next(e['payload'] for e in record['trace']['events'] if e['event']=='provider_draft')
    keys={f.name for f in fields(RetrievalResult)}
    rows=[RetrievalResult(**{k:v for k,v in r.items() if k in keys}) for r in pre['results']]
    class Saved:
        def generate_json(self,*args,**kwargs):return copy.deepcopy(draft)
    answer=GroundedAnswerGenerator(Saved(),source_citations=True,compact_citation_ids=True,
        repair_invalid_answers=False,max_context_chars=8000,balanced_context=True).answer(pre['question'],rows)
    assert not answer.abstained and answer.answer==draft['answer']
    assert all(c.status=='supported' for c in answer.claims)
    assert any('it nhất 02 học ky chính' in c.quote for c in answer.citations)
