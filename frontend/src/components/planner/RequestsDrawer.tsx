import { CalendarPlus, Loader2, Play, X } from "lucide-react";

import { DataCardList, DataToolbar } from "../data";
import { Button, StatusBadge } from "../ui";
import type { ScheduleRequest } from "../../types";
import { formatDate } from "./plannerUtils";
import { recurrenceSummary } from "./ScheduleRequestDrawer";

export function RequestsDrawer({
  requests,
  isLoading,
  isProcessing,
  statusFilter,
  onStatusFilterChange,
  onClose,
  onNewRequest,
  onProcessPending,
}: {
  requests: ScheduleRequest[];
  isLoading: boolean;
  isProcessing: boolean;
  statusFilter: string;
  onStatusFilterChange: (value: string) => void;
  onClose: () => void;
  onNewRequest: () => void;
  onProcessPending: () => void;
}) {
  const filtered = requests.filter((request) => (statusFilter ? request.status === statusFilter : true));

  return (
    <aside className="fixed inset-y-0 right-0 z-40 w-full max-w-xl overflow-y-auto border-l border-stone-200 bg-white p-5 shadow-2xl">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-cyan-700">Planner</p>
          <h2 className="mt-1 text-2xl font-semibold text-slate-950">Requests</h2>
          <p className="mt-1 text-sm text-stone-600">Things you want the Planner to fit into real time.</p>
        </div>
        <button type="button" className="rounded-md p-2 text-stone-500 hover:bg-stone-100 hover:text-slate-900" onClick={onClose} aria-label="Close requests drawer">
          <X className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>

      <div className="mt-5 flex flex-wrap gap-2">
        <Button variant="primary" icon={<CalendarPlus className="h-4 w-4" aria-hidden="true" />} onClick={onNewRequest}>
          New request
        </Button>
        <Button icon={isProcessing ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <Play className="h-4 w-4" aria-hidden="true" />} disabled={isProcessing} onClick={onProcessPending}>
          Place requests
        </Button>
      </div>

      <div className="mt-5">
        <DataToolbar
          filters={[
            {
              key: "status",
              label: "Status",
              value: statusFilter,
              onChange: onStatusFilterChange,
              options: [
                { value: "", label: "All statuses" },
                { value: "pending", label: "Pending" },
                { value: "scheduled", label: "Scheduled" },
                { value: "rejected", label: "Rejected" },
                { value: "cancelled", label: "Cancelled" },
              ],
            },
          ]}
          resultCount={filtered.length}
          totalCount={requests.length}
        />
        {isLoading ? <p className="mb-3 text-sm text-stone-500">Loading requests...</p> : null}
        <DataCardList
          emptyTitle="No schedule requests match these filters."
          emptyDescription="Create a request, clear the status filter, or let Today run without adding anything new."
          rows={filtered.map((request) => {
            const repeat = recurrenceSummary(request.recurrence_rule);
            return {
              id: request.id,
              title: request.title,
              subtitle: `${request.requested_category} · ${request.estimated_minutes} min · ${request.priority}`,
              meta: `${repeat ? `${repeat} · ` : ""}${formatDate(request.earliest_date)} to ${request.latest_date ? formatDate(request.latest_date) : "ongoing"}${request.preferred_time_of_day ? ` · prefers ${request.preferred_time_of_day}` : ""}`,
              description: request.notes ?? request.description,
              badges: <StatusBadge status={request.status} />,
            };
          })}
        />
      </div>
    </aside>
  );
}
