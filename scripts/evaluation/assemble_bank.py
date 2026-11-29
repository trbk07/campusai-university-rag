import argparse
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path
import pymupdf


def read_rows(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def assemble_uet(seed, items):
    """Bind authored UET fact families to reviewed PDF/HTML records, without inference."""
    from scripts.release.native_journal import question_digest

    by_id = {item['chunk_id']: item for item in items}
    selected = sorted({item['doc_id'] for item in items})
    questions, gold = [], []
    ids, digests = set(), set()
    family_splits, conversations = {}, {}
    closed, previous = set(), None
    for case in seed['cases']:
        split = case['split']
        if split not in {'development', 'holdout'}:
            raise ValueError('invalid_uet_split')
        identity, text = case['id'], case['question']
        session = case.get('conversation_id', identity)
        if any(not isinstance(value, str) or not value.strip() for value in (identity, text, session)):
            raise ValueError('question_identity_or_text_missing')
        digest = question_digest(text)
        if identity in ids or digest in digests:
            raise ValueError('duplicate_uet_question')
        ids.add(identity); digests.add(digest)
        if not case['facts'] or any(not isinstance(f, str) or not f.strip() for f in case['facts']):
            raise ValueError('required_gold_facts_missing')
        if not case['fact_families'] or any(
                not isinstance(f, str) or not f.strip() for f in case['fact_families']):
            raise ValueError('fact_family_missing')
        for family in case['fact_families']:
            if family_splits.setdefault(family, split) != split:
                raise ValueError('fact_family_split_leakage')
            if split == 'holdout' and family in seed.get('development_exposed_families', []):
                raise ValueError('previously_exposed_holdout_family')
        session_split, turns = conversations.setdefault(session, (split, []))
        if session_split != split:
            raise ValueError('conversation_split_leakage')
        if session != previous:
            if session in closed:
                raise ValueError('interleaved_conversations')
            if previous is not None:
                closed.add(previous)
        previous = session
        turn = case.get('turn', 1)
        if type(turn) is not int or turn != len(turns) + 1:
            raise ValueError('conversation_turns_invalid')
        turns.append(turn)
        refs = []
        for ref in case['refs']:
            item = by_id[ref['chunk_id']]
            fragments = item.get('fragments', [item])
            if not ref['span'] or not any(ref['span'] in fragment['content'] for fragment in fragments):
                raise ValueError('uet_gold_span_not_in_physical_fragment')
            meta = item['metadata']
            if meta['admission_year'] != case['year']:
                raise ValueError('uet_gold_year_mismatch')
            fragment = next(f for f in fragments if ref['span'] in f['content'])
            start = fragment['content'].index(ref['span'])
            refs.append(dict(chunk_id=item['chunk_id'], source_id=item['doc_id'],
                source_sha256=meta['source_sha256'], canonical_url=meta['canonical_url'],
                attachment_url=meta.get('attachment_url'), page=fragment.get('page', meta.get('page')),
                section_id=meta.get('section_id'), block_index=meta.get('block_index'),
                row_index=meta.get('row_index'), char_start=start, char_end=start + len(ref['span']), span=ref['span'],
                span_sha256=hashlib.sha256(ref['span'].encode()).hexdigest()))
        if type(case['answerable']) is not bool or (case['answerable'] and not refs):
            raise ValueError('answerable_uet_case_requires_evidence')
        if not case['answerable'] and not case.get('absence_basis'):
            raise ValueError('absence_basis_missing')
        questions.append(dict(id=identity, conversation_id=session, turn=turn,
                              question=text, selected_sources=selected))
        gold.append(dict(id=identity, split=split, group=case['group'], year=case['year'],
            answerable=case['answerable'], fact_families=case['fact_families'],
            required_facts=case['facts'], reference_answer=' '.join(case['facts']), evidence=refs,
            critical=case.get('critical', False), version_sensitive=case.get('version_sensitive', False),
            absence_basis=case.get('absence_basis'), reviewer=seed['reviewer']))
    return questions, gold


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
    parser.add_argument('--sources',type=Path)
    parser.add_argument('--ocr',type=Path)
    parser.add_argument('--uet-index',type=Path)
    parser.add_argument('--split',choices=('development','holdout'),required=True)
    parser.add_argument('--output-prefix',type=Path,required=True)
    parser.add_argument('--include-prior',action='store_true')
    args=parser.parse_args();prior_q=prior_g=();quarantine=[]
    if args.include_prior:
        prior_q=read_rows(args.root/(args.split+'.questions.jsonl'));prior_g=read_rows(args.root/(args.split+'.gold.jsonl'))
        quarantine=[r['id'] for r in json.loads((args.root/'gold_review.json').read_text(encoding='utf-8'))['items']
            if r['status']=='GOLD_REVIEW']
    seed=json.loads(args.additional.read_text(encoding='utf-8'))
    if args.uet_index:
        if args.include_prior:raise ValueError('uet_bank_does_not_mix_legacy_questions')
        from campusai.retrieval.dense_index import DenseIndex
        index=DenseIndex.load(args.uet_index)
        if seed.get('corpus_hash') != index.manifest['corpus_hash']:
            raise ValueError('uet_bank_corpus_mismatch')
        all_questions,all_gold=assemble_uet(seed,index.items)
        pairs=[(q,g) for q,g in zip(all_questions,all_gold) if g['split']==args.split]
        if not pairs:raise ValueError('split_has_no_questions')
        questions,gold=map(list,zip(*pairs))
    else:
        if args.sources is None or args.ocr is None:parser.error('--sources and --ocr are required for PDF bank assembly')
        questions,gold=assemble(seed,json.loads((args.root/'source_manifest.json').read_text(encoding='utf-8')),
            args.sources,args.ocr,args.split,prior_q,prior_g,quarantine)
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
