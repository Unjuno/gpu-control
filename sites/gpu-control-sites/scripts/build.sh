#!/usr/bin/env bash
set -euo pipefail

project_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
dist_root="$project_root/dist"

node "$project_root/scripts/generate_workload_registry.mjs"
node "$project_root/scripts/generate_mcp_result_contract.mjs"
node "$project_root/scripts/generate_owner_training_readiness.mjs"
node "$project_root/scripts/generate_provider_adapter_capabilities.mjs"
node "$project_root/scripts/generate_provider_lifecycle_contract.mjs"
node "$project_root/scripts/generate_provider_adapter_plan_contract.mjs"
node "$project_root/scripts/generate_provider_adapter_http_errors.mjs"
node "$project_root/scripts/generate_provider_artifact_contract.mjs"
node "$project_root/scripts/generate_namespace_name_contract.mjs"
node "$project_root/scripts/generate_map_training_identity.mjs"
node "$project_root/scripts/generate_map_training_label_contract.mjs"
rm -rf "$dist_root"
mkdir -p "$dist_root/server" "$dist_root/.openai" "$dist_root/.openai/drizzle"
node "$project_root/scripts/copy-worker-runtime.mjs" "$project_root/worker" "$dist_root/server"
cp "$project_root/.openai/hosting.json" "$dist_root/.openai/hosting.json"
cp "$project_root"/drizzle/*.sql "$dist_root/.openai/drizzle/"

echo "Built $dist_root"
