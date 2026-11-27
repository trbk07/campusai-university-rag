"""Legacy geometry binding preserves source identity, budgets and files."""
import hashlib,json
from dataclasses import replace
import pytest
from campusai.rag.document_scope import RegisteredDocumentScopeReader
from campusai.rag import table_lineage_source as binding
from campusai.retrieval.hybrid import RetrievalResult
from test_native_cell_lineage import GRID,proof

def fixture(tmp_path):
    store=tmp_path/'store';source_bytes=b'parser is mocked for this binding test'
    identity=hashlib.sha256(source_bytes).hexdigest()
    source=store/'uploads'/identity/'source.pdf';source.parent.mkdir(parents=True)
    source.write_bytes(source_bytes)
    registry={identity:dict(doc_id=identity,source_path=str(source))}
    (store/'registry.json').write_text(json.dumps(registry),encoding='utf8')
    row=RetrievalResult('grid',identity,2,json.dumps(GRID,ensure_ascii=False),'table',1.,'test',
        dict(table_cell_lineage=proof(),retained='yes'))
    return RegisteredDocumentScopeReader(store),row,source,registry

def test_exact_grid_is_bound_without_mutating_input_or_files(tmp_path,monkeypatch):
    reader,row,source,registry=fixture(tmp_path)
    before={str(p):p.read_bytes() for p in reader.store.rglob('*') if p.is_file()}
    monkeypatch.setattr(binding,'_native_page',lambda *args:((GRID,proof()),))
    fresh=reader.bind_citation_pages([replace(row,metadata={'retained':'yes'})])[0]
    assert fresh.metadata['table_cell_lineage']==proof()
    assert fresh.content==row.content and fresh.metadata['retained']=='yes'
    assert {str(p):p.read_bytes() for p in reader.store.rglob('*') if p.is_file()}==before

@pytest.mark.parametrize('failure',['outside_root','missing_owner','corrupt_registry','changed_grid','corrupt_content','page_budget','byte_budget','unreadable_pdf'])
def test_unproved_geometry_cannot_keep_a_cached_proof(tmp_path,monkeypatch,failure):
    reader,row,source,registry=fixture(tmp_path)
    if failure!='unreadable_pdf':monkeypatch.setattr(binding,'_native_page',lambda *args:((GRID,proof()),))
    if failure=='outside_root':registry[row.doc_id]['source_path']=str(tmp_path/'outside.pdf')
    if failure=='missing_owner':registry={}
    if failure in {'outside_root','missing_owner'}:(reader.store/'registry.json').write_text(json.dumps(registry),encoding='utf8')
    if failure=='corrupt_registry':(reader.store/'registry.json').write_text('{bad',encoding='utf8')
    if failure=='changed_grid':
        data=json.loads(row.content);data['rows'][0][1]='Other';row=replace(row,content=json.dumps(data,ensure_ascii=False))
    if failure=='corrupt_content':row=replace(row,content='{broken table}')
    if failure=='page_budget':row=replace(row,page=reader.max_pages+1)
    if failure=='byte_budget':reader.max_bytes=1
    result=reader.bind_citation_pages([row])[0]
    assert 'table_cell_lineage' not in result.metadata
    assert result.content==row.content and result.metadata['retained']=='yes'

def test_source_hash_mismatch_cannot_reach_pdf_parsing(tmp_path):
    path=tmp_path/'untrusted.bin';path.write_bytes(b'not a pdf')
    assert binding._native_page(str(path),'0'*64,2,('test-mismatch',),1024)==()
