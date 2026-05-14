import { CheckCircle2, X, XCircle } from "lucide-react";

import { DataCardList, DataToolbar } from "../data";
import { Button, SeverityBadge, StatusBadge } from "../ui";
import type { ScheduleConflict } from "../../types";
import { formatDate, formatDateTime } from "./plannerUtils";

export function ConflictsDrawer({
  conflicts,
  severityFilter,
  onSeverityFilterChange,
  onClose,
  onResolve,
  onDismiss,
}: {
  conflicts: ScheduleConflict[];
  severityFilter: string;
  onSeverityFilterChange: (value: string) => void;
  onClose: () => void;
  onResolve: (conflict: ScheduleConflict) => void;
  onDismiss: (conflict: ScheduleConflict) => void;
}) {
  const filtered = conflicts
    .filter((conflict) => (severityFilter ? conflict.severity === severityFilter : true))
    .sort((left, right) => {
      const weights: Record<string, number> = { critical: 5, high: 4, important: 4, medium: 3, warning: 3, low: 2, info: 1 };
      return (weights[right.severity] ?? 0) - (weights[left.severity] ?? 0) || (left.date ?? "").localeCompare(right.date ?? "");
    });

  return (
    <aside className="fixed inset-y-0 right-0 z-40 w-full max-w-xl overflow-y-auto border-l border-stone-200 bg-white p-5 shadow-2xl">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-amber-700">Planner</p>
          <h2 className="mt-1 text-2xl font-semibold text-slate-950">Schedule notes</h2>
          <p className="mt-1 text-sm text-stone-600">Places where the Planner wants a quick human decision.</p>
        </div>
        <button type="button" className="rounded-md p-2 text-stone-500 hover:bg-stone-100 hover:text-slate-900" onClick={onClose} aria-label="Close schedule notes drawer">
          <X className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>

      <div className="mt-5">
        <DataToolbar
          filters={[
            {
              key: "severity",
              label: "Severity",
              value: severityFilter,
              onChange: onSeverityFilterChange,
              options: [
                { value: "", label: "All severities" },
                { value: "critical", label: "Critical" },
                { value: "high", label: "High" },
                { value: "medium", label: "Medium" },
                { value: "low", label: "Low" },
                { value: "info", label: "Info" },
              ],
            },
          ]}
          resultCount={filtered.length}
          totalCount={conflicts.length}
        />
        <DataCardList
          emptyTitle="No schedule notes match these filters."
          emptyDescription="Clear the severity filter or run a fresh schedule check."
          rows={filtered.map((conflict) => ({
            id: conflict.id,
            title: conflict.title,
            subtitle: `${conflict.conflict_type} · ${formatDate(conflict.date)} · created ${formatDateTime(conflict.created_at)}`,
            description: conflict.description,
            badges: (
              <>
                <SeverityBadge severity={conflict.severity} />
                <StatusBadge status={conflict.status} />
              </>
            ),
            actions: (
              <>
                <Button size="sm" variant="success" icon={<CheckCircle2 className="h-4 w-4" aria-hidden="true" />} onClick={() => onResolve(conflict)}>
                  Handled
                </Button>
                <Button size="sm" variant="ghost" icon={<XCircle className="h-4 w-4" aria-hidden="true" />} onClick={() => onDismiss(conflict)}>
                  Not needed
                </Button>
              </>
            ),
          }))}
        />
      </div>
    </aside>
  );
}
