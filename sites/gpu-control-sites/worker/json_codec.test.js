import assert from "node:assert/strict";
import test from "node:test";
import { decodeUtf8Bytes, parseJsonBytes, parseJsonText } from "./json_codec.js";

test("shared JSON codec preserves JSON values across text and byte boundaries", () => {
  assert.deepEqual(parseJsonText('{"ok":true}'), { ok: true });
  assert.deepEqual(parseJsonBytes(new TextEncoder().encode('[1,"two",null]')), [1, "two", null]);
  assert.equal(parseJsonText("null"), null);
});

test("shared JSON codec preserves native syntax and fatal UTF-8 errors", () => {
  assert.throws(() => parseJsonText("{"), SyntaxError);
  assert.throws(() => decodeUtf8Bytes(new Uint8Array([0xff])), TypeError);
  assert.throws(() => parseJsonBytes(new Uint8Array([0xff])), TypeError);
});
