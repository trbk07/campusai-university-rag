import argparse
import hashlib
import json
from pathlib import Path
import re
import pymupdf


def locate(text,start,end):
    pattern=lambda value:r'\s+'.join(re.escape(part) for part in value.split())
    matches=list(re.finditer(pattern(start),text))
    if len(matches)!=1:raise ValueError('source_start_not_unique: '+start)
    left=matches[0].start()
    if end is None:return left,len(text)
    ends=list(re.finditer(pattern(end),text[matches[0].end():]))
    if len(ends)!=1:raise ValueError('source_end_not_unique: '+end)
    return left,matches[0].end()+ends[0].start()


def build(seed,manifest,directory):
    sources={s['id']:s for s in manifest['sources']}
    source=sources[seed['source_id']]
    raw=(Path(directory)/source['filename']).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=source['sha256']:raise ValueError('source_hash_mismatch')
    with pymupdf.open(stream=raw,filetype='pdf') as pdf:pages=[page.get_text() for page in pdf]
    selected=[s['id'] for s in manifest['sources'] if s['split']==source['split']]
    questions=[];gold=[]
    for row in seed['cases']:
        evidence=[]
        for page,start,end in row['spans']:
            if type(page) is not int or not 1<=page<=len(pages):raise ValueError('invalid_source_page')
            text=pages[page-1];left,right=locate(text,start,end)
            if right<=left:raise ValueError('empty_evidence_span')
            evidence.append(dict(source_id=source['id'],source_sha256=source['sha256'],page=page,
                extraction='pymupdf-native',extraction_version=pymupdf.VersionBind,
                page_text_sha256=hashlib.sha256(text.encode()).hexdigest(),
                char_start=left,char_end=right,span_sha256=hashlib.sha256(text[left:right].encode()).hexdigest()))
        questions.append(dict(id=row['id'],conversation_id=row['id'],turn=1,
            question=row['question'],selected_sources=selected))
        gold.append(dict(id=row['id'],split=source['split'],group=row['group'],answerable=True,
            reference_answer=row['answer'],required_facts=row['facts'],evidence=evidence,
            status='SOURCE_TEXT_BOUND_VISUAL_REVIEW_PENDING'))
    if len({q['id'] for q in questions})!=len(questions):raise ValueError('duplicate_question_id')
    return questions,gold


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--seed',type=Path,required=True)
    parser.add_argument('--manifest',type=Path,required=True)
    parser.add_argument('--sources',type=Path,required=True)
    parser.add_argument('--output-prefix',type=Path,required=True)
    args=parser.parse_args()
    questions,gold=build(json.loads(args.seed.read_text(encoding='utf-8')),
        json.loads(args.manifest.read_text(encoding='utf-8')),args.sources)
    args.output_prefix.parent.mkdir(parents=True,exist_ok=True)
    if any(Path(str(args.output_prefix)+suffix).exists() for suffix in ('.questions.jsonl','.gold.jsonl')):
        raise FileExistsError('bank_output_already_exists')
    for suffix,rows in (('.questions.jsonl',questions),('.gold.jsonl',gold)):
        path=Path(str(args.output_prefix)+suffix)
        with path.open('x',encoding='utf-8') as stream:
            for row in rows:stream.write(json.dumps(row,ensure_ascii=False)+'\n')
    print(json.dumps(dict(questions=len(questions),gold=len(gold),source_spans_verified=True,
        frozen=False,provider_requests=0,visual_review='PENDING',baseline='NOT RUN')))


if __name__=='__main__':main()
