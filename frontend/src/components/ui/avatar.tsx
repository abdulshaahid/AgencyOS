import { cn } from "@/lib/cn";

const sizes = {
  xs: "size-[18px] text-[10px]",
  sm: "size-[22px] text-[11px]",
  md: "size-7 text-[13px]",
  lg: "size-10 text-[17px]",
  xl: "size-[72px] text-[32px]",
};

/** Notion-style avatar: neutral circle with the first initial. */
export function Avatar({
  user, size = "sm", className, title,
}: {
  user: { id: number; initials: string; full_name?: string } | null | undefined;
  size?: keyof typeof sizes;
  className?: string;
  title?: string;
}) {
  if (!user) {
    return (
      <span
        title={title ?? "Unassigned"}
        className={cn("inline-flex shrink-0 items-center justify-center rounded-full shadow-[inset_0_0_0_1px_var(--border-strong)]", sizes[size], className)}
      />
    );
  }
  return (
    <span
      title={title ?? user.full_name}
      className={cn(
        "inline-flex shrink-0 items-center justify-center rounded-full bg-[var(--c-gray-tag)] leading-none text-muted uppercase select-none",
        sizes[size],
        className,
      )}
    >
      {(user.full_name?.trim()[0] ?? user.initials[0] ?? "?")}
    </span>
  );
}

export function AvatarStack({ users, max = 4 }: { users: { id: number; initials: string; full_name?: string }[]; max?: number }) {
  const shown = users.slice(0, max);
  return (
    <div className="flex -space-x-1">
      {shown.map((u) => (
        <Avatar key={u.id} user={u} className="ring-2 ring-background" />
      ))}
      {users.length > max && (
        <span className="inline-flex size-[22px] items-center justify-center rounded-full bg-[var(--c-gray-tag)] text-[10px] text-muted ring-2 ring-background">
          +{users.length - max}
        </span>
      )}
    </div>
  );
}
