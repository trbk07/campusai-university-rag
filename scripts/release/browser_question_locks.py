"""Read-only preflight for genuinely new browser questions, not repeat authority."""
import json
from pathlib import Path
import sqlite3

from .native_journal import question_digest
from .trace_three_school_run import sha


def check_new_questions(root,questions):
    root=Path(root);digests=[question_digest(q) for q in questions]
    if len(set(digests))!=len(digests):raise ValueError('duplicate_browser_question')
    path=root/'evaluation/results/campusai_100_remediation_20261103/results.json'
    registry=json.loads(path.read_text(encoding='utf-8'))
    entries=registry['question_lock_registry']['entries']
    if set(digests)&set(entries):raise ValueError('question_locked_in_registry')
    journals={}
    for path in [*root.glob('data/operations/**/attempts.sqlite3'),*root.glob('evaluation/**/attempts.sqlite3')]:
        connection=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)
        try:
            tables={row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if 'attempts' not in tables:raise ValueError('unknown_attempt_journal')
            for table in ['attempts','locked']:
                if table not in tables:continue
                columns={row[1] for row in connection.execute('PRAGMA table_info('+table+')')}
                if 'digest' not in columns:raise ValueError('unverifiable_attempt_journal')
                for digest in digests:
                    if connection.execute('SELECT 1 FROM '+table+' WHERE digest=?',(digest,)).fetchone():
                        raise ValueError('question_locked_in_retained_journal')
            journals[str(path.relative_to(root))]=sha(path)
        finally:connection.close()
    return dict(question_sha256=digests,registry_sha256=sha(root/'evaluation/results/campusai_100_remediation_20261103/results.json'),
                retained_journals_sha256=journals,all_genuinely_unasked=True)


def persist_attempt_locks(root, journal_path, *, case_id):
    """Append actual reservations to the canonical registry, never unlock them.

    Idempotent per retained journal. Provider failures and unfinished requests
    are reservations too. Existing scores and lock entries are preserved.
    """
    root = Path(root).resolve()
    journal_path = Path(journal_path).resolve()
    relative = journal_path.relative_to(root).as_posix()
    registry_path = root / 'evaluation/results/campusai_100_remediation_20261103/results.json'
    registry = json.loads(registry_path.read_text(encoding='utf-8'))
    entries = registry['question_lock_registry']['entries']
    connection = sqlite3.connect(journal_path.as_uri() + '?mode=ro', uri=True)
    try:
        attempts = connection.execute('SELECT digest,turn FROM attempts').fetchall()
    finally:
        connection.close()
    for digest, turn in attempts:
        if (not isinstance(digest, str) or len(digest) != 64
                or any(c not in '0123456789abcdef' for c in digest) or type(turn) is not int):
            raise ValueError('invalid_reserved_question_binding')
        entry = entries.setdefault(digest, dict(first_run=relative, first_case=case_id,
                                               first_turn=turn, attempt_records=0))
        journals = entry.setdefault('retained_attempt_journals', [])
        if relative not in journals:
            journals.append(relative)
            entry['attempt_records'] += 1
    registry['question_lock_registry']['distinct_locked_questions'] = len(entries)
    temporary = registry_path.with_suffix('.json.uet-lock-pending')
    temporary.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(registry_path)
