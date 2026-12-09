"use client";

import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

interface Row { label: string; a: number; b: number }

const compact = (n: number) => (Math.abs(n) >= 1e7 ? `${(n / 1e7).toFixed(1)}Cr` : Math.abs(n) >= 1e5 ? `${(n / 1e5).toFixed(1)}L` : Math.abs(n) >= 1e3 ? `${(n / 1e3).toFixed(0)}k` : String(Math.round(n)));
const inr = (n: number) => `₹${n.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;

function rounded(fill: string) {
  return function Shape(props: unknown) {
    const { x, y, width, height: h } = props as { x: number; y: number; width: number; height: number };
    if (!h || h <= 0) return <g />;
    const r = Math.min(4, width / 2, h);
    return <path d={`M${x},${y + h} V${y + r} Q${x},${y} ${x + r},${y} H${x + width - r} Q${x + width},${y} ${x + width},${y + r} V${y + h} Z`} style={{ fill }} />;
  };
}

/** Two money series side by side per period (e.g. revenue vs expenses), one shared axis, legend + hover. */
export function PairBars({ data, labels, height = 220 }: { data: Row[]; labels: [string, string]; height?: number }) {
  return (
    <div className="w-full">
      <div className="mb-2 flex gap-4 text-[12px] text-muted">
        <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-sm" style={{ background: "var(--chart-a)" }} />{labels[0]}</span>
        <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-sm" style={{ background: "var(--chart-b)" }} />{labels[1]}</span>
      </div>
      <div style={{ height }} className="w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 6, right: 0, left: -10, bottom: 0 }} barCategoryGap="28%" barGap={2}>
            <CartesianGrid vertical={false} stroke="var(--border)" strokeDasharray="3 4" />
            <XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fill: "var(--subtle)", fontSize: 11 }} tickMargin={8} />
            <YAxis tickLine={false} axisLine={false} tick={{ fill: "var(--subtle)", fontSize: 11 }} tickFormatter={compact} width={48} tickCount={4} />
            <Tooltip
              cursor={{ fill: "var(--hover)", radius: 6 } as object}
              content={({ active, payload }) => {
                if (!active || !payload?.length) return null;
                const p = payload[0].payload as Row;
                return (
                  <div className="min-w-[160px] rounded-xl bg-elevated px-3 py-2 text-[12px] shadow-pop">
                    <div className="mb-1 text-muted">{p.label}</div>
                    {([[labels[0], p.a, "var(--chart-a)"], [labels[1], p.b, "var(--chart-b)"]] as const).map(([l, v, c]) => (
                      <div key={l} className="flex items-center justify-between gap-3"><span className="flex items-center gap-1.5"><span className="size-2 rounded-sm" style={{ background: c }} />{l}</span><span className="font-semibold tabular text-foreground">{inr(v)}</span></div>
                    ))}
                    <div className="mt-1 flex justify-between gap-3 border-t border-border pt-1"><span className="text-muted">Difference</span><span className="font-semibold tabular text-foreground">{inr(p.a - p.b)}</span></div>
                  </div>
                );
              }}
            />
            <Bar dataKey="a" maxBarSize={18} isAnimationActive={false} shape={rounded("var(--chart-a)")} />
            <Bar dataKey="b" maxBarSize={18} isAnimationActive={false} shape={rounded("var(--chart-b)")} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
