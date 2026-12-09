import { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { AlertTriangle, ChevronDown, Eye, EyeOff } from "lucide-react";
import type { FileSummary } from "@/api/types";
import { SearchInput } from "@/components/ui/Field";
import { useI18n } from "@/i18n";
import { cn } from "@/lib/cn";
import { SEV } from "@/lib/styles";
import { useMediaQuery } from "@/lib/useMediaQuery";
import { CHANGE_TEXT, changeIcon, splitPath } from "./changeHelpers";

/** Five-square GitHub-style bar showing the add/remove proportion. */
export function ChangeBar({ added, removed }: { added: number; removed: number }) {
  const total = added + removed;
  const green = total === 0 ? 0 : Math.round((added / total) * 5);
  const red = total === 0 ? 0 : 5 - green;
  return (
    <span className="inline-flex gap-0.5" aria-hidden>
      {Array.from({ length: 5 }, (_, i) => (
        <span key={i} className={cn("size-1.5 rounded-[2px]", i < green ? "bg-add" : i < green + red ? "bg-del" : "bg-fg/12")} />
      ))}
    </span>
  );
}

interface Props {
  files: FileSummary[];
  selected?: string;
  onSelect: (path: string) => void;
}

export function FileList({ files, selected, onSelect }: Props) {
  const { t, fmt } = useI18n();
  const wide = useMediaQuery("(min-width: 1024px)");
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [showUnchanged, setShowUnchanged] = useState(false);

  const unchanged = files.filter((f) => f.change_type === "unchanged").length;
  const needle = query.trim().toLowerCase();
  const visible = files.filter(
    (f) => (showUnchanged || f.change_type !== "unchanged" || f.path === selected) && (!needle || f.path.toLowerCase().includes(needle)),
  );
  const current = files.find((f) => f.path === selected);
  const CurIcon = current ? changeIcon(current.change_type) : null;

  const list = (
    <div className="flex flex-col gap-3">
      {files.length > 6 && <SearchInput value={query} onChange={setQuery} placeholder={t("changes.files.search")} />}
      <ul className="flex flex-col gap-1" role="listbox" aria-label={t("changes.files.title")}>
        {visible.map((f) => {
          const Icon = changeIcon(f.change_type);
          const { dir, name } = splitPath(f.path);
          const active = f.path === selected;
          const sev = f.max_severity ? SEV[f.max_severity] : null;
          return (
            <li key={f.id}>
              <button
                type="button"
                role="option"
                aria-selected={active}
                onClick={() => {
                  onSelect(f.path);
                  setOpen(false);
                }}
                className={cn(
                  "group relative flex w-full items-start gap-2.5 rounded-xl border px-3 py-2.5 text-start transition-colors",
                  active ? "border-brand/40 bg-brand/10" : "border-transparent hover:bg-fg/5",
                )}
              >
                {active && <span className="brand-gradient absolute inset-y-2 start-0 w-[3px] rounded-full" />}
                <Icon className={cn("mt-0.5 size-4 shrink-0", CHANGE_TEXT[f.change_type])} aria-hidden />
                <span className="min-w-0 flex-1" dir="ltr">
                  <span className={cn("block truncate text-start font-mono text-[13px]", f.change_type === "unchanged" ? "text-fg-muted" : "font-medium text-fg")}>{name}</span>
                  {dir && <span className="block truncate text-start font-mono text-[11px] text-fg-subtle">{dir}</span>}
                </span>
                <span className="flex shrink-0 flex-col items-end gap-1 text-[11px] tabular">
                  {f.change_type !== "unchanged" && (
                    <span className="flex items-center gap-1.5" dir="ltr">
                      <span className="text-add">+{fmt.number(f.lines_added)}</span>
                      <span className="text-del">−{fmt.number(f.lines_removed)}</span>
                    </span>
                  )}
                  <span className="flex items-center gap-1.5">
                    {f.has_syntax_error && <AlertTriangle className="size-3.5 text-critical" aria-label={t("changes.files.syntax_error")} />}
                    {f.findings_introduced > 0 && sev && (
                      <span className={cn("inline-flex items-center gap-1 rounded-full border px-1.5 py-px font-medium", sev.bg, sev.border, sev.text)} title={t("changes.files.findings", { count: f.findings_introduced })}>
                        <span className={cn("size-1.5 rounded-full", sev.dot)} />
                        {f.findings_introduced}
                      </span>
                    )}
                    {f.change_type !== "unchanged" && <ChangeBar added={f.lines_added} removed={f.lines_removed} />}
                  </span>
                </span>
              </button>
            </li>
          );
        })}
        {visible.length === 0 && <li className="px-3 py-6 text-center text-sm text-fg-muted">{t("changes.files.none")}</li>}
      </ul>
      {unchanged > 0 && (
        <button
          type="button"
          onClick={() => setShowUnchanged((v) => !v)}
          className="inline-flex items-center gap-2 self-start rounded-lg px-2 py-1 text-[13px] text-fg-muted transition-colors hover:bg-fg/6 hover:text-fg"
        >
          {showUnchanged ? <EyeOff className="size-3.5" /> : <Eye className="size-3.5" />}
          {showUnchanged ? t("changes.files.hide_unchanged") : t("changes.files.show_unchanged", { count: unchanged })}
        </button>
      )}
    </div>
  );

  if (wide) {
    return (
      <div className="card sticky top-24 flex max-h-[calc(100vh-7rem)] flex-col overflow-hidden">
        <div className="flex items-center justify-between px-4 pb-2 pt-4">
          <h3 className="font-display text-[15px] font-semibold tracking-tight">{t("changes.files.title")}</h3>
          <span className="tabular rounded-full bg-fg/8 px-2 py-0.5 text-xs text-fg-muted">{files.length - unchanged}</span>
        </div>
        <div className="overflow-y-auto px-2 pb-3">{list}</div>
      </div>
    );
  }

  // Narrow screens: a compact header that expands into the list.
  return (
    <div className="card overflow-hidden">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-full items-center gap-3 px-4 py-3 text-start"
      >
        {CurIcon && current && <CurIcon className={cn("size-4 shrink-0", CHANGE_TEXT[current.change_type])} aria-hidden />}
        <span className="min-w-0 flex-1">
          <span className="block text-[12px] font-semibold text-fg-subtle">{t("changes.files.title")} · {files.length - unchanged}</span>
          <span className="block truncate font-mono text-[13px] font-medium" dir="ltr">{current ? current.path : "—"}</span>
        </span>
        <ChevronDown className={cn("size-4 text-fg-muted transition-transform", open && "rotate-180")} />
      </button>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={{ duration: 0.2 }} className="overflow-hidden">
            <div className="max-h-[60vh] overflow-y-auto border-t border-line px-2 py-3">{list}</div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
