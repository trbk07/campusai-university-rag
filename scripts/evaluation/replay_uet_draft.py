"""Replay saved UET draft validation offline, without repairing or generating."""
import argparse
import json
from hashlib import sha256
from pathlib import Path

from campusai.llm.client import LLMResponseError
from campusai.rag.uet_answer import _validate_claims


def replay(response):
    pipeline = response['pipeline']
    generation = pipeline['generation']
    retrieved = pipeline['routing_and_retrieval']['result']['evidence']
    by_id = {p['id']: next(r for r in retrieved if r['content'] == p['content'])
             for p in generation['packed_input']['evidence']}
    draft = generation['result']

    def check(value):
        try:
            _validate_claims(value, by_id)
            return {'accepted': True}
        except LLMResponseError as error:
            return {'accepted': False, 'reason': str(error)}

    return dict(kind='offline_saved_draft_validation', question_id=response['case_id'],
                provider_requests=0, generated_answer=False, production_changed=False,
                native_score=None, whole_draft=check(draft), claims=[
                    dict(text=claim['text'], support=claim['support'], **check(dict(
                        claims=[claim], missing_information=draft['missing_information'])))
                    for claim in draft['claims']])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results', type=Path, required=True)
    parser.add_argument('--question-id', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    saved = json.loads(args.results.read_text(encoding='utf8'))
    response = next(r for r in saved['responses'] if r['case_id'] == args.question_id)
    result = replay(response)
    result['source_results_sha256'] = sha256(args.results.read_bytes()).hexdigest()
    with args.output.open('x', encoding='utf8') as stream:
        stream.write(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'whole_draft': result['whole_draft'], 'provider_requests': 0}))


if __name__ == '__main__':
    main()
