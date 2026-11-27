"""One isolated local OCR process. Stdout is a bounded JSON-lines protocol."""
import hashlib
import json
import math
import os
from pathlib import Path
import sys

RENDER_POLICY = 'gray-small-print-grade-cells-relations-v8'


def _symbols(api,allowed):
    """Copy symbol geometry before a later OCR pass resets the recognizer."""
    import tesserocr
    rows=[]
    try:
        iterator=api.GetIterator()
        for _ in range(30000):
            if iterator is None:break
            value=iterator.GetUTF8Text(tesserocr.RIL.SYMBOL)
            if value in allowed:
                box=iterator.BoundingBox(tesserocr.RIL.SYMBOL)
                if box:rows.append(dict(text=value,bbox=list(box),confidence=iterator.Confidence(tesserocr.RIL.SYMBOL)/100))
                if len(rows)>=4096:break
            if not iterator.Next(tesserocr.RIL.SYMBOL):break
    except Exception:
        return []  # Optional geometric recovery cannot destroy primary OCR.
    return rows


def relation_symbols(api):
    return _symbols(api,{'<','>','≤','≥'})


def refine_grade_cells(api,page,image,scale,text,lines,symbols,reader,*,origin=(0,0),skip_lines=(),limit=4):
    """Read suspect cells in upright raster coordinates, including rotated PDFs."""
    import pymupdf as fitz
    import numpy as np
    import tesserocr
    from campusai.ingestion.ocr_grade_cells import recover_cells
    def observe(box):
        reader._load()
        a,b,c,d=box
        clip=(fitz.Rect((a+origin[0])/scale,(b+origin[1])/scale,
            (c+origin[0])/scale,(d+origin[1])/scale)+(-10,-5,10,5)) & page.rect
        if clip.is_empty or clip.get_area()*9>600000:return [],reader.identity
        pix=page.get_pixmap(matrix=fitz.Matrix(3,3),clip=clip,colorspace=fitz.csRGB,alpha=False)
        pixels=np.frombuffer(pix.samples,dtype=np.uint8).reshape(pix.height,pix.width,3)
        observations,_=reader.engine(pixels)
        return [dict(text=value,confidence=float(confidence),bbox=[
            (min(p[0] for p in points)+pix.x)/3*scale-origin[0],
            (min(p[1] for p in points)+pix.y)/3*scale-origin[1],
            (max(p[0] for p in points)+pix.x)/3*scale-origin[0],
            (max(p[1] for p in points)+pix.y)/3*scale-origin[1]])
            for points,value,confidence in observations or []],reader.identity
    def isolated(box):
        a,b,c,d=box
        if not (0<=a<c<=image.width and 0<=b<d<=image.height and 3<=c-a<=128 and 5<=d-b<=128):return {}
        left=max(0,math.floor(a)-3);top=max(0,math.floor(b)-3)
        crop=image.crop((left,top,min(image.width,math.ceil(c)+3),min(image.height,math.ceil(d)+3)))
        api.SetPageSegMode(tesserocr.PSM.SINGLE_CHAR)
        api.SetImage(crop.resize((crop.width*3,crop.height*3)))
        value=api.GetUTF8Text().strip();confidence=api.MeanTextConf()/100
        iterator=api.GetIterator();observed=iterator.BoundingBox(tesserocr.RIL.SYMBOL) if iterator else None
        if not observed:return {}
        return dict(text=value,confidence=confidence,bbox=[left+observed[0]/3,top+observed[1]/3,
            left+observed[2]/3,top+observed[3]/3],raster_sha256=hashlib.sha256(crop.tobytes()).hexdigest())
    updated,layout,audit=recover_cells(text,lines,symbols,observe,isolated,
        skip_lines=skip_lines,limit=min(4,limit,reader.remaining))
    reader.remaining-=audit['checked_cells']
    if audit['status']=='unavailable':reader.unavailable=True
    return updated,layout,audit


def physical_cell_review(audit,physical,scale):
    return {**audit,'corrections':[{**row,'bbox':physical(row['bbox']),'render_scale':scale,
        'primary':{**row['primary'],'bbox':physical(row['primary']['bbox'])},
        'observations':[{**observation,'bbox':physical(observation['bbox'])}
            for observation in row['observations']]} for row in audit['corrections']]}


def physical_relation_review(audit, physical, scale):
    """Keep glyph raster proof while converting only its source coordinates."""
    return {**audit,'corrections':[{**row,'bbox':physical(row['bbox']),'render_scale':scale,
        'edits':[{**edit,'bbox':physical(edit['bbox'])} for edit in row['edits']]}
        for row in audit['corrections']]}


def refine_line_tails(api, image, text, lines):
    """Repeat only suspect physical lines, never choose a whole-page rewrite."""
    import numpy as np
    import tesserocr
    from campusai.ingestion.ocr_line_tails import recover_line_tails
    def read(box, scale):
        if (box[2]-box[0])*(box[3]-box[1])*scale**2 > 1_000_000:
            return '', 0.
        crop = image.crop(box)
        if scale != 1:
            crop = crop.resize((crop.width*scale, crop.height*scale))
        api.SetPageSegMode(tesserocr.PSM.SINGLE_LINE)
        api.SetImage(crop)
        return api.GetUTF8Text().strip(), api.MeanTextConf()/100
    return recover_line_tails(np.asarray(image), text, lines, read)


def paper_like(image):
    """Do not mistake photographic texture for fine print on a light page."""
    import numpy as np
    pixels = np.asarray(image)
    return pixels.ndim == 2 and (pixels >= 225).mean() >= .85 and (pixels < 160).mean() <= .18


def text_render_scale(image, scale, *, max_scale=3.):
    """Spend extra pixels only on several consistently small printed lines.

    Projection is a rendering hint, never text proof or an accuracy score.
    Short decorations, isolated rules and photographs keep the ordinary path.
    """
    import numpy as np
    if scale >= max_scale: return scale
    gray = np.asarray(image)
    if gray.ndim != 2 or min(gray.shape) < 40 or not paper_like(image): return scale
    active = (gray < 160).sum(axis=1) >= max(8, gray.shape[1] * .01)
    edges = np.flatnonzero(np.diff(np.r_[False, active, False]))
    heights = edges[1::2] - edges[::2]
    heights = heights[(heights >= 5) & (heights <= 40)]
    if len(heights) < 6: return scale
    median = float(np.median(heights))
    if median > 10: return scale
    # A large persistent gutter identifies separate columns. Do not change
    # their segmentation into a single block merely because the text is small.
    ink = gray < 160
    rows = active & (ink.mean(axis=1) < .6)
    columns = ink[rows].sum(axis=0) >= max(2, rows.sum() * .01)
    occupied = np.flatnonzero(columns)
    if not len(occupied): return scale
    interior = columns[occupied[0]:occupied[-1] + 1]
    edges = np.flatnonzero(np.diff(np.r_[True, interior, True]))
    if any(edges[1::2] - edges[::2] >= max(4, len(interior) * .025)): return scale
    return min(max_scale, scale * 16 / median)


def render_page(page, scale, *, clip=None):
    """Render displayed content, preserving overlays, masks and physical origin."""
    import pymupdf as fitz
    from PIL import Image
    area = (clip or page.rect).get_area()
    if area * scale ** 2 > 20_000_000: raise ValueError('OCR pixel limit')
    options = dict(alpha=False, colorspace=fitz.csGRAY)
    if clip is not None: options['clip'] = clip
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), **options)
    image = Image.frombytes('L', (pix.width, pix.height), pix.samples)
    if not paper_like(image):
        options['colorspace'] = fitz.csRGB
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), **options)
        return pix, Image.frombytes('RGB', (pix.width, pix.height), pix.samples), scale
    selected = min(text_render_scale(image, scale), math.sqrt(20_000_000 / area))
    if selected > scale * 1.05:
        scale = selected
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), **options)
        image = Image.frombytes('L', (pix.width, pix.height), pix.samples)
    return pix, image, scale


def emit(value):
    print(json.dumps(value, ensure_ascii=True, allow_nan=False), flush=True)


def main():
    # Set before importing native libraries, only in this child process.
    os.environ['OMP_THREAD_LIMIT'] = '1'
    os.environ['OMP_NUM_THREADS'] = '1'
    from contextlib import redirect_stdout
    # Package/native imports can print notices; stdout is exclusively JSON RPC.
    with redirect_stdout(sys.stderr):
        from campusai.ingestion.ocr_symbols import RasterLabelVerifier, has_ambiguous_label
    import pymupdf as fitz
    from PIL import Image
    import tesserocr
    raw_request = sys.stdin.readline(2 * 1024 * 1024 + 1)
    if len(raw_request) > 2 * 1024 * 1024:
        raise ValueError('OCR request size limit exceeded')
    request = json.loads(raw_request)
    directory = Path(request['data_dir'])
    models = request['model_sha256']
    if set(models) != {'vie', 'eng'}:
        raise ValueError('invalid OCR languages')
    for language, expected in models.items():
        if hashlib.sha256((directory / (language + '.traineddata')).read_bytes()).hexdigest() != expected:
            raise ValueError('OCR asset changed')
    scale = request['scale']
    if not isinstance(scale, (int, float)) or not math.isfinite(scale) or not 0 < scale <= 4:
        raise ValueError('invalid OCR scale')
    with fitz.open(request['path']) as pdf, tesserocr.PyTessBaseAPI(
            path=str(directory), lang='vie+eng', oem=tesserocr.OEM.LSTM_ONLY,
            psm=tesserocr.PSM.AUTO) as api:
        label_verifier=RasterLabelVerifier()
        emit({'type': 'ready', 'engine': 'tesseract-vie-eng',
              'tesseract_version': tesserocr.tesseract_version().splitlines()[0],
              'render_policy': RENDER_POLICY,
              'model_sha256': models})
        for number in request['page_numbers']:
            if type(number) is not int or not 1 <= number <= len(pdf):
                raise ValueError('invalid OCR physical page')
            page = pdf[number - 1]
            regions = request.get('hybrid_regions', {}).get(str(number))
            if regions:
                # Inspect each displayed raster region independently. Rendering
                # retains masks, clipping and overlays, unlike raw image bytes.
                # Native text in a background region is deduplicated by geometry.
                lines, audits, texts, confidences = [], [], [], []
                relation_review={'policy':'raster-comparison-v1','checked_glyphs':0,'corrections':[]}
                cell_review={'policy':'raster-grade-cell-v1','status':'not_applicable','checked_cells':0,'model_identity':None,'corrections':[]}
                bounds = page.rect * page.derotation_matrix
                for region in regions:
                    expected = fitz.Rect(region)
                    if expected.is_empty or not bounds.contains(expected):
                        raise ValueError('image region outside page')
                    if expected.get_area() * scale ** 2 > 20_000_000:
                        emit({'type': 'limit'}); return 2
                    pix, image, render_scale = render_page(page, scale, clip=expected * page.rotation_matrix)
                    api.SetPageSegMode(tesserocr.PSM.SINGLE_BLOCK if render_scale > scale * 1.05 else tesserocr.PSM.AUTO)
                    api.SetImage(image)
                    text = api.GetUTF8Text()
                    confidence = api.MeanTextConf() / 100
                    iterator = api.GetIterator()
                    region_lines = [];region_pixel_lines=[]
                    if text.strip() and iterator is not None:
                        for line in tesserocr.iterate_level(iterator, tesserocr.RIL.TEXTLINE):
                            value = line.GetUTF8Text(tesserocr.RIL.TEXTLINE)
                            box = line.BoundingBox(tesserocr.RIL.TEXTLINE)
                            if value and value.strip() and box:
                                x0, y0, x1, y1 = box
                                rect = fitz.Rect((x0 + pix.x) / render_scale, (y0 + pix.y) / render_scale,
                                                (x1 + pix.x) / render_scale, (y1 + pix.y) / render_scale) * page.derotation_matrix
                                region_lines.append({'text': value.strip(), 'bbox': list(rect)})
                                region_pixel_lines.append({'text':value.strip(),'bbox':list(box)})
                    from campusai.ingestion.ocr_relations import recover_relations
                    region_text='\n'.join(row['text'] for row in region_pixel_lines)
                    _,updated,review=recover_relations(image,region_text,region_pixel_lines,relation_symbols(api),
                        limit=64-relation_review['checked_glyphs'])
                    from campusai.ingestion.ocr_grade_cells import has_suspect_cell
                    grade_symbols=_symbols(api,{'@','©','?'}) if has_suspect_cell(region_text) else []
                    region_text='\n'.join(row['text'] for row in updated)
                    _,updated,cell_region=refine_grade_cells(api,page,image,render_scale,region_text,updated,
                        grade_symbols,label_verifier,origin=(pix.x,pix.y),
                        skip_lines={row['replacement'] for row in review['corrections']},
                        limit=4-cell_review['checked_cells'])
                    for line,row in zip(region_lines,updated):line['text']=row['text']
                    def physical_region(box):
                        a,b,c,d=box
                        return list(fitz.Rect((a+pix.x)/render_scale,(b+pix.y)/render_scale,
                            (c+pix.x)/render_scale,(d+pix.y)/render_scale)*page.derotation_matrix)
                    review=physical_relation_review(review,physical_region,render_scale)
                    cell_region=physical_cell_review(cell_region,physical_region,render_scale)
                    cell_review['checked_cells']+=cell_region['checked_cells']
                    cell_review['corrections'].extend(cell_region['corrections'])
                    if cell_region['status']=='checked' or cell_review['status']=='not_applicable':
                        cell_review.update(status=cell_region['status'],model_identity=cell_region['model_identity'])
                    relation_review['checked_glyphs']+=review['checked_glyphs']
                    relation_review['corrections'].extend(review['corrections'])
                    detected = bool(text.strip() or api.GetComponentImages(tesserocr.RIL.TEXTLINE, True))
                    outcome = 'recognized' if region_lines else 'unreadable' if detected else 'no_detected_text'
                    audits.append({'bbox': region, 'outcome': outcome})
                    lines.extend(region_lines)
                    texts.extend(row['text'] for row in region_lines)
                    if region_lines: confidences.append(confidence)
                text='\n'.join(texts)
                # Repeated physical regions cannot share a text-only patch.
                repeated={r['replacement'] for r in relation_review['corrections'] if text.count(r['replacement'])!=1}
                for row in relation_review['corrections']:
                    if row['replacement'] in repeated:
                        for line in lines:
                            if line['text']==row['replacement']:line['text']=row['original']
                relation_review['corrections']=[r for r in relation_review['corrections'] if r['replacement'] not in repeated]
                text='\n'.join(row['text'] for row in lines)
                repeated={row['replacement'] for row in cell_review['corrections'] if text.count(row['replacement'])!=1}
                for row in cell_review['corrections']:
                    if row['replacement'] in repeated:
                        for line in lines:
                            if line['text']==row['replacement']:line['text']=row['original']
                cell_review['corrections']=[row for row in cell_review['corrections'] if row['replacement'] not in repeated]
                text='\n'.join(row['text'] for row in lines)
                text,lines,symbol_review=label_verifier.refine(page,text,lines,
                    excluded_texts={r['replacement'] for review in [relation_review,cell_review] for r in review['corrections']})
                emit({'type': 'page', 'page': number, 'text': text, 'lines': lines,
                      'image_audit': audits,
                      **({'symbol_review':symbol_review} if symbol_review else {}),
                      **({'relation_review':relation_review} if relation_review['checked_glyphs'] else {}),
                      **({'grade_cell_review':cell_review} if cell_review['checked_cells'] or cell_review['status']=='budget_exhausted' else {}),
                      'confidence': sum(confidences) / len(confidences) if confidences else 0})
                continue
            if page.rect.width * page.rect.height * scale ** 2 > 20_000_000:
                emit({'type': 'limit'}); return 2
            pix, image, render_scale = render_page(page, scale)
            api.SetPageSegMode(tesserocr.PSM.SINGLE_BLOCK if render_scale > scale * 1.05 else tesserocr.PSM.AUTO)
            api.SetImage(image)
            text = api.GetUTF8Text()
            result = {'type': 'page', 'page': number, 'text': text,
                      'confidence': api.MeanTextConf() / 100}
            pixel_lines = []
            symbols=relation_symbols(api)
            from campusai.ingestion.ocr_grade_cells import has_suspect_cell
            grade_symbols=_symbols(api,{'@','©','?'}) if has_suspect_cell(text) else []
            iterator = api.GetIterator()
            if iterator is not None:
                for line in tesserocr.iterate_level(iterator, tesserocr.RIL.TEXTLINE):
                    value = line.GetUTF8Text(tesserocr.RIL.TEXTLINE)
                    box = line.BoundingBox(tesserocr.RIL.TEXTLINE)
                    if value and value.strip() and box:
                        pixel_lines.append({'text': value.strip(), 'bbox': list(box)})
            text, pixel_lines, line_review = refine_line_tails(api, image, text, pixel_lines)
            def physical(box):
                return list(fitz.Rect([coordinate/render_scale for coordinate in box]) * page.derotation_matrix)
            if line_review['checked_lines']:
                result['line_review'] = {**line_review, 'corrections': [
                    {**row, 'bbox': physical(row['bbox'])} for row in line_review['corrections']]}
            from campusai.ingestion.ocr_relations import recover_relations
            text,pixel_lines,relation_review=recover_relations(image,text,pixel_lines,symbols,
                skip_lines={r['replacement'] for r in line_review['corrections']})
            if relation_review['checked_glyphs']:
                result['relation_review']=physical_relation_review(relation_review,physical,render_scale)
            text,pixel_lines,cell_review=refine_grade_cells(api,page,image,render_scale,text,pixel_lines,
                grade_symbols,label_verifier,origin=(pix.x,pix.y),skip_lines={
                    row['replacement'] for review in [line_review,relation_review] for row in review['corrections']})
            if cell_review['checked_cells'] or cell_review['status']=='budget_exhausted':
                result['grade_cell_review']=physical_cell_review(cell_review,physical,render_scale)
            result['text'] = text
            if request.get('include_layout') or has_ambiguous_label(text):
                lines = [{**row, 'bbox': physical(row['bbox'])} for row in pixel_lines]
                text,lines,symbol_review=label_verifier.refine(page,text,lines,
                    excluded_texts={r['replacement'] for review in [relation_review,cell_review] for r in review['corrections']})
                result['text']=text
                if symbol_review:result['symbol_review']=symbol_review
                if request.get('include_layout'):result['lines'] = lines
            emit(result)
        emit({'type': 'done'})
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception:
        # Never print source text, environment credentials or local paths.
        emit({'type': 'error'})
        raise SystemExit(1)
