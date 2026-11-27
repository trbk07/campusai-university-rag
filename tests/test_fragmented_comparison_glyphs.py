"""A one-pixel diagonal break must not hide an independently printed bar."""
import copy
import numpy as np
import pytest
from PIL import Image


def broken_glyph(direction='<',scale=1,kind='inclusive'):
    # A source-shaped small-print chevron, with one missing diagonal pixel.
    rows=['...............','...............','...........#...',
          '.........###...','.......###.....','.....##........',
          '...##..........','...##..........','......#........',
          '.......##......','.........###...','...........##..',
          '...............','...............','...............',
          '...#########...','...............','...............']
    ink=np.array([[char=='#' for char in row] for row in rows])
    if kind=='strict':ink[15]=False
    if kind=='long_rule':ink[15,:]=True
    if kind=='dot':ink[15]=False;ink[15,7:9]=True
    if kind=='detached':ink[8:12]=np.roll(ink[8:12],-5,axis=1)
    if kind=='extra_component':ink[1,0:3]=True
    if kind=='touching_bar':ink[12:16,11]=True
    if direction=='>':ink=ink[:,::-1]
    pixels=np.where(ink,0,255).astype(np.uint8)
    pixels=np.asarray(Image.fromarray(pixels).resize((15*scale,18*scale),Image.Resampling.NEAREST))
    # Symbol coordinates encompass both the chevron and the independent bar.
    box=[1*scale,2*scale,14*scale,16*scale]
    return pixels,box


@pytest.mark.parametrize('direction',['<','>'])
@pytest.mark.parametrize('scale',[1,2,3])
def test_source_pixel_fragments_with_an_independent_bar_are_inclusive(direction,scale):
    from campusai.ingestion.ocr_relations import inclusive_operator
    pixels,box=broken_glyph(direction,scale)
    proof=inclusive_operator(pixels,box,direction)
    assert proof is not None
    # A proof may group existing ink; it must not invent raster area.
    assert proof['angle'][4]==21*scale*scale


@pytest.mark.parametrize('kind',['strict','long_rule','dot','detached','extra_component','touching_bar'])
@pytest.mark.parametrize('direction',['<','>'])
def test_fragment_recovery_cannot_turn_noise_or_rules_into_an_equality_bar(kind,direction):
    from campusai.ingestion.ocr_relations import inclusive_operator
    pixels,box=broken_glyph(direction,kind=kind)
    assert inclusive_operator(pixels,box,direction) is None


def test_fragmented_chevron_must_still_face_the_primary_ocr_direction():
    from campusai.ingestion.ocr_relations import inclusive_operator
    pixels,box=broken_glyph('<')
    assert inclusive_operator(pixels,box,'>') is None


def test_recovery_preserves_every_operand_word_and_strict_neighbour():
    from campusai.ingestion.ocr_relations import recover_relations,validate_relation_review
    pixels,box=broken_glyph();strict,other=broken_glyph(kind='strict')
    image=np.full((18,40),255,np.uint8);image[:,:15]=pixels;image[:,24:39]=strict
    text='Progress interval: 7Q < R < 11Q.'
    lines=[dict(text=text,bbox=[0,0,40,18])]
    symbols=[dict(text='<',bbox=box,confidence=.99),
             dict(text='<',bbox=[other[0]+24,other[1],other[2]+24,other[3]],confidence=.99)]
    original=copy.deepcopy(lines)
    updated,layout,audit=recover_relations(image,text,lines,symbols)
    assert updated=='Progress interval: 7Q ≤ R < 11Q.'
    assert lines==original and layout[0]['text']==updated
    assert len(audit['corrections'])==1 and len(audit['corrections'][0]['edits'])==1
    assert validate_relation_review(audit,[0,0,40,18],updated)==audit


@pytest.mark.parametrize('confidence',[.89,float('nan'),True])
def test_primary_ocr_confidence_stays_mandatory(confidence):
    from campusai.ingestion.ocr_relations import recover_relations
    pixels,box=broken_glyph();text='7Q < R'
    updated,_,audit=recover_relations(pixels,text,[dict(text=text,bbox=[0,0,15,18])],
        [dict(text='<',bbox=box,confidence=confidence)])
    assert updated==text and not audit['corrections']


def test_previous_current_producer_ledger_is_readable_but_not_current():
    from campusai.ingestion.background import state
    options=state.normalize_options(dict(enable_ocr=True,ocr_backend='tesseract'))
    previous=state._producer_identity('e'*64,options,current=True,
        chunker_version='structure-v14-indexed-table-rows',
        render_policy='gray-small-print-grade-cells-v7')
    assert previous!=state.job_identity('e'*64,options)
    assert previous in state.accepted_job_identities('e'*64,options)
