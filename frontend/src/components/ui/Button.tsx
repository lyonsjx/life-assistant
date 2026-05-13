import type { ButtonHTMLAttributes, ReactNode } from "react";

import { cn } from "./utils";

type ButtonVariant = "primary" | "secondary" | "success" | "destructive" | "ghost";
type ButtonSize = "sm" | "md" | "icon";

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
  size?: ButtonSize;
  icon?: ReactNode;
};

const variantClasses: Record<ButtonVariant, string> = {
  primary: "bg-cyan-800 text-white hover:bg-cyan-900 disabled:bg-stone-400 disabled:text-white",
  secondary: "border border-stone-300 bg-white text-slate-700 hover:border-cyan-700 hover:text-cyan-800 disabled:bg-stone-100 disabled:text-stone-400",
  success: "border border-emerald-200 bg-emerald-50 text-emerald-800 hover:bg-emerald-100 disabled:bg-stone-100 disabled:text-stone-500",
  destructive: "border border-rose-200 bg-rose-50 text-rose-800 hover:bg-rose-100 disabled:bg-stone-100 disabled:text-stone-500",
  ghost: "text-slate-700 hover:bg-stone-100 hover:text-cyan-800 disabled:text-stone-400",
};

const sizeClasses: Record<ButtonSize, string> = {
  sm: "min-h-9 px-3 py-1.5 text-xs",
  md: "min-h-10 px-4 py-2 text-sm",
  icon: "min-h-10 w-10 p-2 text-sm",
};

export function Button({ variant = "secondary", size = "md", icon, className, children, ...props }: ButtonProps) {
  return (
    <button
      type={props.type ?? "button"}
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-md font-semibold transition focus:outline-none focus:ring-2 focus:ring-cyan-700 focus:ring-offset-2 disabled:cursor-not-allowed",
        variantClasses[variant],
        sizeClasses[size],
        className,
      )}
      {...props}
    >
      {icon}
      {children}
    </button>
  );
}
