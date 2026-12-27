import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { observeOwnerHfQuota } from './owner_hf_quota_observation.js';
import { reserveHfSubmitPreflight, hfPreflightLimit, newHfRequestHint } from './owner_hf_submit_preflight.js';
import { sha256Hex } from './sha256.js';

test('mandatory preflight is owner-bound, paced, counted at upgrade and consumed only once', async()=>{
  const {env:{DB:db},sql}=fixture();
  try {
    const now=1800000000, json=JSON.stringify({provider:'huggingface_space',execution_kind:'owner_selected_python',
      manifest:{task:'evaluate'},control_reservation_microusd:100000});
    const fp=await sha256Hex(JSON.stringify(['owner',json]));
    sql.exec(`CREATE TABLE training_plans(id TEXT PRIMARY KEY,owner_id,fingerprint,plan_json,expires_at,
        dispatch_claimed_at,dispatch_rejection,cancelled_at,cancel_requested_at);
      CREATE TABLE training_authorizations(plan_id,owner_id,fingerprint,provider,authorized_at);`);
    const seed=sql.prepare('INSERT INTO training_plans VALUES(?,?,?,?,?,NULL,NULL,NULL,NULL)');
    for (let i=0;i<7;i++) seed.run(String(i),'owner',fp,json,now+90000);
    sql.prepare("INSERT INTO training_authorizations VALUES('0','owner',?,'huggingface_space',?)").run(fp,now-100);
    sql.exec(readFileSync(new URL('../drizzle/0082_owner_hf_submit_preflight.sql',import.meta.url),'utf8'));
    const reserve=(key,clock=now)=>reserveHfSubmitPreflight(db,'owner',String(key),fp,json,clock);
    await assert.rejects(reserveHfSubmitPreflight(db,'other','1',fp,json,now),/INVALID_ARGUMENTS/);
    assert.deepEqual(await reserve(0),{unavailable:true});
    const attempts=await Promise.all([reserve(1),reserve(1)]);
    assert.equal(attempts.filter(x=>x===null).length,1);
    assert.deepEqual(attempts.filter(Boolean),[{unavailable:true}]);
    assert.equal((await reserve(2,now+59)).retry_at_unix_seconds,now+60);
    for (let i=2;i<=4;i++) assert.equal(await reserve(i,now+60*(i-1)),null);
    assert.equal((await reserve(5,now+240)).retry_at_unix_seconds,now-100+86400);
    assert.equal((await newHfRequestHint(db,now+240)).retry_at_unix_seconds,now-100+86400);
    assert.equal((await newHfRequestHint(db,now-101+86400)).blocking_reason,'HF_SUBMIT_PREFLIGHT_LIMIT');
    assert.deepEqual(await newHfRequestHint(db,now-100+86400),{});
    assert.equal(sql.prepare('SELECT COUNT(*) AS n FROM owner_hf_submit_preflights').get().n,5);
    assert.equal(await hfPreflightLimit(db,'5',now-100+86400),null);
    assert.equal(await reserve(5,now-100+86400),null);
    assert.deepEqual(await reserve(1,now+86399),{unavailable:true});
    assert.equal(sql.prepare('SELECT COUNT(*) AS n FROM owner_hf_quota_limits').get().n,0);
  } finally {sql.close();}
});

function fixture() {
  const sql = new DatabaseSync(':memory:');
  for (const file of ['0055_owner_kaggle_status_limit.sql','0066_owner_hf_quota_limit.sql'])
    sql.exec(readFileSync(new URL(`../drizzle/${file}`,import.meta.url),'utf8'));
  const db={prepare(query){return {bind(...args){return {async first(){return sql.prepare(query).get(...args);},async run(){
    return {meta:{changes:Number(sql.prepare(query).run(...args).changes)}};
  }};}};}};
  return {sql,env:{DB:db,OWNER_HF_QUOTA_PREFLIGHT_ENABLED:'true'}};
}

test('HF observations have independent bounded workspace quota', async()=>{
  const f=fixture(),calls=[];
  try {
    const now=Math.floor(Date.now()/1000);
    f.sql.prepare("INSERT INTO owner_kaggle_status_limits VALUES('workspace',?,?,60)").run(now,now);
    const delegate=async (_env,owner,name,args)=>{calls.push({owner,name,args});return {machine_state:{owner_hf_readiness:{
      quota_state:'sufficient',quota_observation_only:true,execution_available:false,
      provider_cost_cap_verified:false,isolation_verified:false,configured_account_match:true}}};};
    for (let n=0;n<5;n++) {
      const result=await observeOwnerHfQuota(f.env,'owner',60,delegate,()=>true);
      assert.equal(result.quota_state,'sufficient');
      assert.equal(result.execution_available,false);
      f.sql.prepare('UPDATE owner_hf_quota_limits SET last_checked_at=last_checked_at-61').run();
    }
    assert.equal((await observeOwnerHfQuota(f.env,'owner',60,delegate,()=>true)).quota_state,'unknown');
    assert.equal(calls.length,5);
    assert.equal(f.sql.prepare('SELECT call_count FROM owner_kaggle_status_limits').get().call_count,60);
    assert.equal(f.sql.prepare('SELECT call_count FROM owner_hf_quota_limits').get().call_count,5);
    f.sql.prepare('UPDATE owner_hf_quota_limits SET window_started_at=window_started_at-86401').run();
    assert.equal((await observeOwnerHfQuota(f.env,'owner',60,delegate,()=>true)).quota_state,'sufficient');
    assert.equal(f.sql.prepare('SELECT call_count FROM owner_hf_quota_limits').get().call_count,1);
  } finally {f.sql.close();}
});

test('only an exact pinned running private Space can prove a signed empty lookup',async()=>{
  for(const [pin,stage,channel,expected] of [
    ['a','RUNNING','verified_empty_lookup','verified_empty_lookup'],
    ['a','RUNNING','access_denied','access_denied'],
    ['a','RUNNING','untrusted response','not_checked'],
    ['a','SLEEPING','verified_empty_lookup','not_checked'],
    ['b','RUNNING','verified_empty_lookup','not_checked']]){
    const f=fixture();
    try {
      f.env.OWNER_HF_EXPECTED_SPACE_REVISION=pin.repeat(40);
      let got;
      const delegate=async (_env,_owner,_name,args)=>{
        got=args.owner_hf_readiness;
        return {machine_state:{owner_hf_readiness:{
          quota_state:'sufficient',quota_observation_only:true,execution_available:false,
          provider_cost_cap_verified:false,isolation_verified:false,configured_account_match:true,
          space_access:'verified',space_stage:stage,space_revision:'a'.repeat(40),zero_gpu_configured:true,
          receipt_channel:channel}}};
      };
      const value=await observeOwnerHfQuota(f.env,'owner',30,delegate,()=>true);
      assert.deepEqual(got,{runtime_seconds:30,expected_space_revision:pin.repeat(40)});
      assert.equal(value.receipt_channel,expected);
      assert.equal(value.execution_available,false);
      assert.equal(value.isolation_verified,false);
    } finally {f.sql.close();}
  }
});

test('missing quota table fails closed before contacting the provider', async()=>{
  const f=fixture();
  try {
    f.sql.exec('DROP TABLE owner_hf_quota_limits');
    const result=await observeOwnerHfQuota(f.env,'owner',60,async()=>assert.fail('no provider call'),()=>true);
    assert.equal(result.quota_state,'unknown');
    assert.equal(result.execution_available,false);
  } finally {f.sql.close();}
});

test('verified sleeping private Space cannot authorize execution or expose arbitrary metadata',async()=>{
  const f=fixture();
  try {
    const delegate=async()=>({machine_state:{owner_hf_readiness:{
      quota_state:'sufficient',quota_observation_only:true,execution_available:false,
      provider_cost_cap_verified:false,isolation_verified:false,configured_account_match:true,
      space_access:'verified',space_stage:'SLEEPING',space_revision:'a'.repeat(40),zero_gpu_configured:true,
      raw:'private-response'}}});
    const result=await observeOwnerHfQuota(f.env,'owner',60,delegate,()=>true);
    assert.equal(result.space_stage,'SLEEPING');
    assert.equal(result.execution_available,false);
    assert.equal(result.raw,undefined);
  } finally { f.sql.close(); }
});

test('local throttling reports retry time without contacting HF or inferring credential failure',async()=>{
  const f=fixture();
  try {
    const now=Math.floor(Date.now()/1000);
    for(const [count,start,last,retry] of [[1,now-100,now-5,now+55],[5,now-100,now-80,now+86300],
        [4,now-86390,now-1,now+10]]) {
      f.sql.prepare("INSERT OR REPLACE INTO owner_hf_quota_limits VALUES('workspace',?,?,?)").run(start,last,count);
      const result=await observeOwnerHfQuota(f.env,'owner',30,async()=>assert.fail('no provider call'),()=>true);
      assert.equal(result.observation_reason,'HF_LOCAL_OBSERVATION_LIMIT');
      assert.equal(result.provider_contacted,false);
      assert.equal(result.retry_at_unix_seconds,retry);
      assert.equal(result.execution_available,false);
      assert.equal(result.quota_state,'unknown');
    }
  } finally {f.sql.close();}
});
