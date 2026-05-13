import type { ReactNode } from "react";

import { cn } from "./utils";

type BadgeProps = {
  children: ReactNode;
  className?: string;
};

function Badge({ children, className }: BadgeProps) {
  return <span className={cn("inline-flex items-center rounded-full border px-2 py-1 text-xs font-semibold capitalize", className)}>{children}</span>;
}

export function StatusBadge({ status }: { status: string }) {
  const value = status.toLowerCase();
  const className = ["completed", "connected", "synced", "ok", "active", "resolved", "success"].includes(value)
    ? "border-emerald-200 bg-emerald-50 text-emerald-800"
    : ["failed", "error", "critical", "blocked", "overdue", "cancelled"].includes(value)
      ? "border-rose-200 bg-rose-50 text-rose-800"
      : ["pending", "processing", "snoozed", "warning", "needs_review", "needs_mapping"].includes(value)
        ? "border-amber-200 bg-amber-50 text-amber-800"
        : ["skipped", "dismissed", "disabled", "archived"].includes(value)
          ? "border-stone-200 bg-stone-100 text-stone-700"
          : "border-cyan-200 bg-cyan-50 text-cyan-800";
  return <Badge className={className}>{status.split("_").join(" ")}</Badge>;
}

export function SeverityBadge({ severity }: { severity: string }) {
  const value = severity.toLowerCase();
  const className = ["critical", "error"].includes(value)
    ? "border-rose-200 bg-rose-50 text-rose-800"
    : ["important", "high", "warning"].includes(value)
      ? "border-amber-200 bg-amber-50 text-amber-800"
      : "border-stone-200 bg-stone-100 text-stone-700";
  return <Badge className={className}>{severity}</Badge>;
}

export function CategoryBadge({ category }: { category: string }) {
  const value = category.toLowerCase();
  const className = value === "fitness"
    ? "border-emerald-200 bg-emerald-50 text-emerald-800"
    : value === "meals" || value === "meal"
      ? "border-orange-200 bg-orange-50 text-orange-800"
      : value === "housework"
        ? "border-sky-200 bg-sky-50 text-sky-800"
        : value === "finance"
          ? "border-violet-200 bg-violet-50 text-violet-800"
          : value === "review"
            ? "border-rose-200 bg-rose-50 text-rose-800"
            : "border-stone-200 bg-stone-100 text-stone-700";
  return <Badge className={className}>{category || "other"}</Badge>;
}
