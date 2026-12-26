import assert from 'node:assert/strict';
import {createHmac} from 'node:crypto';
import test from 'node:test';
import {checkHfPairing} from './owner_hf_pairing.js';
import {HF_EVALUATOR_DIGEST} from './owner_hf_submit.js';
import {handleOwnerHfClaim} from './owner_hf_claim_routes.js';

test('startup verifies the private Space key and current evaluator without access to run state',async()=>{
  const now=1710000000,key=Buffer.alloc(32,123);
  const env={OWNER_HF_CLAIM_KEY_B64:key.toString('base64'),get DB(){throw Error('unexpected database access');}};
  const base={digest:HF_EVALUATOR_DIGEST,nonce:'a'.repeat(32),issued_at:now};
  function packet(data={},domain='gpu-control/hf-pair/v1'){
    const p={...base,...data};
    const signature=createHmac('sha256',key).update([domain,p.digest,p.nonce,p.issued_at].join('\n')).digest('hex');
    return {...p,signature};
  }
  const request=p=>new Request('https://fixture.test/internal/hf/pairing',
    {method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(p)});
  const ok=await checkHfPairing(request(packet()),env,now);
  assert.equal(ok.status,204);
  assert.equal(await ok.text(),'');
  assert.equal(ok.headers.get('cache-control'),'no-store');
  for(const p of [packet({digest:'hf-python-sha256:'+'1'.repeat(64)}),packet({issued_at:now+31}),
      packet({issued_at:now-31}),packet({run_id:'1'.repeat(32)}),packet({},'gpu-control/hf-eval-claim/v1'),
      packet({nonce:['a'.repeat(32)]}),{...packet(),nonce:'b'.repeat(32)},{padding:'x'.repeat(513)}])
    assert.equal((await checkHfPairing(request(p),env,now)).status,403);
  assert.equal((await checkHfPairing(request(packet()),{},now)).status,404);
  assert.equal((await handleOwnerHfClaim(request(packet()),{...{OWNER_HF_CLAIM_KEY_B64:env.OWNER_HF_CLAIM_KEY_B64},
      OWNER_HF_RESULT_READ_ENABLED:'true',OWNER_HF_CLAIM_ENABLED:'true'},now)).status,403);
});
