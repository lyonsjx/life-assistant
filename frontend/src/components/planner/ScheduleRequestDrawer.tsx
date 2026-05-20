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
  repeat_mode: string;
  repeat_weekly_days: string;
  repeat_month_day: string;
  notes: string;
};

const WEEKDAY_OPTIONS = [
  { code: "MO", label: "Mon" },
  { code: "TU", label: "Tue" },
  { code: "WE", label: "Wed" },
  { code: "TH", label: "Thu" },
  { code: "FR", label: "Fri" },
  { code: "SA", label: "Sat" },
  { code: "SU", label: "Sun" },
];

export function buildRecurrenceRule(form: ScheduleRequestForm): string | null {
  if (form.repeat_mode === "daily") return "FREQ=DAILY";
  if (form.repeat_mode === "weekdays") return "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR";
  if (form.repeat_mode === "weekly") {
    const days = form.repeat_weekly_days
      .split(",")
      .map((day) => day.trim().toUpperCase())
      .filter((day) => WEEKDAY_OPTIONS.some((option) => option.code === day));
    return days.length ? `FREQ=WEEKLY;BYDAY=${days.join(",")}` : null;
  }
  if (form.repeat_mode === "monthly") {
    const day = Math.max(1, Math.min(31, Number(form.repeat_month_day) || 1));
    return `FREQ=MONTHLY;BYMONTHDAY=${day}`;
  }
  return null;
}

export function recurrenceSummary(rule: string | null | undefined): string | null {
  if (!rule) return null;
  const normalized = rule.trim().toUpperCase();
  if (normalized === "DAILY" || normalized === "FREQ=DAILY") return "Repeats daily";
  if (normalized === "WEEKDAYS" || normalized === "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR") return "Repeats weekdays";
  if (normalized === "WEEKLY") return "Repeats weekly";
  if (normalized.startsWith("FREQ=WEEKLY")) {
    const days = normalized
      .split(";")
      .find((part) => part.startsWith("BYDAY="))
      ?.replace("BYDAY=", "")
      .split(",")
      .map((code) => WEEKDAY_OPTIONS.find((option) => option.code === code)?.label)
      .filter(Boolean)
      .join(", ");
    return days ? `Repeats ${days}` : "Repeats weekly";
  }
  if (normalized.startsWith("FREQ=MONTHLY")) {
    const day = normalized
      .split(";")
      .find((part) => part.startsWith("BYMONTHDAY="))
      ?.replace("BYMONTHDAY=", "");
    return day ? `Repeats monthly on day ${day}` : "Repeats monthly";
  }
  return "Repeats";
}

export function buildScheduleRequestPayload(form: ScheduleRequestForm): NewScheduleRequest {
  const recurrence_rule = buildRecurrenceRule(form);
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
    latest_date: recurrence_rule ? (form.latest_date && form.latest_date !== form.earliest_date ? form.latest_date : null) : form.latest_date || form.earliest_date || null,
    preferred_days: form.preferred_days.trim() || null,
    preferred_time_of_day: form.preferred_time_of_day || null,
    avoid_before_time: null,
    avoid_after_time: null,
    recurrence_rule,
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
          <FormField id="planner-request-repeat" label="Repeats" helperText="Use this for routines like gym days or weekly admin blocks. The Planner places only the current and next planning window.">
            <select
              id="planner-request-repeat"
              aria-describedby={fieldDescribedBy("planner-request-repeat", "Use this for routines like gym days or weekly admin blocks. The Planner places only the current and next planning window.")}
              className={inputClass}
              value={form.repeat_mode}
              onChange={(event) => onChange({ ...form, repeat_mode: event.target.value })}
            >
              <option value="none">Does not repeat</option>
              <option value="daily">Daily</option>
              <option value="weekdays">Weekdays</option>
              <option value="weekly">Weekly on specific days</option>
              <option value="monthly">Monthly on date</option>
            </select>
          </FormField>
          {form.repeat_mode === "weekly" ? (
            <fieldset className="rounded-lg border border-stone-200 p-3">
              <legend className="px-1 text-sm font-semibold text-slate-800">Repeat days</legend>
              <p className="mb-3 text-xs text-stone-500">Choose the weekdays this request should appear.</p>
              <div className="flex flex-wrap gap-2">
                {WEEKDAY_OPTIONS.map((day) => {
                  const selected = form.repeat_weekly_days.split(",").includes(day.code);
                  return (
                    <label key={day.code} className={`inline-flex min-h-10 items-center gap-2 rounded-md border px-3 py-2 text-sm font-medium ${selected ? "border-cyan-700 bg-cyan-50 text-cyan-900" : "border-stone-300 text-stone-700"}`}>
                      <input
                        className="h-4 w-4"
                        type="checkbox"
                        checked={selected}
                        onChange={(event) => {
                          const current = new Set(form.repeat_weekly_days.split(",").filter(Boolean));
                          if (event.target.checked) current.add(day.code);
                          else current.delete(day.code);
                          onChange({ ...form, repeat_weekly_days: WEEKDAY_OPTIONS.map((option) => option.code).filter((code) => current.has(code)).join(",") });
                        }}
                      />
                      {day.label}
                    </label>
                  );
                })}
              </div>
            </fieldset>
          ) : null}
          {form.repeat_mode === "monthly" ? (
            <FormField id="planner-request-repeat-month-day" label="Monthly date" helperText="The calendar day this request should repeat on.">
              <input
                id="planner-request-repeat-month-day"
                className={inputClass}
                type="number"
                min={1}
                max={31}
                value={form.repeat_month_day}
                onChange={(event) => onChange({ ...form, repeat_month_day: event.target.value })}
              />
            </FormField>
          ) : null}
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
