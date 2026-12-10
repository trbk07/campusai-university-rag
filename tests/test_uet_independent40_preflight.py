from hashlib import sha256
import json
import sqlite3

import pytest

from scripts.evaluation import preflight_uet_independent40 as acceptance
from scripts.release.native_journal import question_digest


@pytest.fixture
def draft(tmp_path, monkeypatch):
    rows = [
        {"id": f"c{i}-{turn}", "conversation_id": f"c{i}", "turn": turn,
         "question": f"Fixture question {i}.{turn}?"}
        for i in range(10) for turn in range(1, 5)
    ]
    questions = tmp_path / "questions.jsonl"
    questions.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
    identity = {"kind": "uet_lite_tested_oci", "source_commit": "a" * 40,
                "oci_manifest_digest": "sha256:" + "b" * 64, "oci_archive_sha256": "c" * 64,
                "tested_image_config_digest": "sha256:" + "d" * 64, "runtime_identity": {},
                "deployed": False}
    receipt = tmp_path / "draft.json"
    receipt.write_text(json.dumps({
        "status": "DRAFT_UNREVIEWED_UNRUN", "source_candidate_at_draft": identity["source_commit"],
        "questions_sha256": sha256(questions.read_bytes()).hexdigest(), "canonical_journals_checked": 1,
    }), encoding="utf-8")
    oci = tmp_path / "oci.json"
    oci.write_text(json.dumps(identity), encoding="utf-8")
    runtime = tmp_path / "uet-lite-runtime"
    runtime.mkdir()
    for filename in ("container.json", "local-metrics.json"):
        (runtime / filename).write_text("{}", encoding="utf-8")
    monkeypatch.setattr(acceptance, "verify_archive", lambda *_: identity.copy())
    registry = tmp_path / "evaluation/results/campusai_100_remediation_20261103/results.json"
    registry.parent.mkdir(parents=True)
    registry.write_text('{"question_lock_registry":{"entries":{}}}', encoding="utf-8")
    journal = registry.with_name("attempts.sqlite3")
    with sqlite3.connect(journal) as db:
        db.execute("CREATE TABLE attempts (digest TEXT, status TEXT)")
    return (questions, receipt, oci, tmp_path, tmp_path), rows, journal


def test_offline_preflight_binds_candidate_without_creating_a_trial(draft):
    args, rows, journal = draft
    prior = journal.read_bytes()
    receipt = acceptance.preflight(*args)
    assert receipt["questions"] == 40 and receipt["conversations"] == 10
    assert receipt["provider_requests"] == 0
    assert receipt["authorization_confirmed_for_execution"] is False
    assert rows[0]["question"] not in json.dumps(receipt)
    assert journal.read_bytes() == prior
    assert list(journal.parent.rglob("attempts.sqlite3")) == [journal]


def test_offline_preflight_rejects_prior_interruption(draft):
    args, rows, journal = draft
    with sqlite3.connect(journal) as db:
        db.execute("INSERT INTO attempts VALUES (?, ?)", (question_digest(rows[0]["question"]), "reserved"))
    with pytest.raises(ValueError, match="question_locked_in_retained_journal"):
        acceptance.preflight(*args)


def test_offline_preflight_rejects_candidate_or_question_drift(draft):
    args, _, _ = draft
    questions, _, oci, _, _ = args
    identity = json.loads(oci.read_bytes())
    identity["runtime_identity"]["configured_primary_model"] = "other-model"
    oci.write_text(json.dumps(identity), encoding="utf-8")
    with pytest.raises(ValueError, match="tested_candidate_binding_mismatch"):
        acceptance.preflight(*args)
    with questions.open("a", encoding="utf-8") as handle:
        handle.write("\n")
    with pytest.raises(ValueError, match="question_bank_changed"):
        acceptance.preflight(*args)


def test_expanded_draft_has_standalone_and_contiguous_multiturn_sessions():
    sessions = [(f"solo-{i}", 1) for i in range(80)] + [(f"multi-{i}", 4) for i in range(30)]
    rows = [
        {"id": f"{session}-{turn}", "conversation_id": session, "turn": turn,
         "question": f"Fixture {session} turn {turn}"}
        for session, size in sessions for turn in range(1, size + 1)
    ]

    def encode():
        return "\n".join(json.dumps(row) for row in rows).encode()

    assert acceptance.read_question_rows(encode(), "independent200") == rows
    with pytest.raises(ValueError, match="unexpected_session_distribution"):
        acceptance.read_question_rows(encode())
    rows[81], rows[84] = rows[84], rows[81]
    with pytest.raises(ValueError, match="invalid_or_repeated_conversation"):
        acceptance.read_question_rows(encode(), "independent200")
