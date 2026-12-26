import assert from 'node:assert/strict';
import test from 'node:test';
import { validateOwnerHfResult } from './owner_hf_result.js';

function fixture() {
  const context={owner:'owner',run_id:'a'.repeat(32),plan_fingerprint:'b'.repeat(64),
    approved_plan:{commit:'c'.repeat(40),manifest:{outputs:['metrics.json']}}};
  const result={state:'completed_gpu_unverified',gpu_used:null,exit_code:0,checkpoint:null,
    metrics:{filename:'metrics.json',size_bytes:12,sha256:'d'.repeat(64),values:{score:0.5}},
    artifacts:[],output:'',output_truncated:false,cleanup:'unknown'};
  return {context,receipt:{owner:context.owner,run_id:context.run_id,plan_fingerprint:context.plan_fingerprint,
    source_commit:context.approved_plan.commit,report_sha256:'e'.repeat(64),result}};
}

test('validated HF result remains GPU and cleanup unverified',async()=>{
  const {context,receipt}=fixture();
  const result=await validateOwnerHfResult(context,receipt);
  assert.equal(result.state,'completed_gpu_unverified');
  assert.equal(result.gpu_used,null);
  assert.equal(result.cleanup,'unknown');
  assert.equal(result.report_sha256,'e'.repeat(64));
});

test('HF receipt rejects different identity, forged evidence and undeclared outputs',async()=>{
  const {context,receipt}=fixture();
  for(const bad of [
    {...receipt,owner:'other'}, {...receipt,run_id:'f'.repeat(32)}, {...receipt,plan_fingerprint:'f'.repeat(64)},
    {...receipt,source_commit:'f'.repeat(40)}, {...receipt,report_sha256:'invalid'},
    {...receipt,result:{...receipt.result,gpu_used:true}}, {...receipt,result:{...receipt.result,cleanup:'confirmed'}},
    {...receipt,result:{...receipt.result,metrics:{...receipt.result.metrics,values:{score:Infinity}}}},
    {...receipt,result:{...receipt.result,checkpoint:{filename:'checkpoint.pt',size_bytes:1,sha256:'1'.repeat(64)}}},
    {...receipt,result:{...receipt.result,artifacts:[{artifact_id:'1'.repeat(64),path:'artifacts/other',size_bytes:1,sha256:'2'.repeat(64)}]}},
  ]) await assert.rejects(validateOwnerHfResult(context,bad),/HF_RESULT_INVALID/);
});

test('only bound parent observations survive, without upgrading GPU or cleanup claims',async()=>{
  const {context,receipt}=fixture();
  Object.assign(context.approved_plan,{accelerator:'ZeroGPU',gpu_count:1,expected_space_revision:'1'.repeat(40)});
  const o={commands:6,synchronized_cuda_matmuls:2,run_id:receipt.run_id,plan_fingerprint:receipt.plan_fingerprint,
    report_sha256:receipt.report_sha256,space_revision:context.approved_plan.expected_space_revision};
  for (const change of [{commands:2049},{synchronized_cuda_matmuls:true},{synchronized_cuda_matmuls:6},
    {run_id:'d'.repeat(32)},{plan_fingerprint:'e'.repeat(64)},{report_sha256:'f'.repeat(64)},
    {space_revision:'2'.repeat(40)},{extra:true}]) {
    await assert.rejects(validateOwnerHfResult(context,{...receipt,tensor_observation:{...o,...change}}));
  }
  await assert.rejects(validateOwnerHfResult(context,{...receipt,result:{...receipt.result,hf_tensor_observation:o}}));
  const data=await validateOwnerHfResult(context,{...receipt,tensor_observation:o});
  assert.deepEqual(data.hf_tensor_observation,o);
  assert.equal(data.gpu_used,null);
  assert.equal(data.cleanup,'unknown');
});
