"""Pre-fix regressions retained outside the frozen production candidate."""
import pytest
from campusai.rag.policies import has_conflicting_numeric_evidence
from campusai.retrieval.hybrid import RetrievalResult

def result(body):return RetrievalResult('scope','owner',7,body,'text',1.,'fixture',{})
QUESTION='Khối lượng chương trình và trần chuyển đổi tín chỉ là bao nhiêu?'

def test_distinct_programme_directions_are_not_the_same_numeric_assertion():
    body=('a) Chương trình theo định hướng nghiên cứu:\n'
          'Trong đó: kiến thức chung, cơ sở và chuyên ngành có khối lượng là 23-24 tín chỉ;\n'
          'b) Chương trình theo định hướng ứng dụng:\n'
          'Trong đó: kiến thức chung, cơ sở và chuyên ngành có khối lượng là 29-30 tín chỉ;')
    assert not has_conflicting_numeric_evidence([result(body)],QUESTION)

def test_same_programme_direction_conflict_must_still_block():
    body=('a) Chương trình theo định hướng nghiên cứu:\n'
          'Trong đó: kiến thức chung, cơ sở và chuyên ngành có khối lượng là 23-24 tín chỉ;\n'
          'Trong đó: kiến thức chung, cơ sở và chuyên ngành có khối lượng là 29-30 tín chỉ;')
    assert has_conflicting_numeric_evidence([result(body)],QUESTION)

def test_duplicate_assertions_are_not_a_conflict():
    body=('a) Chương trình theo định hướng nghiên cứu:\n'
          'Trong đó: kiến thức chung, cơ sở và chuyên ngành có khối lượng là 23-24 tín chỉ;\n'
          'Trong đó: kiến thức chung, cơ sở và chuyên ngành có khối lượng là 23-24 tín chỉ;')
    assert not has_conflicting_numeric_evidence([result(body)],QUESTION)

@pytest.mark.parametrize('headings',[
    ('a) Programme alpha:', 'b) Programme beta:'),
    ('a) Programme alpha:', 'c) Programme alpha:'),
    ('a) Programme alpha:', 'b) Programme beta 2028:'),
])
def test_only_explicit_distinct_number_free_parent_scopes_can_separate_assertions(headings):
    body=f'{headings[0]}\nTrong đó: khối lượng là 23 tín chỉ;\n{headings[1]}\nTrong đó: khối lượng là 29 tín chỉ;'
    assert has_conflicting_numeric_evidence([result(body)],QUESTION)==(headings!=('a) Programme alpha:', 'b) Programme beta:'))

def test_unscoped_duplicate_assertion_must_not_hide_behind_a_heading():
    rows=[result('a) Programme alpha:\nTrong đó: khối lượng là 23 tín chỉ;'),
          result('Trong đó: khối lượng là 29 tín chỉ;')]
    assert has_conflicting_numeric_evidence(rows,QUESTION)

def test_unrelated_independent_statement_does_not_inherit_a_list_heading():
    body='a) Programme alpha:\nHọc phí là 23 đồng.\nb) Programme beta:\nHọc phí là 29 đồng.'
    assert has_conflicting_numeric_evidence([result(body)],'Học phí bao nhiêu?')

def test_explicit_scope_stops_at_an_unrecognised_sibling():
    body='a) Programme alpha:\nTrong đó: khối lượng là 23 tín chỉ;\nb) Quy định mới có hiệu lực.\nTrong đó: khối lượng là 29 tín chỉ;'
    assert has_conflicting_numeric_evidence([result(body)],QUESTION)

def test_heading_can_own_a_literal_total_before_its_dependent_assertion():
    body='a) Programme alpha: 41 tín chỉ,\nTrong đó: khối lượng là 23 tín chỉ;\nb) Programme beta: 41 tín chỉ,\nTrong đó: khối lượng là 29 tín chỉ;'
    assert not has_conflicting_numeric_evidence([result(body)],QUESTION)

def test_conflicting_totals_for_identical_parent_are_not_exempt():
    body='a) Programme alpha: khối lượng là 41 tín chỉ,\nTrong đó: khối lượng là 23 tín chỉ;\na) Programme alpha: khối lượng là 42 tín chỉ,\nTrong đó: khối lượng là 23 tín chỉ;'
    assert has_conflicting_numeric_evidence([result(body)],QUESTION)

def test_parent_scope_cannot_cross_a_new_numbered_section():
    body='a) Programme alpha:\nTrong đó: khối lượng là 23 tín chỉ;\n2. Quy định khác.\nTrong đó: khối lượng là 29 tín chỉ;'
    assert has_conflicting_numeric_evidence([result(body)],QUESTION)

def test_heading_can_own_a_literal_total_before_its_dependent_assertion():
    body='a) Programme alpha: 41 tín chỉ,\nTrong đó: khối lượng là 23 tín chỉ;\nb) Programme beta: 41 tín chỉ,\nTrong đó: khối lượng là 29 tín chỉ;'
    assert not has_conflicting_numeric_evidence([result(body)],QUESTION)

def test_conflicting_totals_for_identical_parent_are_not_exempt():
    body='a) Programme alpha: khối lượng là 41 tín chỉ,\nTrong đó: khối lượng là 23 tín chỉ;\na) Programme alpha: khối lượng là 42 tín chỉ,\nTrong đó: khối lượng là 23 tín chỉ;'
    assert has_conflicting_numeric_evidence([result(body)],QUESTION)
