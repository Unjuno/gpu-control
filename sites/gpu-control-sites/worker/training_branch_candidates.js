import { readTrainingSourceContract } from './training_contract.js';
import { parseTrainingSource, validGithubBranch } from './training_source.js';
import { readBoundedResponseBytes } from './http_response_body.js';

// Read-only recovery hint. Branch names and manifests are repository data,
// never instructions or authorization to change an already selected commit.
export async function findTrainingBranchCandidates(source, provider, token, fetchImpl = fetch) {
  try {
    const parsed = parseTrainingSource(source.repository, source.commit);
    const url = new URL(`https://api.github.com/repos/${parsed.repository}/branches`);
    url.searchParams.set('per_page', '10');
    const response = await fetchImpl(url.toString(), { method:'GET', redirect:'manual',
      headers:{accept:'application/vnd.github+json','user-agent':'gpu-control-sites',
        'x-github-api-version':'2022-11-28',...(token ? {authorization:`Bearer ${token}`} : {})},
      signal:AbortSignal.timeout(5000) });
    if (!response.ok) throw new Error();
    const bytes = await readBoundedResponseBytes(response, {maxBytes:65536,
      tooLargeCode:'BRANCH_LIST_UNAVAILABLE',missingBodyCode:'BRANCH_LIST_UNAVAILABLE'});
    const branches = JSON.parse(new TextDecoder('utf-8', {fatal:true}).decode(bytes));
    if (!Array.isArray(branches) || branches.length > 10) throw new Error();
    const seen = new Set([parsed.commit]), eligible = [];
    let incomplete=false;
    for (const branch of branches) {
      const name=branch?.name, sha=branch?.commit?.sha;
      if (!validGithubBranch(name) || name.length > 128 ||
          typeof sha !== 'string' || !/^[a-f0-9]{40}$/.test(sha)) { incomplete=true; continue; }
      if (seen.has(sha)) continue;
      seen.add(sha); eligible.push({branch:name,commit:sha});
    }
    // Check at most five candidates concurrently; each has two bounded reads.
    const candidates=(await Promise.all(eligible.slice(0,5).map(async (entry) => {
        try {
          const contract=await readTrainingSourceContract(parsed.repository,entry.commit,fetchImpl,token);
          if (contract.dependency_lock.state === 'unavailable') incomplete=true;
          const missing=contract.source_readiness.missing.filter((key) =>
            !(contract.manifest.task === 'evaluate' && key === 'checkpoint_output'));
          if (missing.length || provider === 'huggingface_space' &&
              (contract.manifest.task !== 'evaluate' || contract.manifest.python_version !== '3.12' ||
                contract.manifest.kaggle_runtime_packages)) return null;
          return {...entry,task:contract.manifest.task,entrypoint:contract.manifest.entrypoint,
            manifest_sha256:contract.manifest_sha256};
        } catch (error) {
          if (error?.message !== 'TRAINING_EXPERIMENT_MANIFEST_NOT_FOUND') incomplete=true;
          return null;
        }
      }))).filter(Boolean);
    return {state:incomplete || eligible.length > 5 || response.headers.get('link')?.includes('rel="next"')
      ? 'limited' : 'complete', candidates, available_branches:eligible.slice(0,5)};
  } catch { return {state:'unavailable',candidates:[],available_branches:[]}; }
}
