"""Preserve degree intent through source routing and bounded rule lookup."""
import pytest
from campusai.retrieval.institution_scope import resolve_institution_request, folded
from campusai.retrieval.bm25_index import BM25Index
from campusai.retrieval.hybrid import HybridRetriever, RetrievalResult
from campusai.rag.regulation_facts import deterministic_regulation_fact, regulation_request


LABEL = 'ĐẠI HỌC LAM HẢI'
UNDERGRAD = ('Đăng ký học tập chương trình đại học.\n'
    'Sinh viên không thuộc diện cảnh báo học tập được đăng ký tối đa 21 TC và tối thiểu 7 TC trong học kỳ chính.')
MASTER = ('Đăng ký học tập chương trình thạc sĩ.\n'
    'Học viên được đăng ký tối đa 17 TC trong mỗi học kỳ và không vượt quá 39 TC trong một năm học.')


def document():
    return {'doc_id': 'school', 'items': [
        {'chunk_id': 'undergrad', 'doc_id':'school', 'page':2, 'content_type':'text', 'content':UNDERGRAD,
         'metadata': {'institution': LABEL, 'document_type':'regulation', 'section_path':'Đăng ký học tập chương trình đại học'}},
        {'chunk_id': 'master', 'doc_id':'school', 'page':8, 'content_type':'text', 'content':MASTER,
         'metadata': {'institution': LABEL, 'document_type':'regulation', 'section_path':'Đăng ký học tập chương trình thạc sĩ'}}]}


@pytest.mark.parametrize('spelling', ['cao học', 'cao hoc', 'CAO HỌC'])
def test_source_alias_replacement_preserves_complete_degree(spelling):
    question = f'Em {spelling} Lam Hải đăng kí 19 tín kì chính được không?'
    docs = [document()]
    result = resolve_institution_request(question, docs)
    assert result.doc_ids == {'school'} and not result.needs_clarification
    assert 'cao hoc' in folded(result.question)


@pytest.mark.parametrize('degree', ['cao học', 'cao hoc', 'thạc sỹ', 'ThS', 'sau đại học', 'postgraduate', 'PhD', 'MBA'])
def test_advanced_degree_never_uses_unqualified_undergraduate_shortcut(degree):
    question = f'Em học {degree} kỳ chính đăng ký tối đa bao nhiêu tín chỉ?'
    row = document()['items'][0]
    evidence = RetrievalResult(row['chunk_id'], row['doc_id'], row['page'], row['content'], 'text', 1., 'test', row['metadata'])
    assert regulation_request(question) is None
    assert deterministic_regulation_fact(question, [evidence], 'vi') is None


def test_postgraduate_query_can_retrieve_master_rule_without_undergraduate_fast_path(tmp_path):
    docs=[document()]
    BM25Index(docs[0]['items']).save(tmp_path/'school'/'bm25.json')
    question='Em cao học Lam Hải kỳ chính đăng ký tối đa bao nhiêu tín chỉ?'
    scoped=resolve_institution_request(question,docs)
    query=scoped.question
    results=HybridRetriever(tmp_path).search(query,['school'],mode='hybrid_rrf')
    assert results[0].chunk_id=='master'
    assert deterministic_regulation_fact(scoped.question,results,'vi') is None


@pytest.mark.parametrize('question', [
    'Kỳ chính đăng ký tối đa bao nhiêu tín chỉ?',
    'So sánh giới hạn tín chỉ thạc sĩ và cử nhân trong kỳ chính?',
    'Tuyển sinh cao học cần điều kiện gì?',
])
def test_degree_filter_does_not_assume_scope_for_other_or_comparison_queries(question):
    from campusai.retrieval.degree_scope import registration_degree_records
    records = {r['chunk_id']: r for r in document()['items']}
    assert registration_degree_records(question, records) == records


def test_absent_master_rule_does_not_borrow_undergraduate_chapter(tmp_path):
    BM25Index(document()['items'][:1]).save(tmp_path/'school'/'bm25.json')
    assert not HybridRetriever(tmp_path).search('Cao học đăng ký tối đa bao nhiêu tín chỉ kỳ chính?',
                                               ['school'],mode='bm25')


def test_unscoped_general_rules_remain_eligible():
    from campusai.retrieval.degree_scope import registration_degree_records
    records = {'general': {'content':'Người học phải đăng ký tín chỉ trước học kỳ.'},
        'entry': {'content':'Người học có bằng cử nhân cần hoàn thành bổ sung trước khi đăng ký.'},
        'undergrad': document()['items'][0], 'master': document()['items'][1]}
    selected = registration_degree_records('Cao học đăng ký tối đa bao nhiêu tín chỉ?', records)
    assert set(selected) == {'general', 'entry', 'master'}


@pytest.mark.parametrize('question', ['Master programme registration credit limits?', 'Doctoral programme registration credit limits?'])
def test_english_registration_headings_preserve_degree_owner(question):
    from campusai.retrieval.degree_scope import registration_degree_records
    records = {name:{'content':f'Registration rules for the {name} programme. Maximum credits per semester: 17.'}
               for name in ['bachelor','master','doctoral']}
    expected = 'master' if question.startswith('Master') else 'doctoral'
    assert set(registration_degree_records(question, records)) == {expected}


def test_credit_abbreviation_proves_a_limit_but_curriculum_total_does_not():
    from campusai.retrieval.source_scope import unsupported_source_reason
    question = 'Học kỳ tối đa bao nhiêu tín chỉ?'
    assert unsupported_source_reason(question, {'a':document()['items'][1]}) is None
    assert unsupported_source_reason(question, {'a':{'content':'Học kỳ 1: 17 TC; học kỳ 2: 16 TC.'}}) == 'semester_credit_constraint_not_in_selected_sources'


@pytest.mark.parametrize('question', [
    'Em cao học kỳ chính đăng ký 19 tín được không?',
    'Em cao học kì chính đăng kí 19 tín đc ko?',
    'Cao học mỗi kỳ đăng ký tối đa bao nhiêu tín chỉ?',
])
def test_colloquial_registration_field_retrieval_keeps_master_chapter(question):
    from campusai.rag.source_windows import registration_evidence
    results = registration_evidence(question, [document()])
    assert [r.chunk_id for r in results] == ['master']
    assert results[0].content == MASTER


def test_credit_count_in_an_unrelated_fee_question_does_not_select_registration_limit():
    from campusai.rag.source_windows import registration_evidence
    assert not registration_evidence('Cao học 19 tín phải đóng học phí bao nhiêu?', [document()])



def test_printed_registration_heading_qualifies_without_legacy_section_path():
    from campusai.rag.source_windows import registration_evidence
    doc=document()
    for row in doc['items']:
        row['metadata'].pop('section_path')
    results=registration_evidence('Cao học đăng kí 19 tín kì chính được không?', [doc])
    assert [r.chunk_id for r in results] == ['master']
