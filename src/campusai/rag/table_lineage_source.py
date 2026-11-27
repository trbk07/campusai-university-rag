"""Read-only native cell geometry binding for current and legacy indexes."""
from dataclasses import replace
from functools import lru_cache
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re

@lru_cache(maxsize=32)
def _native_page(path,identity,page,signature,max_bytes):
    # Immutable bytes prevent mixing one source identity with another PDF's geometry.
    with Path(path).open('rb') as stream:data=stream.read(max_bytes+1)
    if len(data)>max_bytes or hashlib.sha256(data).hexdigest()!=identity:return ()
    import pymupdf
    import pdfplumber
    from ..ingestion.docling_parser import visible_page_text,_visible_characters,_page_lines
    from ..ingestion.table_extractor import _visible_native_page,_page_packet
    with pymupdf.open(stream=data,filetype='pdf') as document:
        if not 1<=page<=len(document):return ()
        native=document[page-1]
        if not visible_page_text(native).strip():return ()
        # The parser already proved clean pages have no hidden spans. Keep
        # their original extraction path; character filtering is necessary
        # only when an invisible span actually needs removal.
        ignored=_page_lines(native)[2]
        characters=_visible_characters(native) if ignored else None
    with pdfplumber.open(BytesIO(data)) as document:
        visible=(_visible_native_page(document.pages[page-1],characters)
                 if characters is not None else document.pages[page-1])
        packet=_page_packet(visible,identity,page)
    found=[]
    for record in packet['records']:
        proof=record.get('proof',{}).get('table_cell_lineage')
        if proof is not None:
            found.append((dict(headers=record['rows'][0],rows=record['rows'][1:]),proof))
    return tuple(found)

def bind_native_lineage(results,reader):
    from .document_scope import DocumentScopeUnavailable
    from .observation import emit
    clean=[replace(r,metadata={k:v for k,v in r.metadata.items() if k!='table_cell_lineage'})
           if r.content_type=='table' and isinstance(r.metadata,dict) else r for r in results]
    try:
        path=reader._inside(reader.store/'registry.json',[reader.store])
        if path.stat().st_size>4*1024*1024:return clean
        registry=json.loads(path.read_text(encoding='utf8'))
    except (OSError,ValueError):return clean
    bound=[]
    for result,updated in zip(results,clean):
        if result.content_type=='table' and isinstance(result.metadata,dict) and re.fullmatch(r'[0-9a-f]{64}',result.doc_id):
            try:
                data=json.loads(result.content[result.content.index('{"headers"'):])
                record=registry[result.doc_id]
                source=reader._inside(Path(record['source_path']),reader.source_roots)
                stat=source.stat()
                if stat.st_size>reader.max_bytes:raise DocumentScopeUnavailable('table_source_too_large')
                if not 1<=result.page<=reader.max_pages:raise DocumentScopeUnavailable('table_page_outside_budget')
                signature=(stat.st_dev,stat.st_ino,stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns)
                matches=[proof for grid,proof in _native_page(str(source),result.doc_id,result.page,signature,reader.max_bytes)
                         if grid==dict(headers=data.get('headers'),rows=data.get('rows'))]
                if len(matches)==1:
                    updated=replace(result,metadata={**result.metadata,'table_cell_lineage':matches[0]})
                    emit('table_geometry_bound',doc_id=result.doc_id,chunk_id=result.chunk_id,page=result.page)
            except (OSError,ValueError,KeyError,TypeError,RuntimeError) as error:
                emit('table_geometry_unavailable',doc_id=result.doc_id,chunk_id=result.chunk_id,error_type=type(error).__name__)
        bound.append(updated)
    return bound
