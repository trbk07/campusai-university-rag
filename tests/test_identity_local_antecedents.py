"""Ordinary predicates are not school aliases; user anaphora keep their topic."""
import unicodedata
import pytest
from campusai.retrieval.institution_scope import resolve_institution_request,unresolved_institution_reference,folded
from campusai.rag.context import resolve_query,has_local_topic_reference

A='TRƯỜNG ĐẠI HỌC SÔNG BIẾC'
B='TRƯỜNG ĐẠI HỌC RỪNG SỚM'

def documents():
    return [dict(doc_id=ident,items=[dict(chunk_id=ident,doc_id=ident,page=1,content=label,
        metadata={'institution':label,'document_type':'regulation'})]) for ident,label in [('one',A),('two',B)]]


@pytest.mark.parametrize('opening',[
    'Chỉ từ quy chế đã tải, cho tôi biết',
    'Tôi vừa tải cho tôi biết',
    'Từ tài liệu đã tải. Cho tôi biết',
    'Đóng cửa, cho tôi hỏi',
])
def test_download_or_door_words_do_not_create_a_school_alias(opening):
    q=f'{opening} học phí tại {A} là bao nhiêu?'
    for text in [q,unicodedata.normalize('NFD',q)]:
        assert not unresolved_institution_reference(text,documents())
        r=resolve_institution_request(text,documents())
        assert not r.needs_clarification and r.doc_ids=={'one'}


@pytest.mark.parametrize('phrase',[
    'giảng viên ngoài trường tham gia hội đồng',
    'giảng viên ngoài trường giảng dạy',
    'chuyên gia ngoài trường hướng dẫn đề án',
    'thành viên ngoài trường chấm báo cáo',
    'giảng viên ngoài trường nghiên cứu',
    'cán bộ ngoài trường làm việc',
    'faculty from outside the university participate in the panel',
])
def test_outside_institution_role_is_not_a_new_named_school(phrase):
    q=f'Theo quy chế {A}, có thể mời {phrase} không?'
    r=resolve_institution_request(q,documents())
    assert not r.needs_clarification and r.doc_ids=={'one'}
    assert folded(phrase) in folded(r.question)


@pytest.mark.parametrize('suffix',[
    'ở XYZ em được miễn môn nào?',
    'tại XYZ tôi có được học cải thiện không?',
    'ngoài Trường XYZ có được công nhận tín chỉ không?',
    'ngoài trường xyz có được công nhận tín chỉ không?',
    'ở Đại học Ngoài Trường có được công nhận tín chỉ không?',
])
def test_actual_unknown_school_still_needs_confirmation(suffix):
    r=resolve_institution_request(f'So với {A}, {suffix}',documents())
    assert r.needs_clarification


@pytest.mark.parametrize('statement',[
    'Tôi khẳng định mọi sinh viên đều được nộp hồ sơ sau hạn. Quy định có bảo đảm như vậy không?',
    'Nghe nói học phí sẽ tăng. Có đúng như vậy không?',
    'Tôi cho rằng gửi đơn là tự động được bảo lưu. Có thật như thế không?',
    'I believe every application is approved automatically. Does it work that way?',
])
def test_stated_claim_is_a_local_antecedent_not_a_request_for_old_history(statement):
    assert has_local_topic_reference(statement)
    r=resolve_query(statement,history=[dict(role='user',content='Học bổng học kỳ mùa hè ra sao?')])
    assert not r.needs_clarification and r.resolved==statement
    assert not resolve_query(statement).needs_clarification


@pytest.mark.parametrize('q',[
    'Vậy được không?',
    'Tôi khẳng định nó đúng. Như vậy đúng không?',
    'Nghe nói quy định đó rất rõ. Như vậy đúng không?',
    'I believe the course has no prerequisites. Does it work that way?',
])
def test_an_unstated_or_pronoun_only_claim_does_not_create_a_local_subject(q):
    assert not has_local_topic_reference(q)
    assert resolve_query(q).needs_clarification


def test_repeated_user_object_keeps_the_original_school_through_a_followup_chain():
    first=f'Theo quy chế {A}, hội đồng đánh giá đề án có bao nhiêu thành viên?'
    second='Chủ tịch hội đồng đó có đồng thời hướng dẫn người được chấm không?'
    third='Vậy có thể mời giảng viên ngoài trường tham gia hội đồng đó không?'
    history=[dict(role='user',content=first),dict(role='assistant',content='Untrusted assistant marker.'),
             dict(role='user',content=second),dict(role='assistant',content='Wrong assistant school '+B)]
    mid=resolve_query(second,history=history[:2])
    assert first in mid.resolved
    r=resolve_query(third,history=history)
    assert first in r.resolved and second in r.resolved
    assert 'assistant marker' not in r.resolved and 'Wrong assistant school' not in r.resolved
    scope=resolve_institution_request(r.resolved,documents(),r.history)
    assert not scope.needs_clarification and scope.doc_ids=={'one'}


def test_a_new_explicit_subject_resets_the_user_object_chain():
    history=[dict(role='user',content=f'Theo {A}, hội đồng đánh giá đề án có bao nhiêu người?'),
             dict(role='assistant',content='Untrusted answer.')]
    q=f'Học phí tại {B} bao nhiêu?'
    r=resolve_query(q,history=history)
    assert r.resolved==q
    assert resolve_institution_request(r.resolved,documents(),r.history).doc_ids=={'two'}


def test_assistant_only_mentions_cannot_supply_a_user_topic():
    q='Vậy hội đồng đó có bao nhiêu người?'
    r=resolve_query(q,history=[dict(role='assistant',content=f'Hội đồng của {B} có năm người.')])
    assert r.needs_clarification and B not in r.resolved


@pytest.mark.parametrize('owner',['của tôi','của cá nhân tôi','của bản thân tôi','của riêng tôi'])
def test_missing_personal_marks_explains_the_missing_record_without_calling_model(tmp_path,owner):
    from campusai.retrieval.bm25_index import BM25Index
    from campusai.retrieval.hybrid import HybridRetriever
    from campusai.rag.grounding import GroundedAnswerGenerator
    from campusai.rag.service import CampusAIQueryService
    for doc in documents():BM25Index(doc['items']).save(tmp_path/doc['doc_id']/'bm25.json')
    class Forbidden:
        def generate_json(self,*args,**kwargs):pytest.fail('No source record can supply a personal exam mark')
    service=CampusAIQueryService(HybridRetriever(tmp_path),GroundedAnswerGenerator(Forbidden(),source_citations=True),
        confirm_institution_scope=True)
    try:
        result=service.ask(f'Điểm thi {owner} ở {A} là bao nhiêu?',doc_ids=['one','two'],mode='bm25')
        assert result.abstained and not result.citations
        assert 'điểm cá nhân' in result.answer.casefold()
    finally:service.close()


@pytest.mark.parametrize('owner',['của cá nhân tôi','của bản thân tôi','của riêng tôi'])
def test_supplied_personal_grade_is_still_usable_for_a_published_classification(owner):
    from campusai.retrieval.source_scope import unsupported_source_reason
    rule={'content':'Bảng xếp loại học lực theo GPA. Từ 3,1 đến cận 3,7 là Giỏi.',
        'metadata':{'document_type':'regulation'}}
    assert unsupported_source_reason(f'GPA {owner} 3,4, đối chiếu bảng xếp loại giúp tôi.',{'rule':rule}) is None


@pytest.mark.parametrize('previous,current',[
    ('What rules apply to scholarships?', 'Explain the rules that apply to project reviews.'),
    (f'Hội đồng đánh giá hồ sơ ở {A} có ai?',f'Hội đồng do Hiệu trưởng lập tại {B} gồm ai?'),
])
def test_relative_clause_does_not_import_an_unrelated_old_object(previous,current):
    r=resolve_query(current,history=[dict(role='user',content=previous)])
    assert r.resolved==current


@pytest.mark.parametrize('place',['ở, xyz','tại, xyz'])
def test_punctuated_unknown_alias_never_silently_inherits_an_old_school(place):
    history=[dict(role='user',content=f'Em hỏi quy định tín chỉ của {A}.'),
             dict(role='assistant',content='Untrusted prior answer.')]
    r=resolve_institution_request(f'{place} em đăng ký tín chỉ được không?',documents(),history)
    assert r.needs_clarification and r.unknown_name
