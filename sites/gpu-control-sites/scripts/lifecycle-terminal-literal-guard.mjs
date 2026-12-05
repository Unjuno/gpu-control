const TRIVIA = String.raw`(?:\s|\/\*[\s\S]*?\*\/|\/\/[^\r\n]*(?:\r?\n|$))*`;

function stateListPatterns(expectedStates) {
  const statePattern = `["'](?:${expectedStates.join("|")})["']`;
  const sequence = expectedStates.map(() => statePattern).join(`${TRIVIA},${TRIVIA}`);
  return [
    new RegExp(String.raw`\[${TRIVIA}${sequence}${TRIVIA}(?:,${TRIVIA})?\]`, "g"),
    new RegExp(String.raw`\bIN${TRIVIA}\(${TRIVIA}${sequence}${TRIVIA}\)`, "gi"),
  ];
}

export function hasDuplicateStateSetLiteral(source, expectedStates) {
  if (typeof source !== "string" || !Array.isArray(expectedStates) || expectedStates.length < 2 ||
      expectedStates.some((state) => typeof state !== "string")) return false;
  const statePattern = new RegExp(`["'](${expectedStates.join("|")})["']`, "g");
  const matches = stateListPatterns(expectedStates).flatMap((pattern) => [...source.matchAll(pattern)]);
  return matches.some((match) => {
    const states = [...match[0].matchAll(statePattern)].map((item) => item[1]);
    return states.length === expectedStates.length && new Set(states).size === expectedStates.length &&
      expectedStates.every((state) => states.includes(state));
  });
}

export function hasDuplicateProviderTerminalStateSet(source) {
  return hasDuplicateStateSetLiteral(source, ["succeeded", "failed", "cancelled"]);
}

export function hasDuplicatePublicTerminalStateSet(source) {
  return hasDuplicateStateSetLiteral(source, ["succeeded", "failed", "cancelled", "expired"]);
}
