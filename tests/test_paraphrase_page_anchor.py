"""Paraphrased claims may have one material page inside a wider kept quote."""
from dataclasses import replace
import hashlib
import pytest
from campusai.rag.source_citations import source_quote_anchor
from campusai.rag.citation_pages import quote_page,compact
from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.retrieval.hybrid import RetrievalResult

INTRO='Điều 3. Chương trình đào tạo\nThông tin chung về tổ chức học tập. Các yêu cầu của chương trình được trình bày dưới đây.'
BACHELOR='a) Chương trình cử nhân: 120 tín chỉ. Khối lượng thực tập nghề nghiệp tối thiểu 10 tín chỉ;'
ENGINEER='b) Chương trình kỹ sư: 150 tín chỉ. Khối lượng thực tập nghề nghiệp tối thiểu 12 tín chỉ;'
FACTS='4. Khối lượng tối thiểu:\n'+BACHELOR+'\n'+ENGINEER
TEXTS=['Khối lượng thực tập nghề nghiệp tối thiểu 10 tín chỉ đối với chương trình cử nhân.',
       'Khối lượng thực tập nghề nghiệp tối thiểu 12 tín chỉ đối với chương trình kỹ sư.']

def fixture(pages=None,texts=None):
    pages=pages or [INTRO,FACTS]
    content='\n'.join(pages)
    proof=dict(doc_id='owner',chunk_id='row',content_sha256=hashlib.sha256(content.encode()).hexdigest(),
               pages=[dict(page=i,text=t) for i,t in enumerate(pages,1)])
    row=RetrievalResult('row','owner',1,content,'text',1.,'fixture',dict(page_range=[1,len(pages)],
        source_name='rules.pdf',citation_page_windows=proof,heading_path=['Điều 3. Chương trình đào tạo']))
    claims=[dict(claim_id=str(i),text=t,citation_ids=['row']) for i,t in enumerate(texts or TEXTS)]
    return row,claims,content

def test_paraphrases_select_the_single_material_page_without_removing_quote_context():
    row,claims,quote=fixture()
    anchor=source_quote_anchor(row,claims,quote)
    assert anchor and quote_page(row,anchor)==2
    assert compact(anchor) in compact(quote) and INTRO in quote

def test_real_grounding_publishes_material_page_and_retains_the_full_quote_range():
    row,claims,quote=fixture()
    class Draft:
        def generate_json(self,*args,**kwargs):
            return dict(answer=' '.join(TEXTS),confidence='high',abstained=False,
                citations=[dict(chunk_id='row')],claims=claims)
    result=GroundedAnswerGenerator(Draft(),source_citations=True).answer('Thực tập nghề nghiệp tối thiểu cần bao nhiêu tín chỉ?',[row])
    assert not result.abstained
    cite=result.citations[0]
    assert cite.page==2 and cite.page_range==(1,2)
    assert cite.support_quote and compact(cite.support_quote) in compact(cite.quote)
    assert result.answer==' '.join(TEXTS)

def test_claims_split_across_physical_pages_do_not_invent_a_single_material_page():
    row,claims,quote=fixture([INTRO+'\n'+BACHELOR,ENGINEER])
    assert source_quote_anchor(row,claims,quote) is None

def test_two_pages_with_the_same_material_facts_remain_ambiguous():
    row,claims,quote=fixture([FACTS,FACTS])
    assert source_quote_anchor(row,claims,quote) is None

def test_facts_outside_the_public_quote_cannot_supply_the_anchor():
    row,claims,_=fixture()
    assert source_quote_anchor(row,claims,INTRO) is None

@pytest.mark.parametrize('replacement',['11 tín chỉ','10 năm'])
def test_wrong_value_or_unit_is_not_page_support(replacement):
    row,claims,quote=fixture(texts=[TEXTS[0].replace('10 tín chỉ',replacement),TEXTS[1]])
    assert source_quote_anchor(row,claims,quote) is None

@pytest.mark.parametrize('invalid',['doc_id','chunk_id','content_sha256','pages'])
def test_invalid_proof_is_never_used_for_paraphrase_alignment(invalid):
    row,claims,quote=fixture()
    proof={**row.metadata['citation_page_windows'],invalid:[] if invalid=='pages' else 'wrong'}
    row=replace(row,metadata={**row.metadata,'citation_page_windows':proof})
    assert source_quote_anchor(row,claims,quote) is None

def test_legacy_evidence_without_physical_page_proof_keeps_its_contract():
    row,claims,quote=fixture()
    row=replace(row,metadata={k:v for k,v in row.metadata.items() if k!='citation_page_windows'})
    assert source_quote_anchor(row,claims,quote) is None

def test_a_claim_jointly_citing_other_chunks_is_not_recast_as_one_page_proof():
    row,claims,quote=fixture()
    claims[0]['citation_ids'].append('other')
    assert source_quote_anchor(row,claims,quote) is None

def test_an_existing_complete_literal_anchor_is_preserved():
    row,claims,quote=fixture(texts=[BACHELOR,ENGINEER])
    assert source_quote_anchor(row,claims,quote)==BACHELOR+'\n'+ENGINEER

def test_the_same_numbers_on_an_unrelated_page_are_not_material_support():
    other='Thông báo học phí: phí đăng ký là 10 tín chỉ, điều chỉnh khác là 12 tín chỉ. Không có thông tin về chương trình hay thực tập.'
    row,claims,quote=fixture([other,FACTS])
    anchor=source_quote_anchor(row,claims,quote)
    assert anchor and quote_page(row,anchor)==2

def test_unprinted_claim_negation_cannot_be_supported_by_numeric_overlap():
    texts=[t.replace('Khối lượng thực tập','Không cần khối lượng thực tập') for t in TEXTS]
    row,claims,quote=fixture(texts=texts)
    assert source_quote_anchor(row,claims,quote) is None
