"""Captioned numeric rows stay literal and do not become numbered sections."""
import pytest
from campusai.ingestion.chunker import make_chunks
from campusai.retrieval.bm25_index import BM25Index

ROWS=['I - 9,1 - 12 ALPHA 4,2','2 Module Alpha 7,2 - 9,0 BETA 3,1',
      '3 Common group 5,3 - 7,1 @ 2,4','4 | shared value 3,2 - 5,2 DELTA 1,2']


@pytest.mark.parametrize('caption',['Bảng 7: Phân bố học phần','Bang 7: Phan bo hoc phan','Table 7: Module distribution'])
@pytest.mark.parametrize('layout',[None,{'bold':True,'is_larger_font':True}])
def test_numeric_rows_keep_the_caption_columns_and_original_corrupt_symbols(caption,layout):
    block=[caption,'STT MODULE RANGE LABEL VALUE',*ROWS[:3],'wrapped group label',ROWS[3]]
    lines=['Article 3. Assessment',*block,'5. Review procedure','Apply with a signed form.']
    page=dict(page=6,text='\n'.join(lines))
    if layout:page['lines_meta']=[layout]*len(lines)
    chunks=make_chunks([page],'fixture',{})
    table=next(chunk for chunk in chunks if caption in chunk.content)
    assert '\n'.join(block) in table.content
    assert table.page_range==(6,6) and len(table.content)<=2400
    assert '5. Review procedure' not in table.content
    assert all(row not in table.heading_path for row in ROWS)
    assert '@' in table.content and 'GAMMA' not in table.content


def test_compact_uppercase_rows_are_not_joined_as_multiline_headings():
    text='TABLE 4: RESULTS\nINDEX SCORE VALUE\n1 A 91 4\n2 B 82 3\n3 C 73 2'
    chunks=make_chunks([dict(page=3,text=text)],'fixture',{})
    assert text in chunks[0].content


def test_numeric_table_can_contain_integer_cells_and_missing_value_placeholders():
    lines=['Table 2: Participation','INDEX PERIOD REGISTERED COMPLETED',
           '1 Autumn 184 172','2 Winter 165 150','3 Spring 155 149','4 Summer PASS -',
           '5 Review','Review applications are signed.']
    chunks=make_chunks([dict(page=2,text='\n'.join(lines))],'fixture',{})
    table=next(chunk for chunk in chunks if lines[0] in chunk.content)
    assert '\n'.join(lines[:6]) in table.content
    assert lines[6] not in table.content
    assert any(lines[6] in chunk.heading_path for chunk in chunks)


def test_query_for_the_caption_retrieves_the_complete_literal_row_run():
    caption='Table 7: Module distribution'
    chunks=make_chunks([dict(page=4,text='\n'.join([caption,'INDEX MODULE RANGE VALUE',*ROWS]))],'fixture',{})
    items=[dict(chunk_id=c.chunk_id,content=c.content,metadata=c.metadata) for c in chunks]
    hits=BM25Index(items).search('module distribution range',top_k=1)
    assert hits
    best=next(item for item in items if item['chunk_id']==hits[0][0])
    assert all(row in best['content'] for row in ROWS)


@pytest.mark.parametrize('prefix',['','Table 1: Notes\n','Table 1: Notes\nGENERAL REQUIREMENTS\n'])
def test_numbered_prose_and_real_sections_are_not_silently_converted_to_a_table(prefix):
    lines=['1 Admission','2 Registration','3 Graduation']
    chunks=make_chunks([dict(page=1,text=prefix+'\n'.join(lines))],'fixture',{})
    assert all(any(line in c.heading_path for c in chunks) for line in lines)


def test_table_context_does_not_cross_an_article_or_physical_page():
    caption='Table 8: Marks'
    first='\n'.join([caption,'INDEX COURSE RANGE VALUE',*ROWS,'Article 9. Applications'])
    chunks=make_chunks([dict(page=2,text=first),dict(page=3,text='1 New section\nApply here.')],'fixture',{})
    table=next(c for c in chunks if caption in c.content)
    assert all(row in table.content for row in ROWS)
    assert 'Article 9. Applications' not in table.content and table.page_range==(2,2)
    assert any('1 New section' in c.heading_path for c in chunks)


@pytest.mark.parametrize('render',[None,'gray-small-print-tail-v5'])
def test_previous_v11_job_identity_remains_readable_but_is_not_current(render):
    from campusai.ingestion.background import state
    options=state.normalize_options(dict(enable_ocr=True,ocr_backend='tesseract'))
    previous=state._producer_identity('d'*64,options,current=True,
        chunker_version='structure-v11-literal-clock-rows',render_policy=render)
    assert previous!=state.job_identity('d'*64,options)
    assert previous in state.accepted_job_identities('d'*64,options)
