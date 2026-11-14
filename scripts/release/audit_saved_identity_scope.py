"""Replay only institution identity decisions from saved requests, with no LLM.

This is a component diagnostic, never a new answer prediction or accuracy score.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import sys


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root', type=Path, required=True)
    parser.add_argument('--trace', type=Path, required=True)
    parser.add_argument('--index', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--expected-runtime-manifest', type=Path)
    args = parser.parse_args()
    root = args.source_root.resolve()
    if args.expected_runtime_manifest:
        expected = json.loads(args.expected_runtime_manifest.read_text(encoding='utf-8'))['runtime_files_sha256']
        for name, value in expected.items():
            if name.replace('\\', '/').startswith('src/') and digest(root / name) != value:
                raise ValueError('baseline_runtime_hash_mismatch: ' + name)
    sys.path.insert(0, str(root / 'src'))
    from campusai.retrieval.institution_scope import resolve_institution_request
    documents = {}
    index_hashes = {}
    for path in sorted(args.index.glob('*/bm25.json')):
        index_hashes[path.parent.name] = digest(path)
        documents[path.parent.name] = {'doc_id': path.parent.name,
            'items': json.loads(path.read_text(encoding='utf-8'))['items']}
    def decision(question, selected, history):
        outcome = resolve_institution_request(question, selected, history)
        return {'doc_ids': sorted(outcome.doc_ids), 'needs_clarification': outcome.needs_clarification,
            'unknown_name': outcome.unknown_name, 'unrecognized_reference': outcome.unrecognized_reference,
            'effective_question': outcome.question}
    rows = []
    for line in args.trace.read_text(encoding='utf-8').splitlines():
        record = json.loads(line)
        request = record['request']
        selected = [documents[ident] for ident in request['doc_ids']]
        row = {'case_id': record['case_id'], 'turn': record['turn'],
            'request_sha256': hashlib.sha256(json.dumps(request, ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
            **decision(request['question'], selected, request.get('history', []))}
        native = next((e for e in record.get('trace', {}).get('events', [])
                       if e['event'] == 'pre_generation_retrieval'), None)
        if native and native['question'] != request['question']:
            # This is the saved runtime question, not a new alias prediction.
            row['saved_native_effective'] = decision(native['question'], selected, request.get('history', []))
        rows.append(row)
    loaded = {}
    for name, module in tuple(sys.modules.items()):
        if name == 'campusai' or name.startswith('campusai.'):
            file = getattr(module, '__file__', None)
            if not file:
                continue
            path = Path(file).resolve()
            if not path.is_relative_to(root / 'src'):
                raise ValueError('foreign_runtime_module: ' + name)
            loaded[str(path.relative_to(root))] = digest(path)
    for path in args.index.glob('*/bm25.json'):
        if digest(path) != index_hashes[path.parent.name]:
            raise ValueError('index_changed')
    payload = {'kind': 'OFFLINE_IDENTITY_COMPONENT_REPLAY_NOT_ANSWER_ACCURACY',
        'live_provider_calls': 0, 'trace_sha256': digest(args.trace),
        'source_files_sha256': loaded, 'index_files_sha256': index_hashes, 'decisions': rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # Do not replace an existing audit receipt.
    with args.output.open('x', encoding='utf-8') as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write('\n')
    print(json.dumps({'requests': len(rows), 'needs_clarification': sum(r['needs_clarification'] for r in rows),
        'live_provider_calls': 0, 'output': str(args.output)}))


if __name__ == '__main__':
    main()
