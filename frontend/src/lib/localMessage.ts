import type { Language } from "@/api/types";

/** The Arabic version of an engine message when the UI is in Arabic and one exists, else the English one. */
export const localMessage = (lang: Language, en: string, ar?: string | null): string => (lang === "ar" && ar ? ar : en);
