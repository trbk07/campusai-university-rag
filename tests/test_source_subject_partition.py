"""Different comparison arms must not impose each other's subject gates."""
import pytest

from campusai.retrieval.bm25_index import BM25Index
from campusai.retrieval.hybrid import HybridRetriever
from campusai.rag.grounding import GroundedAnswer,GroundedAnswerGenerator
from campusai.rag.service import CampusAIQueryService


LABELS=['TRƯỜNG ĐẠI HỌC SÔNG BIẾC','TRƯỜNG ĐẠI HỌC RỪNG SỚM',
        'TRƯỜNG ĐẠI HỌC ĐỒI XA','TRƯỜNG ĐẠI HỌC HỒ TRẮNG']
BODIES=[
    'Lịch thi công bố tối thiểu năm tuần trước kỳ thi. Đổi lịch thi do Trưởng phòng Đào tạo phê duyệt.',
    'Kế hoạch học kỳ công bố trước chín tuần. Phương pháp đánh giá đồ án phải được Hiệu trưởng phê duyệt.',
    'Học bổng được công bố vào đầu học kỳ.',
    'Hồ sơ bảo lưu cần có xác nhận của cố vấn.',
]

def documents(count=2):
    return [dict(doc_id=f'd{i}',items=[dict(chunk_id=f'row{i}',doc_id=f'd{i}',page=2,
        content=label+'\n'+body,content_type='text',metadata={'institution':label,'document_type':'regulation'})])
        for i,(label,body) in enumerate(zip(LABELS[:count],BODIES[:count]))]


@pytest.mark.parametrize('question', [
    f'So sánh mốc công bố lịch thi ở {LABELS[0]} với mốc công bố kế hoạch học kỳ ở {LABELS[1]}. Hai mốc trước sự kiện nào?',
    f'Ở {LABELS[0]} ai phê duyệt đổi lịch thi, còn ở {LABELS[1]} ai phê duyệt phương pháp đánh giá đồ án?',
])
def test_actual_service_retrieves_each_different_subject_without_cross_imposing_gates(tmp_path,question):
    for doc in documents():BM25Index(doc['items']).save(tmp_path/doc['doc_id']/'bm25.json')
    # An unselected index must never supply a missing arm.
    BM25Index([dict(chunk_id='hidden',doc_id='hidden',page=1,content='Lịch thi ngày 18/09 lúc 10:45.',
        content_type='text',metadata={})]).save(tmp_path/'hidden/bm25.json')
    class Capture(GroundedAnswerGenerator):
        def __init__(self):super().__init__(None);self.calls=[]
        def answer(self,question,results,language='vi',**kwargs):
            self.calls.append((question,results))
            return GroundedAnswer('No provider.',(), 'low',True,reason='no_retrieval_evidence')
    generator=Capture()
    service=CampusAIQueryService(HybridRetriever(tmp_path),generator,confirm_institution_scope=True,context_candidates=8)
    try:
        service.ask(question,doc_ids=['d0','d1'],authorized_doc_ids=['d0','d1'],mode='hybrid')
        assert len(generator.calls)==1
        full,rows=generator.calls[0]
        assert 'lịch thi' in full and ('kế hoạch học kỳ' in full or 'đánh giá đồ án' in full)
        assert {r.doc_id for r in rows[:2]}=={'d0','d1'}
        assert all(r.doc_id in {'d0','d1'} for r in rows)
        assert [r.rank for r in rows]==list(range(1,len(rows)+1))
    finally:service.close()


@pytest.mark.parametrize('count',[2,3,4])
def test_partition_uses_any_number_of_source_derived_institutions(count):
    from campusai.retrieval.query_roles import institution_subject_queries
    arms=[f'Ở {label}, {body}' for label,body in zip(LABELS,BODIES)][:count]
    result=institution_subject_queries('; '.join(arms),documents(count))
    assert set(result)=={f'd{i}' for i in range(count)}
    for i,arm in enumerate(arms):assert result[f'd{i}']==arm


@pytest.mark.parametrize('question', [
    f'So sánh học bổng của {LABELS[0]} và {LABELS[1]}?',
    f'Ở {LABELS[0]} và {LABELS[1]}, lịch thi công bố trước bao lâu?',
    f'{LABELS[0]} với {LABELS[1]} có gì khác?',
    f'Ở {LABELS[0]} lịch thi và khi thay đổi lịch, và ở {LABELS[1]} học bổng thế nào?',
    f'Ở {LABELS[0]} lịch thi; ở TRƯỜNG ĐẠI HỌC CHƯA TẢI học bổng?',
])
def test_shared_ambiguous_or_unselected_institution_keeps_original_query(question):
    from campusai.retrieval.query_roles import institution_subject_queries
    assert institution_subject_queries(question,documents())=={}


def test_source_name_containing_conjunction_is_not_split():
    from campusai.retrieval.query_roles import institution_subject_queries
    docs=documents()
    label='TRƯỜNG ĐẠI HỌC NGHỆ THUẬT VÀ THIẾT KẾ'
    docs[0]['items'][0]['metadata']['institution']=label
    docs[0]['items'][0]['content']=label+'\n'+BODIES[0]
    query=f'Ở {label} ai phê duyệt đổi lịch thi, còn ở {LABELS[1]} ai duyệt đánh giá đồ án?'
    result=institution_subject_queries(query,docs)
    assert set(result)=={'d0','d1'} and label in result['d0']
    assert 'đánh giá đồ án' not in result['d0'] and 'lịch thi' not in result['d1']


def test_shared_owner_with_multiple_versions_is_not_misread_as_two_schools():
    from campusai.retrieval.query_roles import institution_subject_queries
    docs=documents(1)
    second=dict(doc_id='another-version',items=[{**docs[0]['items'][0],'doc_id':'another-version','chunk_id':'version'}])
    assert institution_subject_queries(f'Ở {LABELS[0]} lịch thi và kế hoạch học kỳ ra sao?',docs+[second])=={}


@pytest.mark.parametrize('connector',['còn ở','trong khi ở','whereas at','while at'])
def test_explicit_different_subjects_preserve_each_arm_text(connector):
    from campusai.retrieval.query_roles import institution_subject_queries
    query=f'Ở {LABELS[0]} ai duyệt lịch thi, {connector} {LABELS[1]} kế hoạch học kỳ ra sao?'
    result=institution_subject_queries(query,documents())
    assert set(result)=={'d0','d1'}
    assert 'lịch thi' in result['d0'] and 'kế hoạch học kỳ' not in result['d0']
    assert 'kế hoạch học kỳ' in result['d1'] and 'lịch thi' not in result['d1']


def test_unknown_third_school_still_blocks_service_before_generation(tmp_path):
    for doc in documents():BM25Index(doc['items']).save(tmp_path/doc['doc_id']/'bm25.json')
    class Forbidden(GroundedAnswerGenerator):
        def __init__(self):super().__init__(None)
        def answer(self,*args,**kwargs):pytest.fail('Unresolved institution must not reach generation')
    service=CampusAIQueryService(HybridRetriever(tmp_path),Forbidden(),confirm_institution_scope=True,context_candidates=8)
    try:
        answer=service.ask(f'So sánh lịch thi ở {LABELS[0]}, kế hoạch học kỳ ở {LABELS[1]} '
            'và học phí ở TRƯỜNG ĐẠI HỌC CHƯA TẢI?',doc_ids=['d0','d1'],mode='hybrid')
        assert answer.abstained
    finally:service.close()


def test_real_personal_appointment_still_needs_a_calendar_in_its_own_arm():
    from campusai.retrieval.query_roles import institution_subject_queries
    from campusai.retrieval.source_scope import unsupported_source_reason
    query=f'Ở {LABELS[0]} lịch thi môn này ngày nào, còn ở {LABELS[1]} kế hoạch học kỳ công bố trước bao lâu?'
    result=institution_subject_queries(query,documents())
    assert set(result)=={'d0','d1'}
    assert unsupported_source_reason(result['d0'],{'row':documents()[0]['items'][0]})=='exam_schedule_not_in_selected_sources'
    assert unsupported_source_reason(result['d1'],{'row':documents()[1]['items'][0]}) is None
