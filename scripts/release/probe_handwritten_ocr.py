"""Local pinned handwriting OCR experiment, taking only pixel regions as input.

No question bank, references, API, inference service or production mutation.
Read the separately frozen references only in a later offline grading step.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import sys
import time


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', 'utf-8')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--regions',type=Path,required=True)
    parser.add_argument('--sources',type=Path,required=True)
    parser.add_argument('--model-receipt',type=Path,required=True)
    parser.add_argument('--deps',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    root=Path.cwd().resolve();output=args.output.resolve()
    if not output.is_relative_to(root):raise ValueError('output_outside_workspace')
    spec=json.loads(args.regions.read_text('utf-8'))
    receipt=json.loads(args.model_receipt.read_text('utf-8'))
    model_dir=Path(receipt['snapshot_path'])
    for f in receipt['files']:
        if digest(model_dir/f['name'])!=f['sha256']:raise ValueError('model_hash_mismatch')
    sources={s['sha256']:args.sources.parent/'sources'/s['name']
             for s in json.loads(args.sources.read_text('utf-8'))}
    for source in {r['source_sha256'] for r in spec['regions']}:
        if digest(sources[source])!=source:raise ValueError('source_hash_mismatch')
    output.mkdir(parents=True,exist_ok=False)
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_IMPLICIT_TOKEN='1',
                      OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',TOKENIZERS_PARALLELISM='false')
    sys.path.insert(0,str(args.deps.resolve()))
    import torch
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    import pymupdf
    from PIL import Image
    from transformers import TrOCRProcessor,VisionEncoderDecoderModel
    from .trace_three_school_run import runtime_hashes
    frozen=runtime_hashes(root)
    save(output/'manifest.json',dict(created_at=datetime.now(timezone.utc).isoformat(),
        kind='LOCAL_EXPERIMENT_NOT_PRODUCTION',runtime_files_sha256=frozen,
        regions_sha256=digest(args.regions),source_manifest_sha256=digest(args.sources),
        model_receipt_sha256=digest(args.model_receipt),model=receipt['repository'],
        revision=receipt['revision'],generation={k:spec[k] for k in ['max_new_tokens','num_beams','do_sample']},
        device='cpu',cpu_threads=2,provider_calls=0,question_requests=0,expected_values_in_inference=False,
        dependencies={name:importlib.metadata.version(name) for name in ['transformers','torch','sentencepiece','pillow']}))
    started=time.perf_counter()
    processor=TrOCRProcessor.from_pretrained(str(model_dir),local_files_only=True)
    model=VisionEncoderDecoderModel.from_pretrained(str(model_dir),local_files_only=True).eval()
    model_seconds=time.perf_counter()-started
    results=[]
    for region in spec['regions']:
        source=region['source_sha256'];path=sources[source];scale=spec['render_scale']
        with pymupdf.open(path) as pdf:
            page=pdf[spec['page']-1]
            pix=page.get_pixmap(matrix=pymupdf.Matrix(scale,scale),alpha=False,colorspace=pymupdf.csRGB)
        image=Image.frombytes('RGB',(pix.width,pix.height),pix.samples)
        x0,y0,x1,y1=region['bbox_pixels'];pad=spec['padding_pixels']
        if not 0<=x0<x1<=pix.width or not 0<=y0<y1<=pix.height:raise ValueError('invalid_region')
        crop=image.crop((max(0,x0-pad),max(0,y0-pad),min(pix.width,x1+pad),min(pix.height,y1+pad)))
        crop_path=output/(source[:8]+'-'+region['field']+'.png');crop.save(crop_path)
        values=processor(images=crop,return_tensors='pt').pixel_values
        before=time.perf_counter()
        with torch.inference_mode():
            ids=model.generate(values,max_new_tokens=spec['max_new_tokens'],
                               num_beams=spec['num_beams'],do_sample=spec['do_sample'])
        text=processor.batch_decode(ids,skip_special_tokens=True)[0]
        results.append(dict(**region,page=spec['page'],crop_sha256=digest(crop_path),
                            crop_name=crop_path.name,text=text,elapsed_seconds=time.perf_counter()-before))
        save(output/'results.json',results)
        print(source[:8],region['field'],repr(text),flush=True)
    assert runtime_hashes(root)==frozen
    assert all(digest(sources[s])==s for s in {r['source_sha256'] for r in results})
    save(output/'integrity.json',dict(source_config_unchanged=True,source_hashes_verified=True,
         provider_calls=0,application_defaults_changed=False,regions=len(results),model_load_seconds=model_seconds))


if __name__=='__main__':main()
