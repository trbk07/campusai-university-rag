"""A literal governing basis stays attached to its own proved policy item."""
import pytest
from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.retrieval.hybrid import RetrievalResult


VI_BASIS = 'Trên cơ sở đánh giá và công nhận lẫn nhau, '
VI_CORE = ('sinh viên được đăng ký trao đổi nếu hai đơn vị đồng ý và số tín chỉ tích lũy '
           'không vượt quá 37% tổng khối lượng của chương trình đào tạo.')
EN_BASIS = 'On the basis of mutual review and recognition, '
EN_CORE = ('students may register for exchange if both institutions agree and exchange credits '
           'must not exceed 37% of the total programme workload.')


def generate(*, language='vi', variant='normal'):
    basis, core = (VI_BASIS, VI_CORE) if language == 'vi' else (EN_BASIS, EN_CORE)
    text = '2. ' + basis + core + '\n3. Other rules.\n'
    question = ('Điều kiện chấp thuận trao đổi và trần tỷ lệ là gì?' if language == 'vi'
                else 'Who approves exchange and what is the proportional ceiling?')
    answer = core[0].upper() + core[1:]
    if variant == 'already':
        answer = basis + core
    if variant == 'denied_basis':
        answer = ('Không cần đánh giá và công nhận lẫn nhau. ' if language == 'vi'
                  else 'No need for mutual review and recognition. ') + core
    if variant == 'open':
        text = '2. ' + basis + core
    if variant == 'sibling':
        text = '1. ' + basis + 'một thủ tục khác được xem xét.\n2. ' + core + '\n3. Other rules.\n'
    if variant == 'only':
        question = 'Chỉ muốn câu trả lời nguyên văn phần sau dấu phẩy, không thêm ngữ cảnh.'
    if variant == 'duplicate':
        text += '4. Trên cơ sở kiểm định khác, ' + core + '\n5. Other rules.\n'
    rows = [RetrievalResult('rule', 'owner', 7, text, 'text', 1., 'fixture', {'source_name': 'policy.pdf'})]
    if variant == 'other_owner':
        rows[0] = RetrievalResult('rule', 'owner', 7, '2. ' + core + '\n3. Other rules.',
            'text', 1., 'fixture', {'source_name': 'policy.pdf'})
        rows.append(RetrievalResult('other', 'other', 8, '2. ' + basis + core + '\n3. Other rules.',
            'text', 1., 'fixture', {'source_name': 'other.pdf'}))
    class Payload:
        def generate_json(self, *args, **kwargs):
            return {'answer': answer, 'confidence': 'high', 'abstained': False,
                'citations': [{'chunk_id': 'rule'}],
                'claims': [{'claim_id': 'fact', 'text': core, 'citation_ids': ['rule']}]}
    return GroundedAnswerGenerator(Payload(), source_citations=True, repair_invalid_answers=True).answer(
        question, rows, language)


@pytest.mark.parametrize('language', ['vi', 'en'])
def test_proved_same_sentence_basis_is_in_final_and_verified_claim(language):
    result = generate(language=language)
    basis = VI_BASIS if language == 'vi' else EN_BASIS
    assert not result.abstained
    assert basis.strip() in result.answer
    assert any(basis.strip() in claim.text and claim.status == 'supported'
               and claim.citation_ids == ('rule',) for claim in result.claims)


@pytest.mark.parametrize('variant', ['open', 'sibling', 'other_owner', 'only', 'duplicate'])
def test_basis_does_not_cross_item_owner_or_instruction_scope(variant):
    result = generate(variant=variant)
    assert VI_BASIS.strip() not in result.answer


def test_existing_basis_is_not_repeated():
    result = generate(variant='already')
    assert not result.abstained
    assert result.answer.count(VI_BASIS.strip()) == 1


@pytest.mark.parametrize('language', ['vi', 'en'])
def test_explicit_denial_of_source_basis_is_not_fixed_by_appending_a_quote(language):
    result = generate(language=language, variant='denied_basis')
    assert result.abstained
