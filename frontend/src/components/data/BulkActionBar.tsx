import type { ReactNode } from "react";

export function BulkActionBar({
  selectedCount,
  onClearSelection,
  children,
}: {
  selectedCount: number;
  onClearSelection?: () => void;
  children?: ReactNode;
}) {
  if (selectedCount <= 0) {
    return null;
  }

  return (
    <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-cyan-200 bg-cyan-50 px-4 py-3 text-sm">
      <span className="font-semibold text-cyan-950">{selectedCount} selected</span>
      <div className="flex flex-wrap gap-2">
        {children}
        {onClearSelection ? (
          <button type="button" className="rounded-md border border-cyan-300 bg-white px-3 py-2 font-semibold text-cyan-900 hover:border-cyan-700" onClick={onClearSelection}>
            Clear
          </button>
        ) : null}
      </div>
    </div>
  );
}
