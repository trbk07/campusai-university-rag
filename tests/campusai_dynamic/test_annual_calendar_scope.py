"""Annual calendars must not be mistaken for individual-term durations."""
import pytest

from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.rag.presentation import missing_per_term_duration, aggregate_period_conflict
from campusai.retrieval.hybrid import RetrievalResult


VI = 'Một năm học có 02 học kỳ chính với tổng số tối thiểu 34 tuần lên lớp.'
EN = 'An academic year has 2 semesters with a total of at least 34 weeks.'


@pytest.mark.parametrize('question', [
    'Mỗi năm có bao nhiêu học kỳ chính và tối thiểu bao nhiêu tuần lên lớp?',
    'Hàng năm tổ chức mấy học kỳ chính, thời lượng bao nhiêu tuần?',
    'Trong một năm có bao nhiêu học kỳ, tổng cộng mấy tuần lên lớp?',
    'How many semesters and weeks are scheduled each year?',
    'How many weeks of teaching and semesters are there per year?',
])
def test_annual_calendar_does_not_require_an_individual_term_minimum(question):
    assert not missing_per_term_duration(question, '', [VI, EN])


@pytest.mark.parametrize('question', [
    'Một học kỳ chính kéo dài tối thiểu bao nhiêu tuần?',
    'Trong năm 2031, mỗi học kỳ chính có bao nhiêu tuần?',
    'Mỗi năm tổ chức học kỳ chính. Mỗi học kỳ kéo dài bao nhiêu tuần?',
    'How many weeks does each semester last?',
    'Each year has semesters. How many weeks does one semester last?',
])
def test_annual_evidence_still_cannot_answer_an_individual_term_query(question):
    assert missing_per_term_duration(question, '', [VI, EN])


@pytest.mark.parametrize('question', [
    'Mỗi năm có bao nhiêu học kỳ chính và tối thiểu bao nhiêu tuần lên lớp?',
    'Hàng năm có bao nhiêu tuần học, bao nhiêu học kỳ?',
])
def test_supported_annual_provider_answer_survives_full_grounding(question):
    class Model:
        def generate_json(self, *args, **kwargs):
            return dict(answer=VI, confidence='high', abstained=False,
                citations=[{'chunk_id':'calendar'}],
                claims=[{'claim_id':'calendar_fact','text':VI,'citation_ids':['calendar']}])
    row = RetrievalResult('calendar','owner',3,VI,'text',1.,'fixture',{'source_name':'calendar.pdf'})
    answer = GroundedAnswerGenerator(Model(),source_citations=True).answer(question,[row])
    assert not answer.abstained
    assert VI in answer.answer
    assert answer.citations[0].quote in row.content
    assert all(claim.status == 'supported' for claim in answer.claims)


def test_annual_question_does_not_license_mislabelled_semester_answer():
    assert aggregate_period_conflict('Mỗi học kỳ chính có ít nhất 34 tuần.', [VI])
