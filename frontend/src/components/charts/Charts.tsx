import { useState, type ReactNode } from "react";
import { motion } from "motion/react";
import { cn } from "@/lib/cn";
import { useI18n } from "@/i18n";

// ---------------------------------------------------------------------------- donut
export interface DonutSegment {
  key: string;
  label: string;
  value: number;
  color: string;
}

export function Donut({
  segments, size = 176, thickness = 18, center, className,
}: { segments: DonutSegment[]; size?: number; thickness?: number; center?: ReactNode; className?: string }) {
  const r = (size - thickness) / 2;
  const c = 2 * Math.PI * r;
  const total = segments.reduce((s, x) => s + x.value, 0);
  const gap = total > 0 && segments.filter((s) => s.value > 0).length > 1 ? 5 : 0;
  let acc = 0;
  return (
    <div className={cn("relative grid place-items-center", className)} style={{ width: size, height: size }}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="-rotate-90" role="img" aria-label={segments.map((s) => `${s.label}: ${s.value}`).join(", ")}>
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--line)" strokeWidth={thickness} />
        {total > 0 &&
          segments.map((s, i) => {
            if (s.value <= 0) return null;
            const len = Math.max(1, (s.value / total) * c - gap);
            const off = -acc;
            acc += (s.value / total) * c;
            return (
              <motion.circle
                key={s.key} cx={size / 2} cy={size / 2} r={r} fill="none" stroke={s.color} strokeWidth={thickness} strokeLinecap="round"
                strokeDashoffset={off}
                initial={{ strokeDasharray: `0 ${c}` }}
                animate={{ strokeDasharray: `${len} ${c}` }}
                transition={{ duration: 0.9, delay: 0.08 * i, ease: [0.22, 1, 0.36, 1] }}
              />
            );
          })}
      </svg>
      {center && <div className="absolute inset-0 flex flex-col items-center justify-center text-center">{center}</div>}
    </div>
  );
}

export function Legend({ items }: { items: { key: string; label: string; value: number; color: string }[] }) {
  const { fmt } = useI18n();
  return (
    <ul className="grid gap-2">
      {items.map((it) => (
        <li key={it.key} className="flex items-center gap-2.5 text-[13px]">
          <span className="size-2.5 rounded-full" style={{ background: it.color }} aria-hidden />
          <span className="flex-1 text-fg-muted">{it.label}</span>
          <span className="tabular font-semibold">{fmt.number(it.value)}</span>
        </li>
      ))}
    </ul>
  );
}

// ------------------------------------------------------------------------ h-bars
export function HBars({
  items, empty,
}: { items: { key: string; label: ReactNode; value: number; color: string; sub?: ReactNode }[]; empty?: ReactNode }) {
  const { fmt } = useI18n();
  const max = Math.max(1, ...items.map((i) => i.value));
  if (items.length === 0 || items.every((i) => i.value === 0)) return <div className="py-8 text-center text-sm text-fg-subtle">{empty}</div>;
  return (
    <ul className="grid gap-3.5">
      {items.map((it, i) => (
        <li key={it.key}>
          <div className="mb-1.5 flex items-baseline justify-between gap-3 text-[13px]">
            <span className="min-w-0 truncate font-medium">{it.label}</span>
            <span className="tabular shrink-0 font-semibold text-fg-muted">{fmt.number(it.value)}</span>
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-fg/7">
            <motion.div
              className="h-full rounded-full"
              style={{ background: it.color }}
              initial={{ width: 0 }}
              animate={{ width: `${Math.max(4, (it.value / max) * 100)}%` }}
              transition={{ duration: 0.8, delay: 0.05 * i, ease: [0.22, 1, 0.36, 1] }}
            />
          </div>
          {it.sub && <div className="mt-1 text-xs text-fg-subtle">{it.sub}</div>}
        </li>
      ))}
    </ul>
  );
}

// --------------------------------------------------------------------- trend chart
export interface TrendPoint {
  date: string;
  count: number;
  avg_risk: number;
}

/** Bars = reviews per day, line = average risk of that day. */
export function TrendChart({ data, reviewsLabel, riskLabel }: { data: TrendPoint[]; reviewsLabel: string; riskLabel: string }) {
  const { fmt } = useI18n();
  const [hover, setHover] = useState<number | null>(null);
  const W = 640;
  const H = 210;
  const pad = { l: 8, r: 8, t: 14, b: 26 };
  const iw = W - pad.l - pad.r;
  const ih = H - pad.t - pad.b;
  const maxCount = Math.max(3, ...data.map((d) => d.count));
  const slot = iw / data.length;
  const bw = Math.min(26, slot * 0.56);
  const x = (i: number) => pad.l + slot * i + slot / 2;
  const yCount = (v: number) => pad.t + ih - (v / maxCount) * ih;
  const yRisk = (v: number) => pad.t + ih - (v / 100) * ih;
  const withData = data.map((d, i) => ({ ...d, i })).filter((d) => d.count > 0);
  const path = withData.map((d, k) => `${k === 0 ? "M" : "L"}${x(d.i)},${yRisk(d.avg_risk)}`).join(" ");
  const h = hover !== null ? data[hover] : null;

  return (
    <div className="relative" dir="ltr">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full overflow-visible" role="img" aria-label={`${reviewsLabel} / ${riskLabel}`}>
        <defs>
          <linearGradient id="bar-g" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="var(--brand)" />
            <stop offset="1" stopColor="var(--brand-2)" stopOpacity=".55" />
          </linearGradient>
        </defs>
        {[0, 0.5, 1].map((f) => (
          <line key={f} x1={pad.l} x2={W - pad.r} y1={pad.t + ih * f} y2={pad.t + ih * f} stroke="var(--line)" strokeDasharray="3 5" />
        ))}
        {data.map((d, i) => {
          const bh = d.count ? Math.max(4, ih - (yCount(d.count) - pad.t)) : 0;
          return (
            <g key={d.date} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}>
              <rect x={x(i) - slot / 2} y={pad.t} width={slot} height={ih + 8} fill="transparent" />
              {d.count > 0 && (
                <motion.rect
                  x={x(i) - bw / 2} width={bw} rx={5} fill="url(#bar-g)" opacity={hover === null || hover === i ? 1 : 0.45}
                  initial={{ y: pad.t + ih, height: 0 }}
                  animate={{ y: pad.t + ih - bh, height: bh }}
                  transition={{ duration: 0.7, delay: 0.03 * i, ease: [0.22, 1, 0.36, 1] }}
                />
              )}
              {(i % 2 === 0 || data.length <= 8) && (
                <text x={x(i)} y={H - 6} textAnchor="middle" fontSize="10.5" fill="var(--fg-subtle)">
                  {fmt.date(d.date, { day: "numeric", month: "short" })}
                </text>
              )}
            </g>
          );
        })}
        {withData.length > 1 && (
          <motion.path
            d={path} fill="none" stroke="var(--medium)" strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round"
            initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 1.1, ease: "easeOut" }}
          />
        )}
        {withData.map((d) => (
          <circle key={d.date} cx={x(d.i)} cy={yRisk(d.avg_risk)} r={hover === d.i ? 5 : 3.5} fill="var(--bg)" stroke="var(--medium)" strokeWidth={2} />
        ))}
      </svg>
      {h && (
        <div
          className="glass pointer-events-none absolute top-0 z-10 -translate-x-1/2 rounded-xl px-3 py-2 text-xs"
          style={{ left: `${((x(hover!) / W) * 100).toFixed(2)}%` }}
        >
          <div className="font-semibold">{fmt.date(h.date, { weekday: "short", day: "numeric", month: "short" })}</div>
          <div className="mt-1 flex items-center gap-2 text-fg-muted"><span className="size-2 rounded-sm bg-brand" />{reviewsLabel}: <b className="text-fg">{h.count}</b></div>
          {h.count > 0 && <div className="flex items-center gap-2 text-fg-muted"><span className="size-2 rounded-full bg-medium" />{riskLabel}: <b className="text-fg">{h.avg_risk}</b></div>}
        </div>
      )}
    </div>
  );
}
