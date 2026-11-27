"""Compare one grounding predicate on frozen drafts; zero provider requests."""
from __future__ import annotations
import argparse
import ast
import copy
from dataclasses import fields
import hashlib
import json
from pathlib import Path
import re
from unittest.mock import patch


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--experiment', type=Path, required=True)
    parser.add_argument('--baseline', type=Path, required=True)
    parser.add_argument('--baseline-sha256', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--predicate', choices=['conditional_labels_supported', 'location_proofs'],
                        default='conditional_labels_supported')
    args = parser.parse_args()
    assert sha(args.baseline) == args.baseline_sha256
    from campusai.rag import presentation
    from campusai.rag.grounding import GroundedAnswerGenerator
    from campusai.rag.source_options import source_options
    from campusai.request_timings import capture_request
    from campusai.retrieval.hybrid import RetrievalResult
    from contextlib import nullcontext
    node = next(n for n in ast.parse(args.baseline.read_text(encoding='utf-8')).body
                if isinstance(n, ast.FunctionDef) and n.name == args.predicate)
    namespace = dict(vars(presentation))
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(args.baseline), 'exec'), namespace)
    old = namespace[args.predicate]
    current = getattr(presentation, args.predicate)
    runtime = {str(p): sha(p) for p in Path('src/campusai').rglob('*.py')}
    trace_hashes = {}
    rows = []
    for path in sorted(args.experiment.glob('native*/trace.jsonl')):
        trace_hashes[str(path)] = sha(path)
        for record in map(json.loads, path.read_text(encoding='utf-8').splitlines()):
            events = (record.get('trace') or {}).get('events', [])
            retrieval = next((e for e in events if e['event'] == 'pre_generation_retrieval'), None)
            drafts = [e['payload'] for e in events if e['event'] == 'provider_draft']
            if not drafts or retrieval is None:
                continue
            sources = [RetrievalResult(**{k: v for k, v in r.items()
                       if k in {f.name for f in fields(RetrievalResult)}}) for r in retrieval['results']]

            class SavedDraft:
                calls = 0
                def generate_json(self, *a, **kw):
                    self.calls += 1
                    assert self.calls == 1, 'repairs forbidden in first-draft predicate replay'
                    return copy.deepcopy(drafts[0])

            outcomes = {}
            unassigned = bool((record['trace'].get('context_resolution') or {}).get('source_choice_required'))
            for label, predicate in [('before', old), ('after', current)]:
                client = SavedDraft()
                gen = GroundedAnswerGenerator(client, max_context_chars=8000,
                    balanced_context=True, source_citations=True, compact_citation_ids=True,
                    repair_invalid_answers=False)
                with patch.object(presentation, args.predicate, predicate):
                    with source_options() if unassigned else nullcontext():
                        with capture_request() as timing:
                            answer = gen.answer(retrieval['question'], sources, record['request'].get('language', 'vi'))
                outcomes[label] = dict(answer=answer.to_dict(), stages=list(timing['stage_calls']))
            rows.append(dict(trace=str(path), arm=record.get('arm'), phase=record.get('phase'),
                case_id=record['case_id'], turn=record['turn'],
                changed=outcomes['before']['answer'] != outcomes['after']['answer'], **outcomes))
    assert runtime == {str(p): sha(p) for p in Path('src/campusai').rglob('*.py')}
    assert all(sha(Path(p)) == h for p, h in trace_hashes.items())
    payload = dict(kind='OFFLINE_FIRST_DRAFT_PREDICATE_REPLAY_NOT_ACCURACY',
        predicate=args.predicate, provider_calls=0, baseline_sha256=args.baseline_sha256, runtime_sha256=runtime,
        trace_sha256=trace_hashes, rows=rows, replayed=len(rows), changed=sum(r['changed'] for r in rows))
    with args.output.open('x', encoding='utf-8') as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    print(json.dumps(dict(replayed=len(rows), changed=payload['changed'], provider_calls=0,
        changes=[dict(arm=r['arm'], case_id=r['case_id'], turn=r['turn'],
                      before=r['before']['answer']['abstained'], after=r['after']['answer']['abstained'])
                 for r in rows if r['changed']])))


if __name__ == '__main__':
    main()
