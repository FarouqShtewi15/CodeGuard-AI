import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from "react";
import { AnimatePresence, motion } from "motion/react";
import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";
import { cn } from "@/lib/cn";
import { useI18n } from "@/i18n";

type ToastTone = "success" | "error" | "info";
interface ToastItem {
  id: number;
  tone: ToastTone;
  title: string;
  description?: string;
}

const Ctx = createContext<{ toast: (t: Omit<ToastItem, "id">) => void } | null>(null);

const ICON = { success: CheckCircle2, error: AlertCircle, info: Info };
const COLOR = { success: "text-ok", error: "text-critical", info: "text-brand" };

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const seq = useRef(0);
  const { t } = useI18n();

  const dismiss = useCallback((id: number) => setItems((l) => l.filter((x) => x.id !== id)), []);
  const toast = useCallback(
    (item: Omit<ToastItem, "id">) => {
      const id = ++seq.current;
      setItems((l) => [...l.slice(-3), { ...item, id }]);
      window.setTimeout(() => dismiss(id), item.tone === "error" ? 7000 : 4000);
    },
    [dismiss],
  );
  const value = useMemo(() => ({ toast }), [toast]);

  return (
    <Ctx.Provider value={value}>
      {children}
      <div aria-live="polite" className="pointer-events-none fixed bottom-4 end-4 z-[200] flex w-[min(92vw,380px)] flex-col gap-2">
        <AnimatePresence initial={false}>
          {items.map((it) => {
            const Icon = ICON[it.tone];
            return (
              <motion.div
                key={it.id}
                layout
                initial={{ opacity: 0, y: 16, scale: 0.96 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, scale: 0.95 }}
                transition={{ type: "spring", stiffness: 420, damping: 32 }}
                className="glass pointer-events-auto flex items-start gap-3 rounded-2xl p-3.5"
                role="status"
              >
                <Icon className={cn("mt-0.5 size-5 shrink-0", COLOR[it.tone])} aria-hidden />
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium">{it.title}</p>
                  {it.description && <p className="mt-0.5 text-[13px] text-fg-muted">{it.description}</p>}
                </div>
                <button type="button" onClick={() => dismiss(it.id)} aria-label={t("action.close")} className="grid size-6 place-items-center rounded-md text-fg-subtle hover:bg-fg/8 hover:text-fg">
                  <X className="size-3.5" />
                </button>
              </motion.div>
            );
          })}
        </AnimatePresence>
      </div>
    </Ctx.Provider>
  );
}

export function useToast() {
  const v = useContext(Ctx);
  if (!v) throw new Error("useToast must be used inside <ToastProvider>");
  return v.toast;
}
