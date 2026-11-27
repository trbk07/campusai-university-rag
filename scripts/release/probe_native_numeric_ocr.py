"""Reproduce recognition of preregistered crops with the native RapidOCR model."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import time


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--regions',type=Path,required=True)
    p.add_argument('--crops',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    out=args.output.resolve();root=Path.cwd().resolve()
    if not out.is_relative_to(root):raise ValueError('output_outside_workspace')
    out.mkdir(parents=True,exist_ok=False)
    os.environ.update(OMP_NUM_THREADS='1',OMP_THREAD_LIMIT='1')
    import numpy as np
    from PIL import Image
    from rapidocr_onnxruntime import RapidOCR
    from campusai.ingestion.ocr_assets import validate_rapidocr_assets
    from .trace_three_school_run import runtime_hashes
    sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
    save=lambda name,value:(out/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n','utf-8')
    spec=json.loads(args.regions.read_text('utf-8'));frozen=runtime_hashes(root)
    save('manifest.json',dict(kind='EXISTING_NATIVE_RAPIDOCR_RECOGNIZER_DEVELOPMENT_CROPS',
        assets=validate_rapidocr_assets(),runtime_files_sha256=frozen,regions_sha256=sha(args.regions),
        provider_calls=0,expected_values_in_inference=False,colorspace='BGR',
        intra_op_num_threads=1,inter_op_num_threads=1))
    before=time.perf_counter();engine=RapidOCR(intra_op_num_threads=1,inter_op_num_threads=1)
    images=[];paths=[]
    for region in spec['regions']:
        path=args.crops/(region['source_sha256'][:8]+'-'+region['field']+'.png')
        paths.append(path);images.append(np.asarray(Image.open(path).convert('RGB'))[:,:,::-1].copy())
    predictions,elapsed=engine.text_rec(images)
    rows=[dict(**r,text=text,confidence=float(conf),crop_sha256=sha(path))
          for r,(text,conf),path in zip(spec['regions'],predictions,paths)]
    assert len(rows)==len(spec['regions']) and runtime_hashes(root)==frozen
    save('results.json',rows)
    save('integrity.json',dict(source_config_unchanged=True,regions=len(rows),provider_calls=0,
                               total_seconds=time.perf_counter()-before,inference_seconds=elapsed))
    print([(r['field'],r['text']) for r in rows])


if __name__=='__main__':main()
