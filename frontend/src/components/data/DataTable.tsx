import type { ReactNode } from "react";

import { EmptyState } from "../ui";
import { cn } from "../ui/utils";

export type DataColumn<T> = {
  key: string;
  header: string;
  render: (row: T) => ReactNode;
  className?: string;
};

export function DataTable<T>({
  rows,
  columns,
  getRowKey,
  emptyTitle,
  emptyDescription,
  mobileTitle,
  mobileMeta,
  mobileBadges,
  rowActions,
}: {
  rows: T[];
  columns: DataColumn<T>[];
  getRowKey: (row: T) => string | number;
  emptyTitle: string;
  emptyDescription?: ReactNode;
  mobileTitle?: (row: T) => ReactNode;
  mobileMeta?: (row: T) => ReactNode;
  mobileBadges?: (row: T) => ReactNode;
  rowActions?: (row: T) => ReactNode;
}) {
  if (rows.length === 0) {
    return <EmptyState title={emptyTitle} description={emptyDescription} className="py-5" />;
  }

  return (
    <>
      <div className="hidden overflow-x-auto md:block">
        <table className="min-w-full border-separate border-spacing-y-2 text-left text-sm">
          <thead className="text-xs uppercase text-stone-500">
            <tr>
              {columns.map((column) => (
                <th key={column.key} className={cn("px-3 py-1 font-semibold", column.className)}>
                  {column.header}
                </th>
              ))}
              {rowActions ? <th className="px-3 py-1 text-right font-semibold">Actions</th> : null}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={getRowKey(row)} className="bg-stone-50 align-top">
                {columns.map((column, index) => (
                  <td
                    key={column.key}
                    className={cn(
                      "border-y border-stone-200 px-3 py-2",
                      index === 0 && "rounded-l-md border-l",
                      index === columns.length - 1 && !rowActions && "rounded-r-md border-r",
                      column.className,
                    )}
                  >
                    {column.render(row)}
                  </td>
                ))}
                {rowActions ? <td className="rounded-r-md border-y border-r border-stone-200 px-3 py-2 text-right">{rowActions(row)}</td> : null}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="grid gap-3 md:hidden">
        {rows.map((row) => (
          <article key={getRowKey(row)} className="rounded-md border border-stone-200 bg-stone-50 p-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h4 className="font-semibold text-slate-900">{mobileTitle ? mobileTitle(row) : columns[0]?.render(row)}</h4>
                {mobileMeta ? <p className="mt-1 text-sm text-stone-500">{mobileMeta(row)}</p> : null}
              </div>
              {mobileBadges ? <div className="flex flex-wrap gap-1">{mobileBadges(row)}</div> : null}
            </div>
            <dl className="mt-3 grid gap-2 text-sm">
              {columns.slice(1).map((column) => (
                <div key={column.key} className="grid grid-cols-[8rem_1fr] gap-3">
                  <dt className="font-semibold text-stone-500">{column.header}</dt>
                  <dd className="min-w-0 text-slate-800">{column.render(row)}</dd>
                </div>
              ))}
            </dl>
            {rowActions ? <div className="mt-3 flex flex-wrap gap-2">{rowActions(row)}</div> : null}
          </article>
        ))}
      </div>
    </>
  );
}
