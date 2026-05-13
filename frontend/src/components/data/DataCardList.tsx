import type { ReactNode } from "react";

import { EmptyState } from "../ui";
import { cn } from "../ui/utils";

export type DataCardRow = {
  id: string | number;
  title: ReactNode;
  subtitle?: ReactNode;
  meta?: ReactNode;
  description?: ReactNode;
  badges?: ReactNode;
  actions?: ReactNode;
};

export function DataCardList({
  rows,
  emptyTitle,
  emptyDescription,
  className,
}: {
  rows: DataCardRow[];
  emptyTitle: string;
  emptyDescription?: ReactNode;
  className?: string;
}) {
  if (rows.length === 0) {
    return <EmptyState title={emptyTitle} description={emptyDescription} className="py-5" />;
  }

  return (
    <div className={cn("grid gap-3", className)}>
      {rows.map((row) => (
        <article key={row.id} className="grid gap-3 rounded-md border border-stone-200 bg-stone-50 p-3 sm:grid-cols-[1fr_auto] sm:items-start">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h4 className="min-w-0 break-words font-semibold text-slate-900">{row.title}</h4>
              {row.badges}
            </div>
            {row.subtitle ? <p className="mt-1 text-sm font-medium text-stone-600">{row.subtitle}</p> : null}
            {row.meta ? <p className="mt-1 text-sm text-stone-500">{row.meta}</p> : null}
            {row.description ? <div className="mt-2 text-sm leading-6 text-stone-600">{row.description}</div> : null}
          </div>
          {row.actions ? <div className="flex flex-wrap gap-2 sm:justify-end">{row.actions}</div> : null}
        </article>
      ))}
    </div>
  );
}
