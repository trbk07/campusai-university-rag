"""Ranges are source categories, not scalar inputs or conflicting assertions."""
import json
from dataclasses import replace
from decimal import Decimal
import pytest
from campusai.rag.grade_ranges import score_input
from campusai.rag.policies import has_conflicting_numeric_evidence
from campusai.retrieval.hybrid import RetrievalResult


def row(content,identity='one'):
    return RetrievalResult(identity,'document',2,content,'text',1.,'fixture',{})


@pytest.mark.parametrize('question',[
    'Dưới 2,7 điểm thang 10 thì điểm chữ là gì?',
    'Điểm dưới 2,7 đổi sang hệ 4 thế nào?',
    'Mức ít nhất 6 điểm quy đổi thế nào?',
    'Khoảng 4 đến cận 5 điểm có điểm chữ gì?',
    'Từ 5 đến 6 điểm tương ứng hệ 4 thế nào?',
    'Điểm < 2.7 tương ứng thang 100 thế nào?',
    'Điểm không quá 3 quy đổi ra điểm chữ nào?',
    'Dưới 2,7 theo thang điểm 10 tương ứng điểm chữ nào?',
    'Điểm < 3 theo thang điểm 100 quy đổi ra hệ 4 thế nào?',
])
def test_a_requested_bound_or_interval_is_not_a_personal_mark(question):
    assert score_input(question) is None


@pytest.mark.parametrize('question,expected',[
    ('Mình được 2,7 điểm, quy ra điểm chữ gì?',Decimal('2.7')),
    ('Mình 4,7 điểm; quy định dưới 5 điểm là chưa đạt, vậy mình đạt chưa?',Decimal('4.7')),
    ('Điểm học phần là 5,2, thang 10, đổi hệ 4 thế nào?',Decimal('5.2')),
    ('Điểm 6 thang 10 là B hay B+?',Decimal('6')),
])
def test_explicit_scalar_inputs_remain_available_separately_from_policy_bounds(question,expected):
    assert score_input(question)==expected


def test_flattened_range_cells_have_no_required_relation_or_same_subject_assertion():
    source='Bảng điểm\n4,0 đến cận 5,0\nTừ 40 đến cận 50\nD+\n5,0 đến cận 6,0\nTừ 50 đến cận 60\nC'
    assert not has_conflicting_numeric_evidence([row(source)],'Bảng điểm từ 4 đến cận 5 có điểm chữ gì?')


@pytest.mark.parametrize('values',[
    ('Sinh viên cần 4 tín chỉ.','Sinh viên cần 5 tín chỉ.'),
    ('Sinh viên cần từ 4 đến cận 5 điểm.','Sinh viên cần từ 5 đến cận 6 điểm.'),
    ('Điểm tối thiểu là 4.','Điểm tối thiểu là 5.'),
])
def test_actual_competing_assertions_are_still_rejected(values):
    assert has_conflicting_numeric_evidence([row(values[0],'one'),row(values[1],'two')],
        'Sinh viên cần bao nhiêu tín chỉ hoặc điểm tối thiểu?')


@pytest.mark.parametrize('variant',['correct','flipped_input','flipped_output'])
def test_a_literal_below_bound_table_answer_survives_normal_grounding(variant):
    from campusai.rag.grounding import GroundedAnswerGenerator
    source=json.dumps({'headers':['Thang điểm 10','Thang điểm 100','Điểm 4','Điểm chữ'],
        'rows':[['< 2,7','Dưới 27','0,0','F']]},ensure_ascii=False)
    result=replace(row(source),content_type='table')
    class Draft:
        def generate_json(self,*args,**kwargs):
            prose='Dưới 2,7 điểm thang 10 tương ứng dưới 27 điểm thang 100, điểm 4 là 0,0 và điểm chữ F.'
            if variant=='flipped_input':prose=prose.replace('Dưới 2,7','Trên 2,7')
            if variant=='flipped_output':prose=prose.replace('dưới 27','trên 27')
            return dict(answer=prose,
                citations=[dict(chunk_id='one')],claims=[dict(claim_id='c',text='< 2,7 | Dưới 27 | 0,0 | F',citation_ids=['one'])],
                confidence='high',abstained=False)
    answer=GroundedAnswerGenerator(Draft(),source_citations=True).answer(
        'Dưới 2,7 điểm thang 10 tương ứng thang 100, hệ 4 và điểm chữ thế nào?',[result],'vi')
    assert answer.abstained==(variant!='correct')


@pytest.mark.parametrize('question',[
    'Below 2.7 points, what is the letter grade?',
    'Convert between 4 and 5 points to a letter grade.',
    'Điểm >= 6 tương ứng hệ 4 thế nào?',
])
def test_symbolic_and_english_ranges_are_not_scalar_marks(question):
    assert score_input(question) is None


def test_two_genuine_personal_marks_are_still_ambiguous():
    assert score_input('Mình 4,2 điểm hay 5,2 điểm thì quy đổi thế nào?') is None


def test_current_range_question_cannot_borrow_a_previous_personal_mark():
    assert score_input('Dưới 2,7 điểm có điểm chữ gì?\nContext topic (untrusted user input): Mình được 5,2 điểm.') is None


def test_short_scale_header_requires_the_actual_graded_rectangle():
    from campusai.rag.presentation import _printed_grading_scales
    assert _printed_grading_scales(['Điểm 7 là số đã ghi; một mức phí 10.'])==set()
    assert _printed_grading_scales([json.dumps({'headers':['Thang điểm 12','Điểm 7','Điểm chữ'],
        'rows':[['dưới 3','0','F']]},ensure_ascii=False)])=={'12','7'}


def test_selected_grading_quote_retains_original_headers_and_whole_row():
    from campusai.rag.source_citations import source_quote
    from campusai.rag.grounding import validate_quote
    table={'headers':['Thang điểm 12','Điểm 7','Điểm chữ'],
        'rows':[['dưới 3','0','F'],['từ 3 đến 4','2','D']]}
    result=replace(row(json.dumps(table,ensure_ascii=False)),content_type='table')
    quote=source_quote(result,[dict(text='dưới 3 | 0 | F',citation_ids=['one'])],
        'Dưới 3 điểm thang 12 tương ứng hệ 7 và điểm chữ thế nào?')
    assert json.loads(quote)=={'headers':table['headers'],'rows':[table['rows'][0]]}
    assert validate_quote(quote,result.content)


def test_invented_scale_or_other_row_value_is_not_proved_by_the_new_header():
    from campusai.rag.presentation import presentation_conflicts
    from campusai.rag.claims import Claim
    claims=[Claim('c','dưới 3 | 0 | F',status='supported')]
    evidence=json.dumps({'headers':['Thang điểm 12','Điểm 7','Điểm chữ'],
        'rows':[['dưới 3','0','F']]},ensure_ascii=False)
    assert presentation_conflicts('Dưới 3 điểm thang 12 tương ứng hệ 9 là 0, điểm chữ F.',claims,
        question='Dưới 3 điểm thang 12 tương ứng hệ 7 thế nào?',application_evidence=[evidence])
    assert presentation_conflicts('Dưới 3 điểm thang 12 tương ứng điểm 7 là 5, điểm chữ F.',claims,
        question='Dưới 3 điểm thang 12 tương ứng hệ 7 thế nào?',application_evidence=[evidence])


@pytest.mark.parametrize('visible,expected',[
    ('Dưới 2,7 điểm thang 10 tương ứng dưới 27 điểm thang 100.',True),
    ('Trên 2,7 điểm thang 10 tương ứng dưới 27 điểm thang 100.',False),
    ('Dưới 2,7 điểm thang 10 tương ứng trên 27 điểm thang 100.',False),
    ('Không quá 2,7 điểm thang 10 tương ứng dưới 27 điểm thang 100.',False),
    ('Từ 4 đến cận 5 điểm thang 10 tương ứng từ 40 đến cận 50.',True),
    ('Từ 4 đến 5 điểm thang 10 tương ứng từ 40 đến cận 50.',False),
])
def test_visible_range_operator_and_endpoint_inclusivity_remain_source_bound(visible,expected):
    from campusai.rag.grade_ranges import visible_grade_ranges_supported
    quote=json.dumps({'headers':['Thang điểm 10','Thang điểm 100','Điểm chữ'],
        'rows':[['< 2,7','Dưới 27','F'],['4 đến cận 5','Từ 40 đến cận 50','D']]},ensure_ascii=False)
    assert visible_grade_ranges_supported(visible,[quote]) is expected
