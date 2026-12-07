import { forwardRef, type ButtonHTMLAttributes } from "react";
import { CircleNotchIcon } from "@phosphor-icons/react";
import { cn } from "@/lib/cn";

type Variant = "primary" | "secondary" | "ghost" | "danger" | "outline" | "tinted";
type Size = "sm" | "md" | "lg" | "icon" | "icon-sm";

const variants: Record<Variant, string> = {
  primary: "bg-primary text-primary-foreground hover:bg-primary-hover",
  tinted: "bg-primary-soft text-primary hover:bg-[rgba(35,131,226,0.2)]",
  secondary: "text-foreground shadow-[inset_0_0_0_1px_var(--border-strong)] hover:bg-hover active:bg-active",
  outline: "text-foreground shadow-[inset_0_0_0_1px_var(--border-strong)] hover:bg-hover active:bg-active",
  ghost: "text-muted hover:bg-hover hover:text-foreground active:bg-active",
  danger: "text-danger-fg shadow-[inset_0_0_0_1px_rgba(235,87,87,0.5)] hover:bg-[rgba(235,87,87,0.1)]",
};
const sizes: Record<Size, string> = {
  sm: "h-7 px-2 text-[14px] gap-1.5 rounded-md",
  md: "h-8 px-3 text-[14px] gap-1.5 rounded-md",
  lg: "h-9 px-4 text-[14px] gap-2 rounded-md",
  icon: "size-7 rounded-md",
  "icon-sm": "size-6 rounded-md",
};

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
  loading?: boolean;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { className, variant = "secondary", size = "md", loading, disabled, children, type = "button", ...props },
  ref,
) {
  return (
    <button
      ref={ref}
      type={type}
      disabled={disabled || loading}
      className={cn(
        "inline-flex shrink-0 items-center justify-center font-medium whitespace-nowrap select-none",
        "transition-colors duration-[20ms] ease-in",
        "disabled:pointer-events-none disabled:opacity-40 [&_svg]:size-4 [&_svg]:shrink-0",
        variants[variant],
        sizes[size],
        className,
      )}
      {...props}
    >
      {loading && <CircleNotchIcon className="animate-spin" />}
      {children}
    </button>
  );
});
