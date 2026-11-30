import { encodeBase64Url } from "./base64url.js";

function utf8(value) {
  return new TextEncoder().encode(value);
}

function derLength(length) {
  if (length < 0x80) return Uint8Array.of(length);
  const bytes = [];
  for (let value = length; value; value >>>= 8) bytes.unshift(value & 0xff);
  return Uint8Array.of(0x80 | bytes.length, ...bytes);
}

function der(tag, content) {
  const length = derLength(content.length);
  const output = new Uint8Array(1 + length.length + content.length);
  output[0] = tag;
  output.set(length, 1);
  output.set(content, 1 + length.length);
  return output;
}

function concat(...arrays) {
  const output = new Uint8Array(arrays.reduce((sum, value) => sum + value.length, 0));
  let offset = 0;
  for (const value of arrays) { output.set(value, offset); offset += value.length; }
  return output;
}

function pemBytes(pem) {
  if (typeof pem !== "string" || pem.length > 16_384) throw new Error("GITHUB_APP_NOT_CONFIGURED");
  const normalized = pem.replaceAll("\\n", "\n").trim();
  const match = normalized.match(/^-----BEGIN (PRIVATE KEY|RSA PRIVATE KEY)-----\s*([A-Za-z0-9+/=\s]+)\s*-----END (?:PRIVATE KEY|RSA PRIVATE KEY)-----$/);
  if (!match || match[1] !== (match[0].includes("BEGIN RSA PRIVATE KEY") ? "RSA PRIVATE KEY" : "PRIVATE KEY")) {
    throw new Error("GITHUB_APP_NOT_CONFIGURED");
  }
  const encoded = match[2].replace(/\s/g, "");
  if (!/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(encoded)) {
    throw new Error("GITHUB_APP_NOT_CONFIGURED");
  }
  const keyBytes = Uint8Array.from(atob(encoded), (char) => char.charCodeAt(0));
  if (match[1] === "PRIVATE KEY") return keyBytes;
  const algorithm = der(0x30, Uint8Array.of(0x06, 0x09, 0x2a, 0x86, 0x48, 0x86, 0xf7, 0x0d, 0x01, 0x01, 0x01, 0x05, 0x00));
  return der(0x30, concat(Uint8Array.of(0x02, 0x01, 0x00), algorithm, der(0x04, keyBytes)));
}

export function githubAppJwtConfigured(env) {
  return typeof env?.GITHUB_APP_ID === "string" && /^[1-9][0-9]{0,19}$/.test(env.GITHUB_APP_ID) &&
    typeof env?.GITHUB_APP_SLUG === "string" &&
    /^[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?$/.test(env.GITHUB_APP_SLUG) &&
    typeof env?.GITHUB_APP_PRIVATE_KEY === "string" && env.GITHUB_APP_PRIVATE_KEY.length > 0;
}

export function githubAppSlug(env) {
  return githubAppJwtConfigured(env) ? env.GITHUB_APP_SLUG : null;
}

export async function createGithubAppJwt(env, now = Math.floor(Date.now() / 1000)) {
  if (!githubAppJwtConfigured(env) || !Number.isSafeInteger(now)) {
    throw new Error("GITHUB_APP_NOT_CONFIGURED");
  }
  return signGithubAppJwt(env.GITHUB_APP_ID, env.GITHUB_APP_PRIVATE_KEY, now);
}

export async function signGithubAppJwt(appId, privateKey, now) {
  const header = encodeBase64Url(utf8(JSON.stringify({ alg: "RS256", typ: "JWT" })));
  const payload = encodeBase64Url(utf8(JSON.stringify({ iss: appId, iat: now - 60, exp: now + 540 })));
  const unsigned = `${header}.${payload}`;
  let key;
  try {
    key = await crypto.subtle.importKey("pkcs8", pemBytes(privateKey),
      { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["sign"]);
  } catch {
    throw new Error("GITHUB_APP_NOT_CONFIGURED");
  }
  const signature = await crypto.subtle.sign("RSASSA-PKCS1-v1_5", key, utf8(unsigned));
  return `${unsigned}.${encodeBase64Url(new Uint8Array(signature))}`;
}
