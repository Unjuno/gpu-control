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
