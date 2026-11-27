"""Literal timetable rows must keep their column heading and source page."""
import pytest

from campusai.ingestion.chunker import make_chunks
from campusai.retrieval.bm25_index import BM25Index


@pytest.mark.parametrize('dash', ['-', '–', '—', '~'])
@pytest.mark.parametrize('layout', [None, {'bold': True, 'is_larger_font': True}])
def test_numbered_clock_rows_stay_with_table_heading(dash, layout):
    lines = ['SESSION PERIOD STUDY TIME BREAK',
             f'1 06:15 {dash} 07:05 None',
             f'MORNING 2 07:15 {dash} 08:05 10 minutes',
             '3 Shared break',
             f'4 09:10 {dash} 10:00 None',
             'Article 8. Registration', 'Registration is required.']
    page = {'page': 7, 'text': '\n'.join(lines)}
    if layout:
        page['lines_meta'] = [layout] * len(lines)
    chunks = make_chunks([page], 'sample', {})
    table = next(c for c in chunks if lines[0] in c.content)
    assert '\n'.join(lines[:5]) in table.content
    assert table.page_range == (7, 7)
    assert all('09:10' not in h for h in table.heading_path)
    assert 'Article 8. Registration' not in table.content
    assert any(c.heading_path == ['Article 8. Registration'] for c in chunks)


def test_retrieval_of_timetable_heading_contains_literal_row():
    text = ('CLASS PERIOD TIME BREAK\n1 08:05 – 08:55 None\n'
            '2 09:05 – 09:55 None\n3 10:05 – 10:55 None')
    chunks = make_chunks([{'page': 4, 'text': text}], 'sample', {})
    items = [{'chunk_id': c.chunk_id, 'content': c.content, 'metadata': c.metadata}
             for c in chunks]
    index = BM25Index(items)
    best = index.search('class period time', top_k=1)[0][0]
    assert '3 10:05 – 10:55 None' in next(c.content for c in chunks if c.chunk_id == best)


@pytest.mark.parametrize('title', ['2. Arrival at 09:00 – 10:00',
                                  'Article 2. Arrival 09:00 – 10:00',
                                  '2 Registration', '3. Applications'])
def test_real_headings_are_not_swallowed_by_clock_rows(title):
    chunks = make_chunks([{'page': 3, 'text': '\n'.join([
        'SESSION PERIOD TIME BREAK', '1 06:15 – 07:05 None',
        title, 'This section applies to applications.',
        '4 09:10 – 10:00 None'])}], 'sample', {})
    assert any(title in c.heading_path for c in chunks)


def test_rows_are_literal_without_imputing_merged_labels_or_ocr_numbers():
    lines = ['BUỔI TIẾT GIỜ NGHỈ', '1 06:10 — 07:00 Không',
             'SÁNG 2 07:10 — 08:00 Không', '§ 08:10 — 09:00',
             '4 09:10 — 10:00 Không']
    chunks = make_chunks([{'page': 2, 'text': '\n'.join(lines)}], 'sample', {})
    assert '\n'.join(lines) in chunks[0].content
    assert '3 08:10' not in chunks[0].content
    assert 'SÁNG 4' not in chunks[0].content


def test_time_like_invalid_values_do_not_hide_real_heading():
    title = '2 25:88 — 26:99 Policy'
    chunks = make_chunks([{'page': 3, 'text': 'RULES\n' + title}], 'sample', {})
    assert any(title in c.heading_path for c in chunks)


def test_compact_clock_rows_are_not_joined_as_two_line_heading():
    text = 'PERIOD TIME\n1 05:10–06:00\n2 06:10–07:00\n3 07:10–08:00'
    chunks = make_chunks([{'page': 1, 'text': text}], 'sample', {})
    assert text in chunks[0].content


@pytest.mark.parametrize('version',['structure-v10-running-header-continuity','structure-v11-literal-clock-rows'])
def test_previous_chunk_producer_job_identity_still_loads(monkeypatch,version):
    from campusai.ingestion.background import state
    options = state.normalize_options({'enable_ocr': True, 'ocr_backend': 'tesseract'})
    current = state.job_identity('a' * 64, options)
    with monkeypatch.context() as patch:
        patch.setattr(state, 'CHUNKER_VERSION', version)
        previous = state.job_identity('a' * 64, options)
    assert previous != current
    assert previous in state.accepted_job_identities('a' * 64, options)


@pytest.mark.parametrize('version',['structure-v10-running-header-continuity','structure-v11-literal-clock-rows'])
def test_cached_v10_upgrade_rechunks_without_parsing_or_ocr(tmp_path, monkeypatch,version):
    import hashlib
    import json
    from campusai.ingestion import pipeline
    from campusai.ingestion.metadata_detector import METADATA_VERSION
    from campusai.schemas import Document
    source = tmp_path / 'opaque-unit-fixture.bin'
    source.write_bytes(b'validation is mocked; this is not a PDF artifact')
    doc_id = hashlib.sha256(source.read_bytes()).hexdigest()
    store = tmp_path / 'store'
    directory = store / doc_id
    directory.mkdir(parents=True)
    text = 'PERIOD TIME BREAK\n1 05:10 – 06:00 None\n2 06:10 – 07:00 None'
    metadata = {'source_hash': doc_id, 'parser_version': 'pymupdf-text-v1',
                'chunker_version': version,
                'table_extractor_version': pipeline.TABLE_EXTRACTOR_VERSION,
                'text_coverage_version': pipeline.TEXT_COVERAGE_VERSION,
                'metadata_detector_version': METADATA_VERSION,
                'readable_pages': [1], 'coverage_complete': True}
    old = Document(doc_id, str(source), 1, metadata=metadata)
    (directory / 'meta.json').write_text(json.dumps(old.to_dict()), encoding='utf-8')
    parsed = '## Page 1\n' + text
    (directory / 'parsed.md').write_text(parsed, encoding='utf-8')
    monkeypatch.setattr(pipeline, 'validate_pdf', lambda *a, **k: None)
    monkeypatch.setattr(pipeline, 'parse_pdf', lambda *a, **k: pytest.fail('No parse'))
    monkeypatch.setattr(pipeline, '_bounded_ocr', lambda *a, **k: pytest.fail('No OCR'))
    fresh = pipeline.ingest_document(source, store_dir=store)
    assert fresh.cached
    assert fresh.metadata['rechunked_from'] == metadata['chunker_version']
    assert fresh.metadata['chunker_version'] == pipeline.CHUNKER_VERSION
    assert text in fresh.chunks[0].content
    assert (directory / 'parsed.md').read_text(encoding='utf-8') == parsed
    assert hashlib.sha256(source.read_bytes()).hexdigest() == doc_id
