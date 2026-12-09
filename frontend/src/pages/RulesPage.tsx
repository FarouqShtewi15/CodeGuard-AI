import { useEffect, useMemo, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { ChevronDown, GitCompareArrows, SearchX } from "lucide-react";
import { useRules } from "@/api/hooks";
import { SEVERITIES, type Category, type Rule, type Severity } from "@/api/types";
import { PageHeader } from "@/components/layout/PageHeader";
import { Badge, SeverityBadge } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import { CodeBlock } from "@/components/ui/CodeBlock";
import { Chip, SearchInput } from "@/components/ui/Field";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/Feedback";
import { Button } from "@/components/ui/Button";
import { useI18n } from "@/i18n";
import { BRAND, NEUTRAL, SEV, type Tone } from "@/lib/styles";
import { cn } from "@/lib/cn";

const CATEGORIES: Category[] = ["security", "bug", "quality", "change"];
const CAT_TONE: Record<Category, Tone> = { security: SEV.critical, bug: SEV.high, quality: SEV.low, change: BRAND };

function RuleCard({ rule, open, onToggle, index }: { rule: Rule; open: boolean; onToggle: () => void; index: number }) {
  const { t, lang } = useI18n();
  const ar = lang === "ar";
  const diffAware = rule.tags.includes("diff-aware");
  return (
    <motion.article
      id={rule.id}
      initial={false} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(index, 10) * 0.03, duration: 0.4 }}
      className={cn("card scroll-mt-24 overflow-hidden transition-colors", open && "border-brand/40")}
    >
      <button type="button" onClick={onToggle} aria-expanded={open} className="flex w-full items-start gap-4 p-5 text-start">
        <div className="min-w-0 flex-1">
          <div className="mb-1.5 flex flex-wrap items-center gap-2">
            <span className="font-mono text-xs font-semibold text-fg-subtle" dir="ltr">{rule.id}</span>
            <SeverityBadge severity={rule.severity} size="sm" />
            <Badge tone={CAT_TONE[rule.category]} size="sm">{t(`cat.${rule.category}`)}</Badge>
            {rule.cwe && <Badge tone={NEUTRAL} size="sm"><span dir="ltr">{rule.cwe}</span></Badge>}
            {diffAware && <Badge tone={BRAND} size="sm"><GitCompareArrows className="size-3" />{t("rules.diff_aware")}</Badge>}
          </div>
          <h3 className="font-display text-[16.5px] font-semibold leading-snug tracking-tight">{ar ? rule.title_ar : rule.title}</h3>
          <p className="mt-1.5 text-[14px] leading-relaxed text-fg-muted">{ar ? rule.description_ar : rule.description}</p>
        </div>
        <ChevronDown className={cn("mt-1 size-5 shrink-0 text-fg-subtle transition-transform duration-300", open && "rotate-180 text-brand")} />
      </button>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }} className="overflow-hidden">
            <div className="grid gap-4 border-t border-line px-5 pb-5 pt-4">
              <div>
                <div className="mb-1.5 text-xs font-semibold text-brand">{t("rules.remediation")}</div>
                <p className="text-[14px] leading-relaxed">{ar ? rule.remediation_ar : rule.remediation}</p>
              </div>
              {(rule.example_bad || rule.example_good) && (
                <div className="grid gap-3 md:grid-cols-2">
                  {rule.example_bad && (
                    <div>
                      <div className="mb-1.5 text-xs font-semibold text-critical">{t("rules.bad")}</div>
                      <CodeBlock code={rule.example_bad} tone="bad" copy={false} />
                    </div>
                  )}
                  {rule.example_good && (
                    <div>
                      <div className="mb-1.5 text-xs font-semibold text-ok">{t("rules.good")}</div>
                      <CodeBlock code={rule.example_good} tone="good" copy={false} />
                    </div>
                  )}
                </div>
              )}
              {rule.cwe && (
                <a
                  href={`https://cwe.mitre.org/data/definitions/${rule.cwe.replace(/\D/g, "")}.html`}
                  target="_blank" rel="noreferrer noopener"
                  className="w-fit text-[13px] text-brand underline-offset-4 hover:underline"
                  dir="ltr"
                >
                  {rule.cwe} ↗
                </a>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.article>
  );
}

export default function RulesPage() {
  const { t, lang } = useI18n();
  const { data, isLoading, error, refetch } = useRules();
  const [q, setQ] = useState("");
  const [cat, setCat] = useState<Category | "all">("all");
  const [sev, setSev] = useState<Severity | "all">("all");
  const [open, setOpen] = useState<Set<string>>(new Set());

  // deep link: /rules#CG-S003 opens and scrolls to the rule
  useEffect(() => {
    const id = window.location.hash.slice(1);
    if (!id || !data) return;
    setOpen((s) => new Set(s).add(id));
    requestAnimationFrame(() => document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "center" }));
  }, [data]);

  const filtered = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return (data ?? []).filter((r) => {
      if (cat !== "all" && r.category !== cat) return false;
      if (sev !== "all" && r.severity !== sev) return false;
      if (!needle) return true;
      const hay = [r.id, r.title, r.description, r.title_ar, r.description_ar, r.cwe ?? "", ...r.tags].join(" ").toLowerCase();
      return hay.includes(needle);
    });
  }, [data, q, cat, sev]);

  const countBy = (c: Category) => (data ?? []).filter((r) => r.category === c).length;

  return (
    <div>
      <PageHeader title={t("rules.title")} subtitle={data ? t("rules.subtitle", { count: data.length }) : undefined} />
      <Card className="mb-5 grid gap-3 p-4">
        <SearchInput value={q} onChange={setQ} placeholder={t("rules.search")} />
        <div className="flex flex-wrap items-center gap-2">
          <Chip active={cat === "all"} onClick={() => setCat("all")} count={data?.length}>{t("rules.all")}</Chip>
          {CATEGORIES.map((c) => <Chip key={c} active={cat === c} onClick={() => setCat(cat === c ? "all" : c)} count={countBy(c)}>{t(`cat.${c}`)}</Chip>)}
          <span className="mx-1 hidden h-5 w-px bg-line-strong sm:block" />
          {SEVERITIES.map((s) => (
            <Chip key={s} active={sev === s} onClick={() => setSev(sev === s ? "all" : s)}>
              <span className="size-2 rounded-full" style={{ background: SEV[s].css }} />{t(`sev.${s}`)}
            </Chip>
          ))}
        </div>
      </Card>

      {isLoading ? (
        <div className="grid gap-4 lg:grid-cols-2">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-36 rounded-2xl" />)}</div>
      ) : error ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : filtered.length === 0 ? (
        <Card><EmptyState icon={<SearchX className="size-6" />} title={t("rules.empty")} action={<Button variant="secondary" onClick={() => { setQ(""); setCat("all"); setSev("all"); }}>{t("action.reset")}</Button>} /></Card>
      ) : (
        <div className="grid items-start gap-4 lg:grid-cols-2" key={lang}>
          {filtered.map((r, i) => (
            <RuleCard
              key={r.id} rule={r} index={i} open={open.has(r.id)}
              onToggle={() => setOpen((s) => { const n = new Set(s); if (n.has(r.id)) n.delete(r.id); else n.add(r.id); return n; })}
            />
          ))}
        </div>
      )}
    </div>
  );
}
