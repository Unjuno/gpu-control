import assert from 'node:assert/strict';
import test from 'node:test';
import { ownerRunpodPipelineConfigured } from './owner_runpod_admission.js';

test('every RunPod lifecycle component must be enabled before source staging can begin',()=>{
  const flags=['OWNER_RUNPOD_RELEASE_ENABLED','OWNER_RUNPOD_STAGE_ENABLED','OWNER_RUNPOD_CLAIM_ENDPOINT_ENABLED',
    'OWNER_RUNPOD_SOURCE_STATUS_ENABLED','OWNER_RUNPOD_DESCRIBE_ENABLED','OWNER_RUNPOD_UPLOAD_ENABLED',
    'OWNER_RUNPOD_GPU_SUBMIT_ENABLED','OWNER_RUNPOD_STATUS_ENABLED','OWNER_RUNPOD_CANCEL_ENABLED','OWNER_RUNPOD_RESULT_READ_ENABLED'];
  const env={...Object.fromEntries(flags.map(flag=>[flag,'true'])),RUNPOD_STATE_KEY_B64:Buffer.alloc(32,8).toString('base64'),
    BUCKET:{async put(){},async get(){},async createMultipartUpload(){},resumeMultipartUpload(){}}};
  assert.equal(ownerRunpodPipelineConfigured(env),true);
  for(const flag of flags) assert.equal(ownerRunpodPipelineConfigured({...env,[flag]:'false'}),false,flag);
  assert.equal(ownerRunpodPipelineConfigured({...env,RUNPOD_STATE_KEY_B64:'bad'}),false);
  assert.equal(ownerRunpodPipelineConfigured({...env,BUCKET:{async put(){},async get(){}}}),false);
});
