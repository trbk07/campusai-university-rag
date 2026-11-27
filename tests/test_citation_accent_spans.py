"""A diacritic-only OCR difference must not move the source quote backwards."""
import hashlib
from dataclasses import replace
import pytest
from campusai.retrieval.hybrid import RetrievalResult
from campusai.rag.source_citations import source_quote
from campusai.rag.citation_pages import quote_page


def fixture():
    first='Điểm học phần được miễn học và công nhận tín chỉ.\n'
    intro='Điều 8.\nTổ chức xét đề án\n1.\n'
    clause='a) Lam đề án tốt nghiệp có khói lượng 9 tin chỉ.'
    second=intro+clause+'\n'+('Quy định tiếp theo về chương trình đào tạo.\n'*40)
    body=first+second
    row=RetrievalResult('passage','source',40,body,'text',1.,'fixture',{'page_range':[40,41],
        'citation_page_windows':dict(doc_id='source',chunk_id='passage',
            content_sha256=hashlib.sha256(body.encode()).hexdigest(),
            pages=[dict(page=40,text=first),dict(page=41,text=second)])})
    return row,clause


def test_diacritic_only_claim_resolves_verbatim_supporting_sentence():
    row,clause=fixture()
    quote=source_quote(row,[dict(text='Làm đề án tốt nghiệp có khối lượng 9 tín chỉ.',citation_ids=['passage'])])
    assert clause in quote and quote in row.content
    assert 'Điểm học phần được miễn' not in quote
    assert quote_page(row,quote)==41


def test_punctuation_numeric_values_and_negation_are_not_folded_away():
    row,_=fixture()
    from campusai.rag.source_citations import _claim_spans
    assert _claim_spans('Học phí là 1,5 triệu đồng.','Học phí là 15 triệu đồng.')==[]
    assert _claim_spans('Khối lượng 9 tín chỉ.','Khối lượng 19 tín chỉ.')==[]
    negative=RetrievalResult('negative','source',1,'Không phải nộp hồ sơ.','text',1.,'fixture',{})
    quote=source_quote(negative,[dict(text='Phải nộp hồ sơ.',citation_ids=['negative'])])
    assert quote=='Không phải nộp hồ sơ.'


def test_folded_ambiguous_clauses_do_not_choose_a_different_named_object():
    from campusai.rag.source_citations import _claim_spans
    source='Môn Tự học có 3 tín chỉ.\nMôn Từ học có 3 tín chỉ.'
    assert _claim_spans(source,'Môn Tu học có 3 tín chỉ.')==[]


def test_exact_accented_occurrence_keeps_precedence():
    from campusai.rag.source_citations import _claim_spans
    source='Môn Tự học có 3 tín chỉ.\nMôn Từ học có 3 tín chỉ.'
    spans=_claim_spans(source,'Môn Từ học có 3 tín chỉ.')
    assert len(spans)==1 and source[slice(*spans[0])]=='Môn Từ học có 3 tín chỉ.'


@pytest.mark.parametrize('unit',['tín chỉ','tin chỉ','tín chi','tin chi'])
def test_source_credit_unit_diacritics_do_not_change_a_quantity(unit):
    from campusai.rag.claims import align_claims,extract_claims
    from campusai.rag.evidence import EvidenceRegistry
    row=RetrievalResult('rule','source',1,f'Đề án có khối lượng 9 {unit}.','text',1.,'fixture',{})
    claim=extract_claims('Đề án có khối lượng 9 tín chỉ.')[0]
    verdict=align_claims([claim],EvidenceRegistry([row]),{claim.claim_id:('rule',)})[0]
    assert verdict.status=='supported'
    wrong=replace(claim,text='Đề án có khối lượng 19 tín chỉ.')
    assert align_claims([wrong],EvidenceRegistry([row]),{claim.claim_id:('rule',)})[0].status!='supported'


def test_support_page_can_differ_from_governing_context_start_without_losing_context():
    from campusai.rag.grounding import GroundedAnswerGenerator,validate_citation
    first='Điều 8.\n1.\nThủ tục xét đề án được tổ chức vào đầu học kỳ như sau:\n'
    second='a) Lam đề án tốt nghiệp có khói lượng 9 tin chỉ.\n'+('Nội dung khác.\n'*150)
    body=first+second
    row=RetrievalResult('rule','source',40,body,'text',1.,'fixture',{'page_range':[40,41],'source_name':'manual.pdf',
        'citation_page_windows':dict(doc_id='source',chunk_id='rule',
            content_sha256=hashlib.sha256(body.encode()).hexdigest(),
            pages=[dict(page=40,text=first),dict(page=41,text=second)])})
    class Draft:
        def generate_json(self,*args,**kwargs):
            return dict(answer='Làm đề án tốt nghiệp có khối lượng 9 tín chỉ.',abstained=False,confidence='high',
                citations=[dict(chunk_id='rule')],claims=[dict(claim_id='c',
                    text='Làm đề án tốt nghiệp có khối lượng 9 tín chỉ.',citation_ids=['rule'])])
    answer=GroundedAnswerGenerator(Draft(),source_citations=True).answer('Đề án có bao nhiêu tín chỉ?',[row])
    assert not answer.abstained
    cite=answer.citations[0]
    assert 'đầu học kỳ' in cite.quote
    assert cite.page==41 and cite.page_range==(40,41)
    assert cite.support_quote=='Lam đề án tốt nghiệp có khói lượng 9 tin chỉ.'
    assert answer.to_public_dict()['citations'][0]['support_quote']==cite.support_quote
    from campusai.rag.schemas import validate_release_response
    public=answer.to_public_dict()
    public['citations'][0]['support_quote']='Invented supporting text.'
    assert not validate_release_response(public)[0]
    assert validate_citation(cite,row,require_quote=True).valid
    assert not validate_citation(replace(cite,support_quote='Nội dung bịa.'),row).valid
    assert not validate_citation(replace(cite,page=40),row).valid
    import copy
    invalid=replace(row,metadata=copy.deepcopy(row.metadata))
    invalid.metadata['citation_page_windows']['pages'][0]['text']='Unrelated first-page material.'
    assert not validate_citation(cite,invalid).valid


def test_pdf_preview_uses_literal_support_anchor_and_preserves_legacy_quotes():
    import shutil,subprocess
    if not shutil.which('node'):pytest.skip('Node required for actual preview function behavior')
    script=r'''
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const nodes=new Map(),calls=[];
const context=vm.createContext({assert,
 $:key=>{if(!nodes.has(key))nodes.set(key,{removeAttribute(){},replaceChildren(child){this.child=child}});return nodes.get(key)},
 showDialog(){},request:async()=>({document:{name:'Source',file_available:true,page_count:80}}),
 post:async(url,body)=>{calls.push(body);return {page:body.quote==='Actual supporting clause.'?41:40,matched:body.quote!=='OCR supporting clause.'}},
 document:{createElement:()=>({})},errorText:e=>{throw e},nodes,calls});
const source=fs.readFileSync('src/campusai/ui/features/documents.js','utf8');
const start=source.indexOf('export async function preview(');
const end=source.indexOf('\nfunction renderUploadSelection',start);
vm.runInContext(source.slice(start,end).replace('export ',''),context);
(async()=>{
 await vm.runInContext("preview('source',41,{quote:'Governing context and actual supporting clause.',support_quote:'Actual supporting clause.',page_range:[40,41]})",context);
 assert.equal(calls[0].quote,'Actual supporting clause.');
 assert(nodes.get('#preview-body').child.src.endsWith('#page=41'));
 await vm.runInContext("preview('source',40,{quote:'Legacy full quote.',page_range:[40,41]})",context);
 assert.equal(calls[1].quote,'Legacy full quote.');
 await vm.runInContext("preview('source',41,{quote:'OCR context.',support_quote:'OCR supporting clause.',page_range:[40,41]})",context);
 assert(nodes.get('#preview-body').child.src.endsWith('#page=41'));
})().catch(error=>{console.error(error);process.exitCode=1});
'''
    subprocess.run(['node','-e',script],check=True,capture_output=True,text=True)


def test_answer_cache_keeps_support_anchor_and_page_for_next_preview(tmp_path):
    from campusai.rag.grounding import Citation,GroundedAnswer
    from campusai.rag.claims import Claim
    from campusai.rag.cache import RAGAnswerCache
    cite=Citation('rule','source',41,'Governing context. Actual supporting clause.',
        source_name='manual.pdf',page_range=(40,41),support_quote='Actual supporting clause.')
    claim=Claim('c','Actual supporting clause.',citation_ids=('rule',),status='supported')
    answer=GroundedAnswer('Actual supporting clause.',(cite,),'high',False,claims=(claim,))
    with RAGAnswerCache(str(tmp_path/'answers.sqlite')) as cache:
        cache.put('question',answer)
        restored=cache.get('question')
        assert restored is not None and restored.cache_hit
        assert restored.citations[0].support_quote==cite.support_quote
        assert restored.to_public_dict()['citations'][0]['page']==41
        assert restored.to_public_dict()['citations'][0]['support_quote']==cite.support_quote
