import type { InputHTMLAttributes, ReactNode, Ref, TextareaHTMLAttributes } from "react";
import { Search, X } from "lucide-react";
import { cn } from "@/lib/cn";
import { useI18n } from "@/i18n";

const fieldBase =
  "w-full rounded-xl border border-line-strong bg-surface-2/70 text-fg placeholder:text-fg-subtle " +
  "transition-[border-color,box-shadow,background] duration-200 hover:border-fg-subtle/50 " +
  "focus:border-brand/70 focus:bg-surface-2 focus:outline-none focus:ring-4 focus:ring-brand/15";

export function Input({ className, ref, ...rest }: InputHTMLAttributes<HTMLInputElement> & { ref?: Ref<HTMLInputElement> }) {
  return <input ref={ref} className={cn(fieldBase, "h-10 px-3.5 text-sm", className)} {...rest} />;
}

export function Textarea({ className, ref, ...rest }: TextareaHTMLAttributes<HTMLTextAreaElement> & { ref?: Ref<HTMLTextAreaElement> }) {
  return <textarea ref={ref} className={cn(fieldBase, "min-h-20 resize-y px-3.5 py-2.5 text-sm leading-relaxed", className)} {...rest} />;
}

export function Label({ children, hint, htmlFor, className }: { children: ReactNode; hint?: ReactNode; htmlFor?: string; className?: string }) {
  return (
    <label htmlFor={htmlFor} className={cn("mb-1.5 flex items-baseline justify-between gap-2 text-[13px] font-medium text-fg-muted", className)}>
      <span>{children}</span>
      {hint && <span className="text-xs font-normal text-fg-subtle">{hint}</span>}
    </label>
  );
}

export function SearchInput({
  value, onChange, placeholder, className, autoFocus,
}: { value: string; onChange: (v: string) => void; placeholder?: string; className?: string; autoFocus?: boolean }) {
  const { t } = useI18n();
  return (
    <div className={cn("relative", className)}>
      <Search className="pointer-events-none absolute inset-y-0 start-3.5 my-auto size-4 text-fg-subtle" aria-hidden />
      <Input
        type="search"
        autoFocus={autoFocus}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder ?? t("action.search")}
        className="ps-10 pe-9 [&::-webkit-search-cancel-button]:hidden"
      />
      {value && (
        <button
          type="button"
          onClick={() => onChange("")}
          aria-label={t("action.clear")}
          className="absolute inset-y-0 end-2 my-auto grid size-6 place-items-center rounded-md text-fg-subtle hover:bg-fg/8 hover:text-fg"
        >
          <X className="size-3.5" />
        </button>
      )}
    </div>
  );
}

/** Toggleable chip used for multi-select filters. */
export function Chip({
  active, onClick, children, className, count,
}: { active?: boolean; onClick?: () => void; children: ReactNode; className?: string; count?: number }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={cn(
        "inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-[13px] font-medium transition-colors",
        active ? "border-brand/50 bg-brand/14 text-brand" : "border-line-strong bg-surface-2/60 text-fg-muted hover:bg-surface-3 hover:text-fg",
        className,
      )}
    >
      {children}
      {count !== undefined && <span className={cn("tabular rounded-full px-1.5 text-[11px]", active ? "bg-brand/20" : "bg-fg/8")}>{count}</span>}
    </button>
  );
}
