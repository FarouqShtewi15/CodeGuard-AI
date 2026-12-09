import { motion } from "motion/react";
import type { RiskLevel } from "@/api/types";
import { RISK, riskLevelForScore } from "@/lib/styles";
import { cn } from "@/lib/cn";
import { CountUp } from "./CountUp";

/**
 * 270° radial risk gauge. The faint background arcs show the four risk bands
 * (low / medium / high / critical); the bright arc fills up to the score.
 */
export function RiskGauge({
  score, level, size = 220, label, className, showBands = true,
}: { score: number; level?: RiskLevel; size?: number; label?: string; className?: string; showBands?: boolean }) {
  const lv = level ?? riskLevelForScore(score);
  const stroke = Math.max(8, Math.round(size * 0.075));
  const r = (size - stroke) / 2 - 2;
  const c = 2 * Math.PI * r;
  const sweep = 0.75 * c;
  const gap = 0.012 * c;
  const color = RISK[lv].css;
  const value = Math.max(0, Math.min(100, score));

  const band = (from: number, to: number) => {
    const len = sweep * ((to - from) / 100) - gap;
    const off = sweep * (from / 100);
    return { dasharray: `${len} ${c}`, dashoffset: -off };
  };
  const bands: { from: number; to: number; color: string }[] = [
    { from: 0, to: 25, color: RISK.low.css },
    { from: 25, to: 50, color: RISK.medium.css },
    { from: 50, to: 75, color: RISK.high.css },
    { from: 75, to: 100, color: RISK.critical.css },
  ];

  return (
    <div className={cn("relative grid place-items-center", className)} style={{ width: size, height: size }}>
      <svg viewBox={`0 0 ${size} ${size}`} width={size} height={size} className="overflow-visible" role="img" aria-label={`${label ?? "Risk"}: ${value}/100`}>
        <g transform={`rotate(135 ${size / 2} ${size / 2})`}>
          {showBands &&
            bands.map((b) => {
              const d = band(b.from, b.to);
              return (
                <circle
                  key={b.from} cx={size / 2} cy={size / 2} r={r} fill="none" stroke={b.color} strokeOpacity={0.18}
                  strokeWidth={stroke} strokeLinecap="round" strokeDasharray={d.dasharray} strokeDashoffset={d.dashoffset}
                />
              );
            })}
          <motion.circle
            cx={size / 2} cy={size / 2} r={r} fill="none" stroke={color} strokeWidth={stroke} strokeLinecap="round"
            initial={false}
            animate={{ strokeDasharray: `${Math.max(0.001, sweep * (value / 100))} ${c}` }}
            transition={{ duration: 1.2, ease: [0.22, 1, 0.36, 1] }}
          />
        </g>
      </svg>
      <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
        <div className="font-display font-semibold leading-none tracking-tight tabular" style={{ fontSize: size * 0.27, color }}>
          <CountUp value={value} duration={1.2} />
        </div>
        <div className="mt-1.5 text-fg-subtle" style={{ fontSize: Math.max(11, size * 0.055) }}>/ 100</div>
        {label && <div className="mt-1 font-medium text-fg-muted" style={{ fontSize: Math.max(12, size * 0.062) }}>{label}</div>}
      </div>
    </div>
  );
}

/** Compact ring used in lists. */
export function MiniRing({ score, level, size = 40 }: { score: number; level?: RiskLevel; size?: number }) {
  const lv = level ?? riskLevelForScore(score);
  const stroke = 4;
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  return (
    <div className="relative grid shrink-0 place-items-center" style={{ width: size, height: size }}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="-rotate-90" aria-hidden>
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--line-strong)" strokeWidth={stroke} />
        <circle
          cx={size / 2} cy={size / 2} r={r} fill="none" stroke={RISK[lv].css} strokeWidth={stroke} strokeLinecap="round"
          strokeDasharray={`${(c * Math.max(2, score)) / 100} ${c}`}
        />
      </svg>
      <span className="absolute font-display text-[12px] font-semibold tabular" style={{ color: RISK[lv].css }}>{score}</span>
    </div>
  );
}
