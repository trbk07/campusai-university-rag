"""Replay saved conversation intent offline; never generate or score answers."""
from __future__ import annotations

import argparse
from dataclasses import asdict, fields
import hashlib
import importlib.util
import json
from pathlib import Path
import sys


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trace', type=Path, required=True)
    parser.add_argument('--baseline', type=Path, required=True)
    parser.add_argument('--baseline-sha256', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if sha(args.baseline) != args.baseline_sha256:
        raise ValueError('baseline hash mismatch')
    from campusai.rag.context import resolve_query
    from campusai.rag.grounding import GroundedAnswerGenerator
    from campusai.retrieval.hybrid import RetrievalResult
    # Relative imports use the current unchanged dependencies, isolating the
    # context change instead of attributing unrelated edits to this phase.
    name = 'campusai.rag._saved_conversation_baseline'
    spec = importlib.util.spec_from_file_location(name, args.baseline)
    before_module = importlib.util.module_from_spec(spec)
    sys.modules[name] = before_module
    spec.loader.exec_module(before_module)
    runtime = {str(p): sha(p) for p in Path('src/campusai').rglob('*.py')}
    trace_hash = sha(args.trace)
    keys = {f.name for f in fields(RetrievalResult)}
    rows = []
    generator = GroundedAnswerGenerator(None)  # Prompt rendering only.
    for line in args.trace.read_text(encoding='utf-8').splitlines():
        record = json.loads(line)
        request = record['request']
        options = {k: request[k] for k in ('history', 'selected_text', 'requires_context') if k in request}
        before = before_module.resolve_query(request['question'], **options)
        after = resolve_query(request['question'], **options)
        row = dict(case_id=record['case_id'], turn=record['turn'],
                   before=asdict(before), after=asdict(after),
                   changed=asdict(before) != asdict(after))
        if row['changed']:
            retrieval = next((e for e in record.get('trace', {}).get('events', [])
                              if e['event'] == 'pre_generation_retrieval'), None)
            if retrieval:
                sources = [RetrievalResult(**{k: v for k, v in r.items() if k in keys})
                           for r in retrieval['results']]
                # These are HISTORICAL ranked chunks, not candidate retrieval.
                # Only inspect the intent portion; do not infer new Recall.
                prompt = generator.prompt(after.resolved, sources)
                row['candidate_prompt_intent_using_saved_sources'] = prompt.partition('\n\nEVIDENCE:\n')[0]
                row['native_retrieval_question'] = retrieval['question']
        rows.append(row)
    assert sha(args.trace) == trace_hash
    assert sha(args.baseline) == args.baseline_sha256
    assert runtime == {str(p): sha(p) for p in Path('src/campusai').rglob('*.py')}
    payload = dict(kind='OFFLINE_CONVERSATION_COMPONENT_REPLAY_NOT_ACCURACY',
                   provider_calls=0, trace_sha256=trace_hash,
                   baseline_sha256=args.baseline_sha256, runtime_sha256=runtime,
                   rows=rows, requests=len(rows), changed=sum(r['changed'] for r in rows))
    with args.output.open('x', encoding='utf-8') as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    print(json.dumps({k: v for k, v in payload.items() if k not in {'rows', 'runtime_sha256'}}))
    for row in rows:
        if row['changed']:
            print(json.dumps(dict(case_id=row['case_id'], turn=row['turn'],
                                  before=row['before']['resolved'], after=row['after']['resolved']), ensure_ascii=False))


if __name__ == '__main__':
    main()
