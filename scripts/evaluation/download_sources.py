import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request,urlopen


def download(manifest,directory,*,allow_unpinned=False):
    directory=Path(directory).resolve()
    directory.mkdir(parents=True,exist_ok=True)
    rows=[]
    for source in manifest['sources']:
        name=source['filename']
        if Path(name).name!=name or not name.endswith('.pdf'):
            raise ValueError('invalid_source_filename')
        expected=source.get('sha256')
        if not expected and not allow_unpinned:
            raise ValueError('source_hash_required')
        url=source['url']
        if urlsplit(url).scheme!='https':
            raise ValueError('https_source_required')
        destination=directory/name
        try:
            if destination.exists():
                raw=destination.read_bytes();final_url=url;cached=True
            else:
                request=Request(url,headers={'User-Agent':'CampusAI-benchmark/1.0','Accept':'application/pdf'})
                with urlopen(request,timeout=45) as response:
                    final_url=response.url
                    if urlsplit(final_url).scheme!='https':raise ValueError('insecure_source_redirect')
                    raw=response.read(50*1024*1024+1)
                cached=False
            if len(raw)>50*1024*1024 or not raw.startswith(b'%PDF-'):
                raise ValueError('invalid_or_oversized_pdf')
            digest=hashlib.sha256(raw).hexdigest()
            if expected and digest!=expected:raise ValueError('source_hash_mismatch')
            import pymupdf
            with pymupdf.open(stream=raw,filetype='pdf') as pdf:
                pages=len(pdf)
                native_characters=[len(page.get_text().strip()) for page in pdf]
            if not destination.exists():destination.write_bytes(raw)
            rows.append(dict(id=source['id'],ok=True,sha256=digest,bytes=len(raw),pages=pages,
                native_characters_per_page=native_characters,hash_pinned=bool(expected),
                final_url=final_url,cached=cached,path=str(destination)))
        except Exception as exc:
            rows.append(dict(id=source['id'],ok=False,error=type(exc).__name__,detail=str(exc)))
    return dict(kind='SOURCE_DOWNLOAD_NOT_GOLD_OR_MODEL_EVALUATION',provider_requests=0,
        sources=rows,all_downloaded=all(row['ok'] for row in rows))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--manifest',type=Path,required=True)
    parser.add_argument('--directory',type=Path,required=True)
    parser.add_argument('--receipt',type=Path,required=True)
    parser.add_argument('--allow-unpinned',action='store_true')
    args=parser.parse_args()
    result=download(json.loads(args.manifest.read_text(encoding='utf-8')),args.directory,
        allow_unpinned=args.allow_unpinned)
    args.receipt.parent.mkdir(parents=True,exist_ok=True)
    args.receipt.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({**result,'sources':[{k:v for k,v in row.items()
        if k not in {'native_characters_per_page','path'}} for row in result['sources']]}))
    return 0 if result['all_downloaded'] else 1


if __name__=='__main__':raise SystemExit(main())
