import pytest
from campusai.retrieval.institution_scope import institution_headers,requested_institution_documents,unresolved_institution_reference
from campusai.rag.context import resolve_query


A='TRƯỜNG ĐẠI HỌC SÔNG MÂY'
B='TRƯỜNG ĐẠI HỌC ĐỒI SÁNG'


def documents(expansion='Giáo dục công dân',suffix='cụ thể là công tác kiểm tra'):
    return [dict(doc_id=ident,items=[dict(chunk_id=ident,doc_id=ident,page=1,
        content=label+'\nCác học phần '+expansion+' và hoạt động khác.',metadata={'institution':label,'document_type':'regulation'})])
        for ident,label in [('one',A),('two',B+' '+suffix)]]


@pytest.mark.parametrize('suffix',['cụ thể là công tác kiểm tra','cu the la hoat dong dao tao','specifically academic administration','namely examination procedures'])
def test_source_predicate_is_not_part_of_an_institution_name_or_alias(suffix):
    docs=documents(suffix=suffix)
    profiles=institution_headers(docs[1]['items'])
    assert profiles=={'truong dai hoc doi sang'}
    assert requested_institution_documents(f'Theo {A}, yêu cầu cụ thể cần làm rõ lúc nào?',docs)=={'one'}


@pytest.mark.parametrize('locator',[
    'học kỳ I, II và III','học kỳ VII và VIII','chương IV, V và VI',
    'semesters II, III and IV','sections IX and XI',
])
def test_typed_roman_locator_does_not_name_another_institution(locator):
    q=f'Theo {A}, các yêu cầu của {locator} là gì?'
    assert not unresolved_institution_reference(q,documents())
    assert requested_institution_documents(q,documents())=={'one'}


@pytest.mark.parametrize('question',[
    'So sánh Sông Mây và III về tín chỉ.',
    'Tại trường III yêu cầu tín chỉ như thế nào?',
    'Ở XYZ em được đăng ký bao nhiêu tín chỉ?',
])
def test_a_school_named_by_the_user_still_needs_identity_confirmation(question):
    assert unresolved_institution_reference(question,documents())


@pytest.mark.parametrize('expansion,abbreviation',[
    ('Giáo dục công dân','GDCD'),('Giáo dục thẩm mỹ','GDTM'),('Kỹ năng thực hành','KNTH'),
])
def test_counted_academic_acronym_is_proved_from_source_expansion(expansion,abbreviation):
    q=f'Theo {A}, có tính {abbreviation} và môn tự chọn vào tổng tín chỉ không?'
    assert not unresolved_institution_reference(q,documents(expansion))
    assert requested_institution_documents(q,documents(expansion))=={'one'}


def test_unexplained_counted_acronym_is_not_silently_accepted():
    q=f'Theo {A}, có tính ZZZQ và môn tự chọn vào tổng tín chỉ không?'
    assert unresolved_institution_reference(q,documents())=='ZZZQ'


def test_an_academic_expansion_does_not_disguise_an_explicit_school_reference():
    assert unresolved_institution_reference('Tại trường GDCD có giới hạn tín chỉ thế nào?',documents())=='GDCD'


@pytest.mark.parametrize('reference',['cùng chương trình ấy','chương trình đó','that same programme'])
def test_user_programme_antecedent_survives_without_any_assistant_answer(reference):
    previous=f'Theo {A}, ngành đào tạo giáo viên chính quy có thời gian chuẩn bao lâu?'
    q=f'Nếu {reference} tổ chức vừa làm vừa học thì thời gian tối thiểu là bao lâu?'
    result=resolve_query(q,history=[dict(role='user',content=previous)])
    assert previous in result.resolved and not result.needs_clarification


def test_a_programme_reference_without_user_antecedent_still_needs_clarification():
    assert resolve_query('Nếu cùng chương trình ấy tổ chức vừa làm vừa học thì thời gian là bao lâu?').needs_clarification


@pytest.mark.parametrize('name',['Trường Đại học Cụ Thể La','University of Specifically Sciences','Trường Đại học III'])
def test_literal_proper_institution_names_are_not_discarded_by_predicate_or_locator_grammar(name):
    docs=[dict(doc_id='named',items=[dict(page=1,content=name,metadata={'institution':name})])]
    assert institution_headers(docs[0]['items'])
    assert requested_institution_documents(f'Theo {name}, học kỳ III được học gì?',docs)=={'named'}


@pytest.mark.parametrize('prefix',['Ở trường','Tại trường','So sánh Sông Mây và'])
def test_derived_academic_initials_do_not_hide_an_independently_named_school(prefix):
    assert unresolved_institution_reference(prefix+' GDCD có giới hạn tín chỉ thế nào?',documents())=='GDCD'


def test_changed_source_expansion_does_not_reuse_a_stale_academic_classification():
    q=f'Theo {A}, có tính GDCD và môn tự chọn vào tổng tín chỉ không?'
    assert not unresolved_institution_reference(q,documents())
    assert unresolved_institution_reference(q,documents('Kỹ năng làm việc'))=='GDCD'
