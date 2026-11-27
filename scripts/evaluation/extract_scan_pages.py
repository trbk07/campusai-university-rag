import argparse
import hashlib
import json
import os
from pathlib import Path
import io


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--pdf',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--tessdata',type=Path,required=True)
    args=parser.parse_args()
    raw=args.pdf.read_bytes();digest=hashlib.sha256(raw).hexdigest()
    if args.output.exists():raise FileExistsError('source_ocr_output_already_exists')
    os.environ['OMP_THREAD_LIMIT']='1'
    import pymupdf
    import tesserocr
    from PIL import Image
    result=dict(kind='GOLD_AUTHORING_OCR_NOT_VERIFIED_GROUND_TRUTH',source_sha256=digest,
        extraction='tesserocr',engine_version=tesserocr.tesseract_version(),
        pymupdf_version=pymupdf.VersionBind,language='vie+eng',scale=2.5,
        tessdata_sha256={lang:hashlib.sha256((args.tessdata/(lang+'.traineddata')).read_bytes()).hexdigest()
            for lang in ('vie','eng')},pages=[],complete=False,provider_requests=0,
        visual_review='PENDING; OCR output is not an approved answer or evidence annotation')
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with pymupdf.open(stream=raw,filetype='pdf') as pdf,tesserocr.PyTessBaseAPI(
            path=str(args.tessdata.resolve()),lang='vie+eng') as api:
        for number,page in enumerate(pdf,1):
            image=page.get_pixmap(matrix=pymupdf.Matrix(2.5,2.5),colorspace=pymupdf.csGRAY).tobytes('png')
            with Image.open(io.BytesIO(image)) as frame:api.SetImage(frame);text=api.GetUTF8Text()
            result['pages'].append(dict(page=number,text=text,text_sha256=hashlib.sha256(text.encode()).hexdigest(),
                render_sha256=hashlib.sha256(image).hexdigest(),ocr_confidence_not_accuracy=api.MeanTextConf()))
            args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
            print('Source page '+str(number)+'/'+str(len(pdf))+' extracted; visual verification pending.',flush=True)
    result['complete']=True
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__=='__main__':main()
