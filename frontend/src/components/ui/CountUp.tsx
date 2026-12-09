import { useI18n } from "@/i18n";

/** A locale-formatted number. (It used to count up from zero; figures in a review tool should just be there.) */
export function CountUp({ value, decimals = 0, className }: { value: number; duration?: number; decimals?: number; className?: string }) {
  const { fmt } = useI18n();
  const v = decimals ? Number(value.toFixed(decimals)) : Math.round(value);
  return <span className={className}>{fmt.number(v, { minimumFractionDigits: decimals, maximumFractionDigits: decimals })}</span>;
}
