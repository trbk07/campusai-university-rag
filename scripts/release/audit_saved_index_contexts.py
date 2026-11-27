"""Offline BM25 and prompt comparison on saved questions; never calls a model."""
import argparse
import hashlib
import json
from pathlib import Path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--before-index', type=Path, required=True)
    parser.add_argument('--after-index', type=Path, required=True)
    parser.add_argument('--trace', type=Path, required=True)
    parser.add_argument('--cases', nargs='*')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    from campusai.retrieval.bm25_index import BM25Index
    from campusai.rag.grounding import GroundedAnswerGenerator
    from campusai.retrieval.hybrid import RetrievalResult
    runtime = {str(p): sha(p) for p in Path('src/campusai').rglob('*.py')}
    records = [json.loads(s) for s in args.trace.read_text(encoding='utf-8').splitlines()]
    if args.cases:
        records = [record for record in records if record['case_id'] in args.cases]
    files = {args.trace}
    for root in [args.before_index, args.after_index]:
        files.update(root/doc/'bm25.json' for record in records for doc in record['request']['doc_ids'])
    bindings = {str(p): sha(p) for p in files}
    rows = []
    for record in records:
        event = next((e for e in record['trace'].get('events', [])
                      if e['event'] == 'pre_generation_retrieval'), None)
        if event is None:
            continue
        query = event['question']
        arms = {}
        for label, root in [('before', args.before_index), ('after', args.after_index)]:
            items = [value for doc in record['request']['doc_ids']
                     for value in json.loads((root/doc/'bm25.json').read_text(encoding='utf-8'))['items']]
            index = BM25Index(items, 'vi')
            lookup = {value['chunk_id']: value for value in items}
            ranked = [{'rank': rank, 'score': score, **lookup[ident]}
                      for rank, (ident, score) in enumerate(index.search(query, top_k=5), 1)]
            results = [RetrievalResult(chunk_id=value['chunk_id'], doc_id=value['doc_id'], page=value['page'],
                       content=value['content'], content_type=value['content_type'], score=value['score'],
                       retriever='offline_bm25', metadata=value['metadata'], rank=value['rank']) for value in ranked]
            generator = GroundedAnswerGenerator(object(), source_citations=True, compact_citation_ids=True,
                balanced_context=True, max_context_chars=8000, repair_invalid_answers=False)
            prompt = generator.prompt(query, results, record['request'].get('language', 'vi'))
            arms[label] = {'top5': ranked, 'prompt_constructed_not_sent': prompt,
                           'packed_context': prompt.partition('\n\nEVIDENCE:\n')[2]}
        rows.append({'case_id': record['case_id'], 'turn': record['turn'], 'question': query, **arms})
    assert bindings == {str(p): sha(p) for p in files}
    assert runtime == {str(p): sha(p) for p in Path('src/campusai').rglob('*.py')}
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump({'kind': 'READ_ONLY_BM25_CONTEXT_PROOF_NOT_NATIVE_ANSWER_ACCURACY', 'provider_calls': 0,
                   'input_sha256': bindings, 'runtime_sha256': runtime, 'rows': rows},
                  stream, ensure_ascii=False, indent=2)
    print(json.dumps({'rows': len(rows), 'provider_calls': 0}))


if __name__ == '__main__':
    main()
