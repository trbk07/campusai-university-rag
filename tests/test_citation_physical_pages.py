"""Quote location is distinct from the first page of a retrieved passage."""
import hashlib,json
from dataclasses import replace
import pytest
from campusai.rag.grounding import GroundedAnswerGenerator,validate_citation
from campusai.retrieval.hybrid import RetrievalResult


def result(pages):
    body='Article 14. Service\nInitial administrative rules.\nA replacement certificate requires a signed application.'
    proof=dict(doc_id='owner',chunk_id='rule',content_sha256=hashlib.sha256(body.encode()).hexdigest(),
               pages=[dict(page=p,text=t) for p,t in pages])
    return RetrievalResult('rule','owner',4,body,'text',1.,'fixture',
        {'source_name':'manual.pdf','page_range':[4,5],'citation_page_windows':proof})


class Payload:
    def generate_json(self,*a,**kw):
        return dict(answer='A replacement certificate requires a signed application.',abstained=False,
            confidence='high',citations=[{'chunk_id':'rule'}],claims=[dict(claim_id='c',
            text='A replacement certificate requires a signed application.',citation_ids=['rule'])])


def generate(row):
    return GroundedAnswerGenerator(Payload(),source_citations=True).answer('What does a replacement certificate require?',[row],'en')


def test_source_resolved_quote_on_second_page_keeps_original_chunk_and_range():
    row=result([(4,'Article 14. Service\nInitial administrative rules.'),
                (5,'A replacement certificate requires a signed application.')])
    answer=generate(row)
    assert not answer.abstained and answer.citations[0].page==5
    assert answer.citations[0].chunk_id=='rule' and answer.citations[0].page_range==(4,5)
    assert validate_citation(answer.citations[0],row,require_quote=True).valid


def test_a_repeated_quote_on_two_pages_cannot_choose_one_page():
    text='A replacement certificate requires a signed application.'
    assert generate(result([(4,text),(5,text)])).abstained


@pytest.mark.parametrize('variant',['foreign_doc','foreign_chunk','stale_body','outside_range','duplicate_page'])
def test_malformed_page_proof_cannot_authorize_a_new_coordinate(variant):
    row=result([(4,'Initial administrative rules.'),(5,'A replacement certificate requires a signed application.')])
    proof=row.metadata['citation_page_windows']
    if variant=='foreign_doc':proof['doc_id']='other'
    if variant=='foreign_chunk':proof['chunk_id']='other'
    if variant=='stale_body':proof['content_sha256']='0'*64
    if variant=='outside_range':proof['pages'][1]['page']=9
    if variant=='duplicate_page':proof['pages'][1]['page']=4
    assert generate(row).abstained


def test_nonquoted_page_text_never_enters_the_generation_prompt():
    row=result([(4,'PRIVATE_UNUSED_PARAGRAPH'),(5,'A replacement certificate requires a signed application.')])
    assert 'PRIVATE_UNUSED_PARAGRAPH' not in GroundedAnswerGenerator(None).prompt('What is required?',[row])


def test_a_page_gap_cannot_be_joined_into_a_quote():
    row=result([(4,'A replacement certificate'),(6,'requires a signed application.')])
    row.metadata['page_range']=[4,6]
    assert generate(row).abstained


def test_legacy_evidence_without_page_proof_keeps_existing_validation_contract():
    row=result([]);row.metadata.pop('citation_page_windows')
    answer=generate(row)
    assert not answer.abstained and answer.citations[0].page==4


def registered(tmp_path, *, ocr=False):
    import pymupdf
    from campusai.rag.document_scope import RegisteredDocumentScopeReader
    pdf=pymupdf.open()
    for number in range(1,6):
        page=pdf.new_page()
        text=('A replacement certificate requires a signed application.' if number==5 else 'Initial administrative rules.')
        page.insert_text((50,50),text)
    data=pdf.tobytes();pdf.close()
    identity=hashlib.sha256(data).hexdigest()
    upload=tmp_path/'uploads'/identity;upload.mkdir(parents=True)
    path=upload/'manual.pdf';path.write_bytes(data)
    registry={identity:dict(doc_id=identity,status='succeeded',source_path=str(path),page_count=5)}
    (tmp_path/'registry.json').write_text(json.dumps(registry),encoding='utf-8')
    row=replace(result([]),doc_id=identity,metadata={'page_range':[4,5],'source_name':'manual.pdf'})
    if ocr:
        cached=tmp_path/identity;cached.mkdir()
        raw=json.dumps(dict(pages=[dict(page=n,text=('A replacement certificate requires a signed application.'
            if n==5 else 'Initial administrative rules.')) for n in range(1,6)])).encode()
        (cached/'ocr-pages.json').write_bytes(raw)
        row.metadata['ocr_pages_sha256']=hashlib.sha256(raw).hexdigest()
    return RegisteredDocumentScopeReader(tmp_path),row,path


@pytest.mark.parametrize('ocr',[False,True])
def test_registered_native_and_verified_ocr_sources_bind_physical_pages(tmp_path,ocr):
    reader,row,_=registered(tmp_path,ocr=ocr)
    before={str(p):p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()}
    bound=reader.bind_citation_pages([row])[0]
    assert bound.content==row.content and bound.page==row.page and bound.score==row.score
    assert generate(bound).citations[0].page==5
    assert before=={str(p):p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()}


@pytest.mark.parametrize('failure',['source_hash','ocr_hash','outside_root','unregistered'])
def test_unverified_source_cannot_supply_page_windows(tmp_path,failure):
    reader,row,source=registered(tmp_path,ocr=True)
    if failure=='source_hash':source.write_bytes(source.read_bytes()+b'changed')
    if failure=='ocr_hash':row.metadata['ocr_pages_sha256']='0'*64
    if failure=='outside_root':
        registry=json.loads((tmp_path/'registry.json').read_text())
        registry[row.doc_id]['source_path']=str(tmp_path/'elsewhere.pdf')
        (tmp_path/'registry.json').write_text(json.dumps(registry))
    if failure=='unregistered':(tmp_path/'registry.json').write_text('{}')
    assert 'citation_page_windows' not in reader.bind_citation_pages([row])[0].metadata


def test_actual_query_service_binds_pages_before_grounding(tmp_path):
    from campusai.rag.service import CampusAIQueryService
    from campusai.retrieval.bm25_index import BM25Index
    from campusai.retrieval.hybrid import HybridRetriever
    reader,row,_=registered(tmp_path/'store')
    index=tmp_path/'index'
    BM25Index([dict(chunk_id=row.chunk_id,doc_id=row.doc_id,page=row.page,
        content=row.content,content_type=row.content_type,metadata=row.metadata)]).save(index/row.doc_id/'bm25.json')
    service=CampusAIQueryService(HybridRetriever(index),GroundedAnswerGenerator(Payload(),source_citations=True),
                                document_scope_reader=reader)
    try:
        from campusai.request_timings import capture_request
        with capture_request() as timing:
            answer=service.ask('What does a replacement certificate require?',doc_ids=[row.doc_id],mode='bm25',language='en')
        assert not answer.abstained and answer.citations[0].page==5
        assert service.last_retrieval[0].page==4
        assert timing['stage_calls']['citation_page_binding']==1
    finally:service.close()
