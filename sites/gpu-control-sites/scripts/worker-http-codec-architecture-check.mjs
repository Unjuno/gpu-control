import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";

/** Verify that bounded HTTP body and strict JSON decoding use shared owners. */
export function checkWorkerHttpCodecArchitecture({ workerRoot, workerFiles }) {
  const boundedResponseReader = join(workerRoot, "http_response_body.js");
  const rawResponseReaders = workerFiles.filter((file) =>
    file !== boundedResponseReader && /response\.body\??\.getReader\s*\(/.test(readFileSync(file, "utf8")));
  assert.deepEqual(rawResponseReaders, [],
    "External HTTP response streams must use http_response_body.js for bounded byte collection");

  const boundedJsonObjectReaders = new Set([
    join(workerRoot, "provider_adapter_client.js"),
    join(workerRoot, "runpod_provider.js"),
    join(workerRoot, "modal_http_client.js"),
  ]);
  const duplicateBoundedJsonObjectDecoders = workerFiles.filter((file) =>
    boundedJsonObjectReaders.has(file) && /new TextDecoder\(["']utf-8["'],\s*\{\s*fatal:\s*true\s*\}\)\.decode\(bytes\)/
      .test(readFileSync(file, "utf8")));
  assert.deepEqual(duplicateBoundedJsonObjectDecoders, [],
    "Provider adapter, RunPod, and Modal JSON object responses must use readBoundedJsonObject");

  const sharedJsonCodec = join(workerRoot, "json_codec.js");
  const duplicateHttpJsonDecoders = [
    join(workerRoot, "http_request_body.js"),
    join(workerRoot, "http_response_body.js"),
  ].filter((file) => file !== sharedJsonCodec &&
    /JSON\.parse\s*\(|new TextDecoder\(["']utf-8["']/.test(readFileSync(file, "utf8")));
  assert.deepEqual(duplicateHttpJsonDecoders, [],
    "HTTP request and response JSON decoding must use json_codec.js");

  const strictJsonByteConsumers = new Map([
    [join(workerRoot, "training_contract.js"), ["decodeUtf8Bytes", "parseJsonBytes"]],
    [join(workerRoot, "runpod_completion.js"), ["decodeUtf8Bytes", "parseJsonText"]],
  ]);
  for (const [file, helpers] of strictJsonByteConsumers) {
    const source = readFileSync(file, "utf8");
    const name = file.slice(file.lastIndexOf("/") + 1);
    assert.doesNotMatch(source, /JSON\.parse\s*\(|new TextDecoder\(["']utf-8["']/,
      `${name} must use the shared JSON codec for strict byte decoding`);
    for (const helper of helpers) {
      assert.match(source, new RegExp(`\\b${helper}\\b`),
        `${name} must use ${helper} from json_codec.js`);
    }
  }
}
