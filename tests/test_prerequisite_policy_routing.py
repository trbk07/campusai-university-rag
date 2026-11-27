"""Ordinary prerequisite eligibility must reach grounded document retrieval."""
import pytest
from campusai.rag.multi_hop import plan_request


def documents(*names):
    return [dict(doc_id=str(i),items=[dict(metadata={'source_name':name})])
            for i,name in enumerate(names or ('rules.pdf',))]


@pytest.mark.parametrize('question', [
    'Mới học xong môn tiên quyết nhưng chưa đạt thì đăng ký môn sau được chưa?',
    'Em chưa đạt học phần tiên quyết, em có được đăng ký học phần tiếp theo không?',
    'Đã học môn tiên quyết mà không đạt thì có thể học tiếp môn kế tiếp không?',
    'Chưa qua môn tiên quyết thì đăng ký môn sau được không?',
    'Chưa đậu môn tiên quyết thì được đăng ký học phần sau chưa?',
    'Moi hoc xong mon tien quyet nhung chua dat thi dang ky mon sau duoc chua?',
    'I completed the prerequisite course but have not passed. Can I register for the next course?',
    'Can I enroll in the subsequent course if I have not passed the prerequisite?',
])
def test_generic_policy_is_not_an_ambiguous_course_graph(question):
    plan=plan_request(question,documents())
    assert plan.kind=='single' and plan.problem is None


@pytest.mark.parametrize('question', [
    'Môn tiên quyết của CS241 là môn nào?',
    'Các môn tiên quyết là gì và môn sau có những tín chỉ nào?',
    'Liệt kê chuỗi môn tiên quyết liên tiếp để đăng ký môn sau.',
    'What are all prerequisite courses in the chain before the next course?',
    'Môn tiên quyết của Giải tích là gì, đăng ký môn sau như thế nào?',
    'Môn tiên quyết cho Giải tích có điều kiện gì để học môn sau?',
    'I have not passed the prerequisite course for Calculus. Can I register for the next course?',
    'I have not passed the prerequisite of Calculus. Can I register for the next course?',
])
def test_concrete_or_graph_lookups_keep_their_existing_route(question):
    plan=plan_request(question,documents())
    if 'CS241' in question:
        assert plan.kind=='single' and plan.problem is None  # Existing direct lookup.
    else:
        assert plan.problem=='prerequisite_subject_ambiguous'


def test_dependent_credit_lookup_still_requires_a_proved_course_bridge():
    plan=plan_request('Môn tiên quyết của CS241 có bao nhiêu tín chỉ?',documents())
    assert plan.kind=='prerequisite_lookup' and plan.target_code=='CS241'


def test_two_code_assertion_still_uses_relation_proof():
    plan=plan_request('Chứng minh CS140 là môn tiên quyết của CS241.',documents())
    assert plan.kind=='prerequisite_assertion' and plan.claimed_bridge=='CS140' and plan.target_code=='CS241'


def test_explicit_unavailable_source_is_not_ignored_for_a_policy():
    plan=plan_request('Theo absent.pdf, chưa đạt môn tiên quyết thì đăng ký môn sau được chưa?',documents())
    assert plan.problem=='source_not_in_selected_scope'


def test_multiple_source_prerequisite_ambiguity_is_not_silently_selected():
    plan=plan_request('Theo rules.pdf và other.pdf, chưa đạt môn tiên quyết thì đăng ký môn sau được chưa?',
                      documents('rules.pdf','other.pdf'))
    assert plan.problem=='prerequisite_subject_ambiguous'
