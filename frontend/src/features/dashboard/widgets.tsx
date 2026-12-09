"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { format } from "date-fns";
import { cn } from "@/lib/cn";
import { toDate } from "@/lib/format";
import { Card, IconBadge, type Hue } from "@/components/ui/card";

const prefersReduced = () => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Eases a number from its previous value to `target` (ease-out cubic). */
export function useCountUp(target: number, duration = 900) {
  const [v, setV] = useState(0);
  const cur = useRef(0);
  useEffect(() => {
    const set = (n: number) => { cur.current = n; setV(n); };
    if (prefersReduced()) { set(target); return; }
    let raf = 0;
    const start = performance.now();
    const from = cur.current;
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / duration);
      const e = 1 - Math.pow(1 - t, 3);
      set(from + (target - from) * e);
      if (t < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, duration]);
  return v;
}

/** Wrapper that rises into place; `i` staggers siblings. */
export function Rise({ i = 0, className, children }: { i?: number; className?: string; children: React.ReactNode }) {
  return <div className={cn("animate-rise", className)} style={{ animationDelay: `${i * 60}ms` }}>{children}</div>;
}

/* KPI card ------------------------------------------------------------------ */

export function KpiCard({
  label, icon, hue = "blue", value, display, hint, tone = "default", href, footer, className,
}: {
  label: string; icon: React.ReactNode; hue?: Hue; value: number; display?: (n: number) => string;
  hint?: React.ReactNode; tone?: "default" | "danger" | "warn"; href?: string; footer?: React.ReactNode; className?: string;
}) {
  const n = useCountUp(value);
  const shown = display ? display(n) : Math.round(n).toLocaleString();
  const body = (
    <Card
      className={cn(
        "group relative flex h-full flex-col overflow-hidden p-4 transition-[transform,box-shadow,background-color] duration-200 ease-out",
        "hover:-translate-y-0.5 hover:bg-card-hover hover:shadow-raise",
        className,
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <span className="pt-1 text-[13px] font-medium text-muted">{label}</span>
        <IconBadge hue={hue} className="transition-transform duration-200 group-hover:scale-105 max-[400px]:hidden">{icon}</IconBadge>
      </div>
      <div className={cn("mt-1.5 text-[30px] leading-none font-semibold tracking-[-0.02em] whitespace-nowrap tabular", tone === "danger" && "text-danger-fg", tone === "warn" && "text-warning")}>
        {shown}
      </div>
      {hint && <div className="mt-1.5 truncate text-[12px] text-muted">{hint}</div>}
      {footer && <div className="mt-auto pt-4">{footer}</div>}
    </Card>
  );
  return href ? <Link href={href} className="block h-full rounded-xl">{body}</Link> : body;
}

/* Small visuals --------------------------------------------------------------- */

/** Line + soft area revealed left to right; the last point gets a dot. */
export function Sparkline({ values, color = "var(--primary)", className }: { values: number[]; color?: string; className?: string }) {
  const id = useId().replace(/:/g, "");
  const max = Math.max(1, ...values);
  const pts = values.map((v, i) => [values.length > 1 ? (i / (values.length - 1)) * 100 : 50, 30 - (v / max) * 26] as const);
  const line = pts.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(2)},${y.toFixed(2)}`).join(" ");
  const area = `${line} L100,32 L0,32 Z`;
  const last = pts[pts.length - 1];
  return (
    <div className={cn("relative h-9 w-full", className)}>
      <svg viewBox="0 0 100 32" preserveAspectRatio="none" className="absolute inset-0 size-full animate-reveal overflow-visible">
        <defs>
          <linearGradient id={`sg${id}`} x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor={color} stopOpacity="0.22" />
            <stop offset="100%" stopColor={color} stopOpacity="0" />
          </linearGradient>
        </defs>
        <path d={area} fill={`url(#sg${id})`} />
        <path d={line} fill="none" stroke={color} strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
      </svg>
      {last && (
        <span
          className="absolute size-2 -translate-x-1/2 -translate-y-1/2 animate-in rounded-full ring-2 ring-[var(--card)]"
          style={{ left: `${last[0]}%`, top: `${(last[1] / 32) * 100}%`, background: color, animationDelay: "900ms", animationFillMode: "both" }}
        />
      )}
    </div>
  );
}

/** Stacked bar of parts with a compact legend. */
export function Segments({ parts }: { parts: { label: string; value: number; color: string }[] }) {
  const total = parts.reduce((s, p) => s + p.value, 0) || 1;
  return (
    <div>
      <div className="flex h-1.5 w-full origin-left animate-grow-x gap-0.5 overflow-hidden rounded-full bg-surface-3">
        {parts.filter((p) => p.value > 0).map((p) => (
          <span key={p.label} className="h-full first:rounded-l-full last:rounded-r-full" style={{ width: `${(p.value / total) * 100}%`, background: p.color }} />
        ))}
      </div>
      <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-muted">
        {parts.map((p) => (
          <span key={p.label} className="flex items-center gap-1.5">
            <span className="size-1.5 rounded-full" style={{ background: p.color }} />
            {p.label} <span className="font-medium text-foreground tabular">{p.value}</span>
          </span>
        ))}
      </div>
    </div>
  );
}

/** Single bar that grows from zero. */
export function GrowBar({ value, color = "var(--primary)", className }: { value: number; color?: string; className?: string }) {
  const pct = Math.max(0, Math.min(100, value));
  return (
    <div className={cn("h-1.5 w-full overflow-hidden rounded-full bg-surface-3", className)}>
      <div className="h-full origin-left animate-grow-x rounded-full" style={{ width: `${pct}%`, background: color }} />
    </div>
  );
}

/** Circular progress with the percentage in the middle. */
export function Ring({ value, size = 44, color = "var(--primary)", children }: { value: number; size?: number; color?: string; children?: React.ReactNode }) {
  const v = useCountUp(Math.max(0, Math.min(100, value)), 1100);
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <svg viewBox="0 0 36 36" className="size-full -rotate-90">
        <circle cx="18" cy="18" r="15.9155" fill="none" stroke="var(--surface-3)" strokeWidth="3.2" />
        <circle cx="18" cy="18" r="15.9155" fill="none" stroke={color} strokeWidth="3.2" strokeLinecap="round" strokeDasharray={`${v} 100`} />
      </svg>
      <span className="absolute inset-0 flex items-center justify-center text-[11px] font-semibold tabular">{children ?? `${Math.round(v)}%`}</span>
    </div>
  );
}

/** Multi-part donut; parts sweep in together. */
export function Donut({ parts, size = 112, children }: { parts: { label: string; value: number; color: string }[]; size?: number; children?: React.ReactNode }) {
  const t = useCountUp(1, 1100);
  const total = parts.reduce((s, p) => s + p.value, 0) || 1;
  const starts = parts.map((_, i) => parts.slice(0, i).reduce((s, p) => s + (p.value / total) * 100, 0));
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <svg viewBox="0 0 36 36" className="size-full -rotate-90">
        <circle cx="18" cy="18" r="15.9155" fill="none" stroke="var(--surface-3)" strokeWidth="3.6" />
        {parts.map((p, i) => {
          const len = Math.max(0, (p.value / total) * 100 * t - 0.8);
          return p.value > 0 && (
            <circle key={p.label} cx="18" cy="18" r="15.9155" fill="none" stroke={p.color} strokeWidth="3.6"
              strokeDasharray={`${len} ${100 - len}`} strokeDashoffset={-starts[i] * t} />
          );
        })}
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">{children}</div>
    </div>
  );
}

/* Hours chart ----------------------------------------------------------------- */

interface Day { date: string; minutes: number }

const fmt1 = (n: number) => (Math.round(n * 10) / 10).toString();

/** Daily hours: gradient bars that grow in, today in solid blue, a dashed average line,
 *  a 7 / 14 day switch and the change against the previous week. */
export function HoursChart({ series, title = "Hours logged", height = 200 }: { series: Day[]; title?: string; height?: number }) {
  const id = useId().replace(/:/g, "");
  const [range, setRange] = useState<7 | 14>(14);
  const data = useMemo(() => series.slice(-range).map((d) => {
    const dt = toDate(d.date);
    return { label: format(dt, range === 7 ? "EEE" : "d MMM"), sub: format(dt, "EEEE, d MMM"), value: d.minutes / 60, weekend: [0, 6].includes(dt.getDay()) };
  }), [series, range]);
  const total = data.reduce((s, p) => s + p.value, 0);
  const activeDays = data.filter((p) => p.value > 0).length;
  const avg = activeDays ? total / activeDays : 0;
  const last7 = series.slice(-7).reduce((s, d) => s + d.minutes, 0);
  const prev7 = series.slice(-14, -7).reduce((s, d) => s + d.minutes, 0);
  const delta = prev7 ? ((last7 - prev7) / prev7) * 100 : null;
  const shownTotal = useCountUp(total);

  return (
    <div className="flex h-full flex-col">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <div>
          <div className="text-[13px] font-medium text-muted">{title} · last {range} days</div>
          <div className="mt-1.5 flex items-baseline gap-2.5">
            <span className="text-[30px] leading-none font-semibold tracking-[-0.02em] tabular">{fmt1(shownTotal)}<span className="ml-0.5 text-[16px] font-medium text-muted">h</span></span>
            {delta !== null && range === 7 && (
              <span className={cn("rounded-full px-1.5 py-0.5 text-[11px] font-semibold tabular", delta >= 0 ? "bg-[var(--c-green-bg)] text-[var(--c-green)]" : "bg-[var(--c-red-bg)] text-[var(--c-red)]")}>
                {delta >= 0 ? "↑" : "↓"} {Math.abs(Math.round(delta))}%
              </span>
            )}
          </div>
          <div className="mt-1.5 text-[12px] text-muted">
            {fmt1(avg)}h avg per active day{range === 7 && delta !== null && " · vs previous 7 days"}
          </div>
        </div>
        <div className="flex rounded-lg bg-surface-3 p-0.5 text-[12px] font-medium">
          {([7, 14] as const).map((r) => (
            <button key={r} type="button" onClick={() => setRange(r)}
              className={cn("rounded-md px-2.5 py-1 transition-colors duration-150", range === r ? "bg-elevated text-foreground shadow-card" : "text-muted hover:text-foreground")}>
              {r}d
            </button>
          ))}
        </div>
      </div>
      <div style={{ minHeight: height }} className="w-full flex-1">
        <ResponsiveContainer width="100%" height="100%" minHeight={height}>
          <BarChart key={range} data={data} margin={{ top: 8, right: 4, left: -14, bottom: 0 }} barCategoryGap={range === 7 ? "34%" : "26%"}>
            <defs>
              <linearGradient id={`hb${id}`} x1="0" x2="0" y1="0" y2="1">
                <stop offset="0%" stopColor="var(--primary)" stopOpacity="0.55" />
                <stop offset="100%" stopColor="var(--primary)" stopOpacity="0.16" />
              </linearGradient>
              <linearGradient id={`ht${id}`} x1="0" x2="0" y1="0" y2="1">
                <stop offset="0%" stopColor="var(--primary)" stopOpacity="1" />
                <stop offset="100%" stopColor="var(--primary)" stopOpacity="0.7" />
              </linearGradient>
            </defs>
            <CartesianGrid vertical={false} stroke="var(--border)" strokeDasharray="3 4" />
            <XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fill: "var(--subtle)", fontSize: 11 }} tickMargin={8} interval={range === 7 ? 0 : "preserveStartEnd"} minTickGap={8} />
            <YAxis tickLine={false} axisLine={false} tick={{ fill: "var(--subtle)", fontSize: 11 }} allowDecimals={false} width={44} tickCount={4} />
            {avg > 0 && (
              <ReferenceLine y={avg} stroke="var(--muted)" strokeDasharray="4 4" strokeOpacity={0.6}
                label={{ value: `avg ${fmt1(avg)}h`, position: "insideTopRight", fill: "var(--muted)", fontSize: 11, dy: -14 }} />
            )}
            <Tooltip
              cursor={{ fill: "var(--hover)", radius: 8 } as object}
              content={({ active, payload }) => {
                if (!active || !payload?.length) return null;
                const p = payload[0].payload as (typeof data)[number];
                const diff = avg ? p.value - avg : 0;
                return (
                  <div className="min-w-[140px] rounded-xl bg-elevated px-3 py-2.5 text-[12px] shadow-pop">
                    <div className="text-muted">{p.sub}</div>
                    <div className="mt-1 text-[16px] font-semibold tabular text-foreground">{fmt1(p.value)}h</div>
                    {avg > 0 && p.value > 0 && (
                      <div className={cn("mt-0.5 tabular", diff >= 0 ? "text-[var(--c-green)]" : "text-muted")}>{diff >= 0 ? "+" : "−"}{fmt1(Math.abs(diff))}h vs avg</div>
                    )}
                  </div>
                );
              }}
            />
            <Bar
              dataKey="value"
              maxBarSize={range === 7 ? 40 : 26}
              animationDuration={800}
              animationEasing="ease-out"
              shape={(props: unknown) => {
                const { x, y, width, height: h, index } = props as { x: number; y: number; width: number; height: number; index: number };
                if (!h || h <= 0) return <g />;
                const r = Math.min(6, width / 2, h);
                const isLast = index === data.length - 1;
                return (
                  <path
                    d={`M${x},${y + h} V${y + r} Q${x},${y} ${x + r},${y} H${x + width - r} Q${x + width},${y} ${x + width},${y + r} V${y + h} Z`}
                    fill={isLast ? `url(#ht${id})` : `url(#hb${id})`}
                    opacity={data[index]?.weekend ? 0.6 : 1}
                  />
                );
              }}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
