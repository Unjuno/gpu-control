import test from 'node:test';
import assert from 'node:assert/strict';
import { PUBLIC_WHEELS } from './owner_runpod_wheels.generated.js';
import { publicWheelEstimate, runpodDependencyTransfer, describeRunpodTransfer } from './owner_runpod_estimate.js';
import { NO_WHEELS } from './standalone_evaluation.js';

const line=release=>`${release} --hash=sha256:${PUBLIC_WHEELS[release][0]}`;
const read=(lock,python='3.12')=>publicWheelEstimate(Buffer.from(lock),python);
const torch='torch==2.10.0';
const releaseDigest='sha256:'+'a'.repeat(64);
const large={provider:'runpod_gpu',image_digest:releaseDigest,provider_charge_hard_capped:true,
  release_bound:true,funding:{large_input_worker_digest:releaseDigest,wheelhouse_limit_bytes:4*1024**3}};

test('public wheel records can never substitute for a lock or a platform match',()=>{
  for (const [release,[digest,bytes]] of Object.entries(PUBLIC_WHEELS)) {
    assert.match(release,/^[a-z0-9-]+==[a-z0-9.+!_-]+$/);
    assert.match(digest,/^[0-9a-f]{64}$/);
    assert.ok(Number.isSafeInteger(bytes) && bytes>0 && bytes<2**40);
  }
  const real=line(torch);
  for (const value of [NO_WHEELS,real.replace('torch','other'),real.replace('2.10','2.11'),
    real.replace(/[0-9a-f]{64}/,'a'.repeat(64)),real+'\n'+real,real+'\ninvalid']) assert.equal(read(value),null);
  assert.equal(read(real,'3.13'),null);
  assert.equal(read(real.replace('torch','Torch')+' --hash=sha256:'+'b'.repeat(64)).matched_packages,1);
  assert.equal(read(line('typing-extensions==4.16.0').replace('-','_')).matched_packages,1);
});

test('partial public metadata reports only a subtotal and never discloses unmatched names or digests',()=>{
  const estimate=read('# comment\r\n'+line(torch)+'\r\nprivate-test==1 --hash=sha256:'+'b'.repeat(64));
  assert.equal(estimate.total_packages,2);
  assert.equal(estimate.matched_packages,1);
  assert.equal(estimate.estimated_total_bytes,null);
  const result=runpodDependencyTransfer({},estimate);
  assert.equal(result.public_metadata.estimated_over_limit,null);
  assert.equal(result.wheelhouse_bytes,null);
  assert.match(describeRunpodTransfer(result),/小計（総量不明）/);
  assert.doesNotMatch(JSON.stringify(result),/private-test|torch|[a-f0-9]{64}/);
  const none=runpodDependencyTransfer({experiment_overlay:{lock_text:NO_WHEELS}},estimate);
  assert.equal(none.public_metadata,undefined);
  assert.equal(none.wheelhouse_bytes,0);
});

test('the same public CUDA stack is compared to the actual plan limits and never counted as downloaded',()=>{
  const stack=[torch,'nvidia-cublas-cu12==12.8.4.1','nvidia-cudnn-cu12==9.10.2.21'].map(line).join('\n');
  const estimate=read(stack);
  assert.equal(estimate.estimated_total_bytes,915622781+594346921+706758467);
  const small=runpodDependencyTransfer({},estimate);
  assert.equal(small.public_metadata.estimated_over_limit,true);
  assert.match(describeRunpodTransfer(small),/上限を超える見込み/);
  assert.equal(small.size_check,'pending_staging');
  assert.equal(small.wheelhouse_bytes,null);
  const expanded=runpodDependencyTransfer(large,estimate);
  assert.equal(expanded.public_metadata.estimated_over_limit,false);
  assert.equal(expanded.wheelhouse_bytes,null);
  assert.equal(runpodDependencyTransfer(large,{...estimate,largest_matched_bytes:1024**3+1}).public_metadata.estimated_over_limit,true);
  const partial=read(stack+'\nprivate-test==1 --hash=sha256:'+'b'.repeat(64));
  assert.equal(runpodDependencyTransfer({},partial).public_metadata.estimated_over_limit,true);
});
