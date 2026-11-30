"""The remaining schedule reuses the frozen bank without increasing allowance."""
from hashlib import sha256
import json
from pathlib import Path

from scripts.release.native_journal import question_digest


def test_remaining36_preserves_original_bank_and_full_readiness24():
    bank = Path(__file__).resolve().parents[1] / 'benchmarks/uet/recovery'
    schedule = json.loads((bank/'t6_remaining36.json').read_text(encoding='utf-8'))
    commitment_path = bank/'bank_commitment.json'
    assert sha256(commitment_path.read_bytes()).hexdigest() == schedule['original_bank_sha256']
    commitment = json.loads(commitment_path.read_text(encoding='utf-8'))
    for name,expected in commitment['files_sha256'].items():
        assert sha256((bank/name).read_bytes()).hexdigest() == expected
    rows = [json.loads(line) for line in (bank/'development.questions.jsonl').read_text(encoding='utf-8').splitlines()]
    expected = {(row['id'],row['cohort'],question_digest(row['question']))
                for row in rows if row['cohort'] in {'G2','G3','R'}}
    actual = {(row['id'],row['cohort'],row['question_digest']) for row in schedule['questions']}
    assert expected == actual and len(actual) == 36
    assert schedule['prior_total_questions'] + schedule['remaining_total_questions'] == 60
    assert schedule['prior_total_provider_calls'] + schedule['maximum_new_provider_calls'] <= 120
    assert schedule['readiness']['turns'] == 24
    assert schedule['readiness']['minimum_complete_answers'] == 22
    assert schedule['readiness']['single_candidate_for_all_24']
    assert schedule['prerequisites_status'] == 'PASS'
    assert schedule['original_bank_unchanged']
    assert not schedule['heldout_opened']
