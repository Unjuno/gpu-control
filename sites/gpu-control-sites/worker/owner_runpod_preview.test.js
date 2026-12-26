import test from 'node:test';
import assert from 'node:assert/strict';
import { inspectOwnerRunpodSource, addOwnerRunpodAccessEvidence } from './owner_runpod_preview.js';

const source={registration_id:'a'.repeat(32),repository:'owner/model',commit:'b'.repeat(40)};
const manifest={schema_version:1,task:'train',entrypoint:'src/train.py',python_version:'3.12',
  dependencies_lock:'requirements.lock',gpu_profiles:['T4'],outputs:['checkpoints','metrics.json']};
const lock=Buffer.from(`torch==2.0.0 --hash=sha256:${'c'.repeat(64)}\n`);

test('endpoint access evidence reports only bounded connectivity, never secrets or readiness',async()=>{
  const env={OWNER_RUNPOD_ENDPOINT_ID:'endpoint-123',RUNPOD_OWNER_API_KEY:'secret-marker'};
  for(const succeeds of [true,false]) {
    const preview={machine_state:{execution_available:false}};
    await addOwnerRunpodAccessEvidence(env,preview,async()=>{if(!succeeds) throw Error('secret-marker');});
    assert.equal(preview.machine_state.owner_endpoint_access,succeeds?'verified':'unverified');
    assert.equal(preview.machine_state.execution_available,false);
    assert.equal(JSON.stringify(preview).includes('secret-marker'),false);
  }
  const skipped={machine_state:{}};
  await addOwnerRunpodAccessEvidence({},skipped,async()=>assert.fail('not configured'));
  assert.equal(skipped.machine_state.owner_endpoint_access,undefined);
});
function file(path, bytes) {
  return new Response(JSON.stringify({type:'file',path,size:bytes.length,encoding:'base64',content:bytes.toString('base64')}));
}
function github({headStatus=200,missingLock=false,manifestValue=manifest}={}) {
  const calls=[];
  return {calls,fetcher:async (raw,options) => {
    const url=new URL(raw); calls.push({url,options});
    if (options.method==='HEAD') return new Response(null,{status:headStatus});
    if (url.pathname.endsWith('/requirements.lock')) return missingLock
      ? new Response(null,{status:404}) : file('requirements.lock',lock);
    return file('.gpu-control/experiment.json',Buffer.from(JSON.stringify(manifestValue)));
  }};
}

test('owner RunPod inspection binds source but does not prepare, spend, or expose the GitHub token',async()=>{
  const mock=github();
  const result=await inspectOwnerRunpodSource(source,{runtime_seconds:120,max_cost_microusd:10000},
    async()=> 'scoped-private-token',mock.fetcher);
  assert.equal(result.blocking_reason,'OWNER_RUNPOD_ADAPTER_NOT_READY');
  assert.equal(result.status,'blocked');
  assert.equal(result.machine_state.commit,source.commit);
  assert.equal(result.machine_state.provider,'runpod_gpu');
  assert.equal(result.machine_state.execution_available,false);
  assert.equal(result.machine_state.provider_quote,'unverified');
  assert.equal(result.machine_state.isolation,'unverified');
  assert.equal(result.machine_state.artifact_recovery,'unverified');
  assert.equal(result.machine_state.cleanup,'unverified');
  assert.equal(result.machine_state.provider_charge_hard_capped,false);
  assert.equal(result.machine_state.requested_max_cost_microusd,10000);
  assert.deepEqual(result.next_allowed_actions,[]);
  assert.equal(JSON.stringify(result).includes('scoped-private-token'),false);
  assert.ok(mock.calls.every(x=>x.url.searchParams.get('ref')===source.commit &&
    x.options.headers.authorization==='Bearer scoped-private-token' && x.options.redirect==='manual'));
});

test('RunPod source inspection refuses inaccessible files and malformed or unsupported dependencies',async()=>{
  for (const [options,reason] of [[{headStatus:404},'TRAINING_SOURCE_FILE_INVALID'],
    [{headStatus:403},'TRAINING_GITHUB_RATE_LIMITED'],[{missingLock:true},'TRAINING_MANIFEST_OR_LOCK_INVALID'],
    [{manifestValue:{...manifest,kaggle_runtime_packages:{torch:'2.0.0'}}},'PROVIDER_RUNTIME_PACKAGES_UNSUPPORTED']]) {
    const mock=github(options);
    const result=await inspectOwnerRunpodSource(source,{},async()=>null,mock.fetcher);
    assert.equal(result.blocking_reason,reason);
    assert.equal(result.machine_state.execution_available,false);
    assert.deepEqual(result.next_allowed_actions,[]);
  }
});

test('RunPod inspection does not copy credentials from GitHub errors',async()=>{
  const result=await inspectOwnerRunpodSource(source,{},async()=>{throw Error('secret-marker')});
  assert.equal(result.blocking_reason,'TRAINING_GITHUB_LOOKUP_FAILED');
  assert.equal(JSON.stringify(result).includes('secret-marker'),false);
});

test('evaluation does not require producing a new checkpoint',async()=>{
  const mock=github({manifestValue:{...manifest,task:'evaluate',outputs:['metrics.json']}});
  const result=await inspectOwnerRunpodSource(source,{},async()=>null,mock.fetcher);
  assert.equal(result.blocking_reason,'OWNER_RUNPOD_ADAPTER_NOT_READY');
  assert.equal(result.machine_state.source_readiness.checkpoint_output_required,false);
  assert.equal(result.machine_state.source_readiness.ready,true);
  assert.equal(result.machine_state.execution_available,false);
});

test('inline owner configuration is retained for the exact private staged snapshot',async()=>{
  const mock=github();
  const inline={...manifest,dependencies_lock:'.gpu-control/generated-requirements.lock'};
  const lockText=`torch==2.0.0 --hash=sha256:${'c'.repeat(64)}\n`;
  const result=await inspectOwnerRunpodSource(source,{experiment_manifest:inline,dependency_lock_text:lockText},
    async()=>null,mock.fetcher);
  assert.equal(result.blocking_reason,'OWNER_RUNPOD_ADAPTER_NOT_READY');
  assert.deepEqual(result.machine_state.experiment_overlay,{manifest_json:JSON.stringify(inline),lock_text:lockText});
  assert.equal(result.machine_state.manifest_sha256.length,64);
  assert.equal(result.machine_state.dependency_lock.sha256.length,64);
  assert.equal(result.machine_state.execution_available,false);
});

test('read-only shared pool observation does not expose credentials or authorize execution',async()=>{
  const {observeOwnerRunpodPool}=await import('./owner_runpod_offer_reader.js');
  const env={OWNER_RUNPOD_ENDPOINT_ID:'owner-123',RUNPOD_READ_API_KEY:'private-read-key-marker-123'};
  const endpoint={id:'owner-123',type:'QUEUE',gpu:{count:1,pools:['AMPERE_24'],excludedTypes:['other']},
    env:{value:'private-response'},image:'ghcr.io/unjuno/gpu-control-runpod-owner@sha256:'+'a'.repeat(64)};
  const catalog={gpus:['NVIDIA L4','other'].map((id,n)=>({id,pool:'AMPERE_24',price:{serverless:n?1:0.75}}))};
  const calls=[];
  const read=async(url,opts)=>{
    assert.equal(opts.method,'GET'); assert.equal(opts.redirect,'manual'); calls.push(url);
    return Response.json(url.endsWith('/catalog/gpus')?catalog:endpoint);
  };
  const result=await observeOwnerRunpodPool(env,read);
  assert.equal(result.observed_gpu_profile,'L4');
  assert.equal(result.max_observed_hourly_microusd,1000000);
  assert.equal(result.eligible_count,1);
  assert.equal(result.shared_pool,true);
  assert.equal(result.provider_charge_hard_capped,false);
  assert.equal(JSON.stringify(result).includes('private'),false);
  assert.equal(calls.length,2);
  assert.equal(result.worker_budget_matches,false);
  assert.equal(result.initialization_timeout_seconds,null);
  for (const [overrides,expected] of [[{},true],[{initTimeout:59},false],[{initTimeout:60},true],[{initTimeout:421},false],
      [{initTimeout:0},false],[{initTimeout:'420'},false],[{initTimeout:null},true],
      [{max:2},false],[{min:1},false],[{idleTimeout:6},false]]) {
    endpoint.workers={min:0,max:1,idleTimeout:5,initTimeout:420,...overrides};
    const observation=await observeOwnerRunpodPool(env,read);
    assert.equal(observation.worker_budget_matches,expected);
    assert.equal(observation.initialization_assumption_only,false);
    assert.equal(observation.initialization_uses_default,overrides.initTimeout===null);
    if(overrides.initTimeout===null) assert.equal(observation.initialization_timeout_seconds,420);
    assert.equal(observation.provider_charge_hard_capped,false);
  }
  assert.equal(calls.length,22);
  calls.length=0;
  catalog.gpus.push({id:'new',pool:'AMPERE_24',price:{serverless:2}});
  assert.equal((await observeOwnerRunpodPool(env,read)).observed_gpu_profile,null);
  catalog.gpus[2].price.serverless=null;
  assert.equal(await observeOwnerRunpodPool(env,read),null);
  assert.equal(await observeOwnerRunpodPool({...env,RUNPOD_READ_API_KEY:null,RUNPOD_API_KEY:'other-secret'},read),null);
  assert.equal(calls.length,4);
});

test('a queued allocation never becomes an active job, spend or release claim in a preview',async()=>{
  const env={OWNER_RUNPOD_ENDPOINT_ID:'owner-endpoint',RUNPOD_OWNER_API_KEY:'not-a-real-secret'};
  const counts={running:0,idle:0,initializing:0,throttled:1,unhealthy:0};
  for (const [inventory,detail] of [[{state:'scaled_down',total:1,counts},'GPUの空き待ち1件'],
      [{state:'scaled_down',total:1,counts:{...counts,throttled:0,initializing:1}},'初期化中1件'],
      [{state:'empty',total:0,counts:{...counts,throttled:0}},'一覧は計0件'],
      [{state:'unknown'},'未確認']]) {
    const preview={machine_state:{execution_available:false}};
    await addOwnerRunpodAccessEvidence(env,preview,async(_,options)=>{
      assert.deepEqual(options,{observeQueue:true,observeWorkers:true});
      return {state:inventory.state==='unknown'?'unknown':'empty',queued_jobs:0,active_jobs:0,running_workers:0,worker_inventory:inventory};
    });
    assert.ok(preview.human_summary.includes(detail));
    if (inventory.state==='scaled_down') {
      assert.match(preview.human_summary,/ワーカーは停止中/);
      assert.match(preview.human_summary,/新規送信できません/);
    }
    assert.match(preview.human_summary,/処理中0件、稼働ワーカー0件/);
    assert.doesNotMatch(preview.human_summary,/解放済み|実行中です|実験を確認してください|課金中/);
    assert.equal(preview.machine_state.execution_available,false);
  }
});
