const TRIVIA = String.raw`(?:\s|\/\*[\s\S]*?\*\/|\/\/[^\r\n]*(?:\r?\n|$))*`;
const STATE = String.raw`["'](?:succeeded|failed|cancelled)["']`;
const TERMINAL_TRIPLET = `${STATE}${TRIVIA},${TRIVIA}${STATE}${TRIVIA},${TRIVIA}${STATE}`;
const PROVIDER_TERMINAL_ARRAY = new RegExp(String.raw`\[${TRIVIA}${TERMINAL_TRIPLET}${TRIVIA}(?:,${TRIVIA})?\]`, "g");
const PROVIDER_TERMINAL_SQL_IN = new RegExp(String.raw`\bIN${TRIVIA}\(${TRIVIA}${TERMINAL_TRIPLET}${TRIVIA}\)`, "gi");

export function hasDuplicateProviderTerminalStateSet(source) {
  if (typeof source !== "string") return false;
  const matches = [...source.matchAll(PROVIDER_TERMINAL_ARRAY), ...source.matchAll(PROVIDER_TERMINAL_SQL_IN)];
  for (const match of matches) {
    const states = [...match[0].matchAll(/["'](succeeded|failed|cancelled)["']/g)].map((item) => item[1]);
    if (states.length === 3 && new Set(states).size === 3) return true;
  }
  return false;
}
