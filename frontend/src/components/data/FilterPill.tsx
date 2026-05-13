import { X } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "../ui/utils";

export function FilterPill({
  label,
  value,
  onRemove,
  className,
}: {
  label: string;
  value?: ReactNode;
  onRemove?: () => void;
  className?: string;
}) {
  return (
    <span className={cn("inline-flex min-h-8 items-center gap-2 rounded-full border border-stone-200 bg-stone-50 px-3 py-1 text-xs font-semibold text-slate-700", className)}>
      <span>{label}</span>
      {value ? <span className="font-medium text-stone-500">{value}</span> : null}
      {onRemove ? (
        <button type="button" className="rounded-full p-0.5 text-stone-500 hover:bg-stone-200 hover:text-slate-900" onClick={onRemove} aria-label={`Remove ${label} filter`}>
          <X className="h-3.5 w-3.5" aria-hidden="true" />
        </button>
      ) : null}
    </span>
  );
}
