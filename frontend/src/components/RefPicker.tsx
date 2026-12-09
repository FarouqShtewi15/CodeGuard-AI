import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Check, ChevronDown, Search } from "lucide-react";
import { cn } from "@/lib/cn";

export interface RefOption {
  value: string;
  label: string;
  /** Secondary line (commit subject, branch tip…). */
  sub?: string;
  /** Right-aligned detail (date, author). */
  meta?: string;
  group: string;
  icon: ReactNode;
  /** Mono font for the label (commit ids, branch names). */
  mono?: boolean;
}

/** Searchable single-select for Git references. Keyboard: type to filter, ↑ ↓ Home End to move, Enter to pick, Esc to close. */
export function RefPicker({
  id, value, onChange, options, placeholder, searchPlaceholder, emptyText, dot,
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
  options: RefOption[];
  placeholder: string;
  searchPlaceholder: string;
  emptyText: (q: string) => string;
  /** Colour dot shown before the selection (before = high, after = ok). */
  dot?: string;
}) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [active, setActive] = useState(0);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const listId = useId();

  const selected = options.find((o) => o.value === value);
  const filtered = useMemo(() => {
    const needle = q.trim().toLowerCase();
    if (!needle) return options;
    return options.filter((o) => `${o.label} ${o.sub ?? ""} ${o.meta ?? ""} ${o.value}`.toLowerCase().includes(needle));
  }, [options, q]);

  useEffect(() => {
    if (!open) return;
    setQ("");
    const i = options.findIndex((o) => o.value === value);
    setActive(Math.max(0, i));
    const onDown = (e: MouseEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    // on short screens the list can open below the fold (or under the pinned action bar): bring it up
    const raf = requestAnimationFrame(() => panel.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }));
    return () => {
      cancelAnimationFrame(raf);
      document.removeEventListener("mousedown", onDown);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  useEffect(() => setActive(0), [q]);

  // keep the highlighted option in view
  useEffect(() => {
    if (!open) return;
    list.current?.querySelector<HTMLElement>(`[data-index="${active}"]`)?.scrollIntoView({ block: "nearest" });
  }, [active, open]);

  const pick = (v: string) => {
    onChange(v);
    setOpen(false);
    button.current?.focus();
  };

  const onKey = (e: KeyboardEvent) => {
    const n = filtered.length;
    if (e.key === "ArrowDown") setActive((a) => (n ? (a + 1) % n : 0));
    else if (e.key === "ArrowUp") setActive((a) => (n ? (a - 1 + n) % n : 0));
    else if (e.key === "Home") setActive(0);
    else if (e.key === "End") setActive(Math.max(0, n - 1));
    else if (e.key === "Enter") {
      const o = filtered[active];
      if (o) pick(o.value);
    } else if (e.key === "Escape") {
      setOpen(false);
      button.current?.focus();
    } else if (e.key === "Tab") {
      setOpen(false);
      return;
    } else return;
    e.preventDefault();
    e.stopPropagation();
  };

  let lastGroup = "";
  return (
    <div ref={root} className="relative">
      <button
        ref={button}
        id={id}
        type="button"
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown" || e.key === "ArrowUp") {
            e.preventDefault();
            setOpen(true);
          }
        }}
        className={cn(
          "flex h-12 w-full items-center gap-2.5 rounded-xl border border-line-strong bg-surface-2/70 px-3 text-start text-sm text-fg transition-colors",
          "hover:border-fg-subtle/50 focus-visible:border-brand/70 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-brand/15",
          open && "border-brand/70 ring-4 ring-brand/15",
        )}
      >
        {dot && <span className={cn("size-2 shrink-0 rounded-full", dot)} aria-hidden />}
        {selected ? (
          <>
            <span className="grid size-4 shrink-0 place-items-center text-fg-muted" aria-hidden>{selected.icon}</span>
            <span className="min-w-0 flex-1">
              <span className={cn("block truncate font-medium", selected.mono && "font-mono text-[13px]")} dir="auto">{selected.label}</span>
              {selected.sub && <span className="block truncate text-[11.5px] text-fg-subtle" dir="auto">{selected.sub}</span>}
            </span>
          </>
        ) : (
          <span className="min-w-0 flex-1 truncate text-fg-subtle">{placeholder}</span>
        )}
        <ChevronDown className={cn("size-4 shrink-0 text-fg-subtle transition-transform", open && "rotate-180")} aria-hidden />
      </button>

      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ opacity: 0, y: -6, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: -4, scale: 0.98 }}
            transition={{ duration: 0.14 }}
            ref={panel}
            className="popover absolute inset-x-0 top-full z-50 mt-2 min-w-[min(18rem,100%)] origin-top scroll-mb-28 overflow-hidden rounded-2xl xl:scroll-mb-4"
          >
            <div className="flex items-center gap-2 border-b border-line px-3">
              <Search className="size-4 shrink-0 text-fg-subtle" aria-hidden />
              <input
                ref={input}
                autoFocus
                role="combobox"
                aria-expanded="true"
                aria-controls={listId}
                aria-activedescendant={filtered[active] ? `${listId}-${active}` : undefined}
                aria-autocomplete="list"
                aria-label={searchPlaceholder}
                value={q}
                onChange={(e) => setQ(e.target.value)}
                onKeyDown={onKey}
                placeholder={searchPlaceholder}
                spellCheck={false}
                className="h-11 min-w-0 flex-1 bg-transparent text-sm text-fg placeholder:text-fg-subtle focus:outline-none"
              />
            </div>
            <ul ref={list} id={listId} role="listbox" aria-labelledby={id} className="max-h-[min(20rem,50dvh)] overflow-y-auto p-1.5">
              {filtered.length === 0 && <li className="px-3 py-6 text-center text-[13px] text-fg-subtle">{emptyText(q.trim())}</li>}
              {filtered.map((o, i) => {
                const header = o.group !== lastGroup ? o.group : null;
                lastGroup = o.group;
                const on = o.value === value;
                return (
                  <li key={`${o.group}:${o.value}`} role="presentation">
                    {header && <div className="px-3 pb-1 pt-2.5 text-[12px] font-semibold text-fg-subtle" aria-hidden>{header}</div>}
                    <div
                      id={`${listId}-${i}`}
                      data-index={i}
                      role="option"
                      aria-selected={on}
                      onMouseMove={() => setActive(i)}
                      onMouseDown={(e) => e.preventDefault()}
                      onClick={() => pick(o.value)}
                      className={cn(
                        "flex cursor-pointer items-center gap-2.5 rounded-xl px-3 py-2 text-[13px]",
                        i === active ? "bg-fg/7" : "",
                        on && "text-brand",
                      )}
                    >
                      <span className="grid size-4 shrink-0 place-items-center text-fg-muted" aria-hidden>{o.icon}</span>
                      <span className="min-w-0 flex-1">
                        <span className={cn("block truncate", o.mono && "font-mono text-[12.5px]")} dir="auto">{o.label}</span>
                        {o.sub && <span className="block truncate text-[11.5px] text-fg-subtle" dir="auto">{o.sub}</span>}
                      </span>
                      {o.meta && <span className="shrink-0 text-[11px] text-fg-subtle">{o.meta}</span>}
                      {on && <Check className="size-4 shrink-0" aria-hidden />}
                    </div>
                  </li>
                );
              })}
            </ul>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
