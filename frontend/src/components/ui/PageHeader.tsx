import type { ReactNode } from "react";

import { cn } from "./utils";

type PageHeaderProps = {
  eyebrow?: string;
  title: string;
  description?: ReactNode;
  primaryActions?: ReactNode;
  secondaryActions?: ReactNode;
  children?: ReactNode;
  className?: string;
};

export function PageHeader({ eyebrow, title, description, primaryActions, secondaryActions, children, className }: PageHeaderProps) {
  return (
    <section className={cn("rounded-lg border border-stone-200 bg-white p-5 shadow-sm", className)}>
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0">
          {eyebrow ? <p className="text-xs font-semibold uppercase tracking-wide text-cyan-800">{eyebrow}</p> : null}
          <h2 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">{title}</h2>
          {description ? <div className="mt-1 text-sm leading-6 text-stone-600">{description}</div> : null}
        </div>
        {primaryActions || secondaryActions ? (
          <div className="flex flex-wrap items-center gap-2 lg:justify-end">
            {secondaryActions}
            {primaryActions}
          </div>
        ) : null}
      </div>
      {children}
    </section>
  );
}
