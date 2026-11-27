"""Local OCR experiment on original PDFs, without questions or expected values.

The supplied model receipt pins experimental bytes. This does not change the
application's OCR defaults or certify extraction accuracy from confidence.
"""
from __future__ import annotations

import argparse
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import time


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sources',type=Path,required=True)
    parser.add_argument('--model-dir',type=Path,required=True)
    parser.add_argument('--model-receipt',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--scales',type=float,nargs='+',default=[1.5,4.])
    args=parser.parse_args()
    if any(not 0<scale<=4 for scale in args.scales):raise ValueError('invalid_render_scale')
    root=Path.cwd().resolve();output=args.output.resolve()
    if not output.is_relative_to(root):raise ValueError('output_outside_workspace')
    receipt=json.loads(args.model_receipt.read_text(encoding='utf-8'))
    for language in ['vie','eng']:
        filename=language+'.traineddata'
        if digest(args.model_dir/filename)!=receipt['files'][filename]['sha256']:
            raise ValueError('experimental_model_hash_mismatch')
    sources=json.loads(args.sources.read_text(encoding='utf-8'))
    prepared=[(entry,args.sources.parent/'sources'/entry['name']) for entry in sources]
    if any(digest(pdf)!=entry['sha256'] for entry,pdf in prepared):raise ValueError('source_hash_mismatch')
    output.mkdir(parents=True,exist_ok=False)
    os.environ['OMP_THREAD_LIMIT']='1'
    import pymupdf
    from PIL import Image
    import tesserocr
    from .trace_three_school_run import runtime_hashes,save
    frozen=runtime_hashes(root)
    save(output/'manifest.json',dict(kind='experimental_local_ocr_only',created_at=datetime.now(timezone.utc).isoformat(),
        model_receipt_sha256=digest(args.model_receipt),model_receipt=receipt,
        source_manifest_sha256=digest(args.sources),runtime_files_sha256=frozen,
        pages=[1],scales=args.scales,colors=['gray','rgb'],question_requests=0,provider_calls=0,
        expected_values_in_inference=False,application_defaults_changed=False))
    results=[]
    for entry,pdf in prepared:
        with pymupdf.open(pdf) as document:
            for scale in args.scales:
                if document[0].rect.get_area()*scale**2>20_000_000:raise ValueError('pixel_limit')
                for color in ['gray','rgb']:
                    pix=document[0].get_pixmap(matrix=pymupdf.Matrix(scale,scale),alpha=False,
                        colorspace=pymupdf.csGRAY if color=='gray' else pymupdf.csRGB)
                    image=Image.frombytes('L' if color=='gray' else 'RGB',(pix.width,pix.height),pix.samples)
                    started=time.perf_counter()
                    with tesserocr.PyTessBaseAPI(path=str(args.model_dir),lang='vie+eng',
                            oem=tesserocr.OEM.LSTM_ONLY,psm=tesserocr.PSM.AUTO) as api:
                        api.SetImage(image);text=api.GetUTF8Text();confidence=api.MeanTextConf()/100
                    results.append(dict(source_sha256=entry['sha256'],page=1,scale=scale,color=color,
                        text=text,confidence=confidence,elapsed_seconds=time.perf_counter()-started))
                    save(output/'results.json',results)
                    print(entry['sha256'][:8],scale,color,round(confidence,3),flush=True)
        if digest(pdf)!=entry['sha256']:raise ValueError('source_changed')
    if runtime_hashes(root)!=frozen:raise ValueError('source_config_changed')
    save(output/'integrity.json',dict(source_config_unchanged=True,source_hashes_verified=True,
        outputs=len(results),provider_calls=0,application_defaults_changed=False))


if __name__=='__main__':main()
