import assert from "node:assert/strict";
import test from "node:test";
import { escapeHtml, htmlPage } from "./html_response.js";

test("HTML response shell escapes its title and sets the shared security headers", async () => {
  const response = htmlPage("<title> & 'owner'", "<p>Trusted route markup</p>", 403);
  const body = await response.text();
  assert.equal(response.status, 403);
  assert.match(body, /&lt;title&gt; &amp; &#39;owner&#39;/);
  assert.match(body, /<p>Trusted route markup<\/p>/);
  assert.equal(response.headers.get("content-type"), "text/html; charset=utf-8");
  assert.equal(response.headers.get("cache-control"), "no-store");
  assert.match(response.headers.get("content-security-policy"), /default-src 'none'/);
  assert.match(response.headers.get("content-security-policy"), /frame-ancestors 'none'/);
  assert.equal(response.headers.get("referrer-policy"), "no-referrer");
  assert.equal(response.headers.get("x-content-type-options"), "nosniff");
  assert.equal(response.headers.get("x-frame-options"), "DENY");
});

test("HTML value escaping encodes text and attribute metacharacters", () => {
  assert.equal(escapeHtml(`<'&\">`), "&lt;&#39;&amp;&quot;&gt;");
});
