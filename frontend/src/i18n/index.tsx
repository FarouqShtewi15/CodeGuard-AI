import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import type { Language } from "@/api/types";
import { common as enCommon } from "./en/common";
import { app as enApp } from "./en/app";
import { review as enReview } from "./en/review";
import { changes as enChanges } from "./en/changes";
import type { Plural, Value } from "./types";

const en = { ...enCommon, ...enApp, ...enReview, ...enChanges };

export type TKey = keyof typeof en;
type Vars = Record<string, string | number>;
type Dict = Record<string, Value>;

// English is bundled (it is also the fallback); Arabic is fetched the first time it is needed.
const DICTS: Partial<Record<Language, Dict>> & { en: Dict } = { en: en as unknown as Dict };

/** Make sure a language's dictionary is loaded. Call (and await) before switching to it. */
export async function loadLanguage(lang: Language): Promise<void> {
  if (lang === "ar" && !DICTS.ar) DICTS.ar = (await import("./ar")).ar as unknown as Dict;
}
const LOCALES: Record<Language, string> = { en: "en-US", ar: "ar-u-nu-latn" };
const STORAGE_KEY = "cg.lang";

export function readStoredLanguage(): Language {
  try {
    return localStorage.getItem(STORAGE_KEY) === "ar" ? "ar" : "en";
  } catch {
    return "en";
  }
}

function interpolate(s: string, vars?: Vars): string {
  if (!vars) return s;
  return s.replace(/\{(\w+)\}/g, (m, k: string) => (k in vars ? String(vars[k]) : m));
}

/** Pure translation function (also used by tests). */
export function translate(lang: Language, key: string, vars?: Vars): string {
  const raw = DICTS[lang]?.[key] ?? DICTS.en[key];
  if (raw === undefined) return key;
  if (typeof raw === "string") return interpolate(raw, vars);
  const count = Number(vars?.count ?? 0);
  const form = new Intl.PluralRules(LOCALES[lang]).select(count);
  const plural = raw as Plural;
  return interpolate(plural[form] ?? plural.other, vars);
}

export interface Formatters {
  number: (n: number, opts?: Intl.NumberFormatOptions) => string;
  percent: (n: number) => string;
  date: (iso: string, opts?: Intl.DateTimeFormatOptions) => string;
  dateTime: (iso: string) => string;
  relative: (iso: string) => string;
  bytes: (n: number) => string;
  list: (items: string[]) => string;
}

function makeFormatters(lang: Language): Formatters {
  const loc = LOCALES[lang];
  const rtf = new Intl.RelativeTimeFormat(loc, { numeric: "auto" });
  return {
    number: (n, opts) => new Intl.NumberFormat(loc, opts).format(n),
    percent: (n) => new Intl.NumberFormat(loc, { style: "percent", maximumFractionDigits: 0 }).format(n),
    date: (iso, opts) => new Intl.DateTimeFormat(loc, opts ?? { month: "short", day: "numeric" }).format(new Date(iso)),
    dateTime: (iso) => new Intl.DateTimeFormat(loc, { dateStyle: "medium", timeStyle: "short" }).format(new Date(iso)),
    relative: (iso) => {
      const diff = (new Date(iso).getTime() - Date.now()) / 1000;
      const abs = Math.abs(diff);
      if (abs < 45) return rtf.format(0, "second");
      const units: [Intl.RelativeTimeFormatUnit, number][] = [["minute", 60], ["hour", 3600], ["day", 86400], ["week", 604800], ["month", 2_592_000], ["year", 31_536_000]];
      let unit: Intl.RelativeTimeFormatUnit = "minute";
      let size = 60;
      for (const [u, s] of units) {
        if (abs >= s) {
          unit = u;
          size = s;
        }
      }
      return rtf.format(Math.round(diff / size), unit);
    },
    bytes: (n) => {
      if (n < 1024) return `${n} B`;
      if (n < 1024 * 1024) return `${(n / 1024).toFixed(n < 10_240 ? 1 : 0)} KB`;
      return `${(n / 1024 / 1024).toFixed(1)} MB`;
    },
    list: (items) => new Intl.ListFormat(loc, { style: "long", type: "conjunction" }).format(items),
  };
}

interface I18nValue {
  lang: Language;
  dir: "ltr" | "rtl";
  isRtl: boolean;
  setLang: (l: Language) => void;
  toggleLang: () => void;
  t: (key: TKey, vars?: Vars) => string;
  /** Translate a key built at runtime (e.g. `sev.${severity}`); falls back to the key itself. */
  td: (key: string, vars?: Vars) => string;
  fmt: Formatters;
}

const Ctx = createContext<I18nValue | null>(null);

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Language>(readStoredLanguage);

  useEffect(() => {
    const el = document.documentElement;
    el.setAttribute("lang", lang);
    el.setAttribute("dir", lang === "ar" ? "rtl" : "ltr");
    try {
      localStorage.setItem(STORAGE_KEY, lang);
    } catch {
      /* private mode */
    }
  }, [lang]);

  const setLang = useCallback((l: Language) => {
    void loadLanguage(l).then(() => setLangState(l));
  }, []);
  const value = useMemo<I18nValue>(() => {
    const tr = (key: string, vars?: Vars) => translate(lang, key, vars);
    return {
      lang,
      dir: lang === "ar" ? "rtl" : "ltr",
      isRtl: lang === "ar",
      setLang,
      toggleLang: () => setLang(lang === "ar" ? "en" : "ar"),
      t: tr as I18nValue["t"],
      td: tr,
      fmt: makeFormatters(lang),
    };
  }, [lang, setLang]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useI18n(): I18nValue {
  const v = useContext(Ctx);
  if (!v) throw new Error("useI18n must be used inside <I18nProvider>");
  return v;
}
