"use client";

import { DropdownMenu as M, Popover as P, Tooltip as T } from "radix-ui";
import { cn } from "@/lib/cn";

export const Menu = M.Root;
export const MenuTrigger = M.Trigger;

/** Notion menu: white panel, soft layered shadow, gray row highlight. */
export function MenuContent({ children, align = "end", className }: { children: React.ReactNode; align?: "start" | "end" | "center"; className?: string }) {
  return (
    <M.Portal>
      <M.Content
        align={align}
        sideOffset={4}
        collisionPadding={8}
        className={cn("z-50 min-w-[220px] origin-[var(--radix-dropdown-menu-content-transform-origin)] rounded-lg bg-elevated p-1 shadow-pop animate-in", className)}
      >
        {children}
      </M.Content>
    </M.Portal>
  );
}

export function MenuItem({
  children, onSelect, danger, disabled,
}: { children: React.ReactNode; onSelect?: () => void; danger?: boolean; disabled?: boolean }) {
  return (
    <M.Item
      disabled={disabled}
      onSelect={onSelect}
      className={cn(
        "flex h-7 cursor-pointer items-center gap-2 rounded-md px-2 text-[14px] outline-none select-none",
        "data-[highlighted]:bg-hover data-[disabled]:pointer-events-none data-[disabled]:opacity-40 [&_svg]:size-4 [&_svg]:text-foreground/80",
        danger && "text-danger-fg [&_svg]:!text-danger-fg",
      )}
    >
      {children}
    </M.Item>
  );
}

export function MenuLabel({ children }: { children: React.ReactNode }) {
  return <M.Label className="truncate px-2 pt-1.5 pb-1 text-[12px] font-medium text-subtle">{children}</M.Label>;
}

export function MenuSeparator() {
  return <M.Separator className="-mx-1 my-1 h-px bg-border" />;
}

export const Popover = P.Root;
export const PopoverTrigger = P.Trigger;
export function PopoverContent({ children, className, align = "end" }: { children: React.ReactNode; className?: string; align?: "start" | "end" | "center" }) {
  return (
    <P.Portal>
      <P.Content
        align={align}
        sideOffset={4}
        collisionPadding={8}
        className={cn("z-50 origin-[var(--radix-popover-content-transform-origin)] rounded-lg bg-elevated shadow-pop animate-in focus:outline-none", className)}
      >
        {children}
      </P.Content>
    </P.Portal>
  );
}

/** Notion tooltip: small dark label. */
export function Tip({ label, children, side = "top" }: { label: React.ReactNode; children: React.ReactNode; side?: "top" | "right" | "bottom" | "left" }) {
  return (
    <T.Provider delayDuration={400}>
      <T.Root>
        <T.Trigger asChild>{children}</T.Trigger>
        <T.Portal>
          <T.Content side={side} sideOffset={4} className="z-50 rounded-md bg-[rgb(15,15,15)] px-2 py-1 text-[12px] font-medium text-white/90 animate-fade dark:bg-[rgb(47,47,47)]">
            {label}
          </T.Content>
        </T.Portal>
      </T.Root>
    </T.Provider>
  );
}
