"""Native collector must reject gold/reused questions before app startup."""
import json
import pytest

from scripts.release.trace_three_school_run import main, validate_public_bank
from scripts.release.native_journal import question_digest


def bank():
    return {'doc_ids':['a'*64,'b'*64], 'cases':[{'id':'new','turns':['A new source-specific question?']}]}


@pytest.mark.parametrize('variant',['hidden_gold','case_gold','duplicate_id','no_doc','empty_turn'])
def test_collector_public_bank_never_accepts_hidden_gold_or_ambiguous_fixture(variant):
    value=bank()
    if variant=='hidden_gold':value['expected']='not public'
    if variant=='case_gold':value['cases'][0]['expected']='not public'
    if variant=='duplicate_id':value['cases'].append(dict(value['cases'][0]))
    if variant=='no_doc':value['doc_ids']=[]
    if variant=='empty_turn':value['cases'][0]['turns']=[' ']
    with pytest.raises(ValueError,match='public_.*schema'):validate_public_bank(value)


@pytest.mark.parametrize('locked',[True,False])
def test_native_new_question_preflight_is_read_only_and_precedes_runtime(tmp_path,monkeypatch,locked):
    value=bank();public=tmp_path/'public.json';public.write_text(json.dumps(value))
    registry=tmp_path/'evaluation/results/campusai_100_remediation_20261103/results.json'
    registry.parent.mkdir(parents=True)
    digest=question_digest(value['cases'][0]['turns'][0])
    registry.write_text(json.dumps({'question_lock_registry':{'entries':{digest:{}} if locked else {}}}))
    before=registry.read_bytes()
    output=tmp_path/'must_not_exist'
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr('sys.argv',['collector','--public-bank',str(public),'--output',str(output),
        '--authorization','new questions in frozen source holdout','--new-questions-only','--preflight-only'])
    if locked:
        with pytest.raises(ValueError,match='question_locked_in_registry'):main()
    else:main()
    assert not output.exists() and registry.read_bytes()==before
