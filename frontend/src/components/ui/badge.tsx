import { cn } from "@/lib/cn";
import type { Tone } from "@/lib/meta";

/** Tone → Notion colour name (see --c-* tokens). */
export const toneColor: Record<Tone, string> = {
  neutral: "default", slate: "gray", brown: "brown", blue: "blue", violet: "purple", pink: "pink",
  amber: "yellow", orange: "orange", green: "green", red: "red",
};

const tagVar = (c: string) => (c === "default" ? "var(--c-default-bg)" : `var(--c-${c}-tag)`);

/** Notion select tag. */
export function Badge({
  tone = "neutral", className, children,
}: { tone?: Tone; className?: string; children: React.ReactNode }) {
  const c = toneColor[tone];
  return (
    <span
      style={{ background: tagVar(c), color: "var(--c-tag-fg)" }}
      className={cn(
        "inline-flex h-[22px] max-w-full min-w-0 items-center rounded-[7px] px-2 text-[12px] leading-[1.2] whitespace-nowrap",
        className,
      )}
    >
      <span className="truncate [&>svg]:mr-1 [&>svg]:inline-block [&>svg]:size-3 [&>svg]:align-[-0.15em]">{children}</span>
    </span>
  );
}
