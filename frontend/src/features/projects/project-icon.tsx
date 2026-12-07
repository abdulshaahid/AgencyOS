import { cn } from "@/lib/cn";
import type { Project } from "@/lib/types";

const sizes = {
  sm: "size-5 rounded-md text-[10px]",
  md: "size-8 rounded-md text-[12px]",
  lg: "size-[52px] rounded-lg text-[18px] max-sm:size-10 max-sm:text-[15px]",
};

/** Project "page icon": a quiet gray tile with the project key. */
export function ProjectIcon({ p, size = "md" }: { p: Pick<Project, "color" | "key">; size?: keyof typeof sizes }) {
  return (
    <span className={cn("flex shrink-0 items-center justify-center bg-[var(--c-gray-tag)] font-semibold text-muted", sizes[size])}>
      {size === "sm" ? p.key[0] : p.key.slice(0, 3)}
    </span>
  );
}
