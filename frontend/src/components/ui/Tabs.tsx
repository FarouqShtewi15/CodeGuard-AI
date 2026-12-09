import { useEffect, useId, useRef, type ReactNode } from "react";
import { motion } from "motion/react";
import { cn } from "@/lib/cn";

export interface TabItem<T extends string> {
  value: T;
  label: ReactNode;
  icon?: ReactNode;
  badge?: ReactNode;
}

/** Underlined tabs with a sliding indicator. */
export function Tabs<T extends string>({
  items, value, onChange, className, size = "md",
}: { items: TabItem<T>[]; value: T; onChange: (v: T) => void; className?: string; size?: "sm" | "md" }) {
  const id = useId();
  const list = useRef<HTMLDivElement>(null);

  // On narrow screens the row scrolls sideways: keep the selected tab fully in view (without moving the page).
  useEffect(() => {
    const el = list.current;
    const tab = el?.querySelector<HTMLElement>('[aria-selected="true"]');
    if (!el || !tab || el.scrollWidth <= el.clientWidth) return;
    const box = el.getBoundingClientRect();
    const r = tab.getBoundingClientRect();
    if (r.left < box.left) el.scrollLeft -= box.left - r.left + 8;
    else if (r.right > box.right) el.scrollLeft += r.right - box.right + 8;
  }, [value]);

  return (
    <div ref={list} role="tablist" className={cn("no-scrollbar flex items-center gap-1 overflow-x-auto border-b border-line", className)}>
      {items.map((it) => {
        const active = it.value === value;
        return (
          <button
            key={it.value}
            role="tab"
            aria-selected={active}
            type="button"
            onClick={() => onChange(it.value)}
            className={cn(
              "relative flex shrink-0 items-center gap-2 px-3 font-medium transition-colors sm:px-3.5",
              size === "md" ? "h-11 text-sm" : "h-9 text-[13px]",
              active ? "text-fg" : "text-fg-muted hover:text-fg",
            )}
          >
            {it.icon && <span className="hidden shrink-0 sm:contents">{it.icon}</span>}
            {it.label}
            {it.badge}
            {active && (
              <motion.span
                layoutId={`tab-${id}`}
                className="brand-gradient absolute inset-x-2 -bottom-px h-0.5 rounded-full"
                transition={{ type: "spring", stiffness: 500, damping: 40 }}
              />
            )}
          </button>
        );
      })}
    </div>
  );
}

/** Pill-shaped segmented control. */
export function Segmented<T extends string>({
  items, value, onChange, className, size = "md", ariaLabel,
}: { items: TabItem<T>[]; value: T; onChange: (v: T) => void; className?: string; size?: "sm" | "md"; ariaLabel?: string }) {
  const id = useId();
  return (
    <div role="radiogroup" aria-label={ariaLabel} className={cn("inline-flex items-center rounded-xl border border-line bg-surface-2/70 p-1", className)}>
      {items.map((it) => {
        const active = it.value === value;
        return (
          <button
            key={it.value}
            role="radio"
            aria-checked={active}
            type="button"
            onClick={() => onChange(it.value)}
            className={cn(
              "relative flex items-center gap-1.5 rounded-lg px-3 font-medium transition-colors",
              size === "md" ? "h-8 text-[13px]" : "h-7 text-xs",
              active ? "text-fg" : "text-fg-muted hover:text-fg",
            )}
          >
            {active && (
              <motion.span
                layoutId={`seg-${id}`}
                className="absolute inset-0 rounded-lg border border-line-strong bg-surface-3 shadow-sm"
                transition={{ type: "spring", stiffness: 520, damping: 38 }}
              />
            )}
            <span className="relative z-10 flex items-center gap-1.5">
              {it.icon}
              {it.label}
              {it.badge}
            </span>
          </button>
        );
      })}
    </div>
  );
}
