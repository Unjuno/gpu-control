import assert from 'node:assert/strict';
import test from 'node:test';
import { findTrainingBranchCandidates } from './training_branch_candidates.js';
import { inspectOwnerFreePlan } from './free_owner_training_plan.js';

const source={registration_id:'a'.repeat(32),repository:'owner/project',commit:'b'.repeat(40)};
const selected='c'.repeat(40), other='d'.repeat(40);
const manifest={schema_version:1,task:'train',entrypoint:'train.py',python_version:'3.12',
  dependencies_lock:'requirements.lock',gpu_profiles:['T4'],outputs:['metrics.json','checkpoints']};
function file(path, content) {
  const bytes=Buffer.from(content);
  return new Response(JSON.stringify({type:'file',path,size:bytes.length,encoding:'base64',content:bytes.toString('base64')}));
}
function fixture({limited=false}={}) {
  const calls=[];
  const fetcher=async (raw,options) => {
    const url=new URL(raw); calls.push({url,options});
    if (url.pathname.endsWith('/branches')) return new Response(JSON.stringify([
      {name:'main',commit:{sha:source.commit}}, {name:'feat/train',commit:{sha:selected}},
      {name:'same-head',commit:{sha:selected}}, {name:'bad name',commit:{sha:other}},
    ]),{headers:limited ? {link:'<https://api.github.com/x>; rel="next"'} : {}});
    const ref=url.searchParams.get('ref');
    if (ref !== selected) return new Response('',{status:404});
    return url.pathname.endsWith('/requirements.lock')
      ? file('requirements.lock',`torch==2.0.0 --hash=sha256:${'f'.repeat(64)}\n`)
      : file('.gpu-control/experiment.json',JSON.stringify(manifest));
  };
  return {calls,fetcher};
}

test('missing selected manifest yields verified branch candidates without changing the selected commit', async () => {
  const f=fixture({limited:true});
  const result=await inspectOwnerFreePlan(source,{provider:'kaggle'},async()=> 'private-token',f.fetcher);
  assert.equal(result.blocking_reason,'TRAINING_EXPERIMENT_MANIFEST_NOT_FOUND');
  assert.equal(result.machine_state.commit,source.commit);
  assert.equal(result.machine_state.branch_search,'limited');
  assert.deepEqual(result.machine_state.branch_candidates.map(({branch,commit})=>({branch,commit})),
    [{branch:'feat/train',commit:selected}]);
  assert.equal(result.machine_state.execution_available,false);
  assert.deepEqual(result.next_allowed_actions,['training_register']);
  assert.ok(f.calls.every(({options})=>options.headers.authorization==='Bearer private-token'));
  assert.ok(!JSON.stringify(result).includes('private-token'));
  assert.ok(f.calls.every(({options})=>options.method==='GET'));
});

test('ZeroGPU candidates exclude training-only branches and failures reveal no provider text', async () => {
  const f=fixture();
  const result=await findTrainingBranchCandidates(source,'huggingface_space',null,f.fetcher);
  assert.deepEqual(result,{state:'limited',candidates:[],available_branches:[{branch:'feat/train',commit:selected}]});
  const failure=await findTrainingBranchCandidates(source,'kaggle','secret-token',async()=>{throw Error('secret-token');});
  assert.deepEqual(failure,{state:'unavailable',candidates:[],available_branches:[]});
});

test('lookup does not run for authentication failures', async () => {
  let calls=0;
  const result=await inspectOwnerFreePlan(source,{provider:'kaggle'},async()=>{throw Error('secret');},async()=>{calls++;});
  assert.equal(calls,0);
  assert.equal(result.blocking_reason,'TRAINING_GITHUB_LOOKUP_FAILED');
  assert.ok(!JSON.stringify(result).includes('secret'));
});

test('branches without a manifest are listed as unverified choices, never executable candidates', async () => {
  const calls=[];
  const fetcher=async (raw,options)=>{
    const url=new URL(raw); calls.push(url);
    if (url.pathname.endsWith('/branches')) return new Response(JSON.stringify([
      {name:'main',commit:{sha:source.commit}}, {name:'feat/trainable',commit:{sha:selected}},
    ]));
    return new Response('',{status:404});
  };
  const result=await inspectOwnerFreePlan(source,{provider:'kaggle'},async()=>'scoped-token',fetcher);
  assert.equal(result.blocking_reason,'TRAINING_EXPERIMENT_MANIFEST_NOT_FOUND');
  assert.equal(result.machine_state.commit,source.commit);
  assert.deepEqual(result.machine_state.branch_candidates,[]);
  assert.deepEqual(result.machine_state.available_branches,[{branch:'feat/trainable',commit:selected}]);
  assert.deepEqual(result.next_allowed_actions,['training_register']);
  assert.match(result.human_summary,/確認できていません/);
  assert.ok(!JSON.stringify(result).includes('scoped-token'));
});

test('partial branch lookup reports a limited search and never follows returned links', async () => {
  const calls=[];
  const fetcher=async (raw,options) => {
    const url=new URL(raw); calls.push(url);
    assert.equal(url.origin,'https://api.github.com');
    assert.equal(options.redirect,'manual');
    if (url.pathname.endsWith('/branches')) return new Response(JSON.stringify([
      {name:'feat/train',commit:{sha:selected}}, {name:'other',commit:{sha:other}},
    ]),{headers:{link:'<https://other.invalid/>; rel="next"'}});
    if (url.searchParams.get('ref')===other) throw Error('unexpected provider error');
    return url.pathname.endsWith('/requirements.lock')
      ? file('requirements.lock',`torch==2.0.0 --hash=sha256:${'f'.repeat(64)}\n`)
      : file('.gpu-control/experiment.json',JSON.stringify(manifest));
  };
  const result=await findTrainingBranchCandidates(source,'kaggle',null,fetcher);
  assert.equal(result.state,'limited');
  assert.deepEqual(result.candidates.map(x=>x.commit),[selected]);
  assert.ok(calls.every(url=>url.origin==='https://api.github.com'));
});
