"""Literal grading scales distinguish ranges; they do not excuse conflicts."""
import pytest
from campusai.rag.policies import has_conflicting_numeric_evidence
from campusai.retrieval.hybrid import RetrievalResult


def result(content,doc='one',chunk='one'):
    return RetrievalResult(doc_id=doc,chunk_id=chunk,content=content,score=1.0,
        page=1,retriever='fixture',content_type='text',metadata={'page':1,'page_range':[1,1]})


def test_two_explicit_grading_scales_do_not_conflict_on_same_classification():
    text='Theo thang điểm 4:\nTừ 2,1 đến cận 2,7: Trung bình;\nTheo thang điểm 10:\nTừ 5,2 đến cận 7,1: Trung bình;'
    assert not has_conflicting_numeric_evidence([result(text)],'Điểm trung bình năm học 0,9 bị xử lý thế nào?')


@pytest.mark.parametrize('text',[
    'Theo thang điểm 4:\nTừ 2,1 đến cận 2,7: Trung bình;\nTừ 2,2 đến cận 2,8: Trung bình;',
    'Từ 2,1 đến cận 2,7: Trung bình;\nTừ 2,2 đến cận 2,8: Trung bình;',
    'Theo thang điểm 4:\nTừ 2,1 đến cận 2,7: Trung bình;\nTheo thang điểm 4:\nTừ 2,2 đến cận 2,8: Trung bình;',
    'Theo thang điểm 4:\nSinh viên phải học tối thiểu 12 tín chỉ.\nTheo thang điểm 10:\nSinh viên phải học tối thiểu 15 tín chỉ.',
])
def test_actual_conflicts_stay_blocked_despite_scale_labels(text):
    assert has_conflicting_numeric_evidence([result(text)],'Điểm trung bình và số tín chỉ cần bao nhiêu?')
