import json
import sqlite3

import pytest

from scripts.release.browser_question_locks import check_new_questions, persist_attempt_locks
from scripts.release.native_journal import question_digest


def registry(root,entries):
    path=root/'evaluation/results/campusai_100_remediation_20261103/results.json'
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({'question_lock_registry':{'entries':entries}}))


@pytest.mark.parametrize('location',['registry','interrupted_attempt'])
def test_browser_probe_rejects_old_questions_before_any_request(tmp_path,location):
    question='Which rule belongs to the selected laboratory?';digest=question_digest(question)
    registry(tmp_path,{digest:{}} if location=='registry' else {})
    if location=='interrupted_attempt':
        path=tmp_path/'evaluation/old/attempts.sqlite3';path.parent.mkdir()
        with sqlite3.connect(path) as db:
            db.execute('CREATE TABLE attempts(digest TEXT,status TEXT)')
            db.execute('INSERT INTO attempts VALUES(?,?)',(digest,'reserved'))
    with pytest.raises(ValueError,match='question_locked'):
        check_new_questions(tmp_path,[question.lower().rstrip('?')+'!'])


def test_browser_probe_checks_read_only_and_rejects_duplicate_inputs(tmp_path):
    registry(tmp_path,{})
    path=tmp_path/'evaluation/old/attempts.sqlite3';path.parent.mkdir()
    with sqlite3.connect(path) as db:db.execute('CREATE TABLE attempts(digest TEXT,status TEXT)')
    before=path.read_bytes()
    result=check_new_questions(tmp_path,['A genuinely new laboratory question?'])
    assert result['all_genuinely_unasked'] and len(result['retained_journals_sha256'])==1
    assert path.read_bytes()==before
    with pytest.raises(ValueError,match='duplicate_browser_question'):
        check_new_questions(tmp_path,['A new question?','a new question!'])


def test_browser_probe_fails_closed_on_unverifiable_attempt_journal(tmp_path):
    registry(tmp_path,{})
    path=tmp_path/'evaluation/old/attempts.sqlite3';path.parent.mkdir()
    with sqlite3.connect(path) as db:db.execute('CREATE TABLE attempts(unrecognized_identifier TEXT)')
    with pytest.raises(ValueError,match='unverifiable_attempt_journal'):
        check_new_questions(tmp_path,['A genuinely new question?'])


def test_persisted_reservations_are_idempotent_and_preserve_old_evidence(tmp_path):
    old_digest = question_digest('Old question?')
    registry(tmp_path, {old_digest: {'first_run': 'historical', 'attempt_records': 5}})
    path = tmp_path/'evaluation/results/campusai_100_remediation_20261103/results.json'
    original = json.loads(path.read_text())
    original['status'] = 'HISTORICAL_SCORE'
    original['accuracy'] = {'correct': 20, 'total': 100}
    path.write_text(json.dumps(original))
    journal = tmp_path/'evaluation/new/attempts.sqlite3'
    journal.parent.mkdir()
    questions = ['Interrupted request?', 'Provider error?', 'Completed request?']
    with sqlite3.connect(journal) as db:
        db.execute('CREATE TABLE attempts(digest TEXT,turn INTEGER,status TEXT)')
        db.executemany('INSERT INTO attempts VALUES(?,?,?)', [
            (question_digest(q), n, status) for n, (q, status) in enumerate(
                zip(questions, ['reserved', 'failed', 'completed']), 1)])
    persist_attempt_locks(tmp_path, journal, case_id='new')
    once = json.loads(path.read_text())
    persist_attempt_locks(tmp_path, journal, case_id='new')
    assert json.loads(path.read_text()) == once
    assert once['status'] == original['status'] and once['accuracy'] == original['accuracy']
    assert once['question_lock_registry']['entries'][old_digest] == original['question_lock_registry']['entries'][old_digest]
    assert once['question_lock_registry']['distinct_locked_questions'] == 4
    for question in questions:
        with pytest.raises(ValueError, match='question_locked_in_registry'):
            check_new_questions(tmp_path, [question])
