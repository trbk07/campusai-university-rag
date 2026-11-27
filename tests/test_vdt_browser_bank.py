import copy
import hashlib
import json
import subprocess

import pytest

from scripts.evaluation.collect_browser_bank import select_sources,validate_questions,validate_repeat,verify_pin
from scripts.release.native_journal import question_digest


def question(identity='one',session='session',turn=1):
    return dict(id=identity,conversation_id=session,turn=turn,question='A genuinely new question?',selected_sources=['dev'])


def test_complete_conversations_are_contiguous_and_gold_free():
    rows=[question(),question('two',turn=2),question('three','fresh')]
    original=copy.deepcopy(rows)
    validate_questions(rows,['dev'])
    assert rows==original


@pytest.mark.parametrize('field',['expected_answer','evidence','group','source_gold','prompt'])
def test_inference_bank_cannot_include_offline_grading_fields(field):
    row=question();row[field]='Offline only'
    with pytest.raises(ValueError,match='question_fields_not_inference_safe'):
        validate_questions([row],['dev'])


def test_changing_selected_scope_to_gold_document_is_rejected():
    with pytest.raises(ValueError,match='question_source_scope_changed'):
        validate_questions([question()],['dev','second'])


def test_interleaved_sessions_cannot_silently_lose_web_memory():
    with pytest.raises(ValueError,match='interleaved_conversations'):
        validate_questions([question(),question('two','other'),question('three',turn=2)],['dev'])


@pytest.mark.parametrize('turn',[0,2,True])
def test_invalid_first_turn_cannot_be_collected(turn):
    with pytest.raises(ValueError,match='conversation_turns_invalid'):
        validate_questions([question(turn=turn)],['dev'])


def test_collection_is_bound_to_exact_production_files(tmp_path):
    file=tmp_path/'production.py';file.write_text('original',encoding='utf-8')
    pin=dict(files_sha256={'production.py':hashlib.sha256(file.read_bytes()).hexdigest()})
    verify_pin(tmp_path,pin)
    file.write_text('changed',encoding='utf-8')
    with pytest.raises(ValueError,match='production_changed_since_baseline_freeze'):verify_pin(tmp_path,pin)


def test_empty_candidate_pin_cannot_disable_freeze(tmp_path):
    with pytest.raises(ValueError,match='production_pin_missing'):verify_pin(tmp_path,{})


def test_selection_reacquires_each_control_after_ui_rerender():
    class Browser:
        def __init__(self):self.selected=[]
        def evaluate(self,expression):
            script='''
const fs=require('fs'); const input=JSON.parse(fs.readFileSync(0,'utf8'));
let selected=new Set(input.selected),controls=[];
function render(){
  controls.forEach(e=>e.connected=false);
  controls=['first','second'].map(id=>({dataset:{select:id},checked:selected.has(id),connected:true,
    click(){if(this.connected){this.checked?selected.delete(id):selected.add(id);render();}}}));
}
render(); const document={querySelectorAll:()=>controls};
const result=eval(input.expression);
process.stdout.write(JSON.stringify({result,selected:[...selected]}));
'''
            run=subprocess.run(['node','-e',script],input=json.dumps(dict(expression=expression,selected=self.selected)),
                capture_output=True,text=True,check=True)
            result=json.loads(run.stdout);self.selected=result['selected'];return result.get('result')
    browser=Browser();select_sources(browser,['first','second'])
    assert browser.selected==['first','second']


def test_selection_must_be_verified_before_any_question_reservation():
    class Browser:
        def __init__(self):self.calls=0
        def evaluate(self,expression):
            self.calls+=1
            return ['first','second'] if self.calls==1 else ['first'] if self.calls==4 else None
    with pytest.raises(ValueError,match='selected_source_scope_not_ready'):
        select_sources(Browser(),['first','second'])


@pytest.mark.parametrize('change',['question','count','pin','limit'])
def test_repeat_exception_cannot_unlock_other_questions_or_candidates(tmp_path,change):
    file=tmp_path/'pin.json';file.write_text('frozen production pin',encoding='utf-8')
    rows=[question()]
    authorization=dict(kind='EXPLICIT_OWNER_SINGLE_QUESTION_REPEAT',maximum_additional_attempts=1,
        allowed_question_digest=question_digest(rows[0]['question']),candidate_pin_sha256=hashlib.sha256(file.read_bytes()).hexdigest())
    validate_repeat(authorization,rows,file)
    if change=='question':rows[0]['question']='Another old question'
    if change=='count':rows.append(question('two','other'))
    if change=='pin':file.write_text('other candidate',encoding='utf-8')
    if change=='limit':authorization['maximum_additional_attempts']=2
    with pytest.raises(ValueError,match='single_question_repeat_authorization_mismatch'):
        validate_repeat(authorization,rows,file)
