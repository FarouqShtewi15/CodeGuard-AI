import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowDown, Boxes, ArrowRight, ArrowUp, ExternalLink, PackageMinus, PackagePlus, TriangleAlert } from "lucide-react";
import type { ImpactedSymbol, ReviewDetail } from "@/api/types";
import { Badge } from "@/components/ui/Badge";
import { Card, CardHeader } from "@/components/ui/Card";
import { Chip, SearchInput } from "@/components/ui/Field";
import { useI18n } from "@/i18n";
import { cn } from "@/lib/cn";
import { reviewUrl } from "@/lib/reviewNav";
import { NEUTRAL, SEV } from "@/lib/styles";
import { kindIcon, shortId } from "./changeHelpers";
import { InlineText } from "./InlineText";
import { localMessage } from "@/lib/localMessage";

interface Props {
  review: ReviewDetail;
  /** ids present in the graph (so a row can select its node) */
  graphIds: Set<string>;
  selected: string | null;
  onSelect: (id: string) => void;
}

type SortKey = "distance" | "name" | "confidence" | "file";
const CONF_RANK = { high: 3, medium: 2, low: 1 } as const;
const DANGEROUS = new Set(["process", "network", "dynamic_code", "deserialization"]);

export function ImpactLists({ review, graphIds, selected, onSelect }: Props) {
  const { t, td, lang } = useI18n();
  const { impact } = review;
  const hasAny = impact.broken.length + impact.impacted.length + impact.new_dependencies.length + impact.removed_dependencies.length + Object.keys(impact.capabilities_added).length + Object.keys(impact.capabilities_removed).length > 0;
  if (!hasAny) return null;

  const focusGraph = (id: string) => {
    onSelect(id);
    document.getElementById("impact-graph")?.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "center" });
  };

  return (
    <div className="flex flex-col gap-5">
      {impact.broken.length > 0 && (
        <Card className="border-critical/25">
          <CardHeader
            icon={<TriangleAlert className="size-[18px] text-critical" />} title={t("impact.broken.title")} subtitle={t("impact.broken.subtitle")}
            action={<Badge tone={SEV.critical} size="sm">{impact.broken.length}</Badge>}
          />
          <ul className="mt-3 divide-y divide-line px-2 pb-2">
            {impact.broken.map((b, i) => {
              const id = graphIds.has(b.caller) ? b.caller : graphIds.has(b.target) ? b.target : null;
              return (
                <li key={i} className="flex flex-col gap-2 rounded-xl px-3 py-3 transition-colors hover:bg-fg/4 sm:flex-row sm:items-center sm:gap-4">
                  <Badge tone={b.kind === "removed_symbol" ? SEV.critical : SEV.high} size="sm" className="self-start">
                    {t(b.kind === "removed_symbol" ? "impact.broken.removed_symbol" : "impact.broken.signature_mismatch")}
                  </Badge>
                  <div className="min-w-0 flex-1">
                    <p className="flex flex-wrap items-center gap-x-2 gap-y-1 font-mono text-[12.5px]" dir="ltr">
                      <span className="font-semibold text-fg">{shortId(b.caller)}</span>
                      <ArrowRight className="size-3 text-fg-subtle" />
                      <span className="text-critical">{shortId(b.target)}</span>
                    </p>
                    <p className="mt-0.5 text-[13px] text-fg-muted"><InlineText text={localMessage(lang, b.detail, b.detail_ar)} /></p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <Link to={reviewUrl(review.id, { tab: "changes", file: b.caller_file, line: b.line })} className="inline-flex items-center gap-1.5 rounded-lg border border-line-strong bg-surface-2/60 px-2.5 py-1.5 font-mono text-[11.5px] text-fg-muted hover:bg-surface-3 hover:text-fg" dir="ltr">
                      <ExternalLink className="size-3 text-brand" />{b.caller_file}:{b.line}
                    </Link>
                    {id && <button type="button" onClick={() => focusGraph(id)} className="rounded-lg px-2 py-1.5 text-[12px] font-medium text-brand hover:bg-brand/10">{t("impact.list.show_in_graph")}</button>}
                  </div>
                </li>
              );
            })}
          </ul>
        </Card>
      )}

      {impact.impacted.length > 0 && <ImpactedTable review={review} graphIds={graphIds} selected={selected} onFocus={focusGraph} />}

      {(impact.new_dependencies.length + impact.removed_dependencies.length + Object.keys(impact.capabilities_added).length + Object.keys(impact.capabilities_removed).length > 0) && (
        <Card>
          <CardHeader icon={<Boxes className="size-[18px]" />} title={t("impact.deps.title")} subtitle={t("impact.deps.subtitle")} />
          <div className="grid gap-5 p-5 md:grid-cols-2">
            {impact.new_dependencies.length > 0 && <Group icon={<PackagePlus className="size-4 text-ok" />} title={t("impact.deps.new")}>{impact.new_dependencies.map((d) => <code key={d} dir="ltr" className="rounded-md border border-ok/25 bg-ok/8 px-2 py-0.5 font-mono text-[12.5px] text-ok">{d}</code>)}</Group>}
            {impact.removed_dependencies.length > 0 && <Group icon={<PackageMinus className="size-4 text-critical" />} title={t("impact.deps.removed")}>{impact.removed_dependencies.map((d) => <code key={d} dir="ltr" className="rounded-md border border-critical/25 bg-critical/8 px-2 py-0.5 font-mono text-[12.5px] text-critical">{d}</code>)}</Group>}
            {Object.entries(impact.capabilities_added).length > 0 && (
              <div className="md:col-span-2">
                <p className="mb-2 flex items-center gap-2 text-[12px] font-semibold text-fg-subtle"><PackagePlus className="size-4 text-medium" />{t("impact.deps.caps_added")}</p>
                <ul className="flex flex-col gap-2">
                  {Object.entries(impact.capabilities_added).map(([cap, syms]) => (
                    <li key={cap} className="flex flex-wrap items-center gap-2 rounded-xl border border-line bg-surface-2/40 px-3 py-2">
                      <Badge tone={DANGEROUS.has(cap) ? SEV.high : SEV.medium} size="sm">{td(`cap.${cap}`)}</Badge>
                      <span className="text-[12px] text-fg-subtle">{t("impact.deps.in")}</span>
                      {syms.slice(0, 6).map((s) => (
                        <button key={s} type="button" disabled={!graphIds.has(s)} onClick={() => focusGraph(s)} dir="ltr"
                          className="rounded-md bg-fg/7 px-1.5 py-0.5 font-mono text-[12px] text-fg-muted enabled:hover:bg-fg/12 enabled:hover:text-fg">{shortId(s)}</button>
                      ))}
                      {syms.length > 6 && <span className="text-xs text-fg-subtle">+{syms.length - 6}</span>}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {Object.entries(impact.capabilities_removed).length > 0 && (
              <div className="md:col-span-2">
                <p className="mb-2 text-[12px] font-semibold text-fg-subtle">{t("impact.deps.caps_removed")}</p>
                <div className="flex flex-wrap gap-1.5">{Object.keys(impact.capabilities_removed).map((cap) => <Badge key={cap} tone={NEUTRAL} size="sm">{td(`cap.${cap}`)}</Badge>)}</div>
              </div>
            )}
          </div>
        </Card>
      )}
    </div>
  );
}

function Group({ icon, title, children }: { icon: React.ReactNode; title: string; children: React.ReactNode }) {
  return (
    <div>
      <p className="mb-2 flex items-center gap-2 text-[12px] font-semibold text-fg-subtle">{icon}{title}</p>
      <div className="flex flex-wrap gap-1.5">{children}</div>
    </div>
  );
}

// ------------------------------------------------------------------ impacted table

function ImpactedTable({ review, graphIds, selected, onFocus }: { review: ReviewDetail; graphIds: Set<string>; selected: string | null; onFocus: (id: string) => void }) {
  const { t, td } = useI18n();
  const all = review.impact.impacted;
  const [query, setQuery] = useState("");
  const [hops, setHops] = useState<Set<number>>(new Set());
  const [hideChanged, setHideChanged] = useState(false);
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: "distance", dir: 1 });

  const distances = useMemo(() => [...new Set(all.map((i) => i.distance))].sort(), [all]);
  const rows = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const list = all.filter(
      (i) => (hops.size === 0 || hops.has(i.distance)) && (!hideChanged || !i.changed_itself) && (!needle || i.id.toLowerCase().includes(needle) || i.file.toLowerCase().includes(needle)),
    );
    const cmp: Record<SortKey, (a: ImpactedSymbol, b: ImpactedSymbol) => number> = {
      distance: (a, b) => a.distance - b.distance || CONF_RANK[b.confidence] - CONF_RANK[a.confidence],
      name: (a, b) => a.name.localeCompare(b.name),
      confidence: (a, b) => CONF_RANK[a.confidence] - CONF_RANK[b.confidence],
      file: (a, b) => a.file.localeCompare(b.file) || (a.line ?? 0) - (b.line ?? 0),
    };
    return [...list].sort((a, b) => sort.dir * cmp[sort.key](a, b));
  }, [all, query, hops, hideChanged, sort]);

  const header = (key: SortKey, label: string, className?: string) => (
    <button type="button" onClick={() => setSort((s) => (s.key === key ? { key, dir: (-s.dir) as 1 | -1 } : { key, dir: 1 }))}
      className={cn("inline-flex items-center gap-1 text-start text-[12px] font-semibold text-fg-subtle hover:text-fg", sort.key === key && "text-fg", className)}>
      {label}
      {sort.key === key && (sort.dir === 1 ? <ArrowUp className="size-3" /> : <ArrowDown className="size-3" />)}
    </button>
  );

  const reasonText = (i: ImpactedSymbol) => {
    const r = i.reasons[0];
    return r ? td(`impact.reason.${r.code}`, { target: shortId(r.target ?? ""), via: shortId(r.via ?? "") }) : "";
  };

  return (
    <Card>
      <CardHeader
        icon={<ArrowRight className="size-[18px]" />} title={t("impact.table.title")} subtitle={t("impact.table.subtitle")}
        action={<Badge tone={NEUTRAL} size="sm">{rows.length}/{all.length}</Badge>}
      />
      <div className="flex flex-wrap items-center gap-2 px-5 pt-4">
        <SearchInput value={query} onChange={setQuery} placeholder={t("impact.table.search")} className="w-full sm:w-72" />
        {distances.map((d) => (
          <Chip key={d} active={hops.has(d)} onClick={() => setHops((s) => { const n = new Set(s); if (n.has(d)) n.delete(d); else n.add(d); return n; })}>
            {t("impact.node.hops", { count: d })}
          </Chip>
        ))}
        {all.some((i) => i.changed_itself) && <Chip active={hideChanged} onClick={() => setHideChanged((v) => !v)}>{t("impact.table.hide_changed")}</Chip>}
      </div>

      <div className="mt-3 hidden grid-cols-[minmax(0,2.2fr)_5.5rem_6.5rem_8rem_minmax(0,2fr)] gap-3 border-b border-line px-5 pb-2 md:grid">
        {header("name", t("impact.table.symbol"))}
        {header("distance", t("impact.table.distance"))}
        {header("confidence", t("impact.table.confidence"))}
        <span className="text-[12px] font-semibold text-fg-subtle">{t("impact.table.relation")}</span>
        {header("file", t("impact.table.why"))}
      </div>

      {rows.length === 0 ? (
        <p className="px-5 py-10 text-center text-sm text-fg-muted">{t("impact.table.none")}</p>
      ) : (
        <ul className="max-h-[520px] divide-y divide-line overflow-y-auto px-2 pb-2">
          {rows.map((i) => {
            const Icon = kindIcon(i.kind);
            const inGraph = graphIds.has(i.id);
            return (
              <li key={i.id}>
                <div className={cn("group grid items-center gap-x-3 gap-y-1.5 rounded-xl px-3 py-2.5 transition-colors hover:bg-fg/5 md:grid-cols-[minmax(0,2.2fr)_5.5rem_6.5rem_8rem_minmax(0,2fr)]", selected === i.id && "bg-brand/8")}>
                  <button type="button" disabled={!inGraph} onClick={() => onFocus(i.id)} className="flex min-w-0 items-center gap-2.5 text-start enabled:cursor-pointer">
                    <Icon className="size-4 shrink-0 text-fg-subtle" aria-hidden />
                    <span className="min-w-0" dir="ltr">
                      <span className="block truncate font-mono text-[13px] font-semibold">{i.name}</span>
                      <span className="block truncate font-mono text-[11px] text-fg-subtle">{i.file}{i.line ? `:${i.line}` : ""}</span>
                    </span>
                  </button>
                  <span><Badge tone={i.distance === 1 ? SEV.high : SEV.medium} size="sm">{t("impact.node.hops", { count: i.distance })}</Badge></span>
                  <span><Badge tone={i.confidence === "high" ? SEV.low : NEUTRAL} size="sm">{t(`conf.${i.confidence}`)}</Badge></span>
                  <span className="flex flex-wrap items-center gap-1.5 text-[12px] text-fg-muted">
                    {td(`impact.edge.${i.relation}`)}
                    {i.changed_itself && <Badge tone={SEV.medium} size="sm">{t("impact.panel.also_changed")}</Badge>}
                  </span>
                  <span className="flex items-center gap-2 text-[12.5px] text-fg-muted">
                    <span className="min-w-0 flex-1"><InlineText text={reasonText(i)} /></span>
                    <Link to={reviewUrl(review.id, { tab: "changes", file: i.file, line: i.line ?? undefined })} aria-label={t("impact.panel.open_diff")} title={t("impact.panel.open_diff")}
                      className="grid size-7 shrink-0 place-items-center rounded-lg text-fg-subtle hover:bg-fg/8 hover:text-brand">
                      <ExternalLink className="size-3.5" />
                    </Link>
                  </span>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}
