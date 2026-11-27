"""Only visible comparison-glyph strokes may restore a missing equality bar."""
import copy
import numpy as np
import pytest
from PIL import Image,ImageDraw


def glyph(direction='<',bar=True,scale=1,kind='normal'):
    image=Image.new('L',(100,65),255);draw=ImageDraw.Draw(image)
    points=[(28,8),(10,20),(28,32)] if direction=='<' else [(10,8),(28,20),(10,32)]
    draw.line(points,fill=0,width=2)
    if bar:
        box=(10,40,28,41)
        if kind=='long_rule':box=(0,40,99,41)
        if kind=='offset':box=(26,40,44,41)
        if kind=='too_far':box=(10,58,28,59)
        draw.rectangle(box,fill=0)
    if kind=='dot':draw.rectangle((18,40,19,41),fill=0)
    image=image.resize((100*scale,65*scale),Image.Resampling.NEAREST)
    bottom=60 if kind=='too_far' else 43 if bar or kind=='dot' else 34
    return np.asarray(image),[8*scale,6*scale,31*scale,bottom*scale]


@pytest.mark.parametrize('direction',['<','>'])
@pytest.mark.parametrize('scale',[1,2,3])
def test_independent_bar_and_chevron_restore_inclusive_operator(direction,scale):
    from campusai.ingestion.ocr_relations import inclusive_operator
    image,box=glyph(direction,scale=scale)
    assert inclusive_operator(image,box,direction) is not None


@pytest.mark.parametrize('kind',['strict','dot','long_rule','offset','too_far','wrong_direction'])
def test_strict_comparison_noise_or_a_table_rule_cannot_acquire_equality(kind):
    from campusai.ingestion.ocr_relations import inclusive_operator
    image,box=glyph(bar=kind not in {'strict','dot'},kind=kind)
    assert inclusive_operator(image,box,'>' if kind=='wrong_direction' else '<') is None


def example():
    left,box=glyph()
    image=np.full((65,220),255,np.uint8);image[:,:100]=left
    strict,strict_box=glyph(bar=False);image[:,110:210]=strict
    text='c) Progress rule: 4Q < R < 7Q;'
    lines=[dict(text=text,bbox=[0,0,220,65])]
    symbols=[dict(text='<',bbox=box,confidence=.99),
             dict(text='<',bbox=[strict_box[0]+110,strict_box[1],strict_box[2]+110,strict_box[3]],confidence=.99)]
    return image,text,lines,symbols


def test_only_pixel_proven_operator_changes_every_number_and_word_survives():
    from campusai.ingestion.ocr_relations import recover_relations
    image,text,lines,symbols=example();before=copy.deepcopy(lines)
    updated,layout,audit=recover_relations(image,text,lines,symbols)
    assert updated=='c) Progress rule: 4Q ≤ R < 7Q;'
    assert layout[0]['text']==updated and lines==before
    assert audit['checked_glyphs']==2 and len(audit['corrections'])==1


@pytest.mark.parametrize('kind',['low_confidence','nan_confidence','duplicate_text','wrong_count','outside_box','not_math','overlapping_pass'])
def test_ambiguous_binding_preserves_original_text(kind):
    from campusai.ingestion.ocr_relations import recover_relations
    image,text,lines,symbols=example();skip=[]
    if kind=='low_confidence':symbols[0]['confidence']=.6
    if kind=='nan_confidence':symbols[0]['confidence']=float('nan')
    if kind=='duplicate_text':text+='\n'+text
    if kind=='wrong_count':symbols=symbols[:1]
    if kind=='outside_box':symbols[0]['bbox']=[-1,0,15,25]
    if kind=='not_math':text=lines[0]['text']='A prose comparison between colleges < schools < documents'
    if kind=='overlapping_pass':skip=[text]
    updated,_,audit=recover_relations(image,text,lines,symbols,skip_lines=skip)
    assert updated==text and not audit['corrections']


@pytest.mark.parametrize('kind',['number','direction','offset','outside_page','outside_line','scale','confidence','raster_hash','geometry','count'])
def test_worker_proof_cannot_authorize_a_different_fact_or_unbound_coordinate(kind):
    from campusai.ingestion.ocr_relations import recover_relations,validate_relation_review
    image,text,lines,symbols=example();updated,_,audit=recover_relations(image,text,lines,symbols)
    assert validate_relation_review(audit,[0,0,220,65],updated)==audit
    bad=copy.deepcopy(audit);row=bad['corrections'][0];edit=row['edits'][0]
    if kind=='number':row['replacement']=row['replacement'].replace('7Q','8Q')
    if kind=='direction':edit['replacement']='≥'
    if kind=='offset':edit['offset']=0
    if kind=='outside_page':edit['bbox']=[221,2,225,8]
    if kind=='outside_line':row['bbox']=[150,1,219,64]
    if kind=='scale':row['render_scale']=float('nan')
    if kind=='confidence':edit['confidence']=True
    if kind=='raster_hash':edit['raster_sha256']='not a source digest'
    if kind=='geometry':edit['bar'][4]=0
    if kind=='count':bad['checked_glyphs']=0
    with pytest.raises(ValueError):validate_relation_review(bad,[0,0,230,65],updated)
