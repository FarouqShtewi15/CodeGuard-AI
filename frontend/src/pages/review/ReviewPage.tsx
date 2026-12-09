import { lazy, Suspense, useEffect } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { AnimatePresence, motion } from "motion/react";
import { FileSearch, GitCompareArrows, LayoutDashboard, Network, ShieldAlert } from "lucide-react";
import { ApiError } from "@/api/client";
import { useReview } from "@/api/hooks";
import type { ReviewDetail } from "@/api/types";
import { DecisionPanel } from "@/components/review/DecisionPanel";
import FindingsTab from "@/components/review/FindingsTab";
import OverviewTab from "@/components/review/OverviewTab";
import { ReviewHeader } from "@/components/review/ReviewHeader";
import { LinkButton } from "@/components/ui/Button";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/Feedback";
import { Tabs, type TabItem } from "@/components/ui/Tabs";
import { useI18n } from "@/i18n";
import { cn } from "@/lib/cn";
import { parseReviewLocation, reviewUrl, type ReviewTab } from "@/lib/reviewNav";

// Heavy tabs (diff viewer, graph) are built by their own modules and only load when opened.
const ChangesTab = lazy(() => import("@/components/review/ChangesTab"));
const ImpactTab = lazy(() => import("@/components/review/ImpactTab"));

function TabSkeleton() {
  return (
    <div className="space-y-4" aria-busy="true">
      <Skeleton className="h-12 rounded-2xl" />
      <div className="grid gap-4 lg:grid-cols-[280px_minmax(0,1fr)]">
        <Skeleton className="h-96 rounded-2xl" />
        <Skeleton className="h-96 rounded-2xl" />
      </div>
    </div>
  );
}

function PageSkeleton() {
  return (
    <div aria-busy="true">
      <Skeleton className="mb-3 h-4 w-28" />
      <Skeleton className="mb-3 h-9 w-2/3 max-w-xl" />
      <Skeleton className="mb-6 h-5 w-80 max-w-full" />
      <Skeleton className="mb-6 h-20 rounded-2xl" />
      <Skeleton className="mb-6 h-12" />
      <Skeleton className="h-[360px] rounded-3xl" />
    </div>
  );
}

function Count({ n, danger }: { n: number; danger?: boolean }) {
  if (!n) return null;
  return (
    <span className={cn("tabular rounded-full px-1.5 py-px text-[11px] font-semibold", danger ? "bg-critical/15 text-critical" : "bg-fg/8 text-fg-muted")}>{n}</span>
  );
}

export default function ReviewPage() {
  const { id } = useParams<{ id: string }>();
  const { t } = useI18n();
  const navigate = useNavigate();
  const [sp] = useSearchParams();
  const loc = parseReviewLocation(sp);
  const tab = loc.tab ?? "overview";
  const { data: review, error, isLoading, refetch } = useReview(id);

  useEffect(() => {
    if (review) document.title = `${review.title} · CodeGuard AI`;
    return () => {
      document.title = "CodeGuard AI";
    };
  }, [review?.title]); // eslint-disable-line react-hooks/exhaustive-deps

  if (isLoading) return <PageSkeleton />;

  if (error || !review) {
    if (error instanceof ApiError && error.status === 404) {
      return (
        <div className="mx-auto max-w-xl py-16">
          <EmptyState
            icon={<FileSearch className="size-6" />}
            title={t("review.notfound.title")}
            body={t("review.notfound.body")}
            action={<LinkButton to="/reviews" variant="primary">{t("review.notfound.cta")}</LinkButton>}
          />
        </div>
      );
    }
    return <ErrorState error={error} onRetry={() => refetch()} className="py-24" />;
  }

  return <ReviewView review={review} tab={tab} onTab={(next) => navigate(reviewUrl(review.id, { tab: next }))} />;
}

function ReviewView({ review, tab, onTab }: { review: ReviewDetail; tab: ReviewTab; onTab: (t: ReviewTab) => void }) {
  const { t } = useI18n();
  const items: TabItem<ReviewTab>[] = [
    { value: "overview", label: t("review.tab.overview"), icon: <LayoutDashboard className="size-4" /> },
    { value: "changes", label: t("review.tab.changes"), icon: <GitCompareArrows className="size-4" />, badge: <Count n={review.files_changed} /> },
    { value: "impact", label: t("review.tab.impact"), icon: <Network className="size-4" />, badge: <Count n={review.impacted_count + review.broken_count} danger={review.broken_count > 0} /> },
    { value: "findings", label: t("review.tab.findings"), icon: <ShieldAlert className="size-4" />, badge: <Count n={review.findings_introduced} danger={review.max_severity === "critical" || review.max_severity === "high"} /> },
  ];

  return (
    <div>
      <ReviewHeader review={review} />
      <DecisionPanel review={review} />
      <Tabs items={items} value={tab} onChange={onTab} className="no-print mb-6 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden" />
      <AnimatePresence mode="wait" initial={false}>
        <motion.div
          key={tab}
          initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
          transition={{ duration: 0.12 }}
        >
          <Suspense fallback={<TabSkeleton />}>
            {tab === "overview" && <OverviewTab review={review} />}
            {tab === "changes" && <ChangesTab review={review} />}
            {tab === "impact" && <ImpactTab review={review} />}
            {tab === "findings" && <FindingsTab review={review} />}
          </Suspense>
        </motion.div>
      </AnimatePresence>
    </div>
  );
}
