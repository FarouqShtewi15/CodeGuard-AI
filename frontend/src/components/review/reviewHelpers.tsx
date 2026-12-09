import { Box, Braces, FileCode2, Hash, type LucideIcon } from "lucide-react";
import type { ReviewDetail } from "@/api/types";
import { reviewUrl } from "@/lib/reviewNav";

export const KIND_ICON: Record<string, LucideIcon> = {
  function: Braces,
  method: Braces,
  class: Box,
  variable: Hash,
  module: FileCode2,
};

/** `app.payments.charge` → `charge`; `app.orders.OrderService.checkout` → `OrderService.checkout`. */
export function shortName(id: string): string {
  if (id.endsWith(".<module>")) return "<module>";
  const parts = id.split(".");
  const last = parts[parts.length - 1] ?? id;
  const prev = parts[parts.length - 2];
  return prev && /^[A-Z]/.test(prev) ? `${prev}.${last}` : last;
}

export function parsePathLine(loc: string): { path: string; line?: number } | null {
  const m = /^(.+?):(\d+)$/.exec(loc.trim());
  if (m) return { path: m[1]!, line: Number(m[2]) };
  return null;
}

export interface ResolvedLocation {
  label: string;
  to?: string;
}

/** Turns an AI-provided location ("path:line" or a symbol) into a label plus, when possible, a diff link. */
export function resolveLocation(loc: string, review: ReviewDetail): ResolvedLocation {
  const pl = parsePathLine(loc);
  if (pl && review.files.some((f) => f.path === pl.path)) {
    return { label: loc, to: reviewUrl(review.id, { tab: "changes", file: pl.path, line: pl.line }) };
  }
  const bare = loc.trim();
  const hit = review.focus.find((f) => f.id === bare || f.id.endsWith(`.${bare}`) || f.name === bare);
  if (hit) return { label: loc, to: reviewUrl(review.id, { tab: "changes", file: hit.file, line: hit.line ?? undefined }) };
  return { label: loc };
}

export function cweUrl(cwe: string): string | null {
  const m = /(\d+)/.exec(cwe);
  return m ? `https://cwe.mitre.org/data/definitions/${m[1]}.html` : null;
}

export function lsRead<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
}

export function lsWrite(key: string, value: unknown): void {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* private mode / quota */
  }
}

export const prefersReducedMotion = () =>
  typeof window !== "undefined" && !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
