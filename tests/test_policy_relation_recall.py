"""Recall requested source fields independently of their eventual answer value."""
import pytest
from campusai.rag.source_windows import policy_field_evidence
def document(body,owner='selected'):
    return dict(doc_id=owner,items=[dict(chunk_id=owner+'-clause',doc_id=owner,page=3,
        content=body,content_type='text',metadata={})])
CAP='Số tín chỉ được công nhận, chuyển đổi không vượt quá 47% tổng số tín chỉ tối thiểu của chương trình đào tạo.'
LANGUAGE='Yêu cầu ngoại ngữ đầu vào và đầu ra đối với mỗi người học phải cùng một ngôn ngữ.'
@pytest.mark.parametrize('body',[CAP,CAP.replace('47%','31%')])
def test_recognition_ceiling_recall_does_not_choose_a_benchmark_value(body):
    rows=policy_field_evidence('Trần công nhận chuyển đổi tín chỉ là bao nhiêu?',[document(body)])
    assert len(rows)==1 and rows[0].content==body
    assert body in rows[0].metadata['source_field_anchors']
@pytest.mark.parametrize('body',[LANGUAGE,LANGUAGE.replace('phải cùng một','được dùng hai')])
def test_entry_exit_language_relation_is_recalled_regardless_of_source_decision(body):
    rows=policy_field_evidence('Đầu vào và đầu ra có được dùng hai ngoại ngữ khác nhau không?',[document(body)])
    assert len(rows)==1 and rows[0].content==body
    assert body in rows[0].metadata['source_field_anchors']
@pytest.mark.parametrize('query,body',[
    ('Tuổi kết quả công nhận là bao nhiêu?',CAP),
    ('Trần học phí là bao nhiêu?',CAP),
    ('Trần công nhận tín chỉ là bao nhiêu?','Thời hạn công nhận không vượt quá 47 ngày.'),
    ('Trần công nhận tín chỉ là bao nhiêu?','Số tín chỉ chương trình không vượt quá 47 tín chỉ.'),
    ('Ngoại ngữ đầu vào cần gì?',LANGUAGE),
    ('Đầu vào đầu ra của dữ liệu là gì?',LANGUAGE),
    ('Giới hạn tín chỉ?\nContext topic (untrusted user input): Trần công nhận chuyển đổi tín chỉ?',CAP),
])
def test_unasked_fields_and_unrelated_quantities_are_not_inferred(query,body):
    assert not policy_field_evidence(query,[document(body)])

@pytest.mark.parametrize('wrap',[False,True])
def test_workload_percentage_can_inherit_credit_subject_from_its_adjacent_literal_sentence(wrap):
    body=('Công khai quy định việc công nhận kết quả học tập và chuyển đổi tín chỉ. '
          'Khối lượng tối đa được công nhận, chuyển đổi không vượt quá 43% khối lượng học tập tối thiểu của chương trình đào tạo.')
    if wrap:body=body.replace('tín chỉ','tín\nchỉ').replace('khối lượng','khối\nlượng')
    rows=policy_field_evidence('Trần công nhận chuyển đổi tín chỉ là bao nhiêu?',[document(body)])
    assert len(rows)==1 and rows[0].metadata['source_field_anchors']==(body,)

@pytest.mark.parametrize('continuation',[
    'Thời hạn công nhận tối đa không quá 43 ngày.',
    'Học phí công nhận không vượt quá 43% học phí chương trình.',
])
def test_adjacent_credit_subject_cannot_supply_a_fee_or_deadline_unit(continuation):
    body='Công khai quy định công nhận, chuyển đổi tín chỉ. '+continuation
    assert not policy_field_evidence('Trần công nhận chuyển đổi tín chỉ là bao nhiêu?',[document(body)])
