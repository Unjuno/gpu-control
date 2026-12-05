import assert from "node:assert/strict";
import test from "node:test";
import { decodeUtf8Bytes, parseJsonBytes, parseJsonText, parseJsonTextOrNull } from "./json_codec.js";

test("shared JSON codec preserves JSON values across text and byte boundaries", () => {
  assert.deepEqual(parseJsonText('{"ok":true}'), { ok: true });
  assert.deepEqual(parseJsonBytes(new TextEncoder().encode('[1,"two",null]')), [1, "two", null]);
  assert.equal(parseJsonText("null"), null);
});

test("shared JSON codec rejects duplicate object keys at every nesting level", () => {
  for (const text of [
    '{"method":"tools/list","method":"tools/call"}',
    '{"outer":{"key":1,"key":2}}',
    '{"a":1,"\\u0061":2}',
    '[{"id":1,"id":2}]',
  ]) {
    assert.throws(() => parseJsonText(text), /Duplicate JSON object key/);
  }
  assert.deepEqual(parseJsonText('{"left":{"id":1},"right":{"id":2}}'),
    { left: { id: 1 }, right: { id: 2 } });
});

test("optional stored JSON parsing preserves null fallback and rejects ambiguous keys", () => {
  assert.deepEqual(parseJsonTextOrNull('{"ok":true}'), { ok: true });
  assert.equal(parseJsonTextOrNull("{"), null);
  assert.equal(parseJsonTextOrNull('{"cleanup_state":"unknown","cleanup_state":"confirmed"}'), null);
  assert.equal(parseJsonTextOrNull(null), null);
});

test("shared JSON codec scans deeply nested valid JSON without using the call stack", () => {
  const text = "[".repeat(8000) + "0" + "]".repeat(8000);
  assert.doesNotThrow(() => parseJsonText(text));
});

test("shared JSON codec preserves native syntax and fatal UTF-8 errors", () => {
  assert.throws(() => parseJsonText("{"), SyntaxError);
  assert.throws(() => decodeUtf8Bytes(new Uint8Array([0xff])), TypeError);
  assert.throws(() => parseJsonBytes(new Uint8Array([0xff])), TypeError);
});
