"""Local, source-only OCR segmentation diagnostic; no questions or gold input."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pdf', type=Path, required=True)
    parser.add_argument('--pages', type=int, nargs='+', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--scales', type=float, nargs='+', default=[1.5, 2., 3.])
    args = parser.parse_args()
    os.environ['OMP_THREAD_LIMIT'] = '1'
    os.environ['OMP_NUM_THREADS'] = '1'
    import pymupdf
    import tesserocr
    from PIL import Image
    from campusai.ingestion.ocr_assets import validate_tesseract_assets
    from campusai.ingestion.tesseract_worker import render_page
    model_dir = Path('.cache/ocr/tessdata_fast').resolve()
    identity = validate_tesseract_assets(model_dir)
    source_hash = hashlib.sha256(args.pdf.read_bytes()).hexdigest()
    results = []
    with pymupdf.open(args.pdf) as pdf, tesserocr.PyTessBaseAPI(
            path=str(model_dir), lang='vie+eng', oem=tesserocr.OEM.LSTM_ONLY) as api:
        for number in args.pages:
            if not 1 <= number <= len(pdf):
                raise ValueError('invalid page')
            for scale in args.scales:
                if not 0 < scale <= 4:
                    raise ValueError('invalid scale')
                pix, image, actual_scale = render_page(pdf[number-1], scale)
                for label, mode in [('auto', tesserocr.PSM.AUTO), ('single_block', tesserocr.PSM.SINGLE_BLOCK)]:
                    started = time.perf_counter()
                    api.SetPageSegMode(mode)
                    api.SetImage(image)
                    text = api.GetUTF8Text()
                    lines = []
                    iterator = api.GetIterator()
                    if iterator is not None:
                        for line in tesserocr.iterate_level(iterator, tesserocr.RIL.TEXTLINE):
                            value = line.GetUTF8Text(tesserocr.RIL.TEXTLINE)
                            box = line.BoundingBox(tesserocr.RIL.TEXTLINE)
                            if value and box:
                                lines.append({'text': value.strip(), 'bbox': list(box),
                                              'confidence': line.Confidence(tesserocr.RIL.TEXTLINE)/100})
                    results.append({'page': number, 'requested_scale': scale, 'render_scale': actual_scale,
                                    'mode': label, 'text': text, 'lines': lines,
                                    'mean_confidence': api.MeanTextConf()/100,
                                    'elapsed_seconds': time.perf_counter()-started})
                    print(number, scale, label, len(text), flush=True)
    assert hashlib.sha256(args.pdf.read_bytes()).hexdigest() == source_hash
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump({'kind': 'LOCAL_OCR_SEGMENTATION_PROBE_NOT_ANSWER_ACCURACY',
                   'source_sha256': source_hash, 'model': identity, 'provider_calls': 0,
                   'results': results}, stream, ensure_ascii=False, indent=2)


if __name__ == '__main__':
    main()
