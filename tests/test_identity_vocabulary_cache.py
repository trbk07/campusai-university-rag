import pytest

from campusai.retrieval import identity_anchors as anchors


@pytest.fixture(autouse=True)
def clear_caches():
    anchors.academic_acronyms.cache_clear()
    if hasattr(anchors, '_academic_vocabulary'):
        anchors._academic_vocabulary.cache_clear()
    yield
    anchors.academic_acronyms.cache_clear()
    if hasattr(anchors, '_academic_vocabulary'):
        anchors._academic_vocabulary.cache_clear()


def docs(contents):
    return [{'doc_id': 'same-owner', 'items': [{'content': content} for content in contents]}]


def test_selected_corpus_larger_than_chunk_cache_is_not_rescanned(monkeypatch):
    original = anchors.academic_acronyms
    scanned = []

    def track(content):
        scanned.append(content)
        return original(content)

    monkeypatch.setattr(anchors, 'academic_acronyms', track)
    documents = docs([f'Giáo dục thể chất và quy tắc {i}' for i in range(600)])
    question = 'Tổng tín chỉ tính GDTC là bao nhiêu?'
    first = anchors.mask_reference_tokens(question, documents, [])
    second = anchors.mask_reference_tokens(question, documents, [])
    assert first == second and 'GDTC' not in first
    assert len(scanned) == 600


def test_content_changes_under_same_document_id_invalidate_vocabulary():
    documents = docs(['Giáo dục thể chất và nội dung học phần'])
    question = 'Tổng tín chỉ tính GDTC là bao nhiêu?'
    assert 'GDTC' not in anchors.mask_reference_tokens(question, documents, [])
    documents[0]['items'][0]['content'] = 'Không có tên viết tắt học thuật'
    assert anchors.mask_reference_tokens(question, documents, []) == question


def test_cached_vocabulary_cannot_cross_selected_corpus_boundaries():
    question = 'Tổng tín chỉ tính GDTC là bao nhiêu?'
    academic = docs(['Giáo dục thể chất và nội dung học phần'])
    unrelated = docs(['Quy định khác'])
    assert 'GDTC' not in anchors.mask_reference_tokens(question, academic, [])
    assert anchors.mask_reference_tokens(question, unrelated, []) == question
    assert 'GDTC' not in anchors.mask_reference_tokens(question, academic, [])


def test_cached_academic_tokens_do_not_mask_source_names():
    documents = docs(['Giáo dục quốc phòng và nội dung học phần'])
    question = 'Tổng tín chỉ tính GDQP là bao nhiêu?'
    assert 'GDQP' not in anchors.mask_reference_tokens(question, documents, [])
    assert anchors.mask_reference_tokens(
        question, documents, ['Trường Đại học Giáo dục Quốc phòng']) == question


def test_oversized_corpus_is_fully_processed_without_retaining_cache_entry():
    documents = docs(['dữ liệu ' * 12500 + str(i) for i in range(11)]
                     + ['Giáo dục thể chất và nội dung học phần'])
    question = 'Tổng tín chỉ tính GDTC là bao nhiêu?'
    assert 'GDTC' not in anchors.mask_reference_tokens(question, documents, [])
    if hasattr(anchors, '_academic_vocabulary'):
        assert anchors._academic_vocabulary.cache_info().currsize == 0
