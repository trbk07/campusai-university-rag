"""Collect development-only UET raw ranks with the serving scope/filter/fusion code."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import time

from campusai.rag.uet_evidence import resolve_uet_question
from campusai.retrieval.bm25_index import BM25Index
from campusai.retrieval.dense_index import DenseIndex
from campusai.retrieval.model_runtime import retrieval_runtime
from campusai.retrieval.uet import retrieve_uet
from scripts.evaluation.assemble_bank import read_rows
from scripts.operations.encoder_assets import configure_encoder, verify_encoder
from scripts.operations.local_state import configure_cpu_budget


class ObservedRetriever:
    def __init__(self, base, enabled):
        self.base, self.enabled, self.items = base, enabled, base.items
        self.ranks = []

    def search(self, query, top_k, **kwargs):
        self.ranks = self.base.search(query, top_k, **kwargs) if self.enabled else []
        return self.ranks


def collect(questions, bm25, dense):
    """No gold is accepted here; follow-up context consists only of prior questions."""
    histories, rows = {}, []
    for number, case in enumerate(questions, 1):
        history = histories.setdefault(case['conversation_id'], [])
        question = case['question']
        query, year, topic, clarify = resolve_uet_question(question, history)
        outputs = {}
        for mode, lexical, semantic, limit in (
                ('bm25', True, False, 10), ('dense', False, True, 10),
                ('hybrid', True, True, 10), ('serving_hybrid8', True, True, 8)):
            left, right = ObservedRetriever(bm25, lexical), ObservedRetriever(dense, semantic)
            started = time.perf_counter()
            ranked = [] if clarify else retrieve_uet(query, left, right, year=year, topic=topic, top_k=limit)
            elapsed = time.perf_counter() - started
            outputs[mode] = dict(ranked_ids=[i['chunk_id'] for i in ranked],
                                 bm25_ranks=left.ranks, dense_ranks=right.ranks,
                                 elapsed_seconds=elapsed)
            if mode == 'serving_hybrid8':
                packed, size = [], 0
                for item in ranked:
                    if size + len(item['content']) <= 8000:
                        packed.append(item['chunk_id'])
                        size += len(item['content'])
                outputs[mode].update(packed_ids=packed, packed_characters=size)
        rows.append(dict(id=case['id'], conversation_id=case['conversation_id'], turn=case['turn'],
                         resolved_query=query, year=year, topic=topic, clarification=clarify, modes=outputs))
        history.append(dict(role='user', content=question))
        print(f'Collected {number}/{len(questions)} development queries.', flush=True)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bank', type=Path, default=Path('benchmarks/uet'))
    parser.add_argument('--index', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError('raw_uet_rankings_already_exist')
    root = Path.cwd()
    frozen = json.loads((args.bank / 'bank_commitment.json').read_text(encoding='utf-8'))
    question_path = args.bank / 'development.questions.jsonl'
    if sha256(question_path.read_bytes()).hexdigest() != frozen['files_sha256'][question_path.name]:
        raise ValueError('development_bank_changed')
    for name, expected in frozen['index_files_sha256'].items():
        if sha256((args.index / name).read_bytes()).hexdigest() != expected:
            raise ValueError('bank_index_changed')
    env = dict(os.environ)
    env.setdefault('CAMPUSAI_MODEL_CACHE', str(root / 'models'))
    configure_encoder(root, env)
    encoder = verify_encoder(env)
    threads = configure_cpu_budget(os.environ)
    retrieval_runtime().register_encoder_snapshot(env['CAMPUSAI_DENSE_MODEL'], env['CAMPUSAI_DENSE_REVISION'],
                                                 encoder, env['CAMPUSAI_DENSE_MANIFEST_SHA256'])
    dense = DenseIndex.load(args.index / 'dense.json', expected_corpus_hash=frozen['corpus_hash'])
    bm25 = BM25Index.load(args.index / 'bm25.json')
    started = time.perf_counter()
    rows = collect(read_rows(question_path), bm25, dense)
    production = [Path('src/campusai') / name for name in (
        'rag/uet_evidence.py', 'rag/uet_answer.py', 'rag/context.py', 'retrieval/uet.py',
        'retrieval/bm25_index.py', 'retrieval/dense_index.py', 'retrieval/fusion.py',
        'retrieval/tokenizer_vi.py', 'retrieval/model_runtime.py')]
    receipt = dict(kind='uet_development_raw_retrieval_ablation', collected_utc=datetime.now(timezone.utc).isoformat(),
                   provider_requests=0, generation_requests=0, turns=len(rows), holdout_queries_executed=0,
                   corpus_hash=frozen['corpus_hash'], bank_commitment_sha256=sha256((args.bank/'bank_commitment.json').read_bytes()).hexdigest(),
                   model=dense.model_name, model_revision=dense.model_revision, cpu_threads=threads,
                   wall_seconds=time.perf_counter()-started,
                   code_sha256={p.as_posix():sha256(p.read_bytes()).hexdigest() for p in [Path(__file__).relative_to(root),*production]},
                   protocol=dict(pool='Top 10 per retriever on identical serving eligibility; RRF k=60, equal weights.',
                                 serving='Separate top-8-per-retriever run and whole-record 8000-character packing.',
                                 timing='Fixed sequential A/B/C/serving order per query; cold model load remains in first dense observation; no query batching.',
                                 reranker='NOT RUN: no reviewed/pinned local reranker assets in models/configs; no download or substitute.'),
                   results=rows)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as stream:
        stream.write(json.dumps(receipt, ensure_ascii=False, indent=2)+'\n')
    print(f'Raw ranks retained for {len(rows)} dev turns; no answer accuracy score.')


if __name__ == '__main__':
    main()
