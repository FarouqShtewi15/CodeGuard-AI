import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AnimatePresence, motion } from "motion/react";
import { CheckCheck, ChevronDown, EyeOff, FileCode2, Lightbulb, MessageSquarePlus, Quote, Undo2 } from "lucide-react";
import type { Finding, Rule, Triage } from "@/api/types";
import { Badge, LifecycleBadge, SeverityBadge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { CodeBlock } from "@/components/ui/CodeBlock";
import { Textarea } from "@/components/ui/Field";
import { useI18n } from "@/i18n";
import { cn } from "@/lib/cn";
import { reviewUrl } from "@/lib/reviewNav";
import { BRAND, NEUTRAL, SEV } from "@/lib/styles";
import { cweUrl, shortName } from "./reviewHelpers";
import { localMessage } from "@/lib/localMessage";
import { InlineText } from "./InlineText";

const EVIDENCE = new Set(["untrusted_input", "parameter", "dynamic", "constant", "unsafe_loader"]);
const TRIAGE_TONE = { open: NEUTRAL, acknowledged: BRAND, dismissed: NEUTRAL } as const;

interface Props {
  finding: Finding;
  reviewId: string;
  rule?: Rule;
  focused?: boolean;
  busy?: boolean;
  onTriage: (f: Finding, triage: Triage, note: string | null) => void;
}

export function FindingCard({ finding: f, reviewId, rule, focused, busy, onTriage }: Props) {
  const { t, td, lang } = useI18n();
  const ar = lang === "ar";
  const [fixOpen, setFixOpen] = useState(false);
  const [noteOpen, setNoteOpen] = useState(false);
  const [note, setNote] = useState(f.triage_note ?? "");
  useEffect(() => setNote(f.triage_note ?? ""), [f.triage_note]);

  const muted = f.triage !== "open";
  const title = (ar ? rule?.title_ar : rule?.title) ?? f.title;
  const why = ar ? rule?.description_ar : rule?.description;
  const fix = ar ? rule?.remediation_ar : rule?.remediation;
  const evidence = typeof f.data?.evidence === "string" && EVIDENCE.has(f.data.evidence) ? f.data.evidence : null;
  const cwe = f.cwe ? cweUrl(f.cwe) : null;
  const diffLink = reviewUrl(reviewId, { tab: "changes", file: f.file_path, line: f.line, side: f.lifecycle === "resolved" ? "before" : "after" });

  const apply = (next: Triage) => {
    onTriage(f, next, noteOpen || note.trim() ? note.trim() || null : f.triage_note);
    setNoteOpen(false);
  };

  return (
    <motion.article
      id={`finding-${f.id}`}
      layout="position"
      initial={false}
      animate={{
        opacity: 1,
        y: 0,
        boxShadow: focused
          ? ["0 0 0 0 color-mix(in oklab, var(--brand) 0%, transparent)", "0 0 0 6px color-mix(in oklab, var(--brand) 38%, transparent)", "0 0 0 0 color-mix(in oklab, var(--brand) 0%, transparent)"]
          : undefined,
      }}
      transition={{ duration: focused ? 1.4 : 0.35, repeat: focused ? 1 : 0, ease: [0.22, 1, 0.36, 1] }}
      className={cn("card relative scroll-mt-24 overflow-hidden transition-[opacity,filter] duration-300", muted && "opacity-65 saturate-50 hover:opacity-100 hover:saturate-100")}
    >
      <div className="space-y-3.5 p-4 ps-5 sm:p-5 sm:ps-6">
        {/* header */}
        <div className="flex flex-wrap items-center gap-2">
          <SeverityBadge severity={f.severity} />
          <LifecycleBadge value={f.lifecycle} />
          {f.triage !== "open" && <Badge tone={TRIAGE_TONE[f.triage]} dot>{td(`findings.triage.${f.triage}`)}</Badge>}
          <span className="ms-auto rounded-md border border-line bg-surface-2/70 px-1.5 py-0.5 font-mono text-[11px] text-fg-subtle" dir="ltr">{f.rule_id}</span>
        </div>

        <div>
          <h3 className="font-display text-[17px] font-semibold leading-snug tracking-tight" dir="auto">{title}</h3>
          <p className="mt-1.5 text-[13.5px] leading-relaxed text-fg-muted" dir="auto"><InlineText text={localMessage(lang, f.message, f.message_ar)} /></p>
        </div>

        {/* meta */}
        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          <Link
            to={diffLink}
            title={t("findings.view_diff")}
            className="inline-flex max-w-full items-center gap-1.5 rounded-lg border border-line-strong bg-surface-2/70 px-2 py-1 font-mono text-[11.5px] text-fg-muted transition-colors hover:border-brand/50 hover:text-brand"
            dir="ltr"
          >
            <FileCode2 className="size-3 shrink-0" aria-hidden />
            <span className="truncate">{f.file_path}:{f.line}</span>
          </Link>
          {f.symbol && (
            <Badge tone={NEUTRAL} size="sm"><span className="font-mono" dir="ltr">{t("findings.symbol", { symbol: shortName(f.symbol) })}</span></Badge>
          )}
          {cwe && f.cwe && (
            <a href={cwe} target="_blank" rel="noreferrer noopener" className="inline-flex">
              <Badge tone={NEUTRAL} size="sm" className="transition-colors hover:border-brand/50 hover:text-brand"><span dir="ltr">{f.cwe}</span></Badge>
            </a>
          )}
          <Badge tone={NEUTRAL} size="sm">{td(`conf.${f.confidence}`)}</Badge>
          {evidence && <Badge tone={evidence === "untrusted_input" ? SEV.critical : NEUTRAL} size="sm">{td(`findings.evidence.${evidence}`)}</Badge>}
          {f.in_changed_code && <Badge tone={NEUTRAL} size="sm">{t("findings.in_changed")}</Badge>}
        </div>

        {f.snippet && <CodeBlock code={f.snippet} lineNumbers startLine={f.line} copy={false} />}

        {/* how to fix */}
        {(fix || why) && (
          <div>
            <button
              type="button"
              onClick={() => setFixOpen((o) => !o)}
              aria-expanded={fixOpen}
              className="inline-flex items-center gap-2 rounded-lg py-1 text-[13px] font-medium text-brand transition-colors hover:text-fg"
            >
              <Lightbulb className="size-4" aria-hidden />
              {t("rules.remediation")}
              <ChevronDown className={cn("size-4 transition-transform", fixOpen && "rotate-180")} aria-hidden />
            </button>
            <AnimatePresence initial={false}>
              {fixOpen && (
                <motion.div
                  initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }}
                  transition={{ duration: 0.25, ease: [0.22, 1, 0.36, 1] }} className="overflow-hidden"
                >
                  <div className="space-y-4 pt-3">
                    {why && (
                      <div>
                        <div className="mb-1 text-xs font-semibold text-fg-subtle">{t("rules.why")}</div>
                        <p className="text-[13.5px] leading-relaxed text-fg-muted" dir="auto">{why}</p>
                      </div>
                    )}
                    {fix && (
                      <div>
                        <div className="mb-1 text-xs font-semibold text-fg-subtle">{t("rules.remediation")}</div>
                        <p className="text-[13.5px] leading-relaxed" dir="auto">{fix}</p>
                      </div>
                    )}
                    {rule && (rule.example_bad || rule.example_good) && (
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
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        )}

        {/* triage */}
        {f.lifecycle !== "resolved" && (
          <div className="no-print border-t border-line pt-3.5">
            {f.triage_note && !noteOpen && (
              <div className="mb-3 flex items-start gap-2 rounded-xl bg-fg/5 px-3 py-2 text-[13px] text-fg-muted">
                <Quote className="mt-0.5 size-3.5 shrink-0 text-fg-subtle" aria-hidden />
                <span dir="auto">{f.triage_note}</span>
              </div>
            )}
            <AnimatePresence initial={false}>
              {noteOpen && (
                <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden">
                  <Textarea
                    value={note} onChange={(e) => setNote(e.target.value)} rows={2} maxLength={2000}
                    placeholder={t("findings.note.placeholder")} aria-label={t("findings.note.add")} className="mb-3"
                  />
                </motion.div>
              )}
            </AnimatePresence>
            <div className="flex flex-wrap items-center gap-2">
              {f.triage === "open" ? (
                <>
                  <Button size="sm" variant="secondary" loading={busy} onClick={() => apply("acknowledged")} icon={<CheckCheck className="size-4" />}>
                    {t("findings.action.acknowledge")}
                  </Button>
                  <Button size="sm" variant="ghost" disabled={busy} onClick={() => apply("dismissed")} icon={<EyeOff className="size-4" />}>
                    {t("findings.action.dismiss")}
                  </Button>
                </>
              ) : (
                <Button size="sm" variant="outline" loading={busy} onClick={() => apply("open")} icon={<Undo2 className="size-4 rtl:-scale-x-100" />}>
                  {t("findings.action.reopen")}
                </Button>
              )}
              <Button
                size="sm" variant="ghost" onClick={() => setNoteOpen((o) => !o)} aria-expanded={noteOpen}
                icon={<MessageSquarePlus className="size-4" />} className="ms-auto"
              >
                {t("findings.note.add")}
              </Button>
            </div>
          </div>
        )}
      </div>
    </motion.article>
  );
}
