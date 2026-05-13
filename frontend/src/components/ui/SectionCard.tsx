import type { ReactNode } from "react";

import { cn } from "./utils";

type SectionCardProps = {
  title?: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  bodyClassName?: string;
};

export function SectionCard({ title, description, actions, children, className, bodyClassName }: SectionCardProps) {
  const hasHeader = title || description || actions;

  return (
    <section className={cn("rounded-lg border border-stone-200 bg-white shadow-sm", className)}>
      {hasHeader ? (
        <div className="flex flex-col gap-3 border-b border-stone-100 p-5 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0">
            {title ? <h3 className="text-lg font-semibold text-slate-950">{title}</h3> : null}
            {description ? <div className="mt-1 text-sm leading-6 text-stone-600">{description}</div> : null}
          </div>
          {actions ? <div className="flex flex-wrap gap-2 sm:justify-end">{actions}</div> : null}
        </div>
      ) : null}
      <div className={cn(hasHeader ? "p-5" : "p-5", bodyClassName)}>{children}</div>
    </section>
  );
}
