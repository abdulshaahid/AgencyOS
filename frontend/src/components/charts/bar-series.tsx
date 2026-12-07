"use client";

import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { format } from "date-fns";
import { toDate } from "@/lib/format";
import { cn } from "@/lib/cn";

interface Point { label: string; value: number; sub?: string }

const fmt = (n: number) => (Math.round(n * 10) / 10).toString();

/** Single-series bar chart: one hue, fully rounded marks, recessive dashed grid, hover tooltip.
 *  With `title`, a summary header (total + daily average) sits above the plot. */
export function BarSeries({
  data, height = 180, unit = "h", highlightLast, title, className,
}: { data: Point[]; height?: number; unit?: string; highlightLast?: boolean; title?: React.ReactNode; className?: string }) {
  const total = data.reduce((s, p) => s + p.value, 0);
  const active = data.filter((p) => p.value > 0).length;
  const avg = active ? total / active : 0;
  return (
    <div className={cn("w-full", className)}>
      {title && (
        <div className="mb-3 flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
          <div>
            <div className="text-[13px] font-medium text-muted">{title}</div>
            <div className="mt-1 text-[24px] leading-none font-semibold tabular text-foreground">
              {fmt(total)}<span className="ml-0.5 text-[15px] font-medium text-muted">{unit}</span>
            </div>
          </div>
          <div className="text-right">
            <div className="text-[12px] text-muted">Avg per active day</div>
            <div className="mt-1 text-[14px] font-semibold tabular text-foreground">{fmt(avg)}{unit}</div>
          </div>
        </div>
      )}
      <div style={{ height }} className="w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 6, right: 0, left: -22, bottom: 0 }} barCategoryGap="30%">
            <CartesianGrid vertical={false} stroke="var(--border)" strokeDasharray="3 4" />
            <XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fill: "var(--subtle)", fontSize: 11 }} tickMargin={8} interval="preserveStartEnd" minTickGap={10} />
            <YAxis tickLine={false} axisLine={false} tick={{ fill: "var(--subtle)", fontSize: 11 }} allowDecimals={false} width={44} tickCount={4} />
            <Tooltip
              cursor={{ fill: "var(--hover)", radius: 8 } as object}
              content={({ active: on, payload }) => {
                if (!on || !payload?.length) return null;
                const p = payload[0].payload as Point;
                return (
                  <div className="min-w-[120px] rounded-xl bg-elevated px-3 py-2 text-[12px] shadow-pop">
                    <div className="text-muted">{p.sub ?? p.label}</div>
                    <div className="mt-1 flex items-center gap-2">
                      <span className="size-2 rounded-full bg-primary" />
                      <span className="text-[14px] font-semibold tabular text-foreground">{fmt(p.value)}{unit}</span>
                    </div>
                  </div>
                );
              }}
            />
            <Bar
              dataKey="value"
              maxBarSize={22}
              isAnimationActive={false}
              shape={(props: unknown) => {
                const { x, y, width, height: h, index } = props as { x: number; y: number; width: number; height: number; index: number };
                if (!h || h <= 0) return <g />;
                const r = Math.min(6, width / 2, h);
                const fill = highlightLast && index !== data.length - 1
                  ? "color-mix(in srgb, var(--primary) 30%, var(--card))"
                  : "var(--primary)";
                return (
                  <path
                    d={`M${x},${y + h} V${y + r} Q${x},${y} ${x + r},${y} H${x + width - r} Q${x + width},${y} ${x + width},${y + r} V${y + h} Z`}
                    style={{ fill }}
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

export function dailySeries(series: { date: string; minutes: number }[]): Point[] {
  return series.map((d) => ({
    label: format(toDate(d.date), "d MMM"),
    sub: format(toDate(d.date), "EEEE, d MMM"),
    value: d.minutes / 60,
  }));
}
