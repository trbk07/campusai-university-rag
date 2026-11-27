"""Restore an equality bar only when the original raster proves its strokes."""
import hashlib
import math
import re

RELATION_POLICY='raster-comparison-v2-fragmented-chevron'
_OPERAND=r'(?:[+-]?\d+(?:[.,]\d+)?(?:\s*[A-Za-z])?|[A-Za-z]|[A-Z]{2,4})(?:_\d+)?'
_LEFT=re.compile(r'(?<!\w)'+_OPERAND+r'\s*$')
_RIGHT=re.compile(r'^\s*'+_OPERAND+r'(?!\w)')


def _box(box):
    return (isinstance(box,(list,tuple)) and len(box)==4 and all(
        not isinstance(v,bool) and isinstance(v,(int,float)) and math.isfinite(v) for v in box)
        and box[0]<box[2] and box[1]<box[3])


def inclusive_operator(image,box,direction):
    """A separate short underline under an oriented chevron, not a grid rule."""
    import numpy as np
    import cv2
    pixels=np.asarray(image)
    if direction not in {'<','>'} or not _box(box) or pixels.ndim not in {2,3}:return None
    height,width=pixels.shape[:2];x0,y0,x1,y1=map(int,box)
    if not 0<=x0<x1<=width or not 0<=y0<y1<=height or x1-x0>128 or y1-y0>128:return None
    # Include the edge outside the OCR box so a long table/underline cannot
    # masquerade as an isolated bar just because recognition clipped its ends.
    pad=max(2,round((x1-x0)*.2))
    left=max(0,x0-pad);right=min(width,x1+pad)
    top=max(0,y0-pad);bottom=min(height,y1+pad)
    crop=pixels[top:bottom,left:right]
    if crop.ndim==3:
        if crop.shape[2]!=3:return None
        crop=cv2.cvtColor(crop,cv2.COLOR_RGB2GRAY)
    if crop.dtype!=np.uint8:return None
    ink=(crop<160).astype(np.uint8)
    if not .02<float(ink.mean())<.45:return None
    count,labels,stats,_=cv2.connectedComponentsWithStats(ink,8)
    components=[(i,tuple(map(int,stats[i]))) for i in range(1,count)
        if stats[i,cv2.CC_STAT_AREA]>=max(3,(x1-x0)*.12)]
    ordered=sorted(components,key=lambda item:item[1][1])
    if len(ordered)==2:
        (angle_id,angle),(_,bar)=ordered
        angle_ids=[angle_id]
    elif len(ordered)==3:
        # A faint scan can break the diagonal by one or a few raster pixels.
        # Group only two substantial, vertically adjoining chevron fragments.
        # Evaluate their ORIGINAL pixels below; no stroke is drawn or filled.
        (first_id,first),(second_id,second),(_,bar)=ordered
        fx,fy,fw,fh,fa=first;sx,sy,sw,sh,sa=second
        ax=min(fx,sx);ay=min(fy,sy);aw=max(fx+fw,sx+sw)-ax;ah=max(fy+fh,sy+sh)-ay
        if (not sy<=fy+fh<=sy+max(1,round(.1*ah))
                or min(fa,sa)<.15*(fa+sa)):
            return None
        gap=max(2,min(6,round(.2*aw)))
        near=cv2.dilate((labels==first_id).astype(np.uint8),np.ones((2*gap+1,2*gap+1),np.uint8))
        if not np.any(near & (labels==second_id)):
            return None
        angle=(ax,ay,aw,ah,fa+sa);angle_ids=[first_id,second_id]
    else:
        return None
    ax,ay,aw,ah,area=angle;bx,by,bw,bh,barea=bar
    if (aw<8 or ah<7 or not .55<=aw/ah<=2.5 or bh>max(2,.3*ah)
            or not .7*aw<=bw<=1.25*aw or barea<.65*bw*bh
            or not 1<=by-(ay+ah)<=.6*ah
            or abs(bx-ax)>.25*aw or abs(bx+bw-ax-aw)>.25*aw
            or bx==0 or bx+bw==ink.shape[1]):return None
    centers=[]
    for row in range(ay,ay+ah):
        xs=np.flatnonzero(np.isin(labels[row],angle_ids))
        if not len(xs):return None
        centers.append(float(xs.mean()))
    quarter=max(1,ah//4);middle=centers[max(0,ah//2-quarter//2):ah//2+quarter//2+1]
    edge1=float(np.mean(centers[:quarter]));edge2=float(np.mean(centers[-quarter:]));tip=float(np.mean(middle))
    if len(angle_ids)>1 and abs(edge1-edge2)>.25*aw:
        return None  # Displaced fragments cannot masquerade as two chevron arms.
    sign=1 if direction=='<' else -1
    if min(sign*(edge1-tip),sign*(edge2-tip))<.25*aw:return None
    return dict(angle=list(angle),bar=list(bar),raster_sha256=hashlib.sha256(crop.tobytes()).hexdigest())


def recover_relations(image,text,lines,symbols,*,skip_lines=(),limit=64):
    """Bind primary OCR symbols to unique lines and change no other character."""
    audit=dict(policy=RELATION_POLICY,checked_glyphs=0,corrections=[])
    if not isinstance(text,str) or not isinstance(lines,list) or len(lines)>100000:return text,lines,audit
    if not isinstance(symbols,list) or len(symbols)>4096:return text,lines,audit
    selected=symbols[:max(0,min(64,limit))]
    corrected=[dict(row) for row in lines];by_line={}
    for symbol in selected:
        if not isinstance(symbol,dict) or symbol.get('text') not in {'<','>','≤','≥'} or not _box(symbol.get('bbox')):continue
        sx0,sy0,sx1,sy1=symbol['bbox']
        owners=[i for i,row in enumerate(lines) if _box(row.get('bbox')) and
            row['bbox'][0]-1<=sx0<sx1<=row['bbox'][2]+1 and row['bbox'][1]-1<=sy0<sy1<=row['bbox'][3]+1]
        if len(owners)==1:by_line.setdefault(owners[0],[]).append(symbol)
    for index,observations in by_line.items():
        row=lines[index];original=row.get('text')
        if not isinstance(original,str) or len(original)>2048 or text.count(original)!=1 or original in skip_lines:continue
        offsets=[i for i,char in enumerate(original) if char in '<>≤≥']
        observations=sorted(observations,key=lambda item:item['bbox'][0])
        if len(offsets)!=len(observations) or any(original[i]!=s['text'] for i,s in zip(offsets,observations)):continue
        changes=[]
        for offset,symbol in zip(offsets,observations):
            operator=original[offset];confidence=symbol.get('confidence')
            if (operator not in '<>' or isinstance(confidence,bool) or not isinstance(confidence,(int,float))
                    or not math.isfinite(confidence) or not .9<=confidence<=1
                    or not _LEFT.search(original[:offset]) or not _RIGHT.match(original[offset+1:])
                    or original[offset+1:offset+2]=='='):continue
            audit['checked_glyphs']+=1
            proof=inclusive_operator(image,symbol['bbox'],operator)
            if proof is None:continue
            changes.append(dict(offset=offset,original=operator,replacement='≤' if operator=='<' else '≥',
                bbox=list(symbol['bbox']),confidence=confidence,**proof))
        if not changes:continue
        characters=list(original)
        for change in changes:characters[change['offset']]=change['replacement']
        replacement=''.join(characters);text=text.replace(original,replacement,1)
        corrected[index]['text']=replacement
        audit['corrections'].append(dict(original=original,replacement=replacement,bbox=list(row['bbox']),render_scale=1.,edits=changes))
    return text,corrected,audit


def validate_relation_review(audit,bounds=None,text=None):
    """Reject malformed worker proofs and changes to operands, words or direction."""
    if (not isinstance(audit,dict) or set(audit)!={'policy','checked_glyphs','corrections'}
            or audit['policy']!=RELATION_POLICY or type(audit['checked_glyphs']) is not int
            or not 0<=audit['checked_glyphs']<=64 or not isinstance(audit['corrections'],list)
            or len(audit['corrections'])>64):raise ValueError('invalid relation review')
    total=0
    def valid_box(box):
        return _box(box) and (bounds is None or bounds[0]<=box[0]<box[2]<=bounds[2] and bounds[1]<=box[1]<box[3]<=bounds[3])
    for row in audit['corrections']:
        if (not isinstance(row,dict) or set(row)!={'original','replacement','bbox','render_scale','edits'}
                or not isinstance(row['original'],str) or not 0<len(row['original'])<=2048
                or not isinstance(row['replacement'],str) or not valid_box(row['bbox'])
                or isinstance(row['render_scale'],bool) or not isinstance(row['render_scale'],(int,float))
                or not math.isfinite(row['render_scale']) or not 0<row['render_scale']<=4
                or not isinstance(row['edits'],list) or not row['edits']):raise ValueError('invalid relation line')
        chars=list(row['original']);seen=set()
        for edit in row['edits']:
            if (not isinstance(edit,dict) or set(edit)!={'offset','original','replacement','bbox','confidence','angle','bar','raster_sha256'}
                    or type(edit['offset']) is not int or not 0<=edit['offset']<len(chars) or edit['offset'] in seen
                    or edit['original'] not in {'<','>'} or chars[edit['offset']]!=edit['original']
                    or edit['replacement']!=('≤' if edit['original']=='<' else '≥')
                    or not valid_box(edit['bbox']) or isinstance(edit['confidence'],bool)
                    or not isinstance(edit['confidence'],(int,float)) or not math.isfinite(edit['confidence'])
                    or not .9<=edit['confidence']<=1 or not isinstance(edit['raster_sha256'],str)
                    or not re.fullmatch('[0-9a-f]{64}',edit['raster_sha256'])):raise ValueError('invalid relation edit')
            if any(not isinstance(edit[name],list) or len(edit[name])!=5
                   or any(type(v) is not int or v<0 for v in edit[name]) for name in ['angle','bar']):raise ValueError('invalid relation geometry')
            if any(not 0<edit[name][2]<=256 or not 0<edit[name][3]<=256
                   or not 0<edit[name][4]<=edit[name][2]*edit[name][3] for name in ['angle','bar']):
                raise ValueError('impossible relation geometry')
            if not (row['bbox'][0]-2<=edit['bbox'][0]<edit['bbox'][2]<=row['bbox'][2]+2
                    and row['bbox'][1]-2<=edit['bbox'][1]<edit['bbox'][3]<=row['bbox'][3]+2):
                raise ValueError('relation glyph outside owning line')
            chars[edit['offset']]=edit['replacement'];seen.add(edit['offset']);total+=1
        if ''.join(chars)!=row['replacement'] or text is not None and text.count(row['replacement'])!=1:
            raise ValueError('relation replacement not bound to output')
    if total>audit['checked_glyphs']:raise ValueError('relation proof count mismatch')
    return audit
