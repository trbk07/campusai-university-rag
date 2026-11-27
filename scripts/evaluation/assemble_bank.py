import argparse
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path
import pymupdf


def read_rows(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def assemble(seed,manifest,source_dir,ocr_dir,split,prior_questions=(),prior_gold=(),quarantine=()):
    sources={s['id']:s for s in manifest['sources']}
    selected=[s['id'] for s in manifest['sources'] if s['split']==split]
    if not selected:raise ValueError('split_has_no_sources')
    questions=[dict(r) for r in prior_questions if r['id'] not in quarantine]
    gold=[{k:v for k,v in r.items() if k!='status'} for r in prior_gold if r['id'] not in quarantine]
    cached={};transcripts={}
    def evidence(alias,number):
        identity=seed['aliases'][alias];source=sources[identity]
        if source['split']!=split:raise ValueError('source_split_leakage')
        if identity not in cached:
            raw=(Path(source_dir)/source['filename']).read_bytes()
            if hashlib.sha256(raw).hexdigest()!=source['sha256']:raise ValueError('source_hash_mismatch')
            with pymupdf.open(stream=raw,filetype='pdf') as pdf:cached[identity]=[p.get_text() for p in pdf]
        pages=cached[identity]
        if type(number) is not int or not 1<=number<=len(pages):raise ValueError('invalid_source_page')
        text=pages[number-1];extra={};method='pymupdf-native';version=pymupdf.VersionBind
        if len(text.strip())<80:
            if identity not in transcripts:
                transcript=json.loads((Path(ocr_dir)/(identity+'.json')).read_text(encoding='utf-8'))
                if transcript['source_sha256']!=source['sha256'] or not transcript['complete']:
                    raise ValueError('unbound_or_partial_ocr_authoring_view')
                transcripts[identity]=transcript
            transcript=transcripts[identity];page=transcript['pages'][number-1]
            if page['page']!=number:raise ValueError('ocr_page_binding_mismatch')
            text=page['text'];method='ocr-authoring-view';version=transcript['engine_version']
            if hashlib.sha256(text.encode()).hexdigest()!=page['text_sha256']:raise ValueError('ocr_text_hash_mismatch')
            extra=dict(render_sha256=page['render_sha256'],render_scale=transcript['scale'],
                transcript_sha256=hashlib.sha256(json.dumps(transcript,ensure_ascii=False,sort_keys=True).encode()).hexdigest())
        if not text.strip():raise ValueError('empty_evidence_page')
        return dict(source_id=identity,source_sha256=source['sha256'],page=number,
            extraction=method,extraction_version=version,page_text_sha256=hashlib.sha256(text.encode()).hexdigest(),
            char_start=0,char_end=len(text),span_sha256=hashlib.sha256(text.encode()).hexdigest(),**extra)
    for row in seed['cases']:
        if row['id'] in quarantine:continue
        refs=[evidence(*ref) for ref in row['refs']]
        if not row['facts'] or any(not isinstance(f,str) or not f.strip() for f in row['facts']):
            raise ValueError('required_gold_facts_missing')
        questions.append(dict(id=row['id'],conversation_id=row.get('conversation_id',row['id']),
            turn=row.get('turn',1),question=row['question'],selected_sources=selected))
        gold.append(dict(id=row['id'],split=split,group=row['group'],answerable=row.get('answerable',True),
            reference_answer=' '.join(row['facts']),required_facts=row['facts'],evidence=refs))
    if (len({q['id'] for q in questions})!=len(questions) or
            [q['id'] for q in questions]!=[g['id'] for g in gold]):raise ValueError('question_gold_identity_mismatch')
    groups=defaultdict(list)
    for row,answer in zip(questions,gold):
        if set(row)!={'id','conversation_id','turn','question','selected_sources'}:
            raise ValueError('question_fields_not_inference_safe')
        if any(not isinstance(row[k],str) or not row[k].strip() for k in ('id','conversation_id','question')):
            raise ValueError('question_identity_or_text_missing')
        if type(row['turn']) is not int or row['turn']<1:raise ValueError('conversation_turns_invalid')
        if row['selected_sources']!=selected:raise ValueError('question_source_scope_changed')
        if answer['split']!=split or type(answer['answerable']) is not bool:
            raise ValueError('gold_split_or_answerability_invalid')
        if not answer['required_facts'] or not answer['evidence']:
            raise ValueError('required_gold_facts_or_evidence_missing')
        for ref in answer['evidence']:
            if ref['source_id'] not in selected:raise ValueError('source_split_leakage')
            if ref['source_sha256']!=sources[ref['source_id']]['sha256']:
                raise ValueError('gold_source_hash_mismatch')
        groups[row['conversation_id']].append(row['turn'])
    if any(turns!=list(range(1,len(turns)+1)) for turns in groups.values()):raise ValueError('conversation_turns_invalid')
    return questions,gold


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,default=Path('benchmarks/vdt'))
    parser.add_argument('--additional',type=Path,required=True)
    parser.add_argument('--sources',type=Path,required=True)
    parser.add_argument('--ocr',type=Path,required=True)
    parser.add_argument('--split',choices=('development','holdout'),required=True)
    parser.add_argument('--output-prefix',type=Path,required=True)
    parser.add_argument('--include-prior',action='store_true')
    args=parser.parse_args();prior_q=prior_g=();quarantine=[]
    if args.include_prior:
        prior_q=read_rows(args.root/(args.split+'.questions.jsonl'));prior_g=read_rows(args.root/(args.split+'.gold.jsonl'))
        quarantine=[r['id'] for r in json.loads((args.root/'gold_review.json').read_text(encoding='utf-8'))['items']
            if r['status']=='GOLD_REVIEW']
    questions,gold=assemble(json.loads(args.additional.read_text(encoding='utf-8')),
        json.loads((args.root/'source_manifest.json').read_text(encoding='utf-8')),args.sources,args.ocr,
        args.split,prior_q,prior_g,quarantine)
    paths=[Path(str(args.output_prefix)+suffix) for suffix in ('.questions.jsonl','.gold.jsonl')]
    if any(p.exists() for p in paths):raise FileExistsError('bank_output_already_exists')
    args.output_prefix.parent.mkdir(parents=True,exist_ok=True)
    for path,rows in zip(paths,(questions,gold)):
        with path.open('x',encoding='utf-8') as stream:
            for row in rows:stream.write(json.dumps(row,ensure_ascii=False)+'\n')
    print(json.dumps(dict(split=args.split,questions=len(questions),conversations=len({q['conversation_id'] for q in questions}),
        groups=dict(Counter(r['group'] for r in gold)),excluded_before_any_prediction=quarantine,
        frozen=False,provider_requests=0,source_visual_review='REQUIRED')))


if __name__=='__main__':main()
