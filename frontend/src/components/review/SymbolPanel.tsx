import { useEffect, useMemo, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { AlertTriangle, ArrowRight, CornerDownRight, Crosshair, PackageMinus, PackagePlus, TriangleAlert } from "lucide-react";
import type { FileSymbols, SymbolChange } from "@/api/types";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { CodeBlock } from "@/components/ui/CodeBlock";
import { Chip } from "@/components/ui/Field";
import { useI18n } from "@/i18n";
import { cn } from "@/lib/cn";
import { NEUTRAL, SEV, SYMBOL_STATUS } from "@/lib/styles";
import { defString, kindIcon, qualName } from "./changeHelpers";

interface Props {
  symbols: FileSymbols;
  onJump: (change: SymbolChange) => void;
}

const isMeaningful = (c: SymbolChange) => c.status !== "unchanged" && (c.semantic || c.status !== "modified");

export function SymbolPanel({ symbols, onJump }: Props) {
  const { t, fmt } = useI18n();
  const [showCosmetic, setShowCosmetic] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const all = useMemo(() => symbols.changes.filter((c) => c.status !== "unchanged"), [symbols.changes]);
  const meaningful = useMemo(() => all.filter(isMeaningful), [all]);
  const cosmeticCount = all.length - meaningful.length;
  const list = showCosmetic ? all : meaningful;
  const selected = list.find((c) => c.id === selectedId) ?? null;

  // Pick the most interesting symbol first (a breaking signature, else the first one).
  useEffect(() => {
    const first = meaningful.find((c) => c.breaking_signature) ?? meaningful[0] ?? null;
    setSelectedId(first?.id ?? null);
    setShowCosmetic(false);
  }, [symbols.path, meaningful]);

  const hasCallouts = symbols.imports_added.length + symbols.imports_removed.length > 0 || symbols.syntax_error_after || symbols.syntax_error_before;
  if (list.length === 0 && !hasCallouts && cosmeticCount === 0) return null;

  return (
    <section className="card p-4 sm:p-5" aria-label={t("changes.symbols.title")}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="font-display text-[15px] font-semibold tracking-tight">{t("changes.symbols.title")}</h3>
          <p className="mt-0.5 text-[13px] text-fg-muted">{list.length > 0 ? t("changes.symbols.subtitle", { count: meaningful.length }) : t("changes.symbols.none")}</p>
        </div>
        {cosmeticCount > 0 && (
          <Chip active={showCosmetic} onClick={() => setShowCosmetic((v) => !v)} count={cosmeticCount}>
            {t("changes.symbols.show_cosmetic")}
          </Chip>
        )}
      </div>

      {symbols.syntax_error_after && <Callout tone="critical" icon={<AlertTriangle className="size-4" />} title={t("changes.symbols.syntax_after")} body={`${t("changes.symbols.line", { line: symbols.syntax_error_after.line })}: ${symbols.syntax_error_after.message}`} />}
      {symbols.syntax_error_before && <Callout tone="medium" icon={<AlertTriangle className="size-4" />} title={t("changes.symbols.syntax_before")} body={`${t("changes.symbols.line", { line: symbols.syntax_error_before.line })}: ${symbols.syntax_error_before.message}`} />}

      {list.length > 0 && (
        <div className="mt-4 flex flex-wrap gap-2">
          {list.map((c) => {
            const tone = SYMBOL_STATUS[c.status];
            const Icon = kindIcon(c.kind);
            const active = c.id === selectedId;
            return (
              <button
                key={c.id}
                type="button"
                aria-pressed={active}
                onClick={() => {
                  setSelectedId(c.id);
                  onJump(c);
                }}
                className={cn(
                  "group inline-flex max-w-full items-center gap-2 rounded-xl border px-2.5 py-1.5 text-start transition-all",
                  tone.border, active ? cn(tone.bg, "shadow-[0_0_0_1px_currentColor]", tone.text) : "bg-surface-2/50 hover:bg-surface-3",
                )}
              >
                <span className={cn("size-1.5 shrink-0 rounded-full", tone.dot)} aria-hidden />
                <Icon className={cn("size-3.5 shrink-0", tone.text)} aria-hidden />
                <span className="truncate font-mono text-[12.5px] text-fg" dir="ltr">{qualName(c, symbols.module)}</span>
                <span className={cn("text-[11px] font-medium", tone.text)}>{t(`sym.${c.status}`)}</span>
                {c.breaking_signature && <TriangleAlert className="size-3.5 shrink-0 text-critical" aria-label={t("changes.symbols.breaking")} />}
              </button>
            );
          })}
        </div>
      )}

      <AnimatePresence mode="wait" initial={false}>
        {selected && (
          <motion.div
            key={selected.id}
            initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.18 }}
            className="mt-4 rounded-2xl border border-line bg-surface-2/50 p-4"
          >
            <SymbolDetail change={selected} moduleName={symbols.module} onJump={() => onJump(selected)} />
          </motion.div>
        )}
      </AnimatePresence>

      {(symbols.imports_added.length > 0 || symbols.imports_removed.length > 0) && (
        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          <ImportList icon={<PackagePlus className="size-4 text-ok" />} title={t("changes.symbols.imports_added")} items={symbols.imports_added} tone="text-ok" />
          <ImportList icon={<PackageMinus className="size-4 text-critical" />} title={t("changes.symbols.imports_removed")} items={symbols.imports_removed} tone="text-critical" />
        </div>
      )}
      <span className="sr-only">{fmt.number(list.length)}</span>
    </section>
  );
}

function Callout({ tone, icon, title, body }: { tone: "critical" | "medium"; icon: React.ReactNode; title: string; body: string }) {
  const s = SEV[tone];
  return (
    <div className={cn("mt-4 flex items-start gap-3 rounded-xl border px-3.5 py-3", s.bg, s.border)} role="alert">
      <span className={cn("mt-0.5", s.text)}>{icon}</span>
      <div className="min-w-0 text-[13px]">
        <p className={cn("font-medium", s.text)}>{title}</p>
        <p className="mt-0.5 break-words font-mono text-fg-muted" dir="ltr">{body}</p>
      </div>
    </div>
  );
}

function ImportList({ icon, title, items, tone }: { icon: React.ReactNode; title: string; items: string[]; tone: string }) {
  if (items.length === 0) return <div />;
  return (
    <div className="rounded-xl border border-line bg-surface-2/40 p-3">
      <div className="mb-2 flex items-center gap-2 text-[12px] font-semibold text-fg-subtle">{icon}{title}</div>
      <div className="flex flex-wrap gap-1.5" dir="ltr">
        {items.slice(0, 14).map((i) => <code key={i} className={cn("rounded-md bg-fg/6 px-1.5 py-0.5 font-mono text-[12px]", tone)}>{i}</code>)}
        {items.length > 14 && <span className="text-xs text-fg-subtle">+{items.length - 14}</span>}
      </div>
    </div>
  );
}

function SymbolDetail({ change: c, moduleName, onJump }: { change: SymbolChange; moduleName: string; onJump: () => void }) {
  const { t, td, fmt } = useI18n();
  const tone = SYMBOL_STATUS[c.status];
  const Icon = kindIcon(c.kind);
  const sigChanged = c.signature_before !== null && c.signature_after !== null && c.signature_before !== c.signature_after;
  const dcx = c.complexity_before !== null && c.complexity_after !== null ? c.complexity_after - c.complexity_before : null;

  return (
    <div className="flex flex-col gap-3.5">
      <div className="flex flex-wrap items-center gap-2.5">
        <span className={cn("grid size-8 place-items-center rounded-lg border", tone.bg, tone.border, tone.text)}><Icon className="size-4" /></span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="truncate font-mono text-sm font-semibold" dir="ltr">{qualName(c, moduleName)}</span>
            <Badge tone={tone} dot size="sm">{t(`sym.${c.status}`)}</Badge>
            <span className="text-xs text-fg-subtle">{t(`kind.${c.kind}`)}{!c.is_public && ` · ${t("changes.symbols.private")}`}</span>
          </div>
          {c.renamed_from && (
            <p className="mt-0.5 flex items-center gap-1.5 text-xs text-fg-muted" dir="ltr">
              <CornerDownRight className="size-3 rtl:-scale-x-100" /> {t("changes.symbols.renamed_from")} <code className="font-mono text-fg">{c.renamed_from.split(".").slice(-2).join(".")}</code>
            </p>
          )}
        </div>
        <Button variant="secondary" size="sm" onClick={onJump} icon={<Crosshair className="size-3.5" />}>{t("changes.symbols.jump")}</Button>
      </div>

      {c.changes.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {c.changes.map((k) => (
            <Badge key={k} tone={k === "signature" ? SEV.high : k === "cosmetic" || k === "docstring" || k === "annotations" ? NEUTRAL : SEV.medium} size="sm">
              {t(`changes.kind.${k}`)}
            </Badge>
          ))}
        </div>
      )}

      {c.breaking_signature && (
        <div className="flex items-start gap-3 rounded-xl border border-critical/30 bg-critical/10 px-3.5 py-3" role="alert">
          <TriangleAlert className="mt-0.5 size-4 shrink-0 text-critical" />
          <div className="text-[13px]">
            <p className="font-medium text-critical">{t("changes.symbols.breaking")}</p>
            <p className="mt-0.5 text-fg-muted">{t("changes.symbols.breaking_body")}</p>
          </div>
        </div>
      )}

      {sigChanged ? (
        <div className="grid items-stretch gap-2 md:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)]">
          <div><div className="mb-1 text-[12px] font-semibold text-fg-subtle">{t("changes.symbols.before")}</div><CodeBlock code={defString(c, c.signature_before)} tone="bad" copy={false} className="h-[calc(100%-1.5rem)]" /></div>
          <ArrowRight className="hidden size-4 self-center text-fg-subtle md:block rtl:-scale-x-100" aria-hidden />
          <div><div className="mb-1 text-[12px] font-semibold text-fg-subtle">{t("changes.symbols.after")}</div><CodeBlock code={defString(c, c.signature_after)} tone="good" copy={false} className="h-[calc(100%-1.5rem)]" /></div>
        </div>
      ) : (
        (c.signature_after ?? c.signature_before) &&
        c.status !== "modified" && (
          <CodeBlock code={defString(c, c.signature_after ?? c.signature_before)} tone={c.status === "removed" ? "bad" : "good"} copy={false} />
        )
      )}

      <dl className="flex flex-wrap gap-x-8 gap-y-2 text-[13px]">
        {dcx !== null && (
          <div>
            <dt className="text-[12px] font-semibold text-fg-subtle">{t("changes.symbols.complexity")}</dt>
            <dd className="tabular mt-0.5 font-medium">
              {c.complexity_before} → {c.complexity_after}{" "}
              <span className={cn("text-xs", dcx > 0 ? "text-high" : dcx < 0 ? "text-ok" : "text-fg-subtle")}>({dcx > 0 ? "+" : ""}{dcx})</span>
            </dd>
          </div>
        )}
        {c.churn !== null && (
          <div>
            <dt className="text-[12px] font-semibold text-fg-subtle">{t("changes.symbols.rewritten")}</dt>
            <dd className="mt-1 flex items-center gap-2">
              <span className="h-1.5 w-20 overflow-hidden rounded-full bg-fg/10"><span className="block h-full rounded-full brand-gradient" style={{ width: `${Math.round(c.churn * 100)}%` }} /></span>
              <span className="tabular text-xs font-medium">{fmt.percent(c.churn)}</span>
            </dd>
          </div>
        )}
        {(c.loc_before !== null || c.loc_after !== null) && (
          <div>
            <dt className="text-[12px] font-semibold text-fg-subtle">{t("changes.symbols.size")}</dt>
            <dd className="tabular mt-0.5 font-medium">{t("unit.lines", { count: c.loc_after ?? c.loc_before ?? 0 })}</dd>
          </div>
        )}
      </dl>

      {(c.capabilities_added.length > 0 || c.capabilities_removed.length > 0) && (
        <div className="flex flex-wrap items-center gap-1.5">
          {c.capabilities_added.map((cap) => <Badge key={`+${cap}`} tone={SEV.medium} size="sm">+ {td(`cap.${cap}`)}</Badge>)}
          {c.capabilities_removed.map((cap) => <Badge key={`-${cap}`} tone={NEUTRAL} size="sm">− {td(`cap.${cap}`)}</Badge>)}
        </div>
      )}
    </div>
  );
}
