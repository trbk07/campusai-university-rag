import pytest
from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.retrieval.hybrid import RetrievalResult


TARGET='Phiếu đăng ký thiết bị'
OTHER='Phiếu điều chỉnh lịch thực hành'
QUESTION=TARGET+' có mã biểu mẫu nào?'
HEADER='Mã hiệu: PR.ADMIN.42\nQUY TRÌNH XỬ LÝ ĐỀ NGHỊ\nLần ban hành: 01'
FORM='FM.ADMIN.03/X.04'


def generate(body,code,claim,question=QUESTION,answer=None):
    class Draft:
        def generate_json(self,*args,**kwargs):
            return dict(answer=answer or TARGET+' có mã biểu mẫu là '+code+'.',confidence='high',abstained=False,
                citations=[dict(chunk_id='source')],claims=[dict(claim_id='identity',text=claim,citation_ids=['source'])])
    source=RetrievalResult('source','manual',2,body,'text',1.,'fixture',{})
    return GroundedAnswerGenerator(Draft(),source_citations=True,repair_invalid_answers=False).answer(question,[source],'vi')


def test_process_header_identifier_cannot_become_requested_form_identity():
    result=generate(HEADER,'PR.ADMIN.42','Mã hiệu: PR.ADMIN.42')
    assert result.abstained


def test_another_form_identifier_cannot_be_reassigned_to_requested_form():
    row=OTHER+': '+FORM
    body=HEADER+'\nDanh sách biểu mẫu:\n'+TARGET+': FM.ADMIN.03/X.09\n'+row
    result=generate(body,FORM,row)
    assert result.abstained


@pytest.mark.parametrize('separator',[': ',' có mã biểu mẫu là ','\nMã biểu mẫu: '])
def test_literal_form_owner_and_full_identifier_remain_answerable(separator):
    row=TARGET+separator+FORM
    result=generate(HEADER+'\nDanh sách biểu mẫu:\n'+row,FORM,row)
    assert not result.abstained and FORM in result.answer


def test_document_identity_question_can_still_use_its_process_header():
    result=generate(HEADER,'PR.ADMIN.42','Mã hiệu: PR.ADMIN.42',
        question='Quy trình này có mã hiệu nào?',answer='Quy trình có mã hiệu là PR.ADMIN.42.')
    assert not result.abstained


@pytest.mark.parametrize('owner',['Biên bản kiểm kê thiết bị','Sổ theo dõi thiết bị'])
def test_wrapped_register_or_record_owner_has_its_own_following_literal_identifier(owner):
    row=owner+'\n'+FORM+'\n7 năm sau tốt nghiệp'
    question='Chép mã biểu mẫu của '+owner.lower()+'.'
    result=generate('DANH SÁCH BIỂU MẪU\n'+row,FORM,row,question=question,
        answer=owner+' có mã biểu mẫu là '+FORM+'.')
    assert not result.abstained


@pytest.mark.parametrize('intervening',[OTHER,'QUY TRÌNH QUẢN LÝ'])
def test_wrapped_identifier_never_borrows_a_previous_form_across_another_owner(intervening):
    body=TARGET+'\n'+intervening+'\n'+FORM
    result=generate(body,FORM,FORM)
    assert result.abstained
