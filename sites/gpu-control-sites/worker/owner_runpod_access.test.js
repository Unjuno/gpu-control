import assert from 'node:assert/strict';
import test from 'node:test';
import { verifyOwnerRunpodEndpointAccess } from './owner_runpod_status_transport.js';

const env={OWNER_RUNPOD_ENDPOINT_ID:'owner_endpoint_1',RUNPOD_OWNER_API_KEY:'rpa_'+'x'.repeat(46)};

test('owner endpoint access checks the configured endpoint without creating a job',async()=>{
  let calls=0;
  const ok=await verifyOwnerRunpodEndpointAccess(env,{fetchImpl:async(url,options)=>{
    calls++;
    assert.equal(url,'https://api.runpod.ai/v2/owner_endpoint_1/health');
    assert.equal(options.method,'GET');
    assert.equal(options.redirect,'manual');
    assert.equal(options.headers.authorization,`Bearer ${env.RUNPOD_OWNER_API_KEY}`);
    return Response.json({jobs:{inQueue:0},workers:{running:0}});
  }});
  assert.equal(ok,true);
  assert.equal(calls,1);
});

test('owner endpoint access fails closed on rejection, redirects, malformed or oversized responses',async()=>{
  for (const response of [
    new Response(null,{status:401}), new Response(null,{status:302,headers:{location:'https://example.com'}}),
    Response.json({}), new Response('x'.repeat(65537),{status:200}),
  ]) {
    await assert.rejects(()=>verifyOwnerRunpodEndpointAccess(env,{fetchImpl:async()=>response}),
      {message:'RUNPOD_OWNER_ACCESS_UNVERIFIED'});
  }
  await assert.rejects(()=>verifyOwnerRunpodEndpointAccess({...env,OWNER_RUNPOD_ENDPOINT_ID:'bad/path'}),
    {message:'RUNPOD_OWNER_TRANSPORT_NOT_CONFIGURED'});
});

test('only bounded counters leave the owner health reader',async()=>{
  for(const [running,state] of [[0,'empty'],[1,'busy'],[-1,'unknown'],[null,'unknown'],['0','unknown']]){
    const output=await verifyOwnerRunpodEndpointAccess(env,{observeQueue:true,fetchImpl:async()=>
      Response.json({jobs:{inQueue:0,inProgress:0},workers:{running},detail:'private'})});
    assert.equal(output.state,state);
    assert.equal(JSON.stringify(output).includes('private'),false);
  }
});
