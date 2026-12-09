import { useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { AnimatePresence, motion } from "motion/react";
import { FilterX, Layers, SearchX, ShieldCheck } from "lucide-react";
import { useFindings, usePatchFinding, useRules } from "@/api/hooks";
import type { Category, Finding, Lifecycle, ReviewDetail, Severity, Triage } from "@/api/types";
import { SEVERITIES } from "@/api/types";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/Feedback";
import { Chip, SearchInput } from "@/components/ui/Field";
import { Segmented } from "@/components/ui/Tabs";
import { useToast } from "@/components/ui/Toast";
import { useI18n } from "@/i18n";
import { cn } from "@/lib/cn";
import { SEV } from "@/lib/styles";
import { FindingCard } from "./FindingCard";

type LifeFilter = Lifecycle | "all";
const CATEGORIES: Category[] = ["security", "bug", "quality", "change"];
const TRIAGES: Triage[] = ["open", "acknowledged", "dismissed"];
const PAGE = 30;

function toggle<T>(set: Set<T>, v: T): Set<T> {
  const next = new Set(set);
  if (next.has(v)) next.delete(v);
  else next.add(v);
  return next;
}

function FilterRow({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="w-full text-xs font-semibold text-fg-subtle sm:w-20">{label}</span>
      <div className="flex flex-1 flex-wrap items-center gap-1.5">{children}</div>
    </div>
  );
}

export default function FindingsTab({ review }: { review: ReviewDetail }) {
  const { t } = useI18n();
  const toast = useToast();
  const [sp] = useSearchParams();
  const focusId = sp.get("finding");

  const all = useFindings(review.id, {});
  const rulesQ = useRules();
  const patch = usePatchFinding(review.id);
  const rules = useMemo(() => new Map((rulesQ.data ?? []).map((r) => [r.id, r])), [rulesQ.data]);

  const [life, setLife] = useState<LifeFilter>("introduced");
  const [sev, setSev] = useState<Set<Severity>>(new Set());
  const [cat, setCat] = useState<Set<Category>>(new Set());
  const [tri, setTri] = useState<Set<Triage>>(new Set());
  const [query, setQuery] = useState("");
  const [group, setGroup] = useState(false);
  const [limit, setLimit] = useState(PAGE);
  const [pulse, setPulse] = useState<string | null>(null);
  const q = useDeferredValue(query.trim().toLowerCase());

  const items = all.data?.items ?? [];

  // ---- derived: filtering + facet counts (counts reflect the lifecycle + search scope so chips never lie)
  const byLife = useMemo(() => (life === "all" ? items : items.filter((f) => f.lifecycle === life)), [items, life]);
  const searched = useMemo(
    () =>
      q
        ? byLife.filter((f) =>
            [f.title, f.message, f.message_ar ?? "", f.file_path, f.symbol ?? "", f.rule_id, rules.get(f.rule_id)?.title_ar ?? ""].some((s) => s.toLowerCase().includes(q)),
          )
        : byLife,
    [byLife, q, rules],
  );
  const filtered = useMemo(
    () =>
      searched.filter(
        (f) => (!sev.size || sev.has(f.severity)) && (!cat.size || cat.has(f.category)) && (!tri.size || tri.has(f.triage)),
      ),
    [searched, sev, cat, tri],
  );

  const count = <K extends string>(rows: Finding[], pick: (f: Finding) => K) => {
    const out: Partial<Record<K, number>> = {};
    for (const f of rows) out[pick(f)] = (out[pick(f)] ?? 0) + 1;
    return out;
  };
  const lifeCounts = useMemo(() => count(items, (f) => f.lifecycle), [items]);
  const sevCounts = useMemo(() => count(searched, (f) => f.severity), [searched]);
  const catCounts = useMemo(() => count(searched, (f) => f.category), [searched]);
  const triCounts = useMemo(() => count(searched, (f) => f.triage), [searched]);

  const hasFilters = sev.size + cat.size + tri.size > 0 || query !== "";
  const reset = () => {
    setSev(new Set());
    setCat(new Set());
    setTri(new Set());
    setQuery("");
  };
  useEffect(() => setLimit(PAGE), [life, sev, cat, tri, q, group]);

  // ---- deep link: ?finding=<id> → show it, scroll to it, pulse it
  const handled = useRef<string | null>(null);
  useEffect(() => {
    if (!focusId || !all.data || handled.current === focusId) return;
    const idx = all.data.items.findIndex((f) => f.id === focusId);
    if (idx < 0) return;
    const target = all.data.items[idx]!;
    setLife(target.lifecycle);
    setSev(new Set());
    setCat(new Set());
    setTri(new Set());
    setQuery("");
    setGroup(false);
    setLimit(Math.max(PAGE, idx + 5));
    let off = 0;
    // Marked as handled only once the scroll fires: React StrictMode runs effects twice in dev and the
    // first run's timers are cancelled by its cleanup.
    const go = window.setTimeout(() => {
      handled.current = focusId;
      document.getElementById(`finding-${focusId}`)?.scrollIntoView({ block: "center", behavior: "instant" });
      setPulse(focusId);
      off = window.setTimeout(() => setPulse(null), 2200);
    }, 400);
    return () => {
      window.clearTimeout(go);
      window.clearTimeout(off);
    };
  }, [focusId, all.data]);

  const onTriage = (f: Finding, triage: Triage, note: string | null) =>
    patch.mutate(
      { id: f.id, triage, note },
      {
        onSuccess: () => toast({ tone: "success", title: t(`findings.updated.${triage}`) }),
        onError: () => toast({ tone: "error", title: t("findings.update_failed") }),
      },
    );

  const visible = filtered.slice(0, limit);
  const groups = useMemo(() => {
    if (!group) return null;
    const m = new Map<string, Finding[]>();
    for (const f of visible) m.set(f.file_path, [...(m.get(f.file_path) ?? []), f]);
    return [...m.entries()];
  }, [group, visible]);

  const lifeItems = [
    { value: "introduced" as const, label: t("life.introduced"), badge: <span className="tabular rounded-full bg-fg/8 px-1.5 text-[11px]">{lifeCounts.introduced ?? 0}</span> },
    { value: "existing" as const, label: t("life.existing"), badge: <span className="tabular rounded-full bg-fg/8 px-1.5 text-[11px]">{lifeCounts.existing ?? 0}</span> },
    { value: "resolved" as const, label: t("life.resolved"), badge: <span className="tabular rounded-full bg-fg/8 px-1.5 text-[11px]">{lifeCounts.resolved ?? 0}</span> },
    { value: "all" as const, label: t("findings.all"), badge: <span className="tabular rounded-full bg-fg/8 px-1.5 text-[11px]">{items.length}</span> },
  ];

  const renderCard = (f: Finding) => (
    <FindingCard
      key={f.id}
      finding={f}
      reviewId={review.id}
      rule={rules.get(f.rule_id)}
      focused={pulse === f.id}
      busy={patch.isPending && patch.variables?.id === f.id}
      onTriage={onTriage}
    />
  );

  // ---- states
  if (all.isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-36 rounded-2xl" />
        {[0, 1, 2].map((i) => <Skeleton key={i} className="h-52 rounded-2xl" />)}
      </div>
    );
  }
  if (all.isError) return <ErrorState error={all.error} onRetry={() => all.refetch()} />;

  return (
    <div className="space-y-5">
      {/* filter bar */}
      <Card className="space-y-4 p-4 sm:p-5">
        <div className="flex flex-wrap items-center gap-3">
          <Segmented ariaLabel={t("review.tab.findings")} items={lifeItems} value={life} onChange={setLife} />
          <SearchInput value={query} onChange={setQuery} placeholder={t("findings.search")} className="min-w-[200px] flex-1 sm:max-w-sm sm:ms-auto" />
          <Chip active={group} onClick={() => setGroup((g) => !g)}>
            <Layers className="size-3.5" aria-hidden />
            {t("findings.group")}
          </Chip>
        </div>

        <div className="space-y-3 border-t border-line pt-4">
          <FilterRow label={t("findings.filter.severity")}>
            {SEVERITIES.filter((s) => (sevCounts[s] ?? 0) > 0 || sev.has(s)).map((s) => (
              <Chip key={s} active={sev.has(s)} onClick={() => setSev((v) => toggle(v, s))} count={sevCounts[s] ?? 0}>
                <span className={cn("size-2 rounded-full", SEV[s].dot)} aria-hidden />
                {t(`sev.${s}`)}
              </Chip>
            ))}
            {SEVERITIES.every((s) => (sevCounts[s] ?? 0) === 0 && !sev.has(s)) && <span className="text-[13px] text-fg-subtle">{t("dash")}</span>}
          </FilterRow>
          <FilterRow label={t("findings.filter.category")}>
            {CATEGORIES.filter((c) => (catCounts[c] ?? 0) > 0 || cat.has(c)).map((c) => (
              <Chip key={c} active={cat.has(c)} onClick={() => setCat((v) => toggle(v, c))} count={catCounts[c] ?? 0}>
                {t(`cat.${c}`)}
              </Chip>
            ))}
            {CATEGORIES.every((c) => (catCounts[c] ?? 0) === 0 && !cat.has(c)) && <span className="text-[13px] text-fg-subtle">{t("dash")}</span>}
          </FilterRow>
          <FilterRow label={t("findings.filter.triage")}>
            {TRIAGES.map((x) => (
              <Chip key={x} active={tri.has(x)} onClick={() => setTri((v) => toggle(v, x))} count={triCounts[x] ?? 0}>
                {t(`findings.triage.${x}`)}
              </Chip>
            ))}
          </FilterRow>
        </div>

        <div className="flex items-center justify-between gap-3 border-t border-line pt-3 text-[13px] text-fg-muted">
          <span aria-live="polite">{t("findings.showing", { shown: Math.min(limit, filtered.length), total: filtered.length })}</span>
          {hasFilters && (
            <Button size="sm" variant="ghost" onClick={reset} icon={<FilterX className="size-4" />}>{t("action.reset")}</Button>
          )}
        </div>
      </Card>

      {/* results */}
      {items.length === 0 ? (
        <Card>
          <EmptyState icon={<ShieldCheck className="size-6" />} title={t("findings.empty.none.title")} body={t("findings.empty.none.body")} />
        </Card>
      ) : filtered.length === 0 ? (
        <Card>
          {life === "introduced" && !hasFilters ? (
            <EmptyState
              icon={<ShieldCheck className="size-6" />}
              title={t("findings.empty.clean.title")}
              body={t("findings.empty.clean.body")}
              action={items.length > 0 ? <Button variant="secondary" onClick={() => setLife("all")}>{t("findings.show_other")}</Button> : undefined}
            />
          ) : (
            <EmptyState
              icon={<SearchX className="size-6" />}
              title={t("findings.empty.filtered.title")}
              body={t("findings.empty.filtered.body")}
              action={hasFilters ? <Button variant="secondary" onClick={reset}>{t("action.reset")}</Button> : undefined}
            />
          )}
        </Card>
      ) : groups ? (
        <div className="space-y-7">
          {groups.map(([file, rows]) => (
            <section key={file}>
              <h3 className="mb-3 flex items-center gap-2.5 text-[13px]" dir="ltr">
                <span className="truncate font-mono font-medium text-fg">{file}</span>
                <span className="tabular rounded-full bg-fg/8 px-2 py-0.5 text-[11px] text-fg-muted">{rows.length}</span>
              </h3>
              <div className="space-y-4">
                <AnimatePresence initial={false}>{rows.map(renderCard)}</AnimatePresence>
              </div>
            </section>
          ))}
        </div>
      ) : (
        <div className="space-y-4">
          <AnimatePresence initial={false}>{visible.map(renderCard)}</AnimatePresence>
        </div>
      )}

      {filtered.length > limit && (
        <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="flex justify-center pt-1">
          <Button variant="secondary" onClick={() => setLimit((l) => l + PAGE)}>
            {t("action.show_more")} · {t("findings.more", { count: filtered.length - limit })}
          </Button>
        </motion.div>
      )}
    </div>
  );
}
