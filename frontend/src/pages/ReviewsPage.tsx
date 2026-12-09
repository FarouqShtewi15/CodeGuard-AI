import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { AnimatePresence } from "motion/react";
import { ArrowDownUp, FilePlus2, Inbox, SearchX } from "lucide-react";
import { useDeleteReview, useInfiniteReviews } from "@/api/hooks";
import { RISK_LEVELS, type Decision, type ReviewSummary, type RiskLevel } from "@/api/types";
import { PageHeader } from "@/components/layout/PageHeader";
import { ReviewRow } from "@/components/ReviewRow";
import { Button, LinkButton } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { ConfirmDialog } from "@/components/ui/Dialog";
import { Chip, SearchInput } from "@/components/ui/Field";
import { EmptyState, ErrorState, Skeleton, errorMessage } from "@/components/ui/Feedback";
import { Menu } from "@/components/ui/Menu";
import { useToast } from "@/components/ui/Toast";
import { useI18n } from "@/i18n";
import { RISK } from "@/lib/styles";
import { cn } from "@/lib/cn";

const SORTS = ["newest", "oldest", "risk", "risk_asc"] as const;
type Sort = (typeof SORTS)[number];
const DECISIONS: Decision[] = ["none", "approved", "changes_requested"];

function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const id = window.setTimeout(() => setV(value), ms);
    return () => window.clearTimeout(id);
  }, [value, ms]);
  return v;
}

export default function ReviewsPage() {
  const { t, fmt } = useI18n();
  const toast = useToast();
  const [sp, setSp] = useSearchParams();

  const risk = useMemo(() => (sp.get("risk")?.split(",").filter(Boolean) ?? []) as RiskLevel[], [sp]);
  const decision = useMemo(() => (sp.get("decision")?.split(",").filter(Boolean) ?? []) as Decision[], [sp]);
  const sort = (SORTS.includes(sp.get("sort") as Sort) ? sp.get("sort") : "newest") as Sort;
  const [q, setQ] = useState(sp.get("q") ?? "");
  const dq = useDebounced(q.trim(), 250);

  // keep the URL in sync so filtered views can be bookmarked / shared
  const setParam = (key: string, value: string | string[] | null) => {
    const next = new URLSearchParams(sp);
    const v = Array.isArray(value) ? value.join(",") : value;
    if (v) next.set(key, v);
    else next.delete(key);
    setSp(next, { replace: true });
  };
  useEffect(() => {
    const next = new URLSearchParams(sp);
    if (dq) next.set("q", dq);
    else next.delete("q");
    if (next.toString() !== sp.toString()) setSp(next, { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dq]);

  const query = useInfiniteReviews({ q: dq || undefined, risk, decision, sort });
  const items = useMemo(() => query.data?.pages.flatMap((p) => p.items) ?? [], [query.data]);
  const total = query.data?.pages[0]?.total ?? 0;
  const filtered = !!dq || risk.length > 0 || decision.length > 0;

  const del = useDeleteReview();
  const [toDelete, setToDelete] = useState<ReviewSummary | null>(null);

  const toggle = <T extends string>(list: T[], v: T) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);
  const reset = () => {
    setQ("");
    setSp(new URLSearchParams(), { replace: true });
  };

  return (
    <div>
      <PageHeader
        title={t("reviews.title")}
        subtitle={t("reviews.subtitle")}
        actions={<LinkButton to="/new" variant="primary" className="lg:hidden" icon={<FilePlus2 className="size-4" />}>{t("nav.new")}</LinkButton>}
      />

      <Card className="mb-4 grid gap-3 p-4">
        <div className="flex flex-wrap items-center gap-3">
          <SearchInput value={q} onChange={setQ} placeholder={t("reviews.search")} className="min-w-60 flex-1" />
          <Menu
            trigger={({ toggle: tg, open }) => (
              <Button variant="secondary" onClick={tg} aria-expanded={open} icon={<ArrowDownUp className="size-4" />}>{t(`sort.${sort}`)}</Button>
            )}
            items={SORTS.map((s) => ({ key: s, label: t(`sort.${s}`), active: s === sort, onSelect: () => setParam("sort", s === "newest" ? null : s) }))}
          />
        </div>
        <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold text-fg-subtle">{t("reviews.filter.risk")}</span>
            {RISK_LEVELS.map((l) => (
              <Chip key={l} active={risk.includes(l)} onClick={() => setParam("risk", toggle(risk, l))}>
                <span className="size-2 rounded-full" style={{ background: RISK[l].css }} />{t(`risk.${l}`).replace(/ (risk|خطورة)$/i, "").replace(/^خطورة /, "")}
              </Chip>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold text-fg-subtle">{t("reviews.filter.decision")}</span>
            {DECISIONS.map((d) => (
              <Chip key={d} active={decision.includes(d)} onClick={() => setParam("decision", toggle(decision, d))}>{t(`decision.${d}`)}</Chip>
            ))}
          </div>
          {filtered && <Button variant="ghost" size="sm" onClick={reset}>{t("action.reset")}</Button>}
        </div>
      </Card>

      <Card className="p-2.5">
        {query.isLoading ? (
          <div className="grid gap-2 p-2">{Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-[72px] rounded-2xl" />)}</div>
        ) : query.error ? (
          <ErrorState error={query.error} onRetry={() => void query.refetch()} />
        ) : items.length === 0 ? (
          filtered ? (
            <EmptyState icon={<SearchX className="size-6" />} title={t("reviews.empty.title")} body={t("reviews.empty.body")} action={<Button variant="secondary" onClick={reset}>{t("action.reset")}</Button>} />
          ) : (
            <EmptyState icon={<Inbox className="size-6" />} title={t("reviews.none.title")} body={t("reviews.none.body")} action={<LinkButton to="/new" variant="primary">{t("nav.new")}</LinkButton>} />
          )
        ) : (
          <>
            <ul className={cn("transition-opacity", query.isFetching && !query.isFetchingNextPage && "opacity-70")}>
              <AnimatePresence initial={false}>
                {items.map((r, i) => <ReviewRow key={r.id} review={r} index={i} onDelete={setToDelete} />)}
              </AnimatePresence>
            </ul>
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-4 py-3 text-[13px] text-fg-muted">
              <span>{t("reviews.showing", { shown: fmt.number(items.length), total: fmt.number(total) })}</span>
              {query.hasNextPage && (
                <Button variant="secondary" size="sm" loading={query.isFetchingNextPage} onClick={() => void query.fetchNextPage()}>{t("reviews.load_more")}</Button>
              )}
            </div>
          </>
        )}
      </Card>

      <ConfirmDialog
        open={!!toDelete}
        onClose={() => setToDelete(null)}
        title={t("reviews.delete.title")}
        description={toDelete && t("reviews.delete.body", { title: toDelete.title })}
        confirmLabel={t("action.delete")}
        loading={del.isPending}
        onConfirm={() => {
          if (!toDelete) return;
          del.mutate(toDelete.id, {
            onSuccess: () => {
              toast({ tone: "success", title: t("reviews.deleted") });
              setToDelete(null);
            },
            onError: (e) => toast({ tone: "error", title: t("error.title"), description: errorMessage(e, t) }),
          });
        }}
      />
    </div>
  );
}
