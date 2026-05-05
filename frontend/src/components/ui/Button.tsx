import type { ButtonHTMLAttributes, ReactNode } from "react";
import { clsx } from "clsx";

type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  children: ReactNode;
}

const variantClass: Record<ButtonVariant, string> = {
  primary: "bg-clinical-blue text-white hover:bg-blue-700 disabled:bg-blue-300",
  secondary: "border border-clinical-line bg-white text-clinical-ink hover:bg-slate-50",
  ghost: "text-clinical-ink hover:bg-slate-100",
  danger: "bg-clinical-red text-white hover:bg-red-700 disabled:bg-red-300",
};

export function Button({ variant = "primary", className, children, ...props }: ButtonProps) {
  return (
    <button
      className={clsx(
        "inline-flex h-10 items-center justify-center gap-2 rounded-md px-4 text-sm font-semibold transition focus:outline-none focus:ring-2 focus:ring-clinical-blue focus:ring-offset-2 disabled:cursor-not-allowed",
        variantClass[variant],
        className,
      )}
      {...props}
    >
      {children}
    </button>
  );
}
