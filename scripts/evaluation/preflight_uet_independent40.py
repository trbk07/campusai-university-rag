"""Verify the draft UET acceptance inputs offline and emit hashes only.

This preflight neither collects predictions nor establishes independent review,
provider entitlement, or authorization. Keep the draft questions and gold local.
"""

import argparse
from collections import Counter
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path

from scripts.evaluation.uet_acceptance_cohorts import COHORTS
from scripts.release.browser_question_locks import check_new_questions
from scripts.release.verify_uet_oci_artifact import verify_archive


def read_question_rows(raw, cohort="independent40"):
    rows = [json.loads(line) for line in raw.decode("utf-8").splitlines()]
    expected_lengths, _ = COHORTS[cohort]
    if any(not isinstance(row, dict) or set(row) != {"id", "conversation_id", "turn", "question"}
           for row in rows):
        raise ValueError("unexpected_question_fields")
    seen_conversations = set()
    lengths = Counter()
    for ident, conversation in groupby(rows, key=lambda row: row["conversation_id"]):
        if not isinstance(ident, str) or not ident.strip() or ident in seen_conversations:
            raise ValueError("invalid_or_repeated_conversation")
        seen_conversations.add(ident)
        group = list(conversation)
        lengths[len(group)] += 1
        for turn, row in enumerate(group, 1):
            if (type(row["turn"]) is not int or row["turn"] != turn
                    or row["id"] != f"{ident}-{turn}"
                    or not isinstance(row["question"], str) or not 1 <= len(row["question"].strip()) <= 1500):
                raise ValueError("invalid_question_turn")
    if lengths != expected_lengths:
        raise ValueError("unexpected_session_distribution")
    return rows


def preflight(questions, draft_receipt, oci_receipt, bundle, lock_root, *, cohort="independent40"):
    raw_questions = questions.read_bytes()
    draft = json.loads(draft_receipt.read_bytes())
    if draft["status"] != "DRAFT_UNREVIEWED_UNRUN":
        raise ValueError("expected_unreviewed_draft_commitment")
    questions_hash = sha256(raw_questions).hexdigest()
    if draft["questions_sha256"] != questions_hash:
        raise ValueError("question_bank_changed")
    if draft.get("cohort", "independent40") != cohort:
        raise ValueError("draft_cohort_mismatch")
    rows = read_question_rows(raw_questions, cohort)

    tested_oci = json.loads(oci_receipt.read_bytes())
    runtime_dir = bundle / "uet-lite-runtime"
    observed_oci = verify_archive(
        bundle / "uet-lite-tested-oci" / "campusai-uet-lite.oci.tar",
        json.loads((runtime_dir / "container.json").read_bytes()),
        json.loads((runtime_dir / "local-metrics.json").read_bytes()),
    )
    for name in ("kind", "source_commit", "oci_manifest_digest", "oci_archive_sha256",
                 "tested_image_config_digest", "runtime_identity"):
        if observed_oci[name] != tested_oci[name]:
            raise ValueError("tested_candidate_binding_mismatch")
    if observed_oci["source_commit"] != draft["source_candidate_at_draft"]:
        raise ValueError("draft_candidate_mismatch")

    locks = check_new_questions(lock_root, [row["question"] for row in rows])
    journal_count = len(locks["retained_journals_sha256"])
    if not 0 < draft["canonical_journals_checked"] <= journal_count:
        raise ValueError("retained_journal_coverage_regressed")
    return {
        "kind": f"uet_{cohort}_offline_preflight",
        "status": "DRAFT_UNREVIEWED_UNRUN",
        "questions_sha256": questions_hash,
        "questions": len(rows),
        "conversations": len({row["conversation_id"] for row in rows}),
        "candidate": observed_oci,
        "canonical_registry_sha256": locks["registry_sha256"],
        "canonical_journals_checked": journal_count,
        "exact_overlaps": 0,
        "provider_requests": 0,
        "authorization_confirmed_for_execution": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("questions", "draft-receipt", "oci-receipt", "bundle", "lock-root", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--cohort", choices=COHORTS, default="independent40")
    args = parser.parse_args()
    try:
        receipt = preflight(args.questions, args.draft_receipt, args.oci_receipt,
                            args.bundle, args.lock_root, cohort=args.cohort)
        with args.output.open("x", encoding="utf-8") as handle:
            json.dump(receipt, handle, indent=2)
            handle.write("\n")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Offline preflight failed ({type(exc).__name__}).\n")


if __name__ == "__main__":
    main()
