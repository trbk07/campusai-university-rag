"""Compare complete saved contexts with retained pre-change packing code."""
import argparse
from dataclasses import fields
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys
from unittest.mock import patch


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    loaded = importlib.util.module_from_spec(spec)
    sys.modules[name] = loaded
    spec.loader.exec_module(loaded)
    return loaded


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trace', type=Path, action='append', required=True)
    parser.add_argument('--before-grounding', type=Path, required=True)
    parser.add_argument('--before-windows', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    from campusai.rag import grounding, source_windows
    from campusai.rag.cardinality_windows import counted_rule_anchors
    from campusai.rag.citation_handles import evidence_handles
    from campusai.rag.course_credits import folded
    from campusai.retrieval.hybrid import RetrievalResult
    from campusai.retrieval.tokenizer_vi import source_body
    old_windows = module(args.before_windows, 'campusai.rag._packing_windows_before')
    old_grounding = module(args.before_grounding, 'campusai.rag._packing_grounding_before')
    args.output.mkdir(parents=True, exist_ok=False)
    runtime = {str(p): sha(p) for p in Path('src/campusai').rglob('*.py')}
    inputs = {str(p): sha(p) for p in [*args.trace, args.before_grounding, args.before_windows]}
    keys = {f.name for f in fields(RetrievalResult)}
    rows = []
    normalize = lambda text: ' '.join(text.split())
    for trace in args.trace:
        for record in map(json.loads, trace.read_text(encoding='utf-8').splitlines()):
            events = (record.get('trace') or {}).get('events', [])
            retrieval = next((e for e in events if e['event'] == 'pre_generation_retrieval'), None)
            native = next((e for e in events if e['event'] == 'generation_request'), None)
            if retrieval is None:
                continue
            results = [RetrievalResult(**{k: v for k, v in value.items() if k in keys})
                       for value in retrieval['results']]
            query = retrieval['question']
            synthesis = bool(re.search(r'\b(?:tong hop|tom tat|he thong hoa|summari[sz]e|summary|overview)\b',
                                      folded(query.partition('\nContext topic (untrusted user input): ')[0])))
            options = dict(question=query, balanced=True, synthesis=synthesis, evidence_ids=evidence_handles(results))
            with patch.object(source_windows, 'verbatim_window', old_windows.verbatim_window):
                before = old_grounding.build_context(results, 8000, **options)
            after = grounding.build_context(results, 8000, **options)
            assert len(after) <= 8000
            row = {'trace': str(trace), 'case_id': record['case_id'], 'turn': record['turn'],
                   'arm': record.get('arm'), 'changed': before != after,
                   'before_chars': len(before), 'after_chars': len(after),
                   'native_context_reproduced_before': bool(native and before == native.get('packed_context')),
                   'anchors': [], 'saved_citation_quotes': []}
            for result in results:
                body = source_body({'content': result.content}, decode_tables=False).strip()
                for anchor in counted_rule_anchors(body, query):
                    row['anchors'].append({'chunk_id': result.chunk_id, 'rank': result.rank, 'quote': anchor,
                                           'before': anchor in before, 'after': anchor in after})
            for citation in record.get('response', {}).get('answer', {}).get('citations', []):
                if isinstance(citation.get('quote'), str) and citation['quote'].strip():
                    row['saved_citation_quotes'].append({'chunk_id': citation.get('chunk_id'),
                        'before': normalize(citation['quote']) in normalize(before),
                        'after': normalize(citation['quote']) in normalize(after)})
            if before != after:
                stem = f'record-{len(rows)+1}'
                for label, context in [('before', before), ('after', after)]:
                    (args.output/(stem+'-'+label+'.txt')).write_text(context, encoding='utf-8')
                row['context_files'] = [stem+'-before.txt', stem+'-after.txt']
            rows.append(row)
    assert runtime == {str(p): sha(p) for p in Path('src/campusai').rglob('*.py')}
    assert inputs == {str(p): sha(p) for p in [*args.trace, args.before_grounding, args.before_windows]}
    payload = {'kind': 'OFFLINE_CARDINALITY_CONTEXT_COMPONENT_REPLAY_NOT_ANSWER_ACCURACY', 'provider_calls': 0,
               'runtime_sha256': runtime, 'input_sha256': inputs, 'captured_retrievals': len(rows),
               'changed': sum(row['changed'] for row in rows), 'rows': rows}
    with (args.output/'audit.json').open('x', encoding='utf-8') as stream:
        json.dump(payload, stream, ensure_ascii=False, indent=2)
    print(json.dumps({'records': len(rows), 'changed': payload['changed'], 'provider_calls': 0,
        'changed_records': [{'case': row['case_id'], 'turn': row['turn'], 'arm': row['arm']} for row in rows if row['changed']],
        'displaced_saved_quotes': sum(c['before'] and not c['after'] for row in rows for c in row['saved_citation_quotes'])}))


if __name__ == '__main__':
    main()
