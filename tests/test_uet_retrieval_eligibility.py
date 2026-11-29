"""Generic counterexamples for dev-observed eligibility loss, without bank IDs."""
from campusai.retrieval.uet import retrieve_uet
import pytest


def item(identity, topic, content, year=2026, status='official'):
    return dict(chunk_id=identity, content=content, metadata=dict(
        topic=topic, admission_year=year, status=status))


class Ranker:
    def __init__(self, records, expected):
        self.items, self.expected = records, expected

    def search(self, query, top_k, *, eligible_ids):
        assert eligible_ids == self.expected
        return [(identity, 1.) for identity in sorted(eligible_ids)][:top_k]


def test_topic_hint_cannot_exclude_other_official_evidence_in_the_requested_year():
    records = [item('sat', 'methods', 'SAT validity 2 years'),
               item('quota', 'programmes', 'Number of places'),
               item('older', 'methods', 'SAT validity', year=2025),
               item('draft', 'methods', 'Unconfirmed', status='provisional')]
    index = Ranker(records, {'sat', 'quota'})
    result = retrieve_uet('SAT áp dụng các ngành nào năm 2026?', index, index,
                          year=2026, topic='programmes')
    assert {r['chunk_id'] for r in result} == {'sat', 'quota'}


@pytest.mark.parametrize('topic', ['entry_threshold', 'programmes', None])
def test_shared_conditions_survive_code_filter_while_other_programme_rows_do_not(topic):
    records = [item('target', 'entry_threshold', 'CN42: 20 points'),
               item('other', 'entry_threshold', 'CN43: 25 points'),
               item('condition', 'entry_threshold', 'All thresholds use the same score scale.'),
               item('procedure', 'applications', 'General applicant health and eligibility.')]
    for row in records[:3]:
        row['metadata']['topic'] = topic or 'entry_threshold'
    expected = {'target', 'condition'} if topic else {'target', 'condition', 'procedure'}
    index = Ranker(records, expected)
    result = retrieve_uet('Ngưỡng CN42 năm 2026', index, index, year=2026, topic=topic)
    assert {r['chunk_id'] for r in result} == index.expected


def test_unspecified_season_uses_latest_official_year_for_requested_topic():
    records = [item('tuition', 'tuition', 'Published annual fee', year=2025),
               item('quota', 'programmes', 'Number of places', year=2026)]
    index = Ranker(records, {'tuition'})
    assert retrieve_uet('Học phí', index, index, topic='tuition') == [records[0]]
