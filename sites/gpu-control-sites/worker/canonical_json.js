/** Serialize JSON-compatible values with recursively sorted object keys. */
function compareUnicodeCodePoints(left, right) {
  let leftOffset = 0;
  let rightOffset = 0;
  while (leftOffset < left.length && rightOffset < right.length) {
    const leftPoint = left.codePointAt(leftOffset);
    const rightPoint = right.codePointAt(rightOffset);
    if (leftPoint !== rightPoint) return leftPoint - rightPoint;
    leftOffset += leftPoint > 0xffff ? 2 : 1;
    rightOffset += rightPoint > 0xffff ? 2 : 1;
  }
  if (leftOffset === left.length) return rightOffset === right.length ? 0 : -1;
  return 1;
}

export function canonicalJson(value, errorCode = "CANONICAL_JSON_INVALID") {
  if (Array.isArray(value)) return `[${value.map((item) => canonicalJson(item, errorCode)).join(",")}]`;
  if (value && typeof value === "object") {
    return `{${Object.keys(value).sort(compareUnicodeCodePoints).map((key) =>
      `${JSON.stringify(key)}:${canonicalJson(value[key], errorCode)}`).join(",")}}`;
  }
  if (typeof value === "number" && !Number.isFinite(value)) throw new Error(errorCode);
  return JSON.stringify(value);
}
