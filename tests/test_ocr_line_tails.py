"""Recover only an image-read suffix; never rewrite the recognized prefix."""
import copy

import numpy as np
import pytest

from campusai.ingestion.ocr_line_tails import recover_line_tails, verified_tail


ORIGINAL = 'Students with fewer than 37 registrations require approval by the Rector'
READ = ORIGINAL + ' decides. During'


def test_tail_preserves_original_prefix_even_when_a_reread_changes_an_accent():
    original = 'Mã học phần này có điều kiện riêng do trưởng khoa quyết'
    read = 'Mã học phần này có điều kiện riêng do trưởng khoa quyết định. Sau'
    assert verified_tail(original, (read, .95), (read, .96)) == 'định. Sau'


@pytest.mark.parametrize('first,second', [
    ((READ, .89), (READ, .99)), ((READ, .99), (READ, float('nan'))),
    ((READ, True), (READ, .99)), ((READ.replace('37', '38'), .99), (READ, .99)),
    ((READ, .99), (READ.replace('During', 'After'), .99)),
    ((READ.replace('Rector', 'Dean'), .99), (READ, .99)),
    ((ORIGINAL, .99), (ORIGINAL, .99)),
    ((READ + ' one two three four five six seven', .99), (READ, .99)),
    ((READ + '\nOther line.', .99), (READ, .99)),
])
def test_uncertain_or_changed_read_cannot_authorize_tail(first, second):
    assert verified_tail(ORIGINAL, first, second) is None


def test_already_terminated_line_does_not_acquire_another_clause():
    assert verified_tail(ORIGINAL + '.', (READ, .99), (READ, .99)) is None


def example():
    image = np.full((150, 1000), 255, np.uint8)
    # Separate glyph-like components, including real ink past the clipped box.
    for top in [24, 64, 104]:
        for left in range(42, 938, 12):
            image[top:top+12, left:left+5] = 0
    lines = [{'text': 'An ordinary full width paragraph has many words before this line', 'bbox': [40, 20, 940, 40]},
             {'text': ORIGINAL, 'bbox': [40, 60, 700, 80]},
             {'text': 'The next paragraph line has many words and continues to the margin', 'bbox': [40, 100, 940, 120]}]
    return image, lines, '\n\n'.join(line['text'] for line in lines)


def test_only_pixel_supported_tail_changes_with_paragraph_breaks_preserved():
    image, lines, text = example()
    before = copy.deepcopy(lines)
    calls = []
    def read(box, scale):
        calls.append((box, scale))
        return READ, .96
    result, corrected, audit = recover_line_tails(image, text, lines, read)
    assert result == text.replace(ORIGINAL, READ)
    assert lines == before
    assert corrected[1]['text'] == READ
    assert corrected[0] == lines[0] and corrected[2] == lines[2]
    assert len(calls) == 2 and [c[1] for c in calls] == [1, 2]
    assert audit['corrections'][0]['original'] == ORIGINAL


@pytest.mark.parametrize('kind', ['blank_tail', 'column_gap', 'ruled_grid', 'short_row', 'repeated_text', 'no_neighbors'])
def test_ambiguous_geometry_never_calls_recognition(kind):
    image, lines, text = example()
    if kind == 'blank_tail': image[55:86, 700:] = 255
    if kind == 'column_gap': image[55:86, 700:800] = 255
    if kind == 'ruled_grid': image[50:90, 850:852] = 0
    if kind == 'short_row':
        text = text.replace(ORIGINAL, '3 08:00 09:00')
        lines[1]['text'] = '3 08:00 09:00'
    if kind == 'repeated_text': text += '\n' + ORIGINAL
    if kind == 'no_neighbors': lines = lines[1:2]
    result, _, audit = recover_line_tails(image, text, lines,
        lambda *a: pytest.fail('Geometry must reject before recognition'))
    assert result == text and not audit['corrections']


def test_failed_independent_read_leaves_original_text_intact():
    image, lines, text = example()
    result, corrected, audit = recover_line_tails(image, text, lines, lambda *a: (READ, .4))
    assert result == text and corrected == lines
    assert not audit['corrections'] and audit['unresolved_count'] == 1


def test_worker_read_uses_single_line_pixels_at_two_sizes():
    pytest.importorskip('tesserocr')
    from PIL import Image
    from campusai.ingestion.tesseract_worker import refine_line_tails
    image, lines, text = example()
    class Recognizer:
        sizes = []
        def SetPageSegMode(self, mode): self.mode = mode
        def SetImage(self, crop): self.sizes.append(crop.size)
        def GetUTF8Text(self): return READ
        def MeanTextConf(self): return 96
    api = Recognizer()
    result, _, _ = refine_line_tails(api, Image.fromarray(image), text, lines)
    assert result == text.replace(ORIGINAL, READ)
    assert api.sizes[1] == tuple(2*n for n in api.sizes[0])


def test_maximum_eight_suspects_are_read_twice_per_page():
    image = np.full((1400, 1000), 255, np.uint8)
    lines = []
    for group in range(10):
        top = group*140
        for offset in [24, 64, 104]:
            for left in range(42, 938, 12): image[top+offset:top+offset+12, left:left+5] = 0
        lines.extend([
            {'text': 'A full paragraph line with many words and an ordinary ending', 'bbox': [40, top+20, 940, top+40]},
            {'text': ORIGINAL + f' group{group}', 'bbox': [40, top+60, 700, top+80]},
            {'text': 'Another full paragraph line with many words and its original ending', 'bbox': [40, top+100, 940, top+120]}])
    calls = []
    def read(box, scale):
        calls.append(scale)
        return lines[((box[1]+10)//140)*3+1]['text'] + ' decides. During', .96
    text = '\n'.join(line['text'] for line in lines)
    result, _, audit = recover_line_tails(image, text, lines, read)
    assert len(calls) == 16 and len(audit['corrections']) == 8
    assert result.count('decides. During') == 8


def test_reread_pixel_limit_is_checked_before_crop_or_resize(monkeypatch):
    pytest.importorskip('tesserocr')
    from PIL import Image
    from campusai.ingestion import ocr_line_tails
    from campusai.ingestion.tesseract_worker import refine_line_tails
    def attempt(gray, text, lines, read):
        return read([0, 0, 10000, 100], 2)
    monkeypatch.setattr(ocr_line_tails, 'recover_line_tails', attempt)
    monkeypatch.setattr(Image.Image, 'crop', lambda *a: pytest.fail('No oversized crop allocation'))
    assert refine_line_tails(object(), Image.new('L', (2, 2)), '', []) == ('', 0.)


@pytest.mark.parametrize('fault', ['bounds', 'binding', 'prefix', 'observations', 'counts', 'confidence'])
def test_parent_rejects_invalid_worker_tail_proof(fault):
    from campusai.ingestion.ocr_line_tails import validate_line_review
    image, lines, text = example()
    result, _, audit = recover_line_tails(image, text, lines, lambda *a: (READ, .96))
    assert validate_line_review(audit, [0, 0, 1000, 150], result) == audit
    row = audit['corrections'][0]
    if fault == 'bounds': row['bbox'][2] = 1001
    if fault == 'binding': result = text
    if fault == 'prefix': row['replacement'] = READ.replace('37', '38')
    if fault == 'observations': row['observations'][1]['text'] = READ.replace('During', 'After')
    if fault == 'counts': audit['checked_lines'] = 20
    if fault == 'confidence': row['observations'][0]['confidence'] = None
    with pytest.raises(ValueError): validate_line_review(audit, [0, 0, 1000, 150], result)


@pytest.mark.parametrize('version', ['structure-v10-running-header-continuity', 'structure-v11-literal-clock-rows'])
@pytest.mark.parametrize('symbols', [False, True])
def test_v4_durable_job_identity_is_readable_but_not_reused(version, symbols):
    from campusai.ingestion.background import state
    options = state.normalize_options({'enable_ocr': True, 'ocr_backend': 'tesseract'})
    previous = state._producer_identity('b'*64, options, current=True, chunker_version=version,
        symbol_policy=symbols, render_policy='gray-small-print-symbol-v4')
    assert previous != state.job_identity('b'*64, options)
    assert previous in state.accepted_job_identities('b'*64, options)
