import assert from 'node:assert/strict';
import test from 'node:test';
import { inspectOwnerFreePlan as inspectOwnerKagglePlan } from './free_owner_training_plan.js';

const source = { registration_id: 'a'.repeat(32), repository: 'owner/project', commit: 'b'.repeat(40) };
const manifest = { schema_version: 1, task: 'train', entrypoint: 'src/train.py', python_version: '3.12',
  dependencies_lock: 'requirements.lock', gpu_profiles: ['T4', 'L4'], outputs: ['checkpoints', 'metrics.json'] };

function file(path, bytes) {
  return new Response(JSON.stringify({ type: 'file', path, size: bytes.length,
    encoding: 'base64', content: bytes.toString('base64') }));
}

test('Kaggle candidate binds an owner source and says quota and staging price are unverified', async () => {
  const requests = [];
  const fetcher = async (url, options) => {
    requests.push({ url: new URL(url), options });
    return requests.length === 1 ? file('.gpu-control/experiment.json', Buffer.from(JSON.stringify(manifest)))
      : file('requirements.lock', Buffer.from(`torch==2.0.0 --hash=sha256:${'c'.repeat(64)}\n`));
  };
  const result = await inspectOwnerKagglePlan(source, { runtime_seconds: 60, max_cost_microusd: 0 },
    async () => 'private-source-token', fetcher);
  assert.equal(result.status, 'blocked');
  assert.equal(result.blocking_reason, 'OWNER_SELECTED_PROVIDER_NOT_READY');
  assert.equal(result.machine_state.execution_available, false);
  assert.equal(result.machine_state.dataset_limit.max_source_and_wheel_bytes, 64 * 1024 * 1024);
  assert.equal(result.machine_state.dataset_limit.actual_size, 'unknown_until_cpu_staging');
  assert.match(result.human_summary, /64 MiB/);
  const plan = result.machine_state.candidate_plan;
  assert.equal(plan.commit, source.commit);
  assert.equal(plan.repository, source.repository);
  assert.equal(plan.runtime_seconds, 60);
  assert.equal(plan.accelerator, 'NvidiaTeslaT4');
  assert.equal(plan.quota_state, 'unverified');
  assert.equal(plan.staging_and_control_cost, 'not_quoted');
  assert.equal(plan.provider_runtime_image, 'provider_managed_unpinned');
  assert.equal(plan.paid_fallback_allowed, false);
  assert.ok(requests.every(({ url }) => url.searchParams.get('ref') === source.commit));
  assert.ok(requests.every(({ options }) => options.headers.authorization === 'Bearer private-source-token'));
  assert.equal(JSON.stringify(result).includes('private-source-token'), false);
  assert.equal(result.next_allowed_actions.includes('training_submit'), false);
});

test('candidate rejects missing source lock and nonzero GPU cost', async () => {
  const failLock = async (url) => new URL(url).pathname.endsWith('requirements.lock')
    ? new Response('', { status: 404 }) : file('.gpu-control/experiment.json', Buffer.from(JSON.stringify(manifest)));
  const missing = await inspectOwnerKagglePlan(source, {}, async () => null, failLock);
  assert.equal(missing.blocking_reason, 'TRAINING_MANIFEST_OR_LOCK_INVALID');
  assert.equal(missing.machine_state.source_readiness.ready, false);
  assert.equal('candidate_plan' in missing.machine_state, false);
  const valid = async (url) => new URL(url).pathname.endsWith('requirements.lock')
    ? file('requirements.lock', Buffer.from(`torch==2.0.0 --hash=sha256:${'c'.repeat(64)}\n`))
    : file('.gpu-control/experiment.json', Buffer.from(JSON.stringify(manifest)));
  assert.equal((await inspectOwnerKagglePlan(source, { max_cost_microusd: 1 }, async () => null, valid))
    .blocking_reason, 'FREE_PROVIDER_PLAN_INVALID');
});

test('credential or provider errors are not copied into the response', async () => {
  const result = await inspectOwnerKagglePlan(source, {}, async () => { throw new Error('secret-marker'); });
  assert.equal(result.blocking_reason, 'TRAINING_GITHUB_LOOKUP_FAILED');
  assert.equal(JSON.stringify(result).includes('secret-marker'), false);
});

test('missing or inaccessible committed entrypoint blocks before a free-provider plan is created', async () => {
  for (const [status, expected] of [[404, 'TRAINING_SOURCE_FILE_INVALID'], [403, 'TRAINING_GITHUB_RATE_LIMITED'], [500, 'TRAINING_GITHUB_LOOKUP_FAILED']]) {
    let sawHead = false;
    const fetcher = async (url, options) => {
      const path = new URL(url).pathname;
      if (options.method === 'HEAD') {
        sawHead = true;
        assert.equal(new URL(url).searchParams.get('ref'), source.commit);
        assert.equal(options.headers.authorization, 'Bearer scoped-token');
        assert.equal(options.redirect, 'manual');
        return new Response(null, { status });
      }
      return path.endsWith('requirements.lock')
        ? file('requirements.lock', Buffer.from(`torch==2.0.0 --hash=sha256:${'c'.repeat(64)}\n`))
        : file('.gpu-control/experiment.json', Buffer.from(JSON.stringify(manifest)));
    };
    for (const provider of ['kaggle', 'huggingface_space']) {
      const result = await inspectOwnerKagglePlan(source, { provider }, async () => 'scoped-token', fetcher);
      assert.equal(result.blocking_reason, expected);
      assert.equal(result.machine_state.execution_available, false);
      assert.equal(result.machine_state.candidate_plan, undefined);
    }
    assert.equal(sawHead, true);
  }
});

test('only explicit dependency-free ZeroGPU evaluations can omit external wheels', async () => {
  const evaluate={...manifest,task:'evaluate',outputs:['metrics.json']};
  const overlay={...evaluate,dependencies_lock:'.gpu-control/generated-requirements.lock'};
  for (const sentinel of ['# no additional wheels','# no additional wheels\n']) {
    const fetcher=async(url,options)=>options.method==='HEAD'?new Response(null,{status:200}):
      new URL(url).pathname.endsWith('requirements.lock')?file('requirements.lock',Buffer.from(sentinel)):
        file('.gpu-control/experiment.json',Buffer.from(JSON.stringify(evaluate)));
    for (const settings of [{},{experiment_manifest:overlay,dependency_lock_text:sentinel}]) {
      const inspect=async(provider,extra={})=>inspectOwnerKagglePlan(source,{provider,...settings,...extra},async()=>null,fetcher);
      const result=await inspect('huggingface_space');
      assert.equal(result.machine_state.candidate_plan.task,'evaluate');
      assert.equal(result.machine_state.execution_available,false);
      assert.equal((await inspect('kaggle')).machine_state.candidate_plan,undefined);
      for (const lock of ['','# comment\n','\n','\ufeff# no additional wheels','# no additional wheels\ntorch\n']) {
        const blocked=await inspect('huggingface_space',{experiment_manifest:overlay,dependency_lock_text:lock});
        assert.equal(blocked.machine_state.candidate_plan,undefined);
      }
    }
  }
});

test('Kaggle can declare exact provider-managed packages without downloading a wheel', async () => {
  const runtimeManifest = { ...manifest, python_version: '3.13', kaggle_runtime_packages: { torch: '2.11.0+cu130' } };
  const fetcher = async (url) => new URL(url).pathname.endsWith('requirements.lock')
    ? file('requirements.lock', Buffer.from('# no additional wheels\n'))
    : file('.gpu-control/experiment.json', Buffer.from(JSON.stringify(runtimeManifest)));
  const result = await inspectOwnerKagglePlan(source, { provider: 'kaggle' }, async () => null, fetcher);
  assert.equal(result.blocking_reason, 'OWNER_SELECTED_PROVIDER_NOT_READY');
  assert.equal(result.machine_state.source_readiness.ready, true);
  assert.equal(result.machine_state.candidate_plan.runtime_package_provenance, 'provider_managed_version_check_required_not_hash_pinned');
  assert.equal(result.machine_state.candidate_plan.ambient_runtime_packages_visible, true);
  assert.equal(result.machine_state.candidate_plan.runtime_packages.torch, '2.11.0+cu130');
  const hf = await inspectOwnerKagglePlan(source, { provider: 'huggingface_space' }, async () => null, fetcher);
  assert.equal(hf.blocking_reason, 'PROVIDER_RUNTIME_PACKAGES_UNSUPPORTED');
  assert.equal(hf.machine_state.execution_available, false);
});

test('Kaggle plan binds explicit runtime names to versions from the original lock', async () => {
  const fetcher = async (url) => new URL(url).pathname.endsWith('requirements.lock')
    ? file('requirements.lock', Buffer.from(`torch==2.0.0 --hash=sha256:${'c'.repeat(64)}\n`))
    : file('.gpu-control/experiment.json', Buffer.from(JSON.stringify(manifest)));
  const result=await inspectOwnerKagglePlan(source,{provider:'kaggle',kaggle_runtime_package_names:['torch']},async()=>null,fetcher);
  assert.equal(result.blocking_reason,'OWNER_SELECTED_PROVIDER_NOT_READY');
  assert.deepEqual(result.machine_state.candidate_plan.kaggle_runtime_package_names,['torch']);
  assert.deepEqual(result.machine_state.candidate_plan.runtime_packages,{torch:'2.0.0'});
  assert.match(result.human_summary,/ハッシュ固定されず/);
  const invalid=await inspectOwnerKagglePlan(source,{provider:'kaggle',kaggle_runtime_package_names:['unknown']},async()=>null,fetcher);
  assert.equal(invalid.blocking_reason,'KAGGLE_RUNTIME_PACKAGE_NOT_IN_LOCK');
  assert.equal(invalid.machine_state.execution_available,false);
});

test('inline source configuration is strict and cannot supply install commands or arbitrary files', async () => {
  const inline={...manifest,dependencies_lock:'.gpu-control/generated-requirements.lock'};
  const args={provider:'kaggle',experiment_manifest:inline,
    dependency_lock_text:`torch==2.0.0 --hash=sha256:${'c'.repeat(64)}\n`};
  const fetcher=async (url,options)=>{
    assert.equal(options.method,'HEAD');
    return new Response(null,{status:new URL(url).pathname.endsWith('/src/train.py') ? 200 : 404});
  };
  const result=await inspectOwnerKagglePlan(source,args,async()=>null,fetcher);
  assert.equal(result.blocking_reason,'OWNER_SELECTED_PROVIDER_NOT_READY');
  assert.equal(result.machine_state.candidate_plan.experiment_overlay.lock_text,args.dependency_lock_text);
  for (const change of [
    {experiment_manifest:{...inline,entrypoint:'../malicious.py'}},
    {experiment_manifest:{...inline,dependencies_lock:'../../elsewhere.lock'}},
    {dependency_lock_text:'--extra-index-url https://example.invalid\n'},
    {dependency_lock_text:'# secret or arbitrary text\n'},
  ]) {
    const invalid=await inspectOwnerKagglePlan(source,{...args,...change},async()=>null,fetcher);
    assert.equal(invalid.blocking_reason,'TRAINING_EXPERIMENT_MANIFEST_INVALID');
  }
});

test('inline source checks the selected commit and rejects missing entrypoints before staging', async () => {
  const args={provider:'kaggle',experiment_manifest:{...manifest,dependencies_lock:'.gpu-control/generated-requirements.lock'},
    dependency_lock_text:`torch==2.0.0 --hash=sha256:${'c'.repeat(64)}\n`};
  for (const mode of ['missing','available','unavailable']) {
    const urls=[];
    const fetcher=async (raw,options)=>{
      const url=new URL(raw); urls.push(url);
      assert.equal(url.origin,'https://api.github.com'); assert.equal(url.searchParams.get('ref'),source.commit);
      assert.equal(options.headers.authorization,'Bearer owner-token');
      const entry=url.pathname.endsWith('/src/train.py');
      return new Response(null,{status:mode==='unavailable' ? 403 : entry ? mode==='missing' ? 404 : 200 : 404});
    };
    const result=await inspectOwnerKagglePlan(source,args,async()=> 'owner-token',fetcher);
    assert.equal(result.blocking_reason,mode==='missing' ? 'TRAINING_SOURCE_FILE_INVALID' :
      mode==='available' ? 'OWNER_SELECTED_PROVIDER_NOT_READY' : 'TRAINING_GITHUB_RATE_LIMITED');
    assert.equal(result.machine_state.execution_available,false);
    assert.ok(!JSON.stringify(result).includes('owner-token'));
    assert.equal(urls.length,1);
  }
});

test('inline lock accepts a realistic long hash-pinned lock while bounding serialized overlay', async () => {
  const inline={...manifest,dependencies_lock:'.gpu-control/generated-requirements.lock'};
  const fetcher=async (url)=>new Response(null,{status:new URL(url).pathname.endsWith('/src/train.py') ? 200 : 404});
  const line='torch==2.0.0 ' + Array.from({length:370},()=>`--hash=sha256:${'c'.repeat(64)}`).join(' ') + '\n';
  assert.ok(Buffer.byteLength(line)>16384 && Buffer.byteLength(line)<32768);
  const plan=await inspectOwnerKagglePlan(source,{provider:'kaggle',experiment_manifest:inline,dependency_lock_text:line},async()=>null,fetcher);
  assert.equal(plan.blocking_reason,'OWNER_SELECTED_PROVIDER_NOT_READY');
  assert.equal(plan.machine_state.candidate_plan.experiment_overlay.lock_text,line);
  const invalid=await inspectOwnerKagglePlan(source,{provider:'kaggle',experiment_manifest:inline,
    dependency_lock_text:`torch==2.0.0 --hash=sha256:${'c'.repeat(64)}\n`+'\n'.repeat(32000)},async()=>null,fetcher);
  assert.equal(invalid.blocking_reason,'TRAINING_EXPERIMENT_MANIFEST_INVALID');
});

test('ZeroGPU candidate permits evaluation without a checkpoint output and rejects training', async () => {
  const fetchFor = (task) => async (url) => new URL(url).pathname.endsWith('requirements.lock')
    ? file('requirements.lock', Buffer.from(`torch==2.0.0 --hash=sha256:${'c'.repeat(64)}\n`))
    : file('.gpu-control/experiment.json', Buffer.from(JSON.stringify({ ...manifest, task, outputs: ['metrics.json'] })));
  const result = await inspectOwnerKagglePlan(source, { provider: 'huggingface_space' }, async () => null, fetchFor('evaluate'));
  assert.equal(result.blocking_reason, 'OWNER_SELECTED_PROVIDER_NOT_READY');
  assert.equal(result.machine_state.source_readiness.ready, true);
  assert.equal(result.machine_state.candidate_plan.task, 'evaluate');
  assert.equal(result.machine_state.candidate_plan.accelerator, 'ZeroGPU');
  assert.equal(result.machine_state.candidate_plan.gpu, 'provider_dynamic');
  assert.equal(result.machine_state.candidate_plan.quota_state, 'unverified');
  assert.equal(result.machine_state.paid_fallback_allowed, false);
  const trainingManifest = async (url) => new URL(url).pathname.endsWith('requirements.lock')
    ? file('requirements.lock', Buffer.from(`torch==2.0.0 --hash=sha256:${'c'.repeat(64)}\n`))
    : file('.gpu-control/experiment.json', Buffer.from(JSON.stringify(manifest)));
  assert.equal((await inspectOwnerKagglePlan(source, { provider: 'huggingface_space' }, async () => null, trainingManifest))
    .blocking_reason, 'ZERO_GPU_EVALUATION_ONLY');
});

test('Kaggle evaluation may return metrics without producing a checkpoint', async () => {
  const evaluation = { ...manifest, task:'evaluate', outputs:['metrics.json'] };
  const fetcher = async (url) => new URL(url).pathname.endsWith('requirements.lock')
    ? file('requirements.lock', Buffer.from(`torch==2.0.0 --hash=sha256:${'c'.repeat(64)}\n`))
    : file('.gpu-control/experiment.json', Buffer.from(JSON.stringify(evaluation)));
  const result = await inspectOwnerKagglePlan(source, {provider:'kaggle'}, async()=>null, fetcher);
  assert.equal(result.blocking_reason, 'OWNER_SELECTED_PROVIDER_NOT_READY');
  assert.equal(result.machine_state.source_readiness.ready, true);
  assert.equal(result.machine_state.source_readiness.checkpoint_output_required, false);
  assert.equal(result.machine_state.candidate_plan.task, 'evaluate');
});

test('ZeroGPU rejects evaluations longer than its currently supported 60 second route', async () => {
  const evaluate = { ...manifest, task: 'evaluate', outputs: ['metrics.json'] };
  const fetcher = async (url) => new URL(url).pathname.endsWith('requirements.lock')
    ? file('requirements.lock', Buffer.from(`torch==2.0.0 --hash=sha256:${'c'.repeat(64)}\n`))
    : file('.gpu-control/experiment.json', Buffer.from(JSON.stringify(evaluate)));
  const result = await inspectOwnerKagglePlan(source,
    { provider: 'huggingface_space', runtime_seconds: 61 }, async () => null, fetcher);
  assert.equal(result.blocking_reason, 'FREE_PROVIDER_PLAN_INVALID');
  assert.equal('candidate_plan' in result.machine_state, false);
});

test('ZeroGPU rejects manifest Python versions outside its documented overlap before creating a candidate', async () => {
  for (const version of ['3.11', '3.13']) {
    const evaluate = { ...manifest, task:'evaluate', python_version:version, outputs:['metrics.json'] };
    const fetcher = async (url) => new URL(url).pathname.endsWith('requirements.lock')
      ? file('requirements.lock', Buffer.from(`torch==2.0.0 --hash=sha256:${'c'.repeat(64)}\n`))
      : file('.gpu-control/experiment.json', Buffer.from(JSON.stringify(evaluate)));
    const result = await inspectOwnerKagglePlan(source, {provider:'huggingface_space'}, async()=>null, fetcher);
    assert.equal(result.blocking_reason, 'ZERO_GPU_PYTHON_VERSION_UNSUPPORTED');
    assert.deepEqual(result.machine_state.supported_manifest_python_versions, ['3.12']);
    assert.equal(result.machine_state.provider_runtime_version, 'unverified');
    assert.equal('candidate_plan' in result.machine_state, false);
    const kaggle = await inspectOwnerKagglePlan(source, {provider:'kaggle'}, async()=>null, fetcher);
    assert.notEqual(kaggle.blocking_reason, 'ZERO_GPU_PYTHON_VERSION_UNSUPPORTED');
  }
});
