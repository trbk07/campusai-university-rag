"""Bounded repair stays within a request and never retries provider failures."""
import pytest
import json
from unittest.mock import patch

from campusai.llm.client import LLMError, LLMRateLimitError, LLMResponseError
from campusai.rag.uet_answer import _generate_grounded
from campusai.llm import client as provider
from campusai.llm.quota import QuotaGovernor, QuotaPolicy
from scripts.evaluation.uet_native_observation import observe_pipeline, observed_request

RECORDS = {1: {"content": "CN1 | Chỉ tiêu: 100", "metadata": {"admission_year": 2026}}}
VALID = {"status": "answered", "answer_vi": "CN1 có 100 chỉ tiêu [E1].",
         "cited_evidence_ids": ["E1"], "missing_scope_note": ""}


class Client:
    def __init__(self, outcomes):
        self.outcomes = iter(outcomes)
        self.prompts = []

    def generate_json(self, prompt, *, schema):
        self.prompts.append(prompt)
        value = next(self.outcomes)
        if isinstance(value, Exception):
            raise value
        return value


def test_valid_first_answer_has_no_repair():
    client = Client([VALID])
    assert _generate_grounded(client, "original evidence", RECORDS, {"CN1"}, "programmes") == VALID
    assert len(client.prompts) == 1


def test_one_invalid_response_can_be_repaired_with_the_same_client():
    client = Client([{**VALID, "cited_evidence_ids": ["E9"]}, VALID])
    assert _generate_grounded(client, "original evidence", RECORDS, {"CN1"}, "programmes") == VALID
    assert len(client.prompts) == 2
    assert client.prompts[1].startswith("original evidence VALIDATION_REPAIR:")


def test_two_invalid_responses_stop_without_a_third_call():
    client = Client([{}, {}, VALID])
    with pytest.raises(LLMResponseError):
        _generate_grounded(client, "original evidence", RECORDS, {"CN1"}, "programmes")
    assert len(client.prompts) == 2


@pytest.mark.parametrize("failure", [LLMError("timeout"), LLMRateLimitError("quota")])
@pytest.mark.parametrize("repair", [False, True])
def test_provider_errors_never_trigger_a_retry(failure, repair):
    client = Client(([{}] if repair else []) + [failure, VALID])
    with pytest.raises(type(failure)):
        _generate_grounded(client, "evidence", RECORDS, {"CN1"}, "programmes")
    assert len(client.prompts) == 1 + int(repair)


def test_actual_client_charges_both_attempts_and_preserves_quota_after_reopen(tmp_path):
    policy = QuotaPolicy(requests_per_minute=1000000000, requests_per_day=2)
    path = tmp_path / 'quota.sqlite3'
    governor = QuotaGovernor(path, 'repair-fixture', policy, max_wait_seconds=0)
    llm = provider.GeminiClient('fixture-secret-never-recorded', model='fixture', max_retries=0,
                                generation_config={'maxOutputTokens':512}, quota_governor=governor)
    outcomes = iter([{}, VALID])
    def transport(*args, **kwargs):
        return {'candidates':[{'content':{'parts':[{'text':json.dumps(next(outcomes))}]}}],
                'usageMetadata':{'promptTokenCount':10,'candidatesTokenCount':10,'totalTokenCount':20}}
    prompt = 'Instructions\n'+json.dumps({'evidence':[{'id':'E1','content':RECORDS[1]['content']}]})
    try:
        with patch.object(provider, '_request_json', side_effect=transport) as wire, observe_pipeline(), observed_request() as trace:
            assert _generate_grounded(llm,prompt,RECORDS,{'CN1'},'programmes') == VALID
        assert wire.call_count == 2
        assert trace['total_questions'] == 1 and trace['total_provider_calls'] == 2
        assert len(trace['generation_attempts']) == 2
        assert trace['generation_attempts'][0]['error_type'] == 'LLMResponseError'
        assert 'fixture-secret-never-recorded' not in json.dumps(trace)
        reopened = QuotaGovernor(path,'repair-fixture',policy,max_wait_seconds=0)
        assert reopened.snapshot()['reserved_attempts_today'] == 2
        with patch.object(provider,'_request_json') as never_wire:
            with pytest.raises(LLMRateLimitError):
                llm.generate_json(prompt)
        never_wire.assert_not_called()
    finally:
        llm.close()


def test_abstention_with_requested_code_is_accepted_without_citations():
    abstention = {
        "status": "insufficient_evidence",
        "answer_vi": "Nguồn hiện có năm 2026 không có thông tin cho mã này.",
        "cited_evidence_ids": [],
        "missing_scope_note": "mã này",
    }
    client = Client([abstention])
    assert _generate_grounded(client, "original evidence", RECORDS, {"CN1"}, "programmes") == abstention
    assert len(client.prompts) == 1
