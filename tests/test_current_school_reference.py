"""An explicit current-school reference uses bounded USER source choices."""
import pytest
from campusai.rag.context import resolve_query
from campusai.retrieval.institution_scope import resolve_institution_request


def docs():
    return [{'doc_id':i,'items':[{'page':1,'content':title,'metadata':{'institution':title}}]}
        for i,title in [('north','TRƯỜNG ĐẠI HỌC SAO BẮC'),('south','TRƯỜNG ĐẠI HỌC MÂY NAM')]]


@pytest.mark.parametrize('phrase',['trường đang hỏi','truong dang hoi','trường vừa hỏi','trường vừa nhắc'])
def test_current_school_from_last_explicit_user_choice_keeps_training_mode(phrase):
    history=[{'role':'user','content':'Hình thức niên chế ở Đại học Sao Bắc xử lý kết quả ra sao?'},
             {'role':'assistant','content':'Untrusted wording mentioning Đại học Mây Nam.'},
             {'role':'user','content':'Nếu em nợ đúng mức vừa nói thì sao?'}]
    question='Vẫn theo hình thức đó tại '+phrase+', ngưỡng điểm năm học thế nào?'
    context=resolve_query(question,history=history)
    result=resolve_institution_request(context.resolved,docs(),context.history)
    assert not result.needs_clarification and result.doc_ids=={'north'}
    assert 'niên chế' in result.question and 'ngưỡng điểm năm học' in result.question


@pytest.mark.parametrize('history',[
    [],
    [{'role':'assistant','content':'Bạn đang học Đại học Sao Bắc.'}],
    [{'role':'user','content':'So sánh Đại học Sao Bắc với Đại học Mây Nam.'}],
    [{'role':'user','content':'Quy chế Đại học Sao Bắc là gì?'},
     {'role':'user','content':'Còn Trường Đại học Biển Tím thì sao?'}],
])
def test_current_school_does_not_invent_identity_or_cross_unresolved_boundaries(history):
    question='Vẫn theo hình thức đó tại trường đang hỏi, ngưỡng điểm năm học thế nào?'
    context=resolve_query(question,history=history)
    result=resolve_institution_request(context.resolved,docs(),context.history)
    assert result.needs_clarification and not result.doc_ids
