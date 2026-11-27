"""Paired local OCR tail audit over original pages; no question or gold input."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import time


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pdf', type=Path, action='append', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    output = args.output.resolve()
    if not output.is_relative_to(root):
        raise ValueError('output outside workspace')
    source_hashes = {str(p): sha(p) for p in args.pdf}
    runtime_hashes = {str(p): sha(p) for p in Path('src/campusai').rglob('*.py')}
    output.mkdir(parents=True, exist_ok=False)
    os.environ['OMP_THREAD_LIMIT'] = '1'
    os.environ['OMP_NUM_THREADS'] = '1'
    import pymupdf
    import tesserocr
    from campusai.ingestion.ocr_assets import validate_tesseract_assets
    from campusai.ingestion.tesseract_worker import render_page, refine_line_tails
    directory = Path('.cache/ocr/tessdata_fast').resolve()
    identity = validate_tesseract_assets(directory)
    count = corrections = 0
    with (output/'pages.jsonl').open('x', encoding='utf-8') as stream, tesserocr.PyTessBaseAPI(
            path=str(directory), lang='vie+eng', oem=tesserocr.OEM.LSTM_ONLY) as api:
        for source in args.pdf:
            with pymupdf.open(source) as pdf:
                if len(pdf) > 60:
                    raise ValueError('diagnostic page bound')
                for page in pdf:
                    started = time.perf_counter()
                    pix, image, scale = render_page(page, 1.5)
                    api.SetPageSegMode(tesserocr.PSM.SINGLE_BLOCK if scale > 1.5*1.05 else tesserocr.PSM.AUTO)
                    api.SetImage(image)
                    before = api.GetUTF8Text()
                    confidence = api.MeanTextConf()/100
                    lines = []
                    iterator = api.GetIterator()
                    if iterator is not None:
                        for line in tesserocr.iterate_level(iterator, tesserocr.RIL.TEXTLINE):
                            value = line.GetUTF8Text(tesserocr.RIL.TEXTLINE)
                            box = line.BoundingBox(tesserocr.RIL.TEXTLINE)
                            if value and value.strip() and box:
                                lines.append({'text': value.strip(), 'bbox': list(box)})
                    after, revised, audit = refine_line_tails(api, image, before, lines)
                    reconstructed = before
                    for index, correction in enumerate(audit['corrections'], 1):
                        assert reconstructed.count(correction['original']) == 1
                        assert correction['replacement'].startswith(correction['original'].rstrip()+' ')
                        reconstructed = reconstructed.replace(correction['original'], correction['replacement'], 1)
                        name = f'{source_hashes[str(source)][:16]}-p{page.number+1}-tail{index}.png'
                        image.crop(correction['bbox']).save(output/name)
                        correction['crop'] = name
                    assert reconstructed == after
                    row = {'source': str(source), 'source_sha256': source_hashes[str(source)],
                           'page': page.number+1, 'render_scale': scale, 'before': before, 'after': after,
                           'original_mean_confidence_not_accuracy': confidence, 'line_review': audit,
                           'elapsed_seconds': time.perf_counter()-started}
                    stream.write(json.dumps(row, ensure_ascii=False)+'\n')
                    stream.flush()
                    count += 1
                    corrections += len(audit['corrections'])
                    print(source_hashes[str(source)][:8], page.number+1, len(audit['corrections']), flush=True)
    assert source_hashes == {str(p): sha(p) for p in args.pdf}
    assert runtime_hashes == {str(p): sha(p) for p in Path('src/campusai').rglob('*.py')}
    output_hashes = {p.name: sha(p) for p in output.iterdir() if p.is_file()}
    with (output/'manifest.json').open('x', encoding='utf-8') as stream:
        json.dump({'kind': 'PAIRED_LOCAL_OCR_LINE_TAIL_AUDIT_NOT_ACCURACY', 'provider_calls': 0,
                   'model': identity, 'source_sha256': source_hashes, 'runtime_sha256': runtime_hashes,
                   'harness_sha256': sha(Path(__file__)), 'pages': count, 'corrections': corrections,
                   'outputs_sha256': output_hashes},
                  stream, ensure_ascii=False, indent=2)


if __name__ == '__main__':
    main()
