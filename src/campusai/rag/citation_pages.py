"""Read-only physical-page proof, separate from retrieval and source facts."""
from dataclasses import replace
import hashlib
import json
import re
import unicodedata


def compact(text):
    return ' '.join(unicodedata.normalize('NFC',text).split())


def quote_page(result, quote):
    """Prove the first quote page, or return None for invalid/ambiguous proof."""
    proof=result.metadata.get('citation_page_windows')
    if proof is None:return result.page  # Legacy evidence keeps its contract.
    if (not isinstance(proof,dict) or proof.get('doc_id')!=result.doc_id
            or proof.get('chunk_id')!=result.chunk_id
            or proof.get('content_sha256')!=hashlib.sha256(result.content.encode()).hexdigest()):return None
    pages=proof.get('pages');low,high=result.page_range
    if not isinstance(pages,list) or not pages or len(pages)>4:return None
    numbers=[];pieces=[];spans=[];offset=0
    for page in pages:
        if not isinstance(page,dict) or type(page.get('page')) is not int or not isinstance(page.get('text'),str):return None
        number=page['page']
        if not low<=number<=high or number in numbers:return None
        text=compact(page['text']);numbers.append(number);pieces.append(text)
        spans.append((offset,offset+len(text),number));offset+=len(text)+1
    if numbers!=list(range(low,high+1)) or sum(map(len,pieces))>32768:return None
    target=compact(quote)
    if not target:return None
    source=' '.join(pieces);owners=set()
    for match in re.finditer(re.escape(target),source):
        owner=next((page for start,end,page in spans if start<=match.start()<end),None)
        if owner is not None:owners.add(owner)
    return next(iter(owners)) if len(owners)==1 else None


def bind_page_windows(results, reader):
    """Bind already retrieved IDs to bounded source pages; no writes or OCR."""
    from pathlib import Path
    from .document_scope import DocumentScopeUnavailable
    try:
        registry_path=reader._inside(reader.store/'registry.json',[reader.store])
        if registry_path.stat().st_size>4*1024*1024:return results
        registry=json.loads(registry_path.read_text(encoding='utf-8'))
    except (OSError,ValueError,TypeError):return results
    cached={};bound=[]
    for result in results:
        low,high=result.page_range
        if result.content_type!='text' or low==high or high-low>=4:
            bound.append(result);continue
        identity=result.doc_id
        key=(identity,result.metadata.get('ocr_pages_sha256'))
        if key not in cached:
            pages=None
            try:
                if not re.fullmatch(r'[0-9a-f]{64}',identity):raise ValueError('invalid_identity')
                record=registry.get(identity)
                if not isinstance(record,dict) or record.get('doc_id')!=identity or record.get('status')!='succeeded':raise ValueError('not_registered')
                source=reader._inside(Path(record['source_path']),reader.source_roots)
                if source.suffix.lower()!='.pdf' or source.stat().st_size>50*1024*1024:raise ValueError('source_limit')
                with source.open('rb') as stream:source_bytes=stream.read(50*1024*1024+1)
                if len(source_bytes)>50*1024*1024 or hashlib.sha256(source_bytes).hexdigest()!=identity:raise ValueError('source_hash')
                if key[1]:
                    path=reader._inside(reader.store/identity/'ocr-pages.json',[reader.store])
                    if path.stat().st_size>8*1024*1024:raise ValueError('cache_limit')
                    raw=path.read_bytes()
                    if hashlib.sha256(raw).hexdigest()!=key[1]:raise ValueError('cache_hash')
                    records=json.loads(raw)['pages'];pages={}
                    for page in records:
                        number=page['page']
                        if type(number) is not int or number<1 or number in pages or not isinstance(page['text'],str):raise ValueError('invalid_pages')
                        pages[number]=page['text']
                else:
                    import pymupdf
                    needed={n for r in results if r.doc_id==identity and r.content_type=='text'
                            and 0<=r.page_range[1]-r.page_range[0]<4
                            for n in range(r.page_range[0],r.page_range[1]+1)}
                    with pymupdf.open(stream=source_bytes,filetype='pdf') as pdf:
                        pages={n:pdf[n-1].get_text() for n in needed if 1<=n<=len(pdf)}
            except (OSError,ValueError,TypeError,KeyError,DocumentScopeUnavailable):pages=None
            cached[key]=pages
        pages=cached[key]
        try:
            if isinstance(pages,dict):selected=[dict(page=n,text=pages[n]) for n in range(low,high+1)]
            else:selected=None
            if selected and sum(len(p['text']) for p in selected)<=32768:
                proof=dict(doc_id=identity,chunk_id=result.chunk_id,
                    content_sha256=hashlib.sha256(result.content.encode()).hexdigest(),pages=selected)
                result=replace(result,metadata={**result.metadata,'citation_page_windows':proof})
        except (OSError,ValueError,TypeError,KeyError,IndexError):pass
        bound.append(result)
    return bound
