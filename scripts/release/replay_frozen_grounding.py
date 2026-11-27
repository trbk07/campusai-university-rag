"""Replay saved grounding/packing only; no provider, bank, or HTTP requests.

An optional producer source snapshot allows an exact historical comparison.
The output is a component diagnostic, never a new end-to-end answer score.
"""
import argparse
from contextlib import nullcontext
from dataclasses import fields
import hashlib
import json
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trace', type=Path, required=True)
    parser.add_argument('--case-id', action='append', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--source-root', type=Path)
    parser.add_argument('--complete-source-context', action='store_true')
    args = parser.parse_args()
    if args.source_root:
        sys.path.insert(0, str(args.source_root.resolve() / 'src'))
    from campusai.rag.grounding import Citation, _grounding_finalize, build_context
    from campusai.rag import source_options
    from campusai.retrieval.hybrid import RetrievalResult
    from campusai.rag.cache import GROUNDING_POLICY_VERSION

    def model(cls, data):
        keys = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in keys})

    records = [json.loads(s) for s in args.trace.read_text('utf-8').splitlines()]
    args.output.mkdir(parents=True, exist_ok=True)
    outputs = []
    for record in records:
        if record['case_id'] not in args.case_id:
            continue
        events = record['trace']['events']
        retrieval = next(e for e in events if e['event'] == 'pre_generation_retrieval')
        request = next(e for e in events if e['event'] == 'generation_request')
        rows = [model(RetrievalResult, r) for r in retrieval['results']]
        question = retrieval['question']
        # This cohort's manifest pins balanced 8k context and compact handles.
        handles = {r.chunk_id: 'ev' + str(i) for i, r in enumerate(rows, 1)}
        packed = build_context(rows, 8000, question=question, balanced=True,
                               evidence_ids=handles)
        key = f"{record['case_id']}-L{record['turn']}"
        (args.output / (key + '-packed.txt')).write_text(packed, 'utf-8')
        item = dict(case_id=record['case_id'], turn=record['turn'],
                    native_context_reproduced=packed == request['packed_context'],
                    native_context_sha256=hashlib.sha256(request['packed_context'].encode()).hexdigest(),
                    replay_context_sha256=hashlib.sha256(packed.encode()).hexdigest(),
                    replay_context_chars=len(packed), context_budget=8000)
        validated = next((e['answer'] for e in events if e['event'] == 'validation_result'), None)
        if validated and not validated['abstained']:
            citations = tuple(model(Citation, c) for c in validated['citations'])
            claims = [dict(claim_id=c['claim_id'], text=c['text'],
                           citation_ids=c['citation_ids']) for c in validated['claims']]
            feedback = []
            unassigned=bool((record['trace'].get('context_resolution') or {}).get('source_choice_required'))
            with source_options.source_options() if unassigned else nullcontext():
                checked = _grounding_finalize(validated['answer'], citations, {'claims': claims},
                                               rows, 'vi', question=question,
                                               complete_source_context=args.complete_source_context,
                                               validation_feedback=feedback)
                if not checked.abstained and unassigned:
                    text = source_options.render(checked)
                    label_feedback = []
                    labelled = _grounding_finalize(text, checked.citations, {'claims': claims},
                                                    rows, 'vi', question=question,
                                                    validation_feedback=label_feedback)
                    qualified = source_options.qualification(question, checked, rows, 'vi')
                    item.update(labelled_prose_recheck_abstained=labelled.abstained,
                                labelled_prose_feedback=label_feedback,
                                qualification_kept=qualified is not None,
                                qualified_answer=qualified.answer if qualified else None)
            item.update(saved_grounding_replayed=not checked.abstained,
                        grounding_feedback=feedback,
                        complete_source_context=args.complete_source_context,
                        grounded_answer=checked.answer,
                        source_options_requested=unassigned)
        outputs.append(item)
    assert set(args.case_id) == {x['case_id'] for x in outputs}
    report = dict(kind='OFFLINE_COMPONENT_REPLAY_NOT_ANSWER_ACCURACY', provider_calls=0,
                  trace_sha256=hashlib.sha256(args.trace.read_bytes()).hexdigest(),
                  grounding_policy=GROUNDING_POLICY_VERSION,
                  module=str(Path(source_options.__file__).resolve()), rows=outputs)
    (args.output / 'replay.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', 'utf-8')
    print(json.dumps({k: v for k, v in report.items() if k != 'rows'}))
    print(json.dumps([{k: v for k, v in x.items() if k not in {'qualified_answer','grounded_answer'}} for x in outputs]))


if __name__ == '__main__':
    main()
