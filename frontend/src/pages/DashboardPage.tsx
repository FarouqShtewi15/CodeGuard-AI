import { Link } from "react-router-dom";
import { FilePlus2, FlaskConical } from "lucide-react";
import { useSamples, useStats } from "@/api/hooks";
import type { Stats } from "@/api/types";
import { RISK_LEVELS, SEVERITIES } from "@/api/types";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card, CardHeader } from "@/components/ui/Card";
import { LinkButton, buttonClass } from "@/components/ui/Button";
import { Skeleton, ErrorState } from "@/components/ui/Feedback";
import { CountUp } from "@/components/ui/CountUp";
import { Donut, HBars, Legend, TrendChart } from "@/components/charts/Charts";
import { DemoScenarios, useRunDemo } from "@/components/DemoScenarios";
import { ReviewRow } from "@/components/ReviewRow";
import { Menu } from "@/components/ui/Menu";
import { useI18n } from "@/i18n";
import { RISK, SEV } from "@/lib/styles";
import { cn } from "@/lib/cn";

// -------------------------------------------------------------------------- header
/** Page title with the two ways to start: your own code, or a ready-made scenario. */
function DashHeader({ empty }: { empty: boolean }) {
  const { t } = useI18n();
  const { data: samples } = useSamples();
  const { run, busy } = useRunDemo();
  return (
    <PageHeader
      className="mb-0"
      title={empty ? t("dash.empty.title") : t("nav.dashboard")}
      subtitle={t("dash.hero.body")}
      actions={
        <>
          <Menu
            align="end"
            width="w-80"
            trigger={({ toggle, open }) => (
              <button type="button" onClick={toggle} aria-expanded={open} className={buttonClass("secondary", "md")}>
                <FlaskConical className="size-4" /> {t("dash.hero.demo")}
              </button>
            )}
            items={(samples ?? []).map((s) => ({
              key: s.id, label: busy === s.id ? t("demo.running") : s.title, icon: <FlaskConical className="size-4" />,
              onSelect: () => void run(s.id), disabled: busy !== null,
            }))}
          />
          <LinkButton to="/new" variant="primary" size="md" icon={<FilePlus2 className="size-4" />}>{t("dash.hero.cta")}</LinkButton>
        </>
      }
    />
  );
}

// ------------------------------------------------------------------------- figures
/** One strip of figures, read left to right, instead of a wall of identical tiles. */
function Figures({ stats }: { stats: Stats }) {
  const { t } = useI18n();
  const avg = Math.round(stats.avg_risk);
  const items: { label: string; value: number; tone?: string }[] = [
    { label: t("dash.kpi.reviews"), value: stats.total_reviews },
    { label: t("dash.kpi.avg_risk"), value: avg, tone: avg >= 50 ? "text-high" : undefined },
    { label: t("dash.kpi.introduced"), value: stats.totals.findings_introduced ?? 0, tone: (stats.totals.findings_introduced ?? 0) > 0 ? "text-high" : undefined },
    { label: t("dash.kpi.resolved"), value: stats.totals.findings_resolved ?? 0, tone: (stats.totals.findings_resolved ?? 0) > 0 ? "text-ok" : undefined },
    { label: t("dash.kpi.broken"), value: stats.totals.broken ?? 0, tone: (stats.totals.broken ?? 0) > 0 ? "text-critical" : undefined },
    { label: t("dash.kpi.lines"), value: (stats.totals.lines_added ?? 0) + (stats.totals.lines_removed ?? 0) },
  ];
  return (
    // 1px gaps over the line colour draw the dividers, whatever the column count
    <dl className="card grid grid-cols-2 gap-px overflow-hidden bg-line sm:grid-cols-3 xl:grid-cols-6">
      {items.map((it) => (
        <div key={it.label} className="flex flex-col-reverse justify-end gap-1 bg-surface px-5 py-4">
          <dt className="text-[13px] text-fg-muted">{it.label}</dt>
          <dd className={cn("flex items-center gap-2 font-display text-[34px] font-semibold leading-none tabular", it.tone)}>
            <CountUp value={it.value} />
          </dd>
        </div>
      ))}
    </dl>
  );
}

function RiskSummary({ stats }: { stats: Stats }) {
  const { t } = useI18n();
  const levels = RISK_LEVELS.map((l) => ({ key: l, label: t(`risk.${l}`), value: stats.reviews_by_level[l] ?? 0, color: RISK[l].css }));
  return (
    <Card>
      <CardHeader title={t("dash.chart.levels")} />
      <div className="flex items-center gap-6 px-5 pb-5 pt-4">
        <Donut
          size={140} thickness={14} segments={levels}
          center={<><div className="font-display text-3xl font-semibold tabular"><CountUp value={stats.total_reviews} /></div><div className="text-xs text-fg-muted">{t("dash.kpi.reviews")}</div></>}
        />
        <div className="min-w-0 flex-1"><Legend items={levels} /></div>
      </div>
    </Card>
  );
}

function Charts({ stats }: { stats: Stats }) {
  const { t, lang } = useI18n();
  const sev = SEVERITIES.map((s) => ({ key: s, label: t(`sev.${s}`), value: stats.findings_by_severity[s] ?? 0, color: SEV[s].css }));
  const decisions = (["approved", "changes_requested", "none"] as const).map((d) => ({
    key: d, label: t(`decision.${d}`), value: stats.decisions[d] ?? 0,
    color: d === "approved" ? "var(--ok)" : d === "changes_requested" ? "var(--high)" : "var(--fg-subtle)",
  }));
  return (
    <>
      <Card>
        <CardHeader
          title={t("dash.chart.trend")}
          action={<div className="hidden items-center gap-4 text-xs text-fg-muted sm:flex"><span className="inline-flex items-center gap-1.5"><span className="size-2 rounded-sm bg-brand" />{t("dash.kpi.reviews")}</span><span className="inline-flex items-center gap-1.5"><span className="size-2 rounded-full bg-medium" />{t("dash.kpi.avg_risk")}</span></div>}
        />
        <div className="px-5 pb-4 pt-3"><TrendChart data={stats.trend} reviewsLabel={t("dash.kpi.reviews")} riskLabel={t("dash.kpi.avg_risk")} /></div>
      </Card>
      <div className="grid gap-5 lg:grid-cols-3">
        <Card>
          <CardHeader title={t("dash.chart.severity")} />
          <div className="px-5 pb-5 pt-4"><HBars items={sev} empty={t("dash.chart.empty")} /></div>
        </Card>
        <Card>
          <CardHeader title={t("dash.chart.rules")} />
          <div className="px-5 pb-5 pt-4">
            <HBars
              empty={t("dash.chart.empty")}
              items={stats.top_rules.slice(0, 5).map((r) => ({ key: r.rule_id, label: lang === "ar" ? r.title_ar : r.title, value: r.count, color: SEV[r.severity].css }))}
            />
          </div>
        </Card>
        <Card>
          <CardHeader title={t("dash.chart.decisions")} />
          <div className="px-5 pb-5 pt-4"><HBars items={decisions} empty={t("dash.chart.empty")} /></div>
        </Card>
      </div>
    </>
  );
}

function HowItWorks() {
  const { t } = useI18n();
  const steps = ["1", "2", "3", "4"] as const;
  return (
    <section>
      <h2 className="mb-3 text-[17px] font-semibold">{t("dash.how.title")}</h2>
      <ol className="card grid gap-px overflow-hidden bg-line sm:grid-cols-2 xl:grid-cols-4">
        {steps.map((k) => (
          <li key={k} className="flex gap-3 bg-surface p-5">
            <span className="font-display text-[22px] font-semibold leading-none text-brand tabular">{k}</span>
            <div>
              <h3 className="text-[15px] font-semibold">{t(`dash.how.${k}.title`)}</h3>
              <p className="mt-1 text-[13.5px] leading-relaxed text-fg-muted">{t(`dash.how.${k}.body`)}</p>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}

function DashboardSkeleton() {
  return (
    <div className="grid gap-4">
      <Skeleton className="h-16 w-80" />
      <Skeleton className="h-24 rounded-2xl" />
      <div className="grid gap-4 lg:grid-cols-[1.6fr_1fr]"><Skeleton className="h-72 rounded-2xl" /><Skeleton className="h-72 rounded-2xl" /></div>
    </div>
  );
}

export default function DashboardPage() {
  const { t } = useI18n();
  const { data: stats, isLoading, error, refetch } = useStats();

  if (isLoading) return <DashboardSkeleton />;
  if (error || !stats) return <ErrorState error={error} onRetry={() => void refetch()} />;

  const empty = stats.total_reviews === 0;
  return (
    <div className="grid gap-5">
      <DashHeader empty={empty} />
      {empty ? (
        <>
          <section>
            <p className="mb-3 text-[15px] text-fg-muted">{t("dash.empty.body")}</p>
            <DemoScenarios columns={2} />
          </section>
          <HowItWorks />
        </>
      ) : (
        <>
          <Figures stats={stats} />
          <div className="grid gap-5 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
            <Card>
              <CardHeader
                title={t("dash.recent")}
                action={<Link to="/reviews" className={buttonClass("ghost", "sm")}>{t("dash.recent.all")}</Link>}
              />
              <ul className="p-2.5">{stats.recent.map((r, i) => <ReviewRow key={r.id} review={r} index={i} />)}</ul>
            </Card>
            <RiskSummary stats={stats} />
          </div>
          <Charts stats={stats} />
        </>
      )}
    </div>
  );
}
