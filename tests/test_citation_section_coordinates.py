"""Published clause coordinates must follow the actual cited source passage."""
import pytest
from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.retrieval.hybrid import RetrievalResult

ARTICLE='Điều 9. Quản lý học phần'
FACT='Kết quả học phần nhiệm ý được ghi vào bảng điểm nhưng không tính vào điểm trung bình tích lũy.'


def answer(body,*,path=None,texts=None,kind='text',extra_metadata=None,require_answer=True):
    row=RetrievalResult('row','owner',3,body,kind,1.,'fixture',{'source_name':'rules.pdf',
        'heading_path':[ARTICLE,'3. Khái niệm'] if path is None else path,
        'page_range':[3,3],**(extra_metadata or {})})
    texts=texts or [FACT]
    class Draft:
        def generate_json(self,*args,**kwargs):
            return dict(answer=' '.join(texts),confidence='high',abstained=False,
                citations=[dict(chunk_id='row')],claims=[dict(claim_id=str(i),text=t,citation_ids=['row']) for i,t in enumerate(texts)])
    result=GroundedAnswerGenerator(Draft(),source_citations=True,repair_invalid_answers=False).answer('Quy định trong PDF là gì?',[row])
    if require_answer:assert not result.abstained
    return result


@pytest.mark.parametrize('marker',['4.','4)','4...','7.','12.'])
def test_a_later_literal_clause_replaces_stale_chunk_heading(marker):
    body=ARTICLE+'\n3. Khái niệm\nCác khái niệm chung.\n'+marker+'\n'+FACT
    result=answer(body)
    assert result.citations[0].section_path==ARTICLE+' > '+marker
    assert result.answer==FACT


def test_an_already_correct_literal_heading_remains_lossless():
    path=[ARTICLE,'4. Học phần nhiệm ý']
    result=answer(ARTICLE+'\n4. Học phần nhiệm ý\n'+FACT,path=path)
    assert result.citations[0].section_path==' > '.join(path)


def test_two_claims_in_different_clauses_keep_only_the_common_article():
    second='Hồ sơ đăng ký được nộp tại Khoa.'
    body=ARTICLE+'\n3. Khái niệm\nThông tin chung.\n4.\n'+FACT+'\n5.\n'+second
    result=answer(body,texts=[FACT,second])
    assert result.citations[0].section_path==ARTICLE


def test_a_number_inside_a_sentence_does_not_create_a_clause():
    body=ARTICLE+'\n3. Khái niệm\nCó 4.5 năm trong ví dụ tham khảo.\n'+FACT
    result=answer(body)
    assert result.citations[0].section_path==ARTICLE+' > 3. Khái niệm'


def test_grid_row_indexes_cannot_become_legal_clause_coordinates():
    body=ARTICLE+'\n3. Khái niệm\n1 | 17 Nhóm A\n2. | 29 Nhóm B\n'+FACT
    result=answer(body)
    assert result.citations[0].section_path==ARTICLE+' > 3. Khái niệm'


def test_unscoped_legacy_prose_does_not_gain_an_invented_article():
    result=answer('Thông tin chung.\n4.\n'+FACT,path=['Giới thiệu'])
    assert result.citations[0].section_path=='Giới thiệu'


def test_a_new_literal_article_overrides_a_stale_article_label():
    later='Điều 10. Học liệu'
    result=answer(ARTICLE+'\n3. Khái niệm\nThông tin chung.\n'+later+'\n2.\n'+FACT)
    assert result.citations[0].section_path==later+' > 2.'


def test_a_decimal_marker_is_not_a_simple_clause_number():
    result=answer(ARTICLE+'\n3. Khái niệm\n4.5 Các ví dụ về học tập.\n'+FACT)
    assert result.citations[0].section_path==ARTICLE+' > 3. Khái niệm'

def test_a_continuation_without_new_source_coordinates_keeps_its_known_parent():
    result=answer(FACT)
    assert result.citations[0].section_path==ARTICLE+' > 3. Khái niệm'

def test_bound_full_page_context_can_prove_a_clause_lost_at_a_chunk_boundary():
    import hashlib
    proof=dict(doc_id='owner',chunk_id='row',content_sha256=hashlib.sha256(FACT.encode()).hexdigest(),
               pages=[dict(page=3,text='4.\n'+FACT),dict(page=4,text='Thông tin tiếp theo.')])
    result=answer(FACT,extra_metadata={'page_range':[3,4],'citation_page_windows':proof})
    assert result.citations[0].section_path==ARTICLE+' > 4.'

def test_whitespace_differences_in_page_context_cannot_move_the_claim_to_another_clause():
    import hashlib
    body='3. Khái niệm\nNội dung chung.\n4.\n'+FACT
    proof=dict(doc_id='owner',chunk_id='row',content_sha256=hashlib.sha256(body.encode()).hexdigest(),
               pages=[dict(page=3,text='3.   Khái niệm\n\nNội dung chung.\n4.\n\n'+FACT),
                      dict(page=4,text='Thông tin tiếp theo.')])
    result=answer(body,extra_metadata={'page_range':[3,4],'citation_page_windows':proof})
    assert result.citations[0].section_path==ARTICLE+' > 4.'

@pytest.mark.parametrize('invalid',['doc_id','chunk_id','content_sha256','page_order'])
def test_invalid_page_proof_cannot_supply_a_new_coordinate(invalid):
    import hashlib
    proof=dict(doc_id='owner',chunk_id='row',content_sha256=hashlib.sha256(FACT.encode()).hexdigest(),
               pages=[dict(page=3,text='4.\n'+FACT),dict(page=4,text='Tiếp theo.')])
    if invalid=='page_order':proof['pages'].reverse()
    else:proof[invalid]='invalid'
    result=answer(FACT,extra_metadata={'page_range':[3,4],'citation_page_windows':proof},require_answer=False)
    assert result.abstained and not result.citations

def test_table_row_numbers_do_not_replace_existing_section_metadata():
    import json
    body=json.dumps(dict(headers=['Field','Value'],rows=[['Alpha','17']]),ensure_ascii=False)
    result=answer(body,texts=['Alpha 17'],kind='table')
    assert result.citations[0].section_path==ARTICLE+' > 3. Khái niệm'

def test_a_correct_broad_article_coordinate_is_not_unnecessarily_rewritten():
    result=answer(ARTICLE+'\n4.\n'+FACT,path=[ARTICLE])
    assert result.citations[0].section_path==ARTICLE

def test_missing_metadata_can_use_an_explicit_literal_article_and_clause():
    result=answer(ARTICLE+'\n4.\n'+FACT,path=[])
    assert result.citations[0].section_path==ARTICLE+' > 4.'
