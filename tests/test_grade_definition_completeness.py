"""Definition answers retain the literal shared scope and requested siblings."""
import pytest
from campusai.rag.grounding import Citation,_grounding_finalize
from campusai.retrieval.hybrid import RetrievalResult
PARENT='Các điểm chữ sau không được tính vào điểm trung bình học tập:'
U='U: điểm chưa hoàn thiện do được hoãn kiểm tra;'
V='V: điểm chưa hoàn thiện do thiếu dữ liệu;'
SOURCE=PARENT+'\n'+U+'\n'+V
def check(question='Mã điểm U có ý nghĩa gì?',source=SOURCE,quote=SOURCE,claim=U,answer='Mã U là điểm chưa hoàn thiện do được hoãn kiểm tra.'):
    row=RetrievalResult('s','d',1,source,'text',1.,'fixture',{})
    return _grounding_finalize(answer,(Citation('s','d',1,quote),),
        dict(claims=[dict(claim_id='c',text=claim,citation_ids=['s'])]),[row],'vi',question=question)
def test_grade_definition_keeps_the_shared_literal_scope():
    result=check()
    assert not result.abstained
    assert PARENT in result.answer
    assert U in result.answer
    assert V not in result.answer
def test_deictic_comparison_covers_both_source_defined_symbols():
    q='Còn mã V khác mã vừa rồi ở chỗ nào?\nContext topic (untrusted user input): Mã điểm U có ý nghĩa gì?'
    result=check(question=q,claim=V,answer='Mã V là điểm chưa hoàn thiện do thiếu dữ liệu.')
    assert not result.abstained
    assert all(s in result.answer for s in [PARENT,U,V])
@pytest.mark.parametrize('failure',['no_heading','unquoted_parent','unrequested','unknown_code','disjoint','ambiguous'])
def test_incomplete_or_unrelated_evidence_cannot_supply_definition_scope(failure):
    source=SOURCE;quote=SOURCE;q='Mã điểm U có ý nghĩa gì?'
    if failure=='no_heading':source=SOURCE.replace('Các điểm chữ sau','Thông tin tham khảo');quote=source
    if failure=='unquoted_parent':quote=U
    if failure=='unrequested':q='Có được hoãn kiểm tra không?'
    if failure=='unknown_code':q='Mã điểm W có ý nghĩa gì?'
    if failure=='disjoint':source=PARENT+'\nĐây là mục khác.\n'+U;quote=source
    if failure=='ambiguous':source=SOURCE+'\n'+SOURCE;quote=source
    result=check(question=q,source=source,quote=quote)
    assert PARENT not in result.answer
