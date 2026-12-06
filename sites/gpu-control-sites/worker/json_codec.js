function skipWhitespace(text, offset) {
  while (offset < text.length && /[\u0009\u000a\u000d\u0020]/.test(text[offset])) offset += 1;
  return offset;
}

function stringEnd(text, start) {
  let escaped = false;
  for (let offset = start + 1; offset < text.length; offset += 1) {
    const character = text[offset];
    if (escaped) escaped = false;
    else if (character === "\\") escaped = true;
    else if (character === '"') return offset + 1;
  }
  throw new SyntaxError("Unterminated JSON string");
}

function scanValue(text, start) {
  const stack = [];
  let offset = start;

  function beginValue() {
    offset = skipWhitespace(text, offset);
    const opening = text[offset];
    if (opening === '"') {
      offset = stringEnd(text, offset);
      return;
    }
    if (opening === "{") {
      offset += 1;
      stack.push({ type: "object", state: "key_or_end", keys: new Set() });
      return;
    }
    if (opening === "[") {
      offset += 1;
      stack.push({ type: "array", state: "value_or_end" });
      return;
    }
    const tokenStart = offset;
    while (offset < text.length && !/[\u0009\u000a\u000d\u0020,\]}]/.test(text[offset])) offset += 1;
    if (offset === tokenStart) throw new SyntaxError("Invalid JSON value");
  }

  beginValue();
  while (stack.length > 0) {
    const frame = stack[stack.length - 1];
    offset = skipWhitespace(text, offset);
    if (frame.type === "object") {
      if (frame.state === "key_or_end" || frame.state === "key_required") {
        if (frame.state === "key_or_end" && text[offset] === "}") {
          offset += 1;
          stack.pop();
        } else {
          if (text[offset] !== '"') throw new SyntaxError("Invalid JSON object key");
          const keyEnd = stringEnd(text, offset);
          const key = JSON.parse(text.slice(offset, keyEnd));
          if (frame.keys.has(key)) throw new SyntaxError("Duplicate JSON object key");
          frame.keys.add(key);
          offset = skipWhitespace(text, keyEnd);
          if (text[offset] !== ":") throw new SyntaxError("Invalid JSON object member");
          offset = skipWhitespace(text, offset + 1);
          frame.state = "value";
        }
      } else if (frame.state === "value") {
        frame.state = "comma_or_end";
        beginValue();
      } else if (text[offset] === "}") {
        offset += 1;
        stack.pop();
      } else if (text[offset] === ",") {
        offset += 1;
        frame.state = "key_required";
      } else {
        throw new SyntaxError("Invalid JSON object");
      }
    } else if (frame.state === "value_or_end" || frame.state === "value_required") {
      if (frame.state === "value_or_end" && text[offset] === "]") {
        offset += 1;
        stack.pop();
      } else {
        frame.state = "comma_or_end";
        beginValue();
      }
    } else if (text[offset] === "]") {
      offset += 1;
      stack.pop();
    } else if (text[offset] === ",") {
      offset += 1;
      frame.state = "value_required";
    } else {
      throw new SyntaxError("Invalid JSON array");
    }
  }
  return offset;
}

/** Parse JSON syntax while rejecting ambiguous duplicate object keys. */
export function parseJsonText(text) {
  scanValue(text, 0);
  return JSON.parse(text);
}

/** Parse stored JSON text, returning null for non-text or malformed/ambiguous values. */
export function parseJsonTextOrNull(value) {
  if (typeof value !== "string") return null;
  try { return parseJsonText(value); } catch { return null; }
}

/** Decode UTF-8 strictly while preserving the platform decoder error. */
export function decodeUtf8Bytes(bytes) {
  return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
}

/** Decode UTF-8 bytes strictly, then parse JSON while preserving native errors. */
export function parseJsonBytes(bytes) {
  return parseJsonText(decodeUtf8Bytes(bytes));
}
