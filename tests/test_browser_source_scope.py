import ast
import json
from pathlib import Path
import subprocess

import pytest


@pytest.mark.parametrize('wanted,selected',[
    (['a','b'],[]),(['a'],['b']),(['b'],['a']),(['b'],[]),
])
def test_browser_selection_requeries_checkboxes_after_each_rerender(wanted,selected):
    path=Path('scripts/release/browser_chat_probe.py')
    tree=ast.parse(path.read_text(encoding='utf8'))
    expression=next(node.args[0] for node in ast.walk(tree)
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='evaluate'
        and node.args and 'let ids=' in ast.unparse(node.args[0]) and '#document-list' in ast.unparse(node.args[0]))
    selection=eval(compile(ast.Expression(expression),str(path),'eval'),{'json':json,'case':{'doc_ids':wanted}})
    script=r'''
const assert=require('node:assert/strict');
const wanted=JSON.parse(process.argv[1]),selected=new Set(JSON.parse(process.argv[2]));
let epoch=0;
const location={hash:''};
const document={querySelectorAll(){return ['a','b'].map(id=>{
 const version=epoch;
 return {dataset:{select:id},checked:selected.has(id),click(){
  if(version!==epoch)return;
  selected.has(id)?selected.delete(id):selected.add(id);epoch++;
 }};
})}};
eval(process.argv[3]);
assert.deepEqual([...selected].sort(),[...wanted].sort());
'''
    result=subprocess.run(['node','-e',script,json.dumps(wanted),json.dumps(selected),selection],capture_output=True,text=True,timeout=30)
    assert result.returncode==0,result.stderr


@pytest.mark.parametrize('actual,valid',[
    (['a','b'],True),(['b','a'],True),(['a'],False),(['a','a'],False),
    (['a','b','c'],False),(None,False),('a,b',False),([['a'],'b'],False),
])
def test_browser_request_scope_must_match_all_selected_source_identities(actual,valid):
    from scripts.release.browser_chat_probe import scope_matches
    assert scope_matches(actual,['a','b']) is valid
