/** Escape an untrusted value for insertion into HTML text or a quoted attribute. */
export function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;",
  })[character]);
}

/** Render a trusted HTML fragment inside the Worker site's locked-down page shell. */
export function htmlPage(title, content, status = 200) {
  const body = `<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${escapeHtml(title)}</title><style>body{font:16px/1.6 system-ui,sans-serif;max-width:720px;margin:3rem auto;padding:0 1rem;color:#171717}main{border:1px solid #ddd;border-radius:12px;padding:1.5rem}dt{font-weight:700;margin-top:1rem}dd{margin-left:0;overflow-wrap:anywhere}.cost{background:#fff6d5;padding:1rem;border-radius:8px}button{font:inherit;padding:.75rem 1rem}label{display:block;margin:1.5rem 0}</style><main><h1>${escapeHtml(title)}</h1>${content}</main></html>`;
  return new Response(body, { status, headers: {
    "content-type": "text/html; charset=utf-8", "cache-control": "no-store",
    "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
    "referrer-policy": "no-referrer", "x-content-type-options": "nosniff", "x-frame-options": "DENY",
  } });
}
