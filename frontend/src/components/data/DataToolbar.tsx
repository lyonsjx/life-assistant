import type { ReactNode } from "react";
import { Search } from "lucide-react";

import { SortSelect, type SortOption } from "./SortSelect";

export type ToolbarFilter = {
  key: string;
  label: string;
  value: string;
  options: Array<{ value: string; label: string }>;
  onChange: (value: string) => void;
};

export function DataToolbar({
  searchValue,
  onSearchChange,
  searchLabel = "Search",
  searchPlaceholder = "Search",
  filters = [],
  sortValue,
  onSortChange,
  sortOptions = [],
  resultCount,
  totalCount,
  actions,
  children,
}: {
  searchValue?: string;
  onSearchChange?: (value: string) => void;
  searchLabel?: string;
  searchPlaceholder?: string;
  filters?: ToolbarFilter[];
  sortValue?: string;
  onSortChange?: (value: string) => void;
  sortOptions?: SortOption[];
  resultCount?: number;
  totalCount?: number;
  actions?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <div className="mb-4 grid gap-3 rounded-lg border border-stone-200 bg-stone-50 p-3">
      <div className="grid gap-3 lg:grid-cols-[minmax(220px,1fr)_auto] lg:items-end">
        <div className="grid gap-3 md:grid-cols-[minmax(220px,1fr)_auto] md:items-end">
          {onSearchChange ? (
            <label className="grid gap-1 text-sm font-semibold text-slate-700">
              <span>{searchLabel}</span>
              <span className="relative">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-stone-400" aria-hidden="true" />
                <input
                  className="min-h-10 w-full rounded-md border border-stone-300 bg-white py-2 pl-9 pr-3 text-sm font-medium text-slate-800 outline-none transition placeholder:text-stone-400 focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                  value={searchValue ?? ""}
                  onChange={(event) => onSearchChange(event.target.value)}
                  placeholder={searchPlaceholder}
                />
              </span>
            </label>
          ) : null}

          {sortValue !== undefined && onSortChange && sortOptions.length > 0 ? (
            <SortSelect value={sortValue} options={sortOptions} onChange={onSortChange} />
          ) : null}
        </div>

        {actions ? <div className="flex flex-wrap justify-start gap-2 lg:justify-end">{actions}</div> : null}
      </div>

      {filters.length > 0 ? (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          {filters.map((filter) => (
            <label key={filter.key} className="grid gap-1 text-sm font-semibold text-slate-700">
              <span>{filter.label}</span>
              <select
                className="min-h-10 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-medium text-slate-800 outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                value={filter.value}
                onChange={(event) => filter.onChange(event.target.value)}
              >
                {filter.options.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
          ))}
        </div>
      ) : null}

      {children ? <div>{children}</div> : null}

      {resultCount !== undefined && totalCount !== undefined ? (
        <p className="text-xs font-medium text-stone-500">
          Showing {resultCount} of {totalCount}
        </p>
      ) : null}
    </div>
  );
}
