export const SERIES = { engine: "var(--engine)", assignment_rules: "var(--rules)", llm_agent: "var(--llm)" } as const;
export const MAIN = ["assignment_rules", "llm_agent", "engine"] as const;
export const RAMP = ["var(--ramp-0)", "var(--ramp-1)", "var(--ramp-2)", "var(--ramp-3)", "var(--ramp-4)"];
export function rampFor(x: number): string {
  return RAMP[Math.min(RAMP.length - 1, Math.floor(x * RAMP.length))];
}
