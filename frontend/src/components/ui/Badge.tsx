import type { ReactNode } from "react";
import { cn } from "@/lib/cn";
import { useI18n } from "@/i18n";
import type { Decision, Lifecycle, RiskLevel, Severity } from "@/api/types";
import { DECISION, LIFECYCLE, RISK, SEV, type Tone } from "@/lib/styles";

interface BadgeProps {
  tone: Tone;
  children: ReactNode;
  dot?: boolean;
  className?: string;
  title?: string;
  size?: "sm" | "md";
}

export function Badge({ tone, children, dot, className, title, size = "md" }: BadgeProps) {
  return (
    <span
      title={title}
      className={cn(
        "inline-flex items-center gap-1.5 whitespace-nowrap rounded font-medium",
        size === "md" ? "px-2 py-0.5 text-xs" : "px-1.5 py-px text-[11.5px]",
        tone.bg, tone.border, tone.text, className,
      )}
    >
      {dot && <span className={cn("size-1.5 rounded-full", tone.dot)} aria-hidden />}
      {children}
    </span>
  );
}

export function SeverityBadge({ severity, className, size }: { severity: Severity; className?: string; size?: "sm" | "md" }) {
  const { t } = useI18n();
  return (
    <Badge tone={SEV[severity]} dot className={className} size={size}>
      {t(`sev.${severity}`)}
    </Badge>
  );
}

export function RiskBadge({ level, className, size }: { level: RiskLevel; className?: string; size?: "sm" | "md" }) {
  const { t } = useI18n();
  return (
    <Badge tone={RISK[level]} dot className={className} size={size}>
      {t(`risk.${level}`)}
    </Badge>
  );
}

export function LifecycleBadge({ value, className }: { value: Lifecycle; className?: string }) {
  const { t } = useI18n();
  return (
    <Badge tone={LIFECYCLE[value]} className={className} title={t(`life.${value}.hint`)}>
      {t(`life.${value}`)}
    </Badge>
  );
}

export function DecisionBadge({ value, className }: { value: Decision; className?: string }) {
  const { t } = useI18n();
  return (
    <Badge tone={DECISION[value]} dot className={className}>
      {t(`decision.${value}`)}
    </Badge>
  );
}
