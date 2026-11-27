"""Recover an unknown letter-grade cell only from two bound raster readings."""
import math
import re
import unicodedata
from .table_rows import captioned_numeric_lines

CELL_POLICY='raster-grade-cell-v1'
_N=r'\d{1,12}(?:[.,]\d{1,6})?'
_CELL=re.compile(_N+r'\s*[-–—÷]\s*'+_N+r'\s+(?P<glyph>[@©?])\s+'+_N+r'(?!\w|[.,]\d)')


def _fold(text):
    return ''.join(c for c in unicodedata.normalize('NFD',text.casefold()).replace('đ','d')
        if not unicodedata.combining(c))


def _letter_header(text):
    text=_fold(text)
    return bool(re.search(r'\b(?:letter grade|grade letter|diem chu)\b',text)
        or re.search(r'\bchu\b',text) and re.search(r'\b(?:thang|diem\d*)\b',text))


def has_suspect_cell(text):
    return bool(_CELL.search(text) and _letter_header(text))


def _eligible(lines):
    values=[row.get('text','') for row in lines]
    protected=captioned_numeric_lines(values);found=[]
    for index in sorted(protected):
        if not _CELL.search(values[index]):continue
        start=index
        while start-1 in protected:start-=1
        if _letter_header(' '.join(values[start:min(index,start+8)])):found.append(index)
    return found


def _box(box):
    return isinstance(box,(list,tuple)) and len(box)==4 and all(
        type(v) in (int,float) and math.isfinite(v) for v in box) and box[0]<box[2] and box[1]<box[3]


def _inside(inner,outer,pad=0):
    return (_box(inner) and _box(outer) and outer[0]-pad<=inner[0]<inner[2]<=outer[2]+pad
        and outer[1]-pad<=inner[1]<inner[3]<=outer[3]+pad)


def _confidence(value,minimum):
    return type(value) in (int,float) and math.isfinite(value) and minimum<=value<=1


def _same_glyph(first,second):
    if not _box(first) or not _box(second):return False
    area=lambda box:(box[2]-box[0])*(box[3]-box[1])
    overlap=max(0,min(first[2],second[2])-max(first[0],second[0]))*max(0,min(first[3],second[3])-max(first[1],second[1]))
    return overlap/(area(first)+area(second)-overlap)>=.5


def _identity():
    from .ocr_assets import RAPIDOCR_SHA256
    return {'package':'rapidocr-onnxruntime1.4.4','model_sha256':dict(RAPIDOCR_SHA256)}


def recover_cells(text,lines,symbols,observe,read_symbol,*,skip_lines=(),limit=4):
    """Change only a single suspect glyph; preserve every other source byte."""
    audit=dict(policy=CELL_POLICY,status='not_applicable',checked_cells=0,model_identity=None,corrections=[])
    if not isinstance(lines,list) or len(lines)>100000 or not isinstance(symbols,list) or len(symbols)>4096:
        return text,lines,audit
    indexes=_eligible(lines)
    if not indexes:return text,lines,audit
    selected=indexes[:max(0,min(4,limit))]
    if not selected:
        audit['status']='budget_exhausted';return text,lines,audit
    original_text=text;changes={};updated=[dict(row) for row in lines]
    try:
        for index in selected:
            row=lines[index];original=row['text'];cells=list(_CELL.finditer(original))
            if (len(cells)!=1 or len(original)>512 or text.count(original)!=1 or original in skip_lines
                    or not _box(row.get('bbox'))):continue
            cell=cells[0];glyph=cell['glyph']
            primary=[s for s in symbols if isinstance(s,dict) and s.get('text')==glyph
                and _inside(s.get('bbox'),row['bbox'],1)]
            if len(primary)!=1 or not _confidence(primary[0].get('confidence'),.8):continue
            primary=primary[0];audit['checked_cells']+=1
            observations,identity=observe(row['bbox'])
            if identity!=_identity():raise ValueError('unverified cell reader')
            audit.update(status='checked',model_identity=identity)
            choices=[o for o in observations if isinstance(o,dict) and isinstance(o.get('text'),str)
                and re.fullmatch('[A-Z]',o['text']) and _confidence(o.get('confidence'),.98)
                and _same_glyph(o.get('bbox'),primary['bbox'])]
            if len(choices)!=1:continue
            detected=choices[0];isolated=read_symbol(primary['bbox'])
            if (not isinstance(isolated,dict) or isolated.get('text')!=detected['text']
                or not _confidence(isolated.get('confidence'),.9)
                or not _same_glyph(isolated.get('bbox'),primary['bbox'])
                or not re.fullmatch('[0-9a-f]{64}',str(isolated.get('raster_sha256','')))):continue
            offset=cell.start('glyph');replacement=original[:offset]+detected['text']+original[offset+1:]
            changes[original]=replacement;updated[index]['text']=replacement
            audit['corrections'].append(dict(original=original,replacement=replacement,offset=offset,
                bbox=list(row['bbox']),render_scale=1.,primary={k:primary[k] for k in ['text','bbox','confidence']},
                observations=[dict(reader=reader,**{k:observation[k] for k in ['text','bbox','confidence']})
                    for reader,observation in [('rapidocr',detected),('tesseract-char',isolated)]],
                raster_sha256=isolated['raster_sha256']))
        for original,replacement in changes.items():text=text.replace(original,replacement,1)
        return text,updated,audit
    except Exception:
        audit.update(status='unavailable',model_identity=None,corrections=[])
        return original_text,lines,audit


def validate_cell_review(audit,bounds=None,text=None):
    """Reject invented values, reader identities or unbound worker edits."""
    if (not isinstance(audit,dict) or set(audit)!={'policy','status','checked_cells','model_identity','corrections'}
        or audit['policy']!=CELL_POLICY or audit['status'] not in {'checked','not_applicable','budget_exhausted','unavailable'}
        or type(audit['checked_cells']) is not int or not 0<=audit['checked_cells']<=4
        or audit['model_identity']!=(_identity() if audit['status']=='checked' else None)
        or not isinstance(audit['corrections'],list) or len(audit['corrections'])>audit['checked_cells']
        or audit['status']!='checked' and audit['corrections']):raise ValueError('invalid grade cell review')
    for row in audit['corrections']:
        if (not isinstance(row,dict) or set(row)!={'original','replacement','offset','bbox','render_scale','primary','observations','raster_sha256'}
            or not isinstance(row['original'],str) or not 0<len(row['original'])<=512
            or not isinstance(row['replacement'],str) or type(row['offset']) is not int
            or not 0<=row['offset']<len(row['original']) or not _box(row['bbox'])
            or bounds is not None and not _inside(row['bbox'],bounds)
            or type(row['render_scale']) not in (int,float) or not math.isfinite(row['render_scale']) or not 0<row['render_scale']<=4
            or not isinstance(row['primary'],dict) or set(row['primary'])!={'text','bbox','confidence'}
            or not _inside(row['primary']['bbox'],row['bbox'],2)
            or not _confidence(row['primary']['confidence'],.8)
            or row['primary']['text']!=row['original'][row['offset']]
            or not any(m.start('glyph')==row['offset'] for m in _CELL.finditer(row['original']))
            or not isinstance(row['observations'],list) or len(row['observations'])!=2
            or not isinstance(row['raster_sha256'],str) or not re.fullmatch('[0-9a-f]{64}',row['raster_sha256'])):
            raise ValueError('invalid grade cell correction')
        for reader,minimum,observation in zip(['rapidocr','tesseract-char'],[.98,.9],row['observations']):
            if (not isinstance(observation,dict) or set(observation)!={'reader','text','bbox','confidence'}
                or observation['reader']!=reader or not isinstance(observation['text'],str)
                or not re.fullmatch('[A-Z]',observation['text']) or not _confidence(observation['confidence'],minimum)
                or not _same_glyph(observation['bbox'],row['primary']['bbox'])
                or bounds is not None and not _inside(observation['bbox'],bounds)):
                raise ValueError('unbound grade cell reading')
        letter=row['observations'][0]['text']
        if (row['observations'][1]['text']!=letter
            or row['replacement']!=row['original'][:row['offset']]+letter+row['original'][row['offset']+1:]
            or text is not None and text.count(row['replacement'])!=1):raise ValueError('grade cell text mismatch')
        if text is not None:
            restored=text.replace(row['replacement'],row['original'],1)
            lines=[dict(text=line.strip()) for line in restored.splitlines() if line.strip()]
            if not any(lines[i]['text']==row['original'] for i in _eligible(lines)):
                raise ValueError('grade cell outside a letter-grade table')
    return audit
