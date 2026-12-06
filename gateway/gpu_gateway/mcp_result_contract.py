# Generated from sites/gpu-control-sites/modal/contracts/mcp-result-envelope.json.
import json as _json

MCP_RESULT_OUTPUT_SCHEMA = _json.loads("{\"type\":\"object\",\"properties\":{\"schema_version\":{\"type\":\"integer\",\"const\":2},\"status\":{\"type\":\"string\",\"enum\":[\"blocked\",\"pending\",\"ok\",\"error\"]},\"human_summary\":{\"type\":\"string\"},\"machine_state\":{\"type\":\"object\",\"additionalProperties\":true},\"next_allowed_actions\":{\"type\":\"array\",\"items\":{\"type\":\"string\"}},\"blocking_reason\":{\"type\":[\"string\",\"null\"]}},\"required\":[\"schema_version\",\"status\",\"human_summary\",\"machine_state\",\"next_allowed_actions\",\"blocking_reason\"],\"additionalProperties\":true}")
