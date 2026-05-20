import type { FormEvent } from "react";
import { Loader2, X } from "lucide-react";

import { FormField, fieldDescribedBy } from "../forms";
import { Button } from "../ui";
import type { NewScheduleRequest } from "../../types";

export type ScheduleRequestForm = {
  title: string;
  requested_category: string;
  priority: string;
  rigidity: string;
  estimated_minutes: string;
  earliest_date: string;
  latest_date: string;
  preferred_days: string;
  preferred_time_of_day: string;
  notes: string;
};

export function buildScheduleRequestPayload(form: ScheduleRequestForm): NewScheduleRequest {
  return {
    title: form.title.trim(),
    description: form.notes.trim() || null,
    source_module: "planner",
    source_object_type: null,
    source_object_id: null,
    requested_category: form.requested_category.trim() || "admin",
    estimated_minutes: Math.max(5, Number(form.estimated_minutes) || 30),
    priority: form.priority,
    rigidity: form.rigidity,
    earliest_date: form.earliest_date || null,
    latest_date: form.latest_date || form.earliest_date || null,
    preferred_days: form.preferred_days.trim() || null,
    preferred_time_of_day: form.preferred_time_of_day || null,
    avoid_before_time: null,
    avoid_after_time: null,
    recurrence_rule: null,
    status: "pending",
    notes: form.notes.trim() || null,
  };
}

export function ScheduleRequestDrawer({
  form,
  isSaving,
  onClose,
  onSubmit,
  onChange,
}: {
  form: ScheduleRequestForm;
  isSaving: boolean;
  onClose: () => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  onChange: (form: ScheduleRequestForm) => void;
}) {
  const inputClass = "min-h-10 rounded-md border border-stone-300 px-3 py-2 text-sm outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100";
  return (
    <aside className="fixed inset-y-0 right-0 z-50 w-full max-w-lg overflow-y-auto border-l border-stone-200 bg-white p-5 shadow-2xl">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-cyan-700">Schedule Request</p>
          <h2 className="mt-1 text-2xl font-semibold text-slate-950">New request</h2>
          <p className="mt-1 text-sm text-stone-600">Requests go through the Planner instead of forcing blocks directly onto the calendar.</p>
        </div>
        <button type="button" className="rounded-md p-2 text-stone-500 hover:bg-stone-100 hover:text-slate-900" onClick={onClose} aria-label="Close schedule request drawer">
          <X className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>

      <form onSubmit={onSubmit} className="mt-5 grid min-h-[calc(100vh-9rem)] gap-4">
        <div className="grid gap-4 pb-3">
          <FormField id="planner-request-title" label="Title" required helperText="Name the block the Planner should find time for.">
            <input id="planner-request-title" className={inputClass} value={form.title} onChange={(event) => onChange({ ...form, title: event.target.value })} required />
          </FormField>
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField id="planner-request-category" label="Category" helperText="Used for calendar color, load limits, and review summaries.">
              <input id="planner-request-category" className={inputClass} value={form.requested_category} onChange={(event) => onChange({ ...form, requested_category: event.target.value })} />
            </FormField>
            <FormField id="planner-request-minutes" label="Estimated minutes" helperText="How long this usually takes. The Planner uses this to find a slot.">
              <input id="planner-request-minutes" aria-describedby={fieldDescribedBy("planner-request-minutes", "How long this usually takes. The Planner uses this to find a slot.")} className={inputClass} type="number" min={5} step={5} value={form.estimated_minutes} onChange={(event) => onChange({ ...form, estimated_minutes: event.target.value })} />
            </FormField>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField id="planner-request-priority" label="Priority" helperText="Higher priority requests are scheduled first.">
              <select id="planner-request-priority" aria-describedby={fieldDescribedBy("planner-request-priority", "Higher priority requests are scheduled first.")} className={inputClass} value={form.priority} onChange={(event) => onChange({ ...form, priority: event.target.value })}>
                {["low", "medium", "high", "critical"].map((priority) => <option key={priority} value={priority}>{priority}</option>)}
              </select>
            </FormField>
            <FormField id="planner-request-rigidity" label="Rigidity" helperText="Fixed items should not move. Flexible items can be placed where they fit.">
              <select id="planner-request-rigidity" aria-describedby={fieldDescribedBy("planner-request-rigidity", "Fixed items should not move. Flexible items can be placed where they fit.")} className={inputClass} value={form.rigidity} onChange={(event) => onChange({ ...form, rigidity: event.target.value })}>
                {["flexible", "anchored", "fixed"].map((rigidity) => <option key={rigidity} value={rigidity}>{rigidity}</option>)}
              </select>
            </FormField>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField id="planner-request-earliest" label="Earliest date" helperText="The first date this could be scheduled.">
              <input id="planner-request-earliest" className={inputClass} type="date" value={form.earliest_date} onChange={(event) => onChange({ ...form, earliest_date: event.target.value })} />
            </FormField>
            <FormField id="planner-request-latest" label="Latest date" helperText="The last acceptable date. Leave equal to earliest for same-day requests.">
              <input id="planner-request-latest" className={inputClass} type="date" value={form.latest_date} onChange={(event) => onChange({ ...form, latest_date: event.target.value })} />
            </FormField>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField id="planner-request-days" label="Preferred days" optional helperText="Example: monday,wednesday,friday.">
              <input id="planner-request-days" className={inputClass} placeholder="monday,wednesday" value={form.preferred_days} onChange={(event) => onChange({ ...form, preferred_days: event.target.value })} />
            </FormField>
            <FormField id="planner-request-time" label="Preferred time" optional helperText="Used by the Planner when finding a time block.">
              <input id="planner-request-time" className={inputClass} type="time" value={form.preferred_time_of_day} onChange={(event) => onChange({ ...form, preferred_time_of_day: event.target.value })} />
            </FormField>
          </div>
          <FormField id="planner-request-notes" label="Notes" optional>
            <textarea id="planner-request-notes" className={`${inputClass} min-h-24`} value={form.notes} onChange={(event) => onChange({ ...form, notes: event.target.value })} />
          </FormField>
        </div>
        <div className="sticky bottom-0 -mx-5 mt-auto flex flex-wrap gap-2 border-t border-stone-200 bg-white/95 px-5 py-4 backdrop-blur">
          <Button variant="primary" type="submit" disabled={isSaving} icon={isSaving ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : undefined}>
            Create Request
          </Button>
          <Button type="button" onClick={onClose}>Cancel</Button>
        </div>
      </form>
    </aside>
  );
}
