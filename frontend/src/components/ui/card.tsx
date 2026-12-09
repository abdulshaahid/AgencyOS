import Link from "next/link";
import { cn } from "@/lib/cn";

/** Soft panel: a quiet warm-gray fill with generous corners, no border. */
export function Card({ className, children, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div className={cn("rounded-xl bg-card", className)} {...props}>
      {children}
    </div>
  );
}

export type Hue = "gray" | "blue" | "green" | "orange" | "red" | "purple" | "yellow" | "pink" | "brown";

/** Callout block: tinted fill, icon on the left. */
export function Callout({
  icon, children, className, tone,
}: { icon?: React.ReactNode; children: React.ReactNode; className?: string; tone?: Hue }) {
  return (
    <div
      className={cn("flex gap-3 rounded-xl px-4 py-3.5 text-[14px]", className)}
      style={{ background: tone && tone !== "gray" ? `var(--c-${tone}-bg)` : "var(--callout)" }}
    >
      {icon && <span className="mt-[1px] shrink-0 text-foreground [&_svg]:size-[18px]">{icon}</span>}
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  );
}

/** Small rounded square holding an icon, tinted with a Notion colour. */
export function IconBadge({ hue = "gray", children, className }: { hue?: Hue; children: React.ReactNode; className?: string }) {
  return (
    <span
      className={cn("flex size-8 shrink-0 items-center justify-center rounded-[10px] [&_svg]:size-[17px]", className)}
      style={{ background: `var(--c-${hue}-bg)`, color: `var(--c-${hue})` }}
    >
      {children}
    </span>
  );
}

export function CardHeader({
  title, description, action, icon, hue, className,
}: { title: React.ReactNode; description?: React.ReactNode; action?: React.ReactNode; icon?: React.ReactNode; hue?: Hue; className?: string }) {
  return (
    <div className={cn("flex items-center justify-between gap-3", className)}>
      <div className="flex min-w-0 items-center gap-2.5">
        {icon && <IconBadge hue={hue}>{icon}</IconBadge>}
        <div className="min-w-0">
          <h3 className="truncate text-[14px] font-semibold text-foreground">{title}</h3>
          {description && <p className="truncate text-[12px] text-muted">{description}</p>}
        </div>
      </div>
      {action}
    </div>
  );
}

const toneHue: Record<string, Hue> = { default: "blue", danger: "red", warn: "orange", good: "green" };

export function StatCard({
  label, value, hint, icon, tone = "default", href, hue,
}: {
  label: string; value: React.ReactNode; hint?: React.ReactNode; icon?: React.ReactNode;
  tone?: "default" | "danger" | "warn" | "good"; href?: string; hue?: Hue;
}) {
  const body = (
    <Card className={cn("flex h-full flex-col p-4 [container-type:inline-size]", href && "transition-colors duration-150 hover:bg-card-hover")}>
      <div className="flex items-start justify-between gap-2">
        <span className="pt-1 text-[13px] font-medium text-muted">{label}</span>
        {icon && <IconBadge hue={hue ?? toneHue[tone]} className="max-[400px]:hidden">{icon}</IconBadge>}
      </div>
      <div
        className={cn(
          "mt-2 text-[clamp(17px,10.5cqi,28px)] leading-none font-semibold tracking-[-0.01em] whitespace-nowrap tabular",
          tone === "danger" && "text-danger-fg", tone === "warn" && "text-warning",
        )}
      >
        {value}
      </div>
      {hint && <div className="mt-2 text-[12px] text-muted">{hint}</div>}
    </Card>
  );
  return href ? <Link href={href} className="block rounded-xl">{body}</Link> : body;
}

export function Progress({ value, className, tone = "primary" }: { value: number; className?: string; tone?: "primary" | "danger" | "good" | "warn" }) {
  const pct = Math.max(0, Math.min(100, value));
  return (
    <div className={cn("h-1.5 w-full overflow-hidden rounded-full bg-[color-mix(in_srgb,var(--foreground)_8%,transparent)]", className)}>
      <div
        className={cn(
          "h-full rounded-full transition-[width] duration-500 ease-out",
          tone === "primary" && "bg-primary",
          tone === "danger" && "bg-danger",
          tone === "good" && "bg-[var(--c-green)]",
          tone === "warn" && "bg-warning",
        )}
        style={{ width: `${pct}%` }}
      />
    </div>
  );
}
