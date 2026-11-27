import json
import subprocess

import pytest


@pytest.mark.parametrize('status,seconds',[
    ({'error_code':'provider_overloaded','retry_after_seconds':60},60),
    ({'error_code':'provider_rate_limited','retry_after_seconds':120},120),
    ({'error_code':'provider_busy','retry_after_seconds':1.2},2),
    ({'error_code':'provider_timeout','retry_after_seconds':60},0),
    ({'error_code':'provider_overloaded','retry_after_seconds':'60'},0),
    ({'error_code':'provider_overloaded','retry_after_seconds':-1},0),
    ({'error_code':'provider_overloaded','retry_after_seconds':True},0),
    ({'error_code':'provider_overloaded'},0),
    (None,0),
])
def test_provider_wait_requires_a_valid_explicit_cooldown(status,seconds):
    script=r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const context=vm.createContext({esc:String});
vm.runInContext(fs.readFileSync('src/campusai/ui/features/excerpts.js','utf8').replace(/^import .*;\r?$/gm,'').replace(/^export /gm,''),context);
const status=JSON.parse(process.argv[1]);
context.status=status;
assert.equal(vm.runInContext('providerRetryUntil(status,1000)',context),Number(process.argv[2])?1000+Number(process.argv[2])*1000:0);
'''
    result=subprocess.run(['node','-e',script,json.dumps(status),str(seconds)],capture_output=True,text=True,timeout=30)
    assert result.returncode==0,result.stderr


def test_fallback_response_preserves_wait_without_automatic_resubmit():
    script=r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const nodes=new Map(),timers=[];let sends=0,clock=10000;
const $=key=>{if(!nodes.has(key))nodes.set(key,{value:'',textContent:'',style:{},setAttribute(){},focus(){}});return nodes.get(key)};
const state={busy:false,aiConfigured:true,documents:[{doc_id:'source',ready:true,metadata:{}}],replyLanguage:'vi',tab:'assistant'};
const response={answer:{answer:'',abstained:true,citations:[]},partial:true,provider_status:{error_code:'provider_overloaded',retry_after_seconds:60},fallback:{kind:'source_excerpts',citations:[{quote:'Original source excerpt',doc_id:'source',page:1}]}};
const context=vm.createContext({assert,$,state,Date:class extends Date{static now(){return clock}},setTimeout:fn=>{timers.push(fn);return timers.length},clearTimeout(){},document:{querySelectorAll:()=>[],querySelector:()=>null},esc:String,icon:()=>'',pdfIcon:()=>'',errorText:error=>{throw error},hasPendingAttachments:()=>false,readySelected:()=>state.documents,post:async()=>{sends++;return response}});
for(const name of ['excerpts','chat'])vm.runInContext(fs.readFileSync('src/campusai/ui/features/'+name+'.js','utf8').replace(/^import .*;\r?$/gm,'').replace(/^export /gm,''),context);
(async()=>{
 await vm.runInContext("send('Unseen UI protocol question',['source'],'vi')",context);
 assert.equal(sends,1);
 assert.equal(vm.runInContext('providerWaitUntil',context),70000);
 assert($('#query-status').textContent.includes('60'));
 assert(vm.runInContext('messages.at(-1).failed',context));
 assert(vm.runInContext('messages.at(-1).fallback.citations[0].quote',context)==='Original source excerpt');
 assert(vm.runInContext('renderMessage(messages.at(-1),1)',context).includes('60'));
 clock=71000;
 vm.runInContext('updateWait()',context);
 assert(!$('#query-status').textContent.includes('tạm nghỉ'));
 assert.equal(sends,1);
 $('#question').value='A new question';vm.runInContext('updateComposer()',context);assert.equal($('#send').disabled,false);
})().catch(error=>{console.error(error);process.exitCode=1});
'''
    result=subprocess.run(['node','-e',script],capture_output=True,text=True,timeout=30)
    assert result.returncode==0,result.stderr
