import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { BookOpenCheck, Settings2, CornerDownLeft, FilePlus2, Languages, LayoutDashboard, ListChecks, Moon, Search } from "lucide-react";
import { Dialog } from "@/components/ui/Dialog";
import { Kbd } from "@/components/ui/Feedback";
import { RiskBadge } from "@/components/ui/Badge";
import { useReviews } from "@/api/hooks";
import { useI18n } from "@/i18n";
import { useTheme } from "@/lib/theme";
import { cn } from "@/lib/cn";

interface Item {
  id: string;
  group: "pages" | "actions" | "reviews";
  label: string;
  icon: ReactNode;
  run: () => void;
  trailing?: ReactNode;
}

export function CommandPalette({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t, toggleLang } = useI18n();
  const { toggle: toggleTheme } = useTheme();
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const [cursor, setCursor] = useState(0);
  const list = useRef<HTMLDivElement>(null);

  const debounced = useDebounced(q, 180);
  const reviews = useReviews({ q: debounced || undefined, limit: 6, sort: "newest" });

  useEffect(() => {
    if (open) {
      setQ("");
      setCursor(0);
    }
  }, [open]);

  const items = useMemo<Item[]>(() => {
    const go = (to: string) => () => navigate(to);
    const needle = q.trim().toLowerCase();
    const match = (s: string) => !needle || s.toLowerCase().includes(needle);
    const pages: Item[] = [
      { id: "p-dash", group: "pages" as const, label: t("nav.dashboard"), icon: <LayoutDashboard className="size-4" />, run: go("/") },
      { id: "p-new", group: "pages" as const, label: t("nav.new"), icon: <FilePlus2 className="size-4" />, run: go("/new") },
      { id: "p-reviews", group: "pages" as const, label: t("nav.reviews"), icon: <ListChecks className="size-4" />, run: go("/reviews") },
      { id: "p-rules", group: "pages" as const, label: t("nav.rules"), icon: <BookOpenCheck className="size-4" />, run: go("/rules") },
      { id: "p-settings", group: "pages" as const, label: t("nav.settings"), icon: <Settings2 className="size-4" />, run: go("/settings") },
    ].filter((i) => match(i.label));
    const actions: Item[] = [
      { id: "a-theme", group: "actions" as const, label: t("palette.theme"), icon: <Moon className="size-4" />, run: toggleTheme },
      { id: "a-lang", group: "actions" as const, label: t("palette.lang"), icon: <Languages className="size-4" />, run: toggleLang },
    ].filter((i) => match(i.label));
    const found: Item[] = (reviews.data?.items ?? []).map((r) => ({
      id: `r-${r.id}`,
      group: "reviews" as const,
      label: r.title,
      icon: <ListChecks className="size-4" />,
      run: go(`/reviews/${r.id}`),
      trailing: <RiskBadge level={r.risk_level} size="sm" />,
    }));
    return [...pages, ...found, ...actions];
  }, [q, t, navigate, toggleTheme, toggleLang, reviews.data]);

  useEffect(() => setCursor(0), [q]);
  useEffect(() => {
    list.current?.querySelector<HTMLElement>(`[data-index="${cursor}"]`)?.scrollIntoView({ block: "nearest" });
  }, [cursor]);

  const run = (item: Item | undefined) => {
    if (!item) return;
    onClose();
    item.run();
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setCursor((c) => Math.min(items.length - 1, c + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setCursor((c) => Math.max(0, c - 1));
    } else if (e.key === "Enter") {
      e.preventDefault();
      run(items[cursor]);
    }
  };

  const groups: { key: Item["group"]; label: string }[] = [
    { key: "pages", label: t("palette.pages") },
    { key: "reviews", label: t("palette.reviews") },
    { key: "actions", label: t("palette.actions") },
  ];

  return (
    <Dialog open={open} onClose={onClose} hideClose top className="max-w-xl p-0">
      <div onKeyDown={onKeyDown}>
        <div className="flex items-center gap-3 border-b border-line px-5">
          <Search className="size-[18px] text-fg-subtle" aria-hidden />
          <input
            data-autofocus
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder={t("palette.placeholder")}
            className="h-14 flex-1 bg-transparent text-[15px] outline-none placeholder:text-fg-subtle"
            aria-label={t("action.search")}
          />
          <Kbd>Esc</Kbd>
        </div>
        <div ref={list} className="max-h-[52vh] overflow-y-auto p-2">
          {items.length === 0 && <p className="px-4 py-10 text-center text-sm text-fg-muted">{t("palette.empty", { q })}</p>}
          {groups.map((g) => {
            const rows = items.map((it, index) => ({ it, index })).filter((x) => x.it.group === g.key);
            if (!rows.length) return null;
            return (
              <div key={g.key} className="mb-1">
                <div className="px-3 pb-1 pt-2 text-[12px] font-semibold text-fg-subtle">{g.label}</div>
                {rows.map(({ it, index }) => (
                  <button
                    key={it.id}
                    type="button"
                    data-index={index}
                    onMouseMove={() => setCursor(index)}
                    onClick={() => run(it)}
                    className={cn(
                      "flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-start text-sm transition-colors",
                      cursor === index ? "bg-brand/12 text-fg" : "text-fg-muted",
                    )}
                  >
                    <span className={cn("grid size-7 place-items-center rounded-lg border border-line bg-surface-2", cursor === index && "text-brand")}>{it.icon}</span>
                    <span className="flex-1 truncate">{it.label}</span>
                    {it.trailing}
                    {cursor === index && <CornerDownLeft className="size-3.5 text-fg-subtle rtl:-scale-x-100" />}
                  </button>
                ))}
              </div>
            );
          })}
        </div>
        <div className="flex items-center gap-4 border-t border-line bg-surface-2/40 px-5 py-2.5 text-xs text-fg-subtle">
          <span className="flex items-center gap-1.5"><Kbd>↑</Kbd><Kbd>↓</Kbd> {t("palette.hint.nav")}</span>
          <span className="flex items-center gap-1.5"><Kbd>↵</Kbd> {t("palette.hint.open")}</span>
          <span className="flex items-center gap-1.5"><Kbd>Esc</Kbd> {t("palette.hint.close")}</span>
        </div>
      </div>
    </Dialog>
  );
}

function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const id = window.setTimeout(() => setV(value), ms);
    return () => window.clearTimeout(id);
  }, [value, ms]);
  return v;
}
