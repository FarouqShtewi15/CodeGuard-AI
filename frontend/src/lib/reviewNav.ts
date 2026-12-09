/**
 * Cross-tab navigation inside a review. The review page is one route (`/reviews/:id`); everything else
 * lives in the query string so any view can be linked to, shared and restored on reload:
 *
 *   tab      overview | changes | impact | findings
 *   file     path of the file selected in the Changes tab
 *   line     1-based line in the *after* file to scroll to / highlight (Changes tab)
 *   side     "before" | "after" — which side `line` refers to (default "after")
 *   node     symbol id selected in the Impact tab
 *   finding  finding id to focus in the Findings tab
 */
export type ReviewTab = "overview" | "changes" | "impact" | "findings";
export const REVIEW_TABS: ReviewTab[] = ["overview", "changes", "impact", "findings"];

export interface ReviewLocation {
  tab?: ReviewTab;
  file?: string;
  line?: number;
  side?: "before" | "after";
  node?: string;
  finding?: string;
}

export function reviewUrl(reviewId: string, loc: ReviewLocation = {}): string {
  const sp = new URLSearchParams();
  if (loc.tab && loc.tab !== "overview") sp.set("tab", loc.tab);
  if (loc.file) sp.set("file", loc.file);
  if (loc.line) sp.set("line", String(loc.line));
  if (loc.side && loc.side !== "after") sp.set("side", loc.side);
  if (loc.node) sp.set("node", loc.node);
  if (loc.finding) sp.set("finding", loc.finding);
  const qs = sp.toString();
  return `/reviews/${reviewId}${qs ? `?${qs}` : ""}`;
}

export function parseReviewLocation(sp: URLSearchParams): ReviewLocation {
  const tab = sp.get("tab") as ReviewTab | null;
  const line = Number(sp.get("line"));
  return {
    tab: tab && REVIEW_TABS.includes(tab) ? tab : "overview",
    file: sp.get("file") ?? undefined,
    line: Number.isFinite(line) && line > 0 ? line : undefined,
    side: sp.get("side") === "before" ? "before" : "after",
    node: sp.get("node") ?? undefined,
    finding: sp.get("finding") ?? undefined,
  };
}
