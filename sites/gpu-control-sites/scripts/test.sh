#!/usr/bin/env bash
set -euo pipefail

# Generated cross-runtime contracts must be current before behavioral tests run.
node scripts/generate_namespace_name_contract.mjs --check
node scripts/generate_map_training_identity.mjs --check
node scripts/generate_map_training_label_contract.mjs --check
node scripts/generate_artifact_transfer_limit.mjs --check

# Exercise script-level contracts, then enforce runtime ownership and graph rules.
node --test scripts/*.test.mjs
node scripts/check-worker-architecture.mjs

# Validate generated registries and provider/MCP contracts before Worker tests.
node scripts/generate_workload_registry.mjs --check
node scripts/generate_mcp_result_contract.mjs --check
node scripts/generate_provider_lifecycle_contract.mjs --check
node scripts/generate_provider_adapter_plan_contract.mjs --check
node scripts/generate_provider_adapter_http_errors.mjs --check
node scripts/generate_provider_artifact_contract.mjs --check
node scripts/generate_owner_training_readiness.mjs --check
node scripts/generate_provider_adapter_capabilities.mjs --check

node --test worker/*.test.js
