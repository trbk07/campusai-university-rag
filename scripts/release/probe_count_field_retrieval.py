"""Real local hybrid retrieval on held saved scope, with no LLM/provider calls."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import time


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=Path, required=True)
    parser.add_argument('--trace', type=Path, required=True)
    parser.add_argument('--before-hybrid', type=Path, required=True)
    parser.add_argument('--cases', nargs='+', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', TOKENIZERS_PARALLELISM='false')
    os.environ.setdefault('CAMPUSAI_MODEL_CACHE', str(root/'models'))
    from scripts.operations.encoder_assets import configure_encoder, verify_encoder
    from scripts.operations.local_state import configure_cpu_budget
    from campusai.retrieval.model_runtime import retrieval_runtime
    from campusai.retrieval.hybrid import HybridRetriever
    from campusai.rag.grounding import GroundedAnswerGenerator
    from campusai.rag.service import retrieval_query
    configure_cpu_budget(os.environ)
    identity = configure_encoder(root, os.environ)
    snapshot = verify_encoder(os.environ)
    retrieval_runtime().register_encoder_snapshot(identity['model'], identity['revision'], snapshot,
        os.environ['CAMPUSAI_DENSE_MANIFEST_SHA256'], allowed_devices=('cpu', 'cuda', 'cuda:0'))
    name = 'campusai.retrieval._count_hybrid_before'
    spec = importlib.util.spec_from_file_location(name, args.before_hybrid)
    baseline = importlib.util.module_from_spec(spec)
    sys.modules[name] = baseline
    spec.loader.exec_module(baseline)
    runtime = {str(p): sha(p) for p in Path('src/campusai').rglob('*.py')}
    files = [args.trace, args.before_hybrid, *(p for p in args.index.rglob('*') if p.is_file())]
    inputs = {str(p): sha(p) for p in files}
    records = [r for r in map(json.loads, args.trace.read_text(encoding='utf-8').splitlines())
               if r['case_id'] in args.cases]
    kwargs = dict(dense_device='cuda', dense_model_name=identity['model'],
                  dense_model_revision=identity['revision'], query_cache_size=0)
    retrievers = {'before': baseline.HybridRetriever(args.index, **kwargs),
                  'after': HybridRetriever(args.index, **kwargs)}
    rows = []
    for record in records:
        event = next((e for e in record['trace'].get('events', []) if e['event'] == 'pre_generation_retrieval'), None)
        if event is None or not event['results']:
            continue
        # Scope is held to the saved effective source set. This neither tests
        # fresh source routing nor derives a source from gold/expected answers.
        docs = sorted({r['doc_id'] for r in event['results']})
        query = event['question']
        documents = [{'doc_id': doc, 'items': json.loads((args.index/doc/'bm25.json').read_text(encoding='utf-8'))['items']}
                     for doc in docs]
        search_query = retrieval_query(query, documents=documents)
        arms = {}
        for label, retriever in retrievers.items():
            started = time.perf_counter()
            results = retriever.search(search_query, docs, mode='hybrid_rrf', top_k=len(event['results']))
            elapsed = time.perf_counter()-started
            prompt = GroundedAnswerGenerator(object(), source_citations=True, compact_citation_ids=True,
                       balanced_context=True, max_context_chars=8000, repair_invalid_answers=False).prompt(query, results, 'vi')
            arms[label] = {'ranked_results': [r.to_dict() for r in results],
                           'trace': retriever.last_trace.to_dict(), 'elapsed_seconds': elapsed,
                           'prompt_constructed_not_sent': prompt}
        rows.append({'case_id': record['case_id'], 'turn': record['turn'], 'query': query,
                     'retrieval_query': search_query,
                     'held_effective_doc_ids': docs,
                     'before_rank_ids_match_native': [r['chunk_id'] for r in arms['before']['ranked_results']]
                                                    == [r['chunk_id'] for r in event['results']], **arms})
    assert runtime == {str(p): sha(p) for p in Path('src/campusai').rglob('*.py')}
    assert inputs == {str(p): sha(p) for p in files}
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump({'kind': 'OFFLINE_REAL_HYBRID_RETRIEVAL_HELD_SCOPE_NOT_NATIVE_ANSWER_ACCURACY',
                   'provider_calls': 0, 'model': identity, 'runtime_sha256': runtime,
                   'input_sha256': inputs, 'rows': rows}, stream, ensure_ascii=False, indent=2)
    print(json.dumps({'records': len(rows), 'before_rank_matches': sum(r['before_rank_ids_match_native'] for r in rows),
                      'provider_calls': 0}))


if __name__ == '__main__':
    main()
