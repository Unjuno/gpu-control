import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import test from 'node:test';
import {validToolArguments} from './experiment_input_contract.js';
import {listMcpTools} from './mcp_tool_contract.js';
import {parseMcpProtocolRequest} from './mcp_protocol.js';
import {handleTrainingTool} from './training_tools.js';

const run='d'.repeat(32), fp='a'.repeat(64), revision='b'.repeat(40), hash='f'.repeat(64);
const input={run_id:run,saved_only:true};

test('recovering a pending plan is explicit, exclusive and still requires delegated execution',async()=>{
  const tools=listMcpTools('2026-07-28','2025-03-26');
  const t=tools.find(x=>x.name==='training_status');
  const resume={run_id:run,resume_prepared:true};
  assert.equal(validToolArguments(t.name,resume,{}),true);
  assert.deepEqual(t.inputSchema.properties.resume_prepared.enum,[true]);
  assert.equal(t.inputSchema.maxProperties,2);
  assert.match(t.description,/resume_prepared/);
  assert.match(tools.find(x=>x.name==='training_list').description,/resume_prepared/);
  for(const bad of [{resume_prepared:true},{...resume,run_id:'bad'},{...resume,resume_prepared:false},
    {...resume,resume_prepared:'true'},{...resume,saved_only:true},{...resume,reconcile_hf_cleanup:true},
    {...resume,provider:'modal'},{...resume,approved_plan:{}}]){
    assert.equal(validToolArguments(t.name,bad,{}),false);
    await assert.rejects(handleTrainingTool(t.name,bad,{env:{},owner:'owner'}),/INVALID_ARGUMENTS/);
  }
  for(const name of ['training_cancel','training_prepare','training_submit','training_list','experiment_status'])
    assert.equal(validToolArguments(name,resume,{}),false);
  const req=new Request('https://site.invalid/mcp',{method:'POST'});
  const read=async()=>({jsonrpc:'2.0',id:4,method:'tools/call',params:{name:t.name,arguments:resume}});
  const principal={auth_method:'mcp_oauth',scopes:['experiments:read','experiments:execute','account:private_read']};
  assert.equal((await parseMcpProtocolRequest(req,principal,read)).response.status,403);
  principal.scopes.push('experiments:delegated_execute');
  const executionOnly={...principal,scopes:principal.scopes.filter(x=>x!=='account:private_read')};
  assert.equal((await parseMcpProtocolRequest(req,executionOnly,read)).response.status,403);
  assert.equal((await parseMcpProtocolRequest(req,principal,read)).message.method,'tools/call');
  const native={auth_method:'chatgpt_sites',scopes:['experiments:read','experiments:execute']};
  assert.equal((await parseMcpProtocolRequest(req,native,read)).message.method,'tools/call');
});

test('saved status selects the existing operation, retains authorization, and excludes live reconciliation',async()=>{
  const t=listMcpTools('2026-07-28','2025-03-26').find(x=>x.name==='training_status');
  assert.deepEqual(t.inputSchema.properties.saved_only.enum,[true]);
  assert.equal(t.inputSchema.maxProperties,2);
  assert.equal(t.annotations.readOnlyHint,false);
  assert.equal(t.annotations.idempotentHint,false);
  assert.match(t.description,/saved_only/);
  assert.match(t.description,/charges/);
  assert.equal(validToolArguments(t.name,input,{}),true);
  assert.equal(validToolArguments(t.name,{run_id:run},{}),true);
  for(const args of [{...input,reconcile_hf_cleanup:true},{saved_only:true},{...input,saved_only:'true'},
    {...input,run_id:'bad'},{...input,saved_only:false},{...input,provider:'modal'}])
    assert.equal(validToolArguments(t.name,args,{}),false);
  for(const other of ['training_cancel','experiment_status','experiment_result','training_list'])
    assert.equal(validToolArguments(other,input,{}),false);
  const req=new Request('https://site.invalid/mcp',{method:'POST'});
  const read=async()=>({jsonrpc:'2.0',id:4,method:'tools/call',params:{name:t.name,arguments:input}});
  const principal={auth_method:'mcp_oauth',scopes:['experiments:read','experiments:execute','account:private_read']};
  assert.equal((await parseMcpProtocolRequest(req,principal,read)).response.status,403);
  principal.scopes.push('experiments:delegated_execute');
  assert.equal((await parseMcpProtocolRequest(req,principal,read)).message.method,'tools/call');
});

function fixture(t) {
  const raw=new DatabaseSync(':memory:');
  t.after(()=>raw.close());
  raw.exec(`CREATE TABLE training_registrations(id TEXT,owner_id TEXT,repository TEXT,source_sha TEXT);
    CREATE TABLE training_plans(id TEXT PRIMARY KEY,registration_id TEXT,owner_id TEXT,fingerprint TEXT,
      plan_json TEXT,dispatch_claimed_at INTEGER,dispatch_rejection TEXT,cleanup_confirmed_at INTEGER,
      provider_result_json TEXT,provider_observation_json TEXT,cancel_requested_at INTEGER);
    INSERT INTO training_registrations VALUES ('source','owner','owner/project','${'c'.repeat(40)}')`);
  let reads=0;
  const DB={prepare(sql){
    assert.match(sql,/^\s*SELECT\b/i);
    reads++;
    return {bind(...a){return {async all(){return {results:raw.prepare(sql).all(...a)};}};}};
  }};
  const unexpected=()=>assert.fail('a history request cannot contact an adapter or resolve credentials');
  const status=(owner='owner',args=input)=>handleTrainingTool('training_status',args,{
    env:{DB,OWNER_KAGGLE_EXPORT_RELEASE_ENABLED:'true'},owner,delegate:unexpected,
    isConfigured:unexpected,getSourceToken:unexpected});
  function set({provider='huggingface_space',id=run,claimed=101,result=null,obs=null,clean=null,rejection=null}={}) {
    const plan={provider,execution_kind:'owner_selected_python',manifest:{task:'evaluate',entrypoint:'eval.py'},
      accelerator:'ZeroGPU',gpu_count:1,expected_space_revision:revision,command:['private-argument']};
    raw.prepare(`INSERT OR REPLACE INTO training_plans VALUES (?,'source','owner',?,?,?,?,?,?,?,NULL)`)
      .run(id,fp,JSON.stringify(plan),claimed,rejection,clean,result&&JSON.stringify(result),obs&&JSON.stringify(obs));
  }
  return {raw,set,status,reads:()=>reads};
}
const receipt={state:'completed_gpu_unverified',execution_kind:'owner_selected_python',exit_code:0,
  gpu_used:null,output:'private-log',report_sha256:hash,artifacts:[{path:'private-path'}],
  metrics:{filename:'metrics.json',size_bytes:98,sha256:hash,values:{rows:64,output_sum:10144,note:'private-text'}},
  hf_tensor_observation:{commands:11,run_id:run,plan_fingerprint:fp,report_sha256:hash,
    synchronized_cuda_matmuls:2,space_revision:revision}};

test('saved selection reads one owned result outside the latest page and does not expose the receipt',async t=>{
  const f=fixture(t);
  f.set({clean:105,result:receipt});
  for(let i=1;i<=55;i++) f.set({id:i.toString(16).padStart(32,'0'),claimed:200+i});
  const before=f.raw.prepare('SELECT total_changes() AS n').get().n;
  const reply=await f.status(),s=reply.machine_state;
  assert.equal(f.reads(),1);
  assert.equal(s.run_id,run);
  assert.equal(s.entrypoint,'eval.py');
  assert.equal(s.result_available,true);
  assert.equal(s.provider_contacted,false);
  assert.equal(s.saved_only,true);
  assert.equal(s.exit_code,0);
  assert.equal(s.gpu_used,null);
  assert.equal(s.gpu_observation.count,2);
  assert.equal(s.gpu_observation.whole_workload_verified,false);
  assert.equal(s.cleanup_state,'confirmed');
  assert.deepEqual(s.metrics.values,{rows:64,output_sum:10144});
  assert.equal(s.metrics.omitted_values,1);
  assert.equal(s.commit,'c'.repeat(40));
  assert.equal(s.repository,'owner/project');
  assert.equal(s.metrics.sha256,hash);
  assert.doesNotMatch(JSON.stringify(reply),/private-|fingerprint|report_sha256|hf_tensor_observation|command/);
  assert.deepEqual(reply.next_allowed_actions,[]);
  await assert.rejects(f.status('stranger'),/RUN_NOT_FOUND/);
  assert.equal(f.raw.prepare('SELECT total_changes() AS n').get().n,before);
});

test('saved Kaggle history distinguishes the requested T4 profile from GPU activity and release',async t=>{
  const f=fixture(t);
  f.set({provider:'kaggle',result:receipt,obs:{state:'cleanup_pending',kaggle_phase:'complete',observed_at:123}});
  const adjust=f.raw.prepare("UPDATE training_plans SET plan_json=json_set(plan_json,'$.accelerator',?,'$.gpu_count',?)");
  // node:sqlite binds Number as REAL, so use BigInt for a JSON integer.
  adjust.run('NvidiaTeslaT4',1n);
  const reply=await f.status(),s=reply.machine_state;
  assert.equal(s.provider_contacted,false);
  assert.equal(s.provider_session_state,'terminal');
  assert.equal(s.provider_kernel_version,1);
  assert.equal(s.provider_machine,'T4 x2');
  assert.equal(s.machine_evidence,'requested_profile_only');
  assert.equal(s.requested_gpu_count,1);
  assert.equal(s.used_gpu_count,null);
  assert.equal(s.gpu_used,null);
  assert.equal(s.gpu_observation,undefined);
  assert.equal(s.cleanup_state,'unknown');
  assert.doesNotMatch(JSON.stringify(reply),/private-|fingerprint|report_sha256|command/);
  assert.match(reply.human_summary,/T4.*指定.*使用.*解放/);
  for(const [accelerator,n] of [['NvidiaTeslaT4',2n],['NvidiaTeslaT4','1'],['NvidiaTeslaT4',1],['other',1n]]) {
    adjust.run(accelerator,n);
    const m=(await f.status()).machine_state;
    assert.equal(m.provider_machine,undefined);
    assert.equal(m.machine_evidence,undefined);
  }
  for (const provider of ['runpod_gpu','modal','huggingface_space','kaggle']) {
    f.set({provider,result:receipt,obs:{state:'cleanup_pending',kaggle_phase:provider==='kaggle'?'error':'complete',observed_at:125}});
    adjust.run('NvidiaTeslaT4',1n);
    assert.equal((await f.status()).machine_state.provider_machine,undefined);
  }
  f.set({provider:'kaggle',result:{...receipt,kaggle_process_sm_observed:true},
    obs:{state:'cleanup_pending',kaggle_phase:'complete',observed_at:126}});
  adjust.run('NvidiaTeslaT4',1n);
  const sampled=await f.status();
  assert.match(sampled.human_summary,/GPU使用を一部観測.*解放は未確認/);
  assert.equal(sampled.machine_state.gpu_observation.whole_workload_verified,false);
  assert.equal(sampled.machine_state.used_gpu_count,null);
});

test('saved status cannot advance staging, submit work, export data, or certify release',async t=>{
  const f=fixture(t);
  for(const provider of ['kaggle','runpod_gpu','huggingface_space','modal']) {
    f.set({provider,obs:{state:'staging',observed_at:102,kaggle_phase:'queued',private:'private-observation'}});
    const r=await f.status();
    assert.equal(r.machine_state.state,'staging');
    assert.equal(r.machine_state.result_available,false);
    assert.equal(r.machine_state.cleanup_state,'unknown');
    assert.equal(r.machine_state.provider_contacted,false);
    assert.deepEqual(r.next_allowed_actions,[]);
    assert.doesNotMatch(JSON.stringify(r),/private-|training_submit/);
    f.set({provider,claimed:null});
    await assert.rejects(f.status(),/RUN_NOT_FOUND/);
  }
  f.set({provider:'kaggle',result:receipt,obs:{state:'cleanup_pending',observed_at:103,kaggle_phase:'complete'}});
  const k=(await f.status()).machine_state;
  assert.equal(k.provider_terminal_state,'complete');
  assert.equal(k.cleanup_state,'unknown');
  assert.equal(k.resource_release_verified,false);
  assert.equal(k.gpu_observation,undefined);
  assert.equal(k.metrics.values.output_sum,10144);
});

test('saved status scopes worker evidence and omits malformed or unrelated details',async t=>{
  const f=fixture(t);
  f.set({provider:'runpod_gpu',result:{...receipt,worker_gpu_observation:'descendant_sm_sample',
    metrics:{...receipt.metrics,sha256:'bad'}}});
  const r=(await f.status()).machine_state;
  assert.equal(r.gpu_observation.kind,'worker_descendant_sm_sample');
  assert.equal(r.cleanup_state,'unknown');
  assert.equal(r.metrics,undefined);
  assert.equal(r.final_cost_verified,false);
  f.set({provider:'runpod_gpu',clean:105,rejection:'RUNPOD_DEPENDENCY_SIZE_EXCEEDED'});
  const blocked=(await f.status()).machine_state;
  assert.equal(blocked.state,'blocked');
  assert.equal(blocked.submitted,false);
  assert.equal(blocked.result_available,false);
  assert.equal(blocked.staging_reservation_retained,true);
  assert.equal(blocked.resubmit_allowed,false);
  f.set({result:{...receipt,hf_tensor_observation:{...receipt.hf_tensor_observation,run_id:'b'.repeat(32)}}});
  assert.equal((await f.status()).machine_state.gpu_observation,undefined);
  f.set({provider:'modal',result:{...receipt,state:'succeeded',gpu_used:true,
    checkpoint:{filename:'checkpoint.pt',size_bytes:14,sha256:hash,unknown:'private-key'}}});
  const m=(await f.status()).machine_state;
  assert.deepEqual(m.checkpoint,{filename:'checkpoint.pt',size_bytes:14,sha256:hash});
  assert.equal(m.gpu_used,true);
  f.set({provider:'modal',result:{...receipt,metrics:{...receipt.metrics,values:{
    measured:true,loss:0.5,nested:{private:'text'},'invalid key':33}}}});
  const mixed=(await f.status()).machine_state;
  assert.deepEqual(mixed.metrics.values,{measured:true,loss:0.5});
  assert.equal(mixed.metrics.omitted_values,2);
  assert.equal(mixed.gpu_observation,undefined);
  assert.equal(mixed.gpu_used,null);
});

test('a stored RunPod failure is a terminal record, not a successful experiment or permission to retry',async t=>{
  const f=fixture(t);
  for (const [terminal,code] of [['completed','OWNER_RUNPOD_EXECUTION_FAILED'],
    ['failed','RUNPOD_FAILED'],['timed_out','RUNPOD_TIMED_OUT']]) {
    for (const clean of [null,108]) {
      const result={state:'failed',execution_kind:'owner_selected_python',failure_code:code,
        provider_terminal_state:terminal,gpu_used:null,output:'private-log'};
      f.set({provider:'runpod_gpu',clean,result});
      const {machine_state:m,human_summary:summary,next_allowed_actions:next}=await f.status();
      assert.equal(m.state,'failed');
      assert.equal(m.result_available,true);
      assert.equal(m.failure_code,code);
      assert.equal(m.provider_terminal_state,terminal);
      assert.equal(m.cleanup_state,clean?'confirmed':'unknown');
      assert.equal(m.resubmit_allowed,false);
      assert.equal(m.provider_contacted,false);
      assert.equal(m.gpu_used,null);
      assert.match(summary,/失敗/);
      assert.match(summary,clean?/解放を確認済み/:/解放は未確認/);
      assert.doesNotMatch(JSON.stringify(m)+summary,/private-log/);
      assert.deepEqual(next,[]);
    }
  }
});

test('saved failures never echo untrusted error text or infer worker failures from unrelated states',async t=>{
  const f=fixture(t);
  const result={state:'failed',execution_kind:'owner_selected_python',failure_code:'OWNER_RUNPOD_EXECUTION_FAILED',
    provider_terminal_state:'completed',gpu_used:null};
  for(const patch of [{failure_code:'private-value'},{failure_code:['OWNER_RUNPOD_EXECUTION_FAILED']},
    {provider_terminal_state:'failed'},{execution_kind:'unrelated'},{gpu_used:true},{state:'cancelled'}]){
    f.set({provider:'runpod_gpu',result:{...result,...patch}});
    const r=await f.status();
    assert.equal(r.machine_state.failure_code,undefined);
    assert.doesNotMatch(JSON.stringify(r),/private-value|OWNER_RUNPOD_EXECUTION_FAILED/);
  }
  f.set({provider:'modal',result});
  assert.equal((await f.status()).machine_state.failure_code,undefined);
});

test('no fallback from saved-only input to live status on malformed or missing records',async t=>{
  const f=fixture(t);
  const withheld='e'.repeat(32);
  f.set({claimed:200,result:receipt});
  for(const args of [{...input,saved_only:false},{...input,reconcile_hf_cleanup:true},
    {saved_only:true},{...input,run_id:''}])
    await assert.rejects(f.status('owner',args),/INVALID_ARGUMENTS/);
  await assert.rejects(f.status('owner',{...input,run_id:withheld}),/RUN_NOT_FOUND/);
  f.raw.prepare('UPDATE training_plans SET provider_result_json=? WHERE id=?').run('{',run);
  const reply=await f.status();
  assert.equal(reply.machine_state.result_available,false);
  assert.equal(reply.machine_state.cleanup_state,'unknown');
  assert.equal(reply.machine_state.metrics,undefined);
  assert.equal(reply.machine_state.gpu_observation,undefined);
  assert.equal(reply.machine_state.provider_contacted,false);
  assert.deepEqual(reply.next_allowed_actions,[]);
});

test('explicit cleanup validates its target before cancellation, plan readiness or any adapter',async t=>{
  let reads=0,contacts=0;
  const deny=()=>{contacts++;throw new Error('unexpected contact');};
  t.mock.method(globalThis,'fetch',deny);
  const row={dispatch_claimed_at:null,dispatch_rejection:null,fingerprint:fp};
  const DB={prepare(sql){
    reads++;
    assert.match(sql,/^SELECT .*FROM training_plans WHERE owner_id=\? AND id=\?$/s);
    return {bind:(who,id)=>{
      assert.equal(id,run);
      return {first:async()=>who==='owner'?row:null};
    }};
  }};
  const ctx={env:{DB},owner:'owner',isConfigured:deny,getSourceToken:deny,delegate:deny};
  for (const [key,target] of [['reconcile_kaggle_cleanup','kaggle'],['reconcile_hf_cleanup','huggingface_space']]) {
    const args={run_id:run,[key]:true};
    const before=reads;
    for(const bad of [{...args,run_id:'invalid'},{[key]:true},{...args,[key]:false},
        {...args,resume_prepared:true},{...args,saved_only:true},{...args,reconcile_hf_cleanup:true,reconcile_kaggle_cleanup:true}])
      await assert.rejects(handleTrainingTool('training_status',bad,ctx),/INVALID_ARGUMENTS/);
    await assert.rejects(handleTrainingTool('training_cancel',args,ctx),/INVALID_ARGUMENTS/);
    assert.equal(reads,before);
    await assert.rejects(handleTrainingTool('training_status',args,{...ctx,owner:'other'}),/RUN_NOT_FOUND/);
    for (const [provider,sent,rejected,kind] of [['runpod_gpu',null],['runpod_gpu',10],
        [target,null],[target,10,'rejected'],[target,10,null,'registered'],
        [target==='kaggle'?'huggingface_space':'kaggle',10]]) {
      Object.assign(row,{plan_json:JSON.stringify({provider,execution_kind:kind??'owner_selected_python'}),
        dispatch_claimed_at:sent,dispatch_rejection:rejected??null});
      const response=await handleTrainingTool('training_status',args,ctx);
      assert.equal(response.blocking_reason,'CLEANUP_TARGET_MISMATCH');
      assert.deepEqual(response.machine_state,{run_id:run,provider_contacted:false});
    }
    assert.equal(reads,before+7);
    assert.equal(contacts,0);
  }
});
