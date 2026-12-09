import type { Decision, Lifecycle, RiskLevel, Severity, SymbolStatus } from "@/api/types";

// Full class names are spelled out so Tailwind can see them at build time.
export interface Tone {
  text: string;
  bg: string;
  border: string;
  dot: string;
  /** CSS colour for SVG / inline styles */
  css: string;
}

export const SEV: Record<Severity, Tone> = {
  critical: { text: "text-critical", bg: "bg-critical/12", border: "border-critical/30", dot: "bg-critical", css: "var(--critical)" },
  high: { text: "text-high", bg: "bg-high/12", border: "border-high/30", dot: "bg-high", css: "var(--high)" },
  medium: { text: "text-medium", bg: "bg-medium/12", border: "border-medium/30", dot: "bg-medium", css: "var(--medium)" },
  low: { text: "text-low", bg: "bg-low/12", border: "border-low/30", dot: "bg-low", css: "var(--low)" },
  info: { text: "text-info", bg: "bg-info/12", border: "border-info/30", dot: "bg-info", css: "var(--info)" },
};

export const RISK: Record<RiskLevel, Tone> = {
  low: { text: "text-ok", bg: "bg-ok/12", border: "border-ok/30", dot: "bg-ok", css: "var(--ok)" },
  medium: SEV.medium,
  high: SEV.high,
  critical: SEV.critical,
};

export const NEUTRAL: Tone = {
  text: "text-fg-muted", bg: "bg-fg/6", border: "border-line-strong", dot: "bg-fg-subtle", css: "var(--fg-muted)",
};
export const BRAND: Tone = {
  text: "text-brand", bg: "bg-brand/12", border: "border-brand/30", dot: "bg-brand", css: "var(--brand)",
};

export const LIFECYCLE: Record<Lifecycle, Tone> = {
  introduced: SEV.high,
  existing: NEUTRAL,
  resolved: RISK.low,
};

export const DECISION: Record<Decision, Tone> = {
  none: NEUTRAL,
  approved: RISK.low,
  changes_requested: SEV.high,
};

export const SYMBOL_STATUS: Record<SymbolStatus, Tone> = {
  added: RISK.low,
  removed: SEV.critical,
  modified: SEV.medium,
  renamed: SEV.low,
  unchanged: NEUTRAL,
};

export const riskLevelForScore = (score: number): RiskLevel =>
  score >= 75 ? "critical" : score >= 50 ? "high" : score >= 25 ? "medium" : "low";
