"""Pixel-only numeric crop experiment; never reads expected field values."""
import argparse
import hashlib
import json
from pathlib import Path
import os
import time


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--regions',type=Path,required=True)
    parser.add_argument('--sources',type=Path,required=True)
    parser.add_argument('--tessdata',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    root=Path.cwd().resolve();out=args.output.resolve()
    if not out.is_relative_to(root):raise ValueError('output_outside_workspace')
    out.mkdir(parents=True,exist_ok=False)
    sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
    save=lambda name,value:(out/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n','utf-8')
    spec=json.loads(args.regions.read_text('utf-8'))
    sources={s['sha256']:args.sources.parent/'sources'/s['name'] for s in json.loads(args.sources.read_text('utf-8'))}
    assert all(sha(path)==s for s,path in sources.items())
    os.environ['OMP_THREAD_LIMIT']='1'
    import numpy as np
    import pymupdf
    from PIL import Image
    import tesserocr
    from .trace_three_school_run import runtime_hashes
    frozen=runtime_hashes(root)
    policy=dict(blue_over_red=35,blue_over_green=20,red_max=200,minimum_ink_fraction=.003,
                protocols=['rgb-psm7','blue-mask-psm7','blue-mask-psm8'],numeric_alphabet='0123456789')
    save('manifest.json',dict(kind='PREREGISTERED_LOCAL_NUMERIC_PIXEL_DIAGNOSTIC',policy=policy,
        regions_sha256=sha(args.regions),runtime_files_sha256=frozen,provider_calls=0,
        expected_values_in_inference=False,application_defaults_changed=False,
        tessdata_sha256={lang:sha(args.tessdata/(lang+'.traineddata')) for lang in ['vie','eng']}))
    results=[]
    for region in spec['regions']:
        source=region['source_sha256']
        with pymupdf.open(sources[source]) as doc:
            pix=doc[spec['page']-1].get_pixmap(matrix=pymupdf.Matrix(spec['render_scale'],spec['render_scale']),alpha=False,colorspace=pymupdf.csRGB)
        image=Image.frombytes('RGB',(pix.width,pix.height),pix.samples)
        x0,y0,x1,y1=region['bbox_pixels'];pad=spec['padding_pixels']
        image=image.crop((max(0,x0-pad),max(0,y0-pad),min(pix.width,x1+pad),min(pix.height,y1+pad)))
        array=np.asarray(image).astype(np.int16)
        ink=((array[:,:,2]-array[:,:,0]>policy['blue_over_red'])
             & (array[:,:,2]-array[:,:,1]>policy['blue_over_green'])
             & (array[:,:,0]<policy['red_max']))
        fraction=float(ink.mean())
        masked=Image.fromarray(np.where(ink,0,255).astype('uint8'))
        used_mask=fraction>=policy['minimum_ink_fraction']
        if used_mask:masked.save(out/(source[:8]+'-'+region['field']+'-blue-mask.png'))
        for protocol in policy['protocols']:
            started=time.perf_counter()
            psm=8 if protocol.endswith('psm8') else 7
            applied=protocol.startswith('blue-mask') and used_mask
            with tesserocr.PyTessBaseAPI(path=str(args.tessdata),lang='vie+eng',psm=psm) as api:
                api.SetVariable('tessedit_char_whitelist',policy['numeric_alphabet'])
                api.SetImage(masked if applied else image)
                text=api.GetUTF8Text().strip();confidence=api.MeanTextConf()
            results.append(dict(**region,protocol=protocol,mask_applied=applied,
                                chromatic_ink_fraction=fraction,text=text,confidence=confidence,
                                elapsed_seconds=time.perf_counter()-started))
        save('results.json',results)
        print(source[:8],region['field'],[(r['protocol'],r['text']) for r in results[-3:]],flush=True)
    assert runtime_hashes(root)==frozen and all(sha(path)==s for s,path in sources.items())
    save('integrity.json',dict(source_config_unchanged=True,source_hashes_verified=True,outputs=len(results),
                               provider_calls=0,application_defaults_changed=False))


if __name__=='__main__':main()
