import type { HTMLAttributes, ReactNode } from "react";
import { AlertTriangle, Loader2, WifiOff } from "lucide-react";
import { cn } from "@/lib/cn";
import { useI18n } from "@/i18n";
import { ApiError } from "@/api/client";
import { Button } from "./Button";

export function Skeleton({ className, ...rest }: HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("skeleton", className)} aria-hidden {...rest} />;
}

export function Spinner({ className }: { className?: string }) {
  return <Loader2 className={cn("size-5 animate-spin text-brand", className)} aria-label="Loading" />;
}

export function Kbd({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <kbd
      className={cn(
        "inline-flex min-w-5 items-center justify-center rounded-md border border-line-strong bg-surface-2 px-1.5 py-0.5 font-mono text-[11px] leading-none text-fg-muted",
        className,
      )}
    >
      {children}
    </kbd>
  );
}

interface EmptyProps {
  icon?: ReactNode;
  title: ReactNode;
  body?: ReactNode;
  action?: ReactNode;
  className?: string;
}

export function EmptyState({ icon, title, body, action, className }: EmptyProps) {
  return (
    <div className={cn("flex flex-col items-center justify-center px-6 py-14 text-center", className)}>
      {icon && (
        <div className="mb-5 grid size-14 place-items-center rounded-xl border border-line bg-surface-2 text-fg-muted">
          {icon}
        </div>
      )}
      <h3 className="font-display text-lg font-semibold tracking-tight">{title}</h3>
      {body && <p className="mt-1.5 max-w-md text-sm text-fg-muted">{body}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function errorMessage(error: unknown, t: ReturnType<typeof useI18n>["t"]): string {
  if (error instanceof ApiError) {
    if (error.status === 0) return t("error.network");
    if (error.code) {
      // Server errors with a code have a translated sentence under ``error.code.<code>``.
      const key = `error.code.${error.code}`;
      const text = (t as (k: string, v?: Record<string, string | number>) => string)(key, error.params);
      if (text !== key) return text;
    }
    if (error.status === 404) return t("error.notfound");
    if (error.message && error.message !== "error" && error.status < 500) return error.message;
  }
  return t("error.generic");
}

export function ErrorState({ error, onRetry, className }: { error: unknown; onRetry?: () => void; className?: string }) {
  const { t } = useI18n();
  const offline = error instanceof ApiError && error.status === 0;
  return (
    <EmptyState
      className={className}
      icon={offline ? <WifiOff className="size-6" /> : <AlertTriangle className="size-6" />}
      title={t("error.title")}
      body={errorMessage(error, t)}
      action={onRetry && <Button variant="secondary" onClick={onRetry}>{t("action.retry")}</Button>}
    />
  );
}
