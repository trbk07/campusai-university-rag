"""Read-only re-chunking and BM25 diagnostic; never a native accuracy score."""
import argparse
import copy
import hashlib
import importlib.util
import json
import re
import sys
from dataclasses import asdict
from pathlib import Path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--store', type=Path, required=True)
    parser.add_argument('--trace', type=Path, required=True)
    parser.add_argument('--baseline-code', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    from campusai.ingestion import chunker
    from campusai.retrieval.bm25_index import BM25Index
    from campusai.retrieval.hybrid import RetrievalResult
    from campusai.rag.grounding import GroundedAnswerGenerator
    from campusai.schemas import Document
    # The baseline is an audited source file, not an alternate answer generator.
    name = 'campusai.ingestion._saved_chunker'
    spec = importlib.util.spec_from_file_location(name, args.baseline_code)
    old = importlib.util.module_from_spec(spec)
    sys.modules[name] = old
    spec.loader.exec_module(old)
    trace = [json.loads(line) for line in args.trace.read_text(encoding='utf-8').splitlines()]
    doc_ids = sorted({doc_id for row in trace for doc_id in row['request']['doc_ids']})
    bound = [args.trace, args.baseline_code]
    for doc_id in doc_ids:
        bound.extend(p for p in (args.store / doc_id).rglob('*') if p.is_file())
    before_hashes = {str(p): sha(p) for p in bound}
    runtime = {str(p): sha(p) for p in Path('src/campusai').rglob('*.py')}
    documents = []
    banks = {'before': {}, 'after': {}}
    for doc_id in doc_ids:
        directory = args.store / doc_id
        document = Document.from_dict(json.loads((directory / 'meta.json').read_text(encoding='utf-8')))
        text = (directory / 'parsed.md').read_text(encoding='utf-8')
        markers = list(re.finditer(r'^## Page (\d+)\s*$', text, re.M))
        assert [int(m[1]) for m in markers] == list(range(1, document.page_count + 1))
        pages = [{'page': int(m[1]), 'text': text[m.end():markers[i+1].start() if i+1 < len(markers) else len(text)]}
                 for i, m in enumerate(markers)]
        arms = {}
        for label, producer in [('before', old), ('after', chunker)]:
            metadata = copy.deepcopy(document.metadata)
            metadata['chunker_version'] = producer.CHUNKER_VERSION
            chunks = producer.make_chunks(pages, doc_id, metadata, copy.deepcopy(document.tables))
            banks[label][doc_id] = [asdict(c) for c in chunks]
            body = ' '.join(' '.join(c.content.split(']\n\n', 1)[-1].split()) for c in chunks if c.content_type == 'text')
            missing = [line.strip() for page in pages for line in page['text'].splitlines()
                       if line.strip() and ' '.join(line.split()) not in body]
            arms[label] = {'chunks': len(chunks), 'missing_source_lines': missing,
                           'text_chunks': [{'chunk_id': c.chunk_id, 'content': c.content,
                                            'heading_path': c.heading_path, 'page_range': c.page_range}
                                           for c in chunks if c.content_type == 'text']}
        documents.append({'doc_id': doc_id, **arms})
    rows = []
    for record in trace:
        event = next((e for e in record['trace'].get('events', [])
                      if e['event'] == 'pre_generation_retrieval'), None)
        if event is None:
            continue
        query = event['question']
        ranks = {}
        prompts = {}
        for label in banks:
            items = [item for doc_id in record['request']['doc_ids'] for item in banks[label][doc_id]]
            index = BM25Index(items, 'vi')
            by_id = {v['chunk_id']: v for v in items}
            ranks[label] = [{'rank': rank, 'score': score, **by_id[chunk_id]}
                            for rank, (chunk_id, score) in enumerate(index.search(query, top_k=5), 1)]
            results = [RetrievalResult(chunk_id=r['chunk_id'], doc_id=r['doc_id'], page=r['page'],
                       content=r['content'], content_type=r['content_type'], score=r['score'],
                       retriever='offline_bm25', metadata=r['metadata'], rank=r['rank']) for r in ranks[label]]
            # Prompt construction only: no generate_json method is available.
            generator = GroundedAnswerGenerator(object(), source_citations=True, compact_citation_ids=True,
                       balanced_context=True, max_context_chars=8000, repair_invalid_answers=False)
            prompt = generator.prompt(query, results, record['request'].get('language', 'vi'))
            prompts[label] = {'prompt': prompt, 'packed_context': prompt.partition('\n\nEVIDENCE:\n')[2]}
        rows.append({'case_id': record['case_id'], 'turn': record['turn'], 'query': query,
                     'prompt_construction_only_not_sent': prompts, **ranks})
    assert before_hashes == {str(p): sha(p) for p in bound}
    assert runtime == {str(p): sha(p) for p in Path('src/campusai').rglob('*.py')}
    # Existing long-line splitting/heading joins can interrupt literal lines.
    # Report those baseline limitations; a new interruption must be visible.
    for document in documents:
        document['new_missing_source_lines'] = sorted(
            set(document['after']['missing_source_lines']) - set(document['before']['missing_source_lines']))
    payload = {'kind': 'OFFLINE_BM25_AND_CHUNKING_DIAGNOSTIC_NOT_NATIVE_ACCURACY',
               'provider_calls': 0, 'source_sha256': before_hashes, 'runtime_sha256': runtime,
               'documents': documents, 'retrieval': rows,
               'limitation': 'BM25 only; no dense re-embedding, hybrid reranking, generation or new native score.'}
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(payload, stream, ensure_ascii=False, indent=2)
    print(json.dumps({'documents': len(documents), 'queries': len(rows), 'provider_calls': 0,
                      'chunks': [{d['doc_id']: [d['before']['chunks'], d['after']['chunks']]}
                                 for d in documents],
                      'new_missing_source_lines': [d['new_missing_source_lines'] for d in documents]}))


if __name__ == '__main__':
    main()
