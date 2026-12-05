import assert from "node:assert/strict";
import test from "node:test";
import { staticallyNamedEnvironmentReads } from "./worker-environment-ownership-check.mjs";

test("static environment read discovery covers dot, optional, literal, and destructured bindings", () => {
  const source = "env.VALUE; env?.OPTIONAL; env[\"BRACKET\"]; env?.[\"OPTIONAL_BRACKET\"]; " +
    "const { DESTRUCTURED: alias } = env; endpoint.env?.EXTERNAL;";
  assert.deepEqual([...staticallyNamedEnvironmentReads(source)].sort(),
    ["BRACKET", "DESTRUCTURED", "OPTIONAL", "OPTIONAL_BRACKET", "VALUE"]);
});
