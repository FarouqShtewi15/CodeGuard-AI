import { cn } from "@/lib/cn";

/** Three lines of code, the last one ticked off in blue pencil. */
export function LogoMark({ className, size = 30 }: { className?: string; size?: number }) {
  return (
    <svg viewBox="0 0 32 32" width={size} height={size} className={className} aria-hidden>
      <rect x="0.75" y="0.75" width="30.5" height="30.5" rx="7" fill="var(--surface-2)" stroke="var(--line-strong)" strokeWidth="1.5" />
      <path d="M8 10h14M8 16h9M8 22h5" stroke="var(--fg)" strokeWidth="2.6" strokeLinecap="round" />
      <path d="m17 21.5 3.2 3.2 6.3-8.2" fill="none" stroke="var(--brand)" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function Logo({ className, compact }: { className?: string; compact?: boolean }) {
  return (
    <div className={cn("flex items-center gap-2.5", className)} dir="ltr">
      <LogoMark />
      {!compact && (
        <span className="font-display text-[19px] font-semibold leading-none tracking-tight">
          CodeGuard <span className="font-medium text-fg-subtle">AI</span>
        </span>
      )}
    </div>
  );
}
