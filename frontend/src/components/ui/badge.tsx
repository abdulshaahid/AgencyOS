import { cn } from "@/lib/cn";
import type { Tone } from "@/lib/meta";

/** Tone → Notion colour name (see --c-* tokens). */
export const toneColor: Record<Tone, string> = {
  neutral: "default", slate: "gray", brown: "brown", blue: "blue", violet: "purple", pink: "pink",
  amber: "yellow", orange: "orange", green: "green", red: "red",
};

const dotVar = (c: string) => (c === "default" ? "var(--c-gray)" : `var(--c-${c})`);
const tagVar = (c: string) => (c === "default" ? "var(--c-default-bg)" : `var(--c-${c}-tag)`);

export const dotTones: Record<Tone, string> = Object.fromEntries(
  Object.entries(toneColor).map(([t, c]) => [t, c === "default" ? "bg-[var(--c-gray)]" : `bg-[var(--c-${c})]`]),
) as Record<Tone, string>;

/** Notion select tag (square-ish) or, with `dot`, a status pill. */
export function Badge({
  tone = "neutral", dot, className, children,
}: { tone?: Tone; dot?: boolean; className?: string; children: React.ReactNode }) {
  const c = toneColor[tone];
  return (
    <span
      style={{ background: tagVar(c), color: "var(--c-tag-fg)" }}
      className={cn(
        "inline-flex h-[22px] max-w-full min-w-0 items-center gap-1.5 px-2 text-[12px] leading-[1.2] whitespace-nowrap",
        dot ? "rounded-full pr-2.5" : "rounded-[7px]",
        className,
      )}
    >
      {dot && <span className="size-2 shrink-0 rounded-full" style={{ background: dotVar(c) }} />}
      <span className="truncate">{children}</span>
    </span>
  );
}
