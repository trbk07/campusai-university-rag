"""A missing or unrelated waiver cannot prove that a requirement is optional."""
import pytest
from campusai.rag.claims import Claim, align_claims
from campusai.rag.evidence import EvidenceRegistry
from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.retrieval.hybrid import RetrievalResult


def row(text, ident='rule', **metadata):
    return RetrievalResult(ident, 'manual', 1, text, 'text', 1., 'fixture',
                           {'source_name': 'Rules.pdf', **metadata})


@pytest.mark.parametrize('source,claim', [
    ('Khối lượng thực tập tối thiểu 10 tín chỉ.', 'Không cần khối lượng thực tập tối thiểu 10 tín chỉ.'),
    ('Khối lượng thực tập tối thiểu 13 tín chỉ.', 'Không bắt buộc khối lượng thực tập tối thiểu 13 tín chỉ.'),
    ('Internship: minimum 9 credits.', 'Internship is not mandatory: minimum 9 credits.'),
    ('The safety briefing covers evacuation.', 'The safety briefing is not required and covers evacuation.'),
    ('Khối lượng thực tập tối thiểu 10 tín chỉ. Không cần nộp lệ phí.',
     'Không cần khối lượng thực tập tối thiểu 10 tín chỉ.'),
    ('Internship: minimum 9 credits. Payment is not required.',
     'Internship is not required: minimum 9 credits.'),
    ('Không cần thực tập tối thiểu 12 tín chỉ. Thực tập tối thiểu 10 tín chỉ.',
     'Không cần thực tập tối thiểu 10 tín chỉ.'),
    ('Không cần nộp lệ phí, nhưng thực tập tối thiểu 10 tín chỉ.',
     'Không cần thực tập tối thiểu 10 tín chỉ.'),
    ('Internship: minimum 9 credits.', 'Internship is not required: minimum 9 credits.'),
])
def test_absent_or_unrelated_waiver_is_not_supported(source, claim):
    result = align_claims([Claim('fact', claim, citation_ids=('rule',))],
                          EvidenceRegistry([row(source)]), {})[0]
    assert result.status != 'supported'


@pytest.mark.parametrize('source,claim', [
    ('Khối lượng thực tập tối thiểu 10 tín chỉ.', 'Cần khối lượng thực tập tối thiểu 10 tín chỉ.'),
    ('Internship: minimum 9 credits.', 'Internship must total a minimum 9 credits.'),
    ('Không cần nộp lệ phí.', 'Không cần nộp lệ phí.'),
    ('Payment is not required.', 'Payment is not required.'),
    ('Không bắt buộc thực tập tối thiểu 12 tín chỉ.', 'Không cần thực tập tối thiểu 12 tín chỉ.'),
    ('Không cần nộp lệ phí nếu hồ sơ được miễn.', 'Không cần nộp lệ phí nếu hồ sơ được miễn.'),
    ('Khối lượng thực tập tối thiểu 10 tín chỉ. Không cần nộp lệ phí.',
     'Cần khối lượng thực tập tối thiểu 10 tín chỉ.'),
    ('Không cần nộp lệ phí. Khối lượng thực tập tối thiểu 10 tín chỉ.',
     'Không cần nộp lệ phí.'),
    ('Thời gian tối thiểu 4,5 năm.', 'Cần thời gian tối thiểu 4,5 năm.'),
])
def test_source_owned_waivers_and_terse_positive_requirements_remain_supported(source, claim):
    result = align_claims([Claim('fact', claim, citation_ids=('rule',))],
                          EvidenceRegistry([row(source)]), {})[0]
    assert result.status == 'supported'


def test_metadata_cannot_supply_the_missing_waiver():
    claim = 'Không cần khối lượng thực tập tối thiểu 10 tín chỉ.'
    evidence = row('Khối lượng thực tập tối thiểu 10 tín chỉ.', program=claim)
    result = align_claims([Claim('fact', claim, citation_ids=('rule',))], EvidenceRegistry([evidence]), {})[0]
    assert result.status != 'supported'


def test_other_cited_chunk_cannot_lend_an_unrelated_waiver():
    claim = 'Không cần khối lượng thực tập tối thiểu 10 tín chỉ.'
    rows = [row('Khối lượng thực tập tối thiểu 10 tín chỉ.'), row('Không cần nộp lệ phí.', 'fees')]
    result = align_claims([Claim('fact', claim, citation_ids=('rule', 'fees'))], EvidenceRegistry(rows), {})[0]
    assert result.status != 'supported'


def test_same_proposition_waiver_in_another_chunk_remains_supported():
    claim = 'Không cần khối lượng thực tập tối thiểu 10 tín chỉ.'
    rows = [row('Khối lượng thực tập tối thiểu 10 tín chỉ.'), row(claim, 'exception')]
    result = align_claims([Claim('fact', claim, citation_ids=('rule', 'exception'))], EvidenceRegistry(rows), {})[0]
    assert result.status == 'supported'


def test_real_generator_rejects_the_retained_synthetic_waiver_counterexample():
    from test_paraphrase_page_anchor import fixture, TEXTS
    texts = [text.replace('Khối lượng thực tập', 'Không cần khối lượng thực tập') for text in TEXTS]
    evidence, claims, _ = fixture(texts=texts)
    class Draft:
        def generate_json(self, *args, **kwargs):
            return dict(answer=' '.join(texts), abstained=False, confidence='high',
                        citations=[dict(chunk_id='row')], claims=claims)
    result = GroundedAnswerGenerator(Draft(), source_citations=True,
        repair_invalid_answers=False).answer('Khối lượng thực tập tối thiểu là bao nhiêu?', [evidence])
    assert result.abstained
    assert all(text not in result.answer for text in texts)


def test_normal_repair_can_replace_a_rejected_waiver_with_the_supported_rule():
    source = 'Khối lượng thực tập tối thiểu 17 tín chỉ.'
    class Draft:
        calls = 0
        def generate_json(self, prompt, **kwargs):
            self.calls += 1
            assert self.calls <= 2
            text = 'Không cần khối lượng thực tập tối thiểu 17 tín chỉ.' if self.calls == 1 else source
            return dict(answer=text, abstained=False, confidence='high', citations=[dict(chunk_id='rule')],
                        claims=[dict(claim_id='fact', text=text, citation_ids=['rule'])])
    draft = Draft()
    result = GroundedAnswerGenerator(draft, source_citations=True,
        repair_invalid_answers=True).answer('Khối lượng thực tập tối thiểu là bao nhiêu?', [row(source)])
    assert not result.abstained and result.answer == source and draft.calls == 2
