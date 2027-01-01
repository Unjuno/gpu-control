import { inspectOwnerFreePlan } from './free_owner_training_plan.js';
import { inspectOwnerRunpodSource } from './owner_runpod_preview.js';
import { runpodWheelBinding } from './standalone_evaluation.js';
import { sha256Hex } from './sha256.js';
import test from 'node:test';
import assert from 'node:assert/strict';
import { listMcpTools } from './mcp_tool_contract.js';
import { normalizeTrainingArguments, validToolArguments } from './experiment_input_contract.js';
import { inlineTrainingSourceContract } from './training_contract.js';

const input = Object.freeze({registration_id:'c'.repeat(32), provider:'huggingface_space',
  evaluation_entrypoint:'examples/owner_tensor_projection.py'});
const legacy = {schema_version:1, task:'evaluate', entrypoint:input.evaluation_entrypoint,
  python_version:'3.12', dependencies_lock:'.gpu-control/generated-requirements.lock',
  gpu_profiles:['T4'], outputs:['metrics.json']};

for (const name of ['training_preview','training_prepare']) {
  test(name+' exposes a no-wheel ZeroGPU shortcut identical to the explicit contract',async()=>{
    const tool = listMcpTools('2026-07-28','2025-03-26').find(t=>t.name===name);
    assert.match(tool.description,/evaluation_entrypoint/);
    const field=tool.inputSchema.properties.evaluation_entrypoint;
    assert.match(input.evaluation_entrypoint,new RegExp(field.pattern));
    assert.match(field.description,/tensor_client/);
    assert.match(field.description,/_tensor\.py/);
    assert.match(field.description,/never approval/);
    assert.match(field.description,/max_runtime_seconds/);
    assert.doesNotMatch(field.description,/runpod_gpu [^.]*T4\/L4/);
    const duration=tool.inputSchema.properties.runtime_seconds.description;
    assert.match(duration,/live_checks_required.*30/);
    assert.match(duration,/max_runtime_seconds/);
    const args=normalizeTrainingArguments(name,input,{});
    assert.equal(validToolArguments(name,args,{}),true);
    const {evaluation_entrypoint,...rest}=input;
    const explicit={...rest,experiment_manifest:legacy,dependency_lock_text:'# no additional wheels\n',
      runtime_seconds:30,max_cost_microusd:0};
    if(name==='training_prepare') explicit.idempotency_key=args.idempotency_key;
    assert.deepEqual(args,normalizeTrainingArguments(name,explicit,{}));
    assert.equal(normalizeTrainingArguments(name,{...input,runtime_seconds:12},{}).runtime_seconds,12);
    const source='e'.repeat(40);
    const check=async (status)=>inlineTrainingSourceContract('owner/repository',source,
      args.experiment_manifest,args.dependency_lock_text,async(url,init)=>{
        assert.equal(init.method,'HEAD');
        assert.equal(String(url),'https://api.github.com/repos/owner/repository/contents/'+evaluation_entrypoint+'?ref='+source);
        return new Response(null,{status});
      },null,args.provider);
    const result=await check(200);
    assert.equal(result.commit,source);
    assert.deepEqual(result.manifest,legacy);
    assert.equal(result.experiment_overlay.lock_text,args.dependency_lock_text);
    await assert.rejects(check(404),/TRAINING_SOURCE_FILE_INVALID/);
  });

  test(name+' never drops conflicting inputs or changes a requested provider, budget or task',()=>{
    for(const override of [
      ...['modal','runpod_gpu','kaggle',undefined].map(provider=>({provider})),
      ...['../x.py','/x.py','dir/../x.py','x.py\n','dir//x.py','https://host/x.py',
        'a'.repeat(238)+'.py','train.sh',null,{}].map(evaluation_entrypoint=>({evaluation_entrypoint})),
      ...[0,61,1.1,'30',null].map(runtime_seconds=>({runtime_seconds})),
      {experiment_manifest:legacy},{dependency_lock_text:'x'},{max_cost_microusd:1},
      {source_run_id:'f'.repeat(32)},{execution_spec_id:'f'.repeat(32)},
      {kaggle_runtime_package_names:['torch']},{unknown:true}
    ]) {
      const args=normalizeTrainingArguments(name,{...input,...override},{});
      assert.equal(validToolArguments(name,args,{}),false,JSON.stringify(override));
    }
  });
}

const source = {registration_id:input.registration_id, repository:'owner/model', commit:'b'.repeat(40)};
const file = 'src/evaluate.py';
for (const provider of ['kaggle','runpod_gpu']) {
  const paid = provider === 'runpod_gpu';
  const request = {registration_id:source.registration_id,provider,evaluation_entrypoint:file,
    runtime_seconds:180,max_cost_microusd:paid ? 450000 : 0};
  for (const name of ['training_preview','training_prepare']) {
    test(name+' pins an explicit standalone file, duration and ceiling for '+provider, async()=>{
      const tool=listMcpTools('2026-07-28','2025-03-26').find(t=>t.name===name);
      assert.match(tool.inputSchema.properties.evaluation_entrypoint.description,/kaggle.*runpod_gpu/i);
      const args=normalizeTrainingArguments(name,request,{});
      assert.equal(validToolArguments(name,args,{}),true);
      const manifest={...legacy,entrypoint:file,python_version:paid?'3.12':'3.13',gpu_profiles:paid?['T4','L4']:['T4']};
      assert.deepEqual(args.experiment_manifest,manifest);
      assert.equal(args.runtime_seconds,request.runtime_seconds);
      assert.equal(args.max_cost_microusd,request.max_cost_microusd);
      assert.equal(args.dependency_lock_text,'# no additional wheels\n');
      const inspect=paid ? inspectOwnerRunpodSource : inspectOwnerFreePlan;
      let calls=0;
      const head=async(url,init)=>{
        calls++;
        assert.equal(init.method,'HEAD');
        assert.equal(String(url),'https://api.github.com/repos/owner/model/contents/'+file+'?ref='+source.commit);
        return new Response(null,{status:200});
      };
      const result=await inspect(source,args,async()=>null,head);
      assert.equal(calls,1);
      assert.equal(result.machine_state.execution_available,false);
      assert.equal(result.machine_state.source_readiness.ready,true);
      assert.equal(result.machine_state.provider,provider);
      assert.deepEqual(result.machine_state.manifest,manifest);
      assert.equal(result.machine_state.dependency_lock.sha256,await sha256Hex(args.dependency_lock_text));
      assert.deepEqual((result.machine_state.candidate_plan||result.machine_state).experiment_overlay,
        {manifest_json:JSON.stringify(manifest),lock_text:args.dependency_lock_text});
      for (const change of [{task:'train'},{arguments:['train']},{outputs:['metrics.json','checkpoint']},
          {python_version:paid?'3.13':'3.12'},{entrypoint_module:'wrong.module'}]) {
        await assert.rejects(inlineTrainingSourceContract(source.repository,source.commit,{...manifest,...change},
          args.dependency_lock_text,head,null,provider),/MANIFEST_INVALID/);
      }
      assert.equal(calls,1);
    });

    test(name+' cannot infer paid consent or weaken package validation for '+provider,()=>{
      for (const change of [{runtime_seconds:undefined},{runtime_seconds:119},{runtime_seconds:3001},
          {max_cost_microusd:undefined},{max_cost_microusd:paid?0:1},{max_cost_microusd:1000001},
          {evaluation_entrypoint:'../x.py'},{source_run_id:'e'.repeat(32)},{kaggle_runtime_package_names:['torch']},
          {experiment_manifest:legacy},{dependency_lock_text:''},{execution_spec_id:'f'.repeat(32)},{provider:'modal'}]) {
        const args=normalizeTrainingArguments(name,{...request,...change},{});
        assert.equal(validToolArguments(name,args,{}),false,JSON.stringify(change));
      }
    });
  }
}

test('an empty RunPod stage requires the exact approved generated lock and empty digest',async()=>{
  const args=normalizeTrainingArguments('training_preview',{registration_id:input.registration_id,
    provider:'runpod_gpu',runtime_seconds:120,max_cost_microusd:500000,evaluation_entrypoint:file},{});
  const plan={provider:args.provider,experiment_overlay:{lock_text:args.dependency_lock_text},
    manifest:args.experiment_manifest,lock_sha256:await sha256Hex(args.dependency_lock_text)};
  const empty={wheelhouse_packages:0,wheelhouse_bytes:0,wheelhouse_sha256:await sha256Hex('')};
  assert.equal(await runpodWheelBinding(plan,empty),true);
  for (const change of [{wheelhouse_packages:1},{wheelhouse_bytes:1},{wheelhouse_sha256:'a'.repeat(64)},
                        {wheelhouse_packages:1,wheelhouse_bytes:1}])
    assert.equal(await runpodWheelBinding(plan,{...empty,...change}),false);
  for (const change of [{manifest:{...plan.manifest,task:'train'}},{lock_sha256:'0'.repeat(64)},
                        {experiment_overlay:null},{provider:'kaggle'}])
    assert.equal(await runpodWheelBinding({...plan,...change},empty),false);
});

test('only RunPod prepare can opt in to the full verified prepaid balance',()=>{
  const tool=listMcpTools('2026-07-28','2025-03-26').find(t=>t.name==='training_prepare');
  assert.match(tool.inputSchema.properties.runpod_prepaid_exposure_microusd.description,/individual paid approval/);
  const base={registration_id:'c'.repeat(32),provider:'runpod_gpu',idempotency_key:'explicit-balance-1',
    runtime_seconds:120,max_cost_microusd:1000000,runpod_prepaid_exposure_microusd:15000000};
  assert.equal(validToolArguments('training_prepare',base,{}),true);
  for(const patch of [{provider:'kaggle'},{provider:'modal'},{provider:'huggingface_space'},{max_cost_microusd:undefined},
     {runtime_seconds:undefined},...['15000000',null,0,1000000.5,999999,1000000001].map(runpod_prepaid_exposure_microusd=>({runpod_prepaid_exposure_microusd}))])
    assert.equal(validToolArguments('training_prepare',{...base,...patch},{}),false);
  const {idempotency_key:_,...preview}=base;
  assert.equal(validToolArguments('training_preview',preview,{}),false);
});

for(const gpu of ['RTX A4000','RTX A5000','RTX 3090','A40','RTX A6000','RTX 4090']) {
  test('RunPod preview and prepare bind only the configured '+gpu+' in a no-wheel evaluation',async()=>{
    const request={registration_id:input.registration_id,provider:'runpod_gpu',
      evaluation_entrypoint:file,runtime_seconds:120,max_cost_microusd:500000};
    const env={OWNER_RUNPOD_GPU_PROFILE:gpu};
    const preview=normalizeTrainingArguments('training_preview',request,env);
    const prepared=normalizeTrainingArguments('training_prepare',request,env);
    assert.deepEqual(preview.experiment_manifest.gpu_profiles,[gpu]);
    assert.deepEqual(preview.experiment_manifest,prepared.experiment_manifest);
    assert.equal(validToolArguments('training_prepare',prepared,env),true);
    const check=(provider,gpu_profiles)=>inlineTrainingSourceContract('owner/repository','e'.repeat(40),
      {...prepared.experiment_manifest,gpu_profiles},prepared.dependency_lock_text,async()=>new Response(null,{status:200}),null,provider);
    assert.equal((await check('runpod_gpu',[gpu])).source_readiness.checks.supported_gpu_profile,true);
    for (const profiles of [[gpu,'L4'],['A40','RTX A6000'],['RTX A4000','RTX A5000'],['RTX 3090','RTX A5000'],[gpu+' Ti']])
      await assert.rejects(check('runpod_gpu',profiles),/MANIFEST_INVALID/);
    for (const provider of ['kaggle','modal','huggingface_space',null])
      await assert.rejects(check(provider,[gpu]),/MANIFEST_INVALID/);
    assert.deepEqual(normalizeTrainingArguments('training_preview',input,env).experiment_manifest,legacy);
  });
}
