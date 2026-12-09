import type { AIProvider } from "@/api/types";
import type { TKey } from "@/i18n";

type T = (key: TKey, vars?: Record<string, string | number>) => string;

/** Label + hint for whichever engine wrote (or will write) the explanations. */
export function providerText(t: T, provider: AIProvider, model: string): { label: string; hint: string; live: boolean } {
  if (provider === "anthropic") return { label: t("ai.claude", { model }), hint: t("ai.claude.hint"), live: true };
  if (provider === "openai") return { label: t("ai.openai", { model }), hint: t("ai.openai.hint"), live: true };
  if (provider === "gemini") return { label: t("ai.gemini", { model }), hint: t("ai.gemini.hint"), live: true };
  return { label: t("ai.offline"), hint: t("ai.offline.hint"), live: false };
}
