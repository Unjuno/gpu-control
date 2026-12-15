import assert from 'node:assert/strict';
import test from 'node:test';
import { reconcileProviderRuns } from './run_reconciliation.js';
import { GOOGLE_COLAB_WORKLOAD } from './google_colab_plan.js';

test('reconciliation does not select or advance a retired Colab run', async () => {
  const calls=[];
  const env={DB:{prepare(sql){return {bind(...args){calls.push({sql,args});return {async first(){return null;}};}};}}};
  const result=await reconcileProviderRuns(env,'owner',{
    googleColabRunTool:async()=>assert.fail('retired Colab must not be called'),
    maybeDelegateRunTool:async()=>assert.fail('no matching delegated run'),
    synchronizeRunpod:async()=>assert.fail('no matching RunPod run'),
  });
  assert.equal(result.machine_state.active_run,false);
  assert.equal(calls.length,2);
  assert.ok(calls.every(({args})=>!args.includes(GOOGLE_COLAB_WORKLOAD)));
});
