import { FormEvent, useEffect, useMemo, useState } from "react";
import { friendlyErrorMessage } from "./errorHandling";
import { AlertTriangle, CheckCircle2, Loader2, Plus, RotateCw, Settings2, XCircle } from "lucide-react";

import {
  cancelSchedulingRequest,
  createCategoryLoadLimit,
  createEnergyProfile,
  createScheduleRequest,
  detectScheduleConflicts,
  dismissScheduleConflict,
  getCategoryLoadLimits,
  getEnergyProfiles,
  getOpenScheduleConflicts,
  getScheduleRequests,
  processPendingScheduleRequests,
  rejectSchedulingRequest,
  resolveScheduleConflict,
  scheduleSchedulingRequest,
} from "./api";
import { FormField, fieldDescribedBy } from "./components/forms";
import type { CategoryLoadLimit, EnergyProfile, NewCategoryLoadLimit, NewEnergyProfile, NewScheduleRequest, ScheduleConflict, ScheduleRequest } from "./types";

const initialRequest: NewScheduleRequest = {
  title: "",
  description: "",
  source_module: "planner",
  source_object_type: null,
  source_object_id: null,
  requested_category: "admin",
  estimated_minutes: 30,
  priority: "medium",
  rigidity: "flexible",
  earliest_date: null,
  latest_date: null,
  preferred_days: null,
  preferred_time_of_day: "afternoon",
  avoid_before_time: null,
  avoid_after_time: null,
  recurrence_rule: null,
  status: "pending",
  notes: null,
};

const initialEnergyProfile: NewEnergyProfile = {
  day_of_week: 0,
  start_time: "13:00",
  end_time: "17:00",
  energy_level: "high",
  notes: null,
  active: true,
};

const initialLoadLimit: NewCategoryLoadLimit = {
  category: "admin",
  max_minutes_per_day: 60,
  max_minutes_per_week: 180,
  max_blocks_per_day: null,
  active: true,
};

const dayNames = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function badgeClass(value: string) {
  if (["scheduled", "resolved", "low"].includes(value)) return "bg-emerald-50 text-emerald-700 ring-emerald-200";
  if (["critical", "high"].includes(value)) return "bg-rose-50 text-rose-700 ring-rose-200";
  if (["warning", "pending", "medium"].includes(value)) return "bg-amber-50 text-amber-700 ring-amber-200";
  return "bg-stone-50 text-stone-700 ring-stone-200";
}

function formatDate(value: string | null) {
  if (!value) return "No date";
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" }).format(new Date(`${value}T00:00:00`));
}

function addDaysKey(value: string, days: number) {
  const date = new Date(`${value}T00:00:00`);
  date.setDate(date.getDate() + days);
  return date.toISOString().slice(0, 10);
}

export default function SchedulingPanel({ weekStart, onScheduleChanged }: { weekStart: string; onScheduleChanged: () => Promise<void> }) {
  const [requests, setRequests] = useState<ScheduleRequest[]>([]);
  const [conflicts, setConflicts] = useState<ScheduleConflict[]>([]);
  const [energyProfiles, setEnergyProfiles] = useState<EnergyProfile[]>([]);
  const [loadLimits, setLoadLimits] = useState<CategoryLoadLimit[]>([]);
  const [requestForm, setRequestForm] = useState<NewScheduleRequest>(initialRequest);
  const [energyForm, setEnergyForm] = useState<NewEnergyProfile>(initialEnergyProfile);
  const [limitForm, setLimitForm] = useState<NewCategoryLoadLimit>(initialLoadLimit);
  const [isLoading, setIsLoading] = useState(true);
  const [isWorking, setIsWorking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const pendingRequests = useMemo(() => requests.filter((request) => request.status === "pending"), [requests]);
  const scheduledRequests = useMemo(() => requests.filter((request) => request.status === "scheduled"), [requests]);

  async function loadScheduling() {
    setIsLoading(true);
    setError(null);
    try {
      const [requestList, conflictList, profiles, limits] = await Promise.all([
        getScheduleRequests(),
        getOpenScheduleConflicts(),
        getEnergyProfiles(),
        getCategoryLoadLimits(),
      ]);
      setRequests(requestList);
      setConflicts(conflictList);
      setEnergyProfiles(profiles);
      setLoadLimits(limits);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to load scheduling data"));
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    void loadScheduling();
  }, []);

  async function runAction(action: () => Promise<unknown>, refreshSchedule = false) {
    setIsWorking(true);
    setError(null);
    try {
      await action();
      if (refreshSchedule) {
        await onScheduleChanged();
      }
      await loadScheduling();
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Scheduling action failed"));
    } finally {
      setIsWorking(false);
    }
  }

  async function handleCreateRequest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const title = requestForm.title.trim();
    if (!title) {
      setError("Request title is required.");
      return;
    }
    await runAction(() =>
      createScheduleRequest({
        ...requestForm,
        title,
        description: requestForm.description?.trim() || null,
        source_module: requestForm.source_module || "planner",
        requested_category: requestForm.requested_category || "general",
        earliest_date: requestForm.earliest_date || null,
        latest_date: requestForm.latest_date || null,
        preferred_days: requestForm.preferred_days?.trim() || null,
        preferred_time_of_day: requestForm.preferred_time_of_day || null,
        avoid_before_time: requestForm.avoid_before_time || null,
        avoid_after_time: requestForm.avoid_after_time || null,
        recurrence_rule: requestForm.recurrence_rule?.trim() || null,
        notes: requestForm.notes?.trim() || null,
      }),
    );
    setRequestForm(initialRequest);
  }

  async function handleCreateEnergyProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await runAction(() => createEnergyProfile(energyForm));
  }

  async function handleCreateLoadLimit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await runAction(() => createCategoryLoadLimit(limitForm));
  }

  return (
    <section className="grid gap-6">
      {error ? <div className="rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-950">{error}</div> : null}

      <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <h2 className="text-xl font-semibold">Requests for the Planner</h2>
            <p className="mt-1 text-sm text-stone-500">{pendingRequests.length} pending, {scheduledRequests.length} scheduled</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="inline-flex min-h-10 items-center justify-center gap-2 rounded-md bg-cyan-800 px-4 py-2 text-sm font-semibold text-white transition hover:bg-cyan-900 disabled:bg-stone-400"
              disabled={isWorking}
              onClick={() => void runAction(() => processPendingScheduleRequests({ start_date: weekStart, end_date: addDaysKey(weekStart, 6) }), true)}
            >
              {isWorking ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <CheckCircle2 className="h-4 w-4" aria-hidden="true" />}
              Place requests
            </button>
            <button
              type="button"
              className="inline-flex min-h-10 items-center justify-center gap-2 rounded-md border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800"
              disabled={isLoading}
              onClick={() => void loadScheduling()}
            >
              {isLoading ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <RotateCw className="h-4 w-4" aria-hidden="true" />}
              Refresh
            </button>
          </div>
        </div>

        <form onSubmit={handleCreateRequest} className="mt-5 grid gap-4 rounded-lg border border-stone-200 bg-stone-50 p-4">
          <div className="grid gap-3 lg:grid-cols-[1fr_150px_140px_140px]">
            <FormField id="schedule-request-title" label="Request title" required helperText="Name the thing you want the Planner to place.">
              <input
                id="schedule-request-title"
                aria-describedby={fieldDescribedBy("schedule-request-title", "Name the thing you want the Planner to place.")}
                className="min-h-10 rounded-md border border-stone-300 px-3 py-2 text-sm outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                value={requestForm.title}
                onChange={(event) => setRequestForm((current) => ({ ...current, title: event.target.value }))}
                placeholder="Example: Weekly finance review"
              />
            </FormField>
            <FormField id="schedule-request-category" label="Category" helperText="Used for load limits and schedule balance.">
              <input
                id="schedule-request-category"
                aria-describedby={fieldDescribedBy("schedule-request-category", "Used for load limits and schedule balance.")}
                className="min-h-10 rounded-md border border-stone-300 px-3 py-2 text-sm outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                value={requestForm.requested_category}
                onChange={(event) => setRequestForm((current) => ({ ...current, requested_category: event.target.value }))}
                placeholder="Example: finance"
              />
            </FormField>
            <FormField id="schedule-request-priority" label="Priority" helperText="Higher priority requests are scheduled first.">
              <select
                id="schedule-request-priority"
                aria-describedby={fieldDescribedBy("schedule-request-priority", "Higher priority requests are scheduled first.")}
                className="min-h-10 rounded-md border border-stone-300 px-3 py-2 text-sm outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                value={requestForm.priority}
                onChange={(event) => setRequestForm((current) => ({ ...current, priority: event.target.value }))}
              >
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
            </FormField>
            <FormField id="schedule-request-rigidity" label="Rigidity" helperText="Fixed items should not move. Flexible items can be placed where they fit.">
              <select
                id="schedule-request-rigidity"
                aria-describedby={fieldDescribedBy("schedule-request-rigidity", "Fixed items should not move. Flexible items can be placed where they fit.")}
                className="min-h-10 rounded-md border border-stone-300 px-3 py-2 text-sm outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                value={requestForm.rigidity}
                onChange={(event) => setRequestForm((current) => ({ ...current, rigidity: event.target.value }))}
              >
                <option value="anchored">Anchored</option>
                <option value="flexible">Flexible</option>
                <option value="fixed">Fixed</option>
                <option value="optional">Optional</option>
              </select>
            </FormField>
          </div>

          <div className="grid gap-3 lg:grid-cols-6">
            <FormField id="schedule-request-minutes" label="Estimated minutes" helperText="How long this usually takes. The Planner uses this to find a slot.">
              <input
                id="schedule-request-minutes"
                type="number"
                min={1}
                aria-describedby={fieldDescribedBy("schedule-request-minutes", "How long this usually takes. The Planner uses this to find a slot.")}
                className="min-h-10 rounded-md border border-stone-300 px-3 py-2 text-sm outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                value={requestForm.estimated_minutes}
                onChange={(event) => setRequestForm((current) => ({ ...current, estimated_minutes: Number(event.target.value) }))}
              />
            </FormField>
            <FormField id="schedule-request-earliest" label="Earliest date" optional helperText="Choose when this can first appear on your schedule.">
              <input
                id="schedule-request-earliest"
                type="date"
                aria-describedby={fieldDescribedBy("schedule-request-earliest", "Choose when this can first appear on your schedule.")}
                className="min-h-10 rounded-md border border-stone-300 px-3 py-2 text-sm outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                value={requestForm.earliest_date ?? ""}
                onChange={(event) => setRequestForm((current) => ({ ...current, earliest_date: event.target.value || null }))}
              />
            </FormField>
            <FormField id="schedule-request-latest" label="Latest date" optional helperText="Used by the Planner when finding a safe time block.">
              <input
                id="schedule-request-latest"
                type="date"
                aria-describedby={fieldDescribedBy("schedule-request-latest", "Used by the Planner when finding a safe time block.")}
                className="min-h-10 rounded-md border border-stone-300 px-3 py-2 text-sm outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                value={requestForm.latest_date ?? ""}
                onChange={(event) => setRequestForm((current) => ({ ...current, latest_date: event.target.value || null }))}
              />
            </FormField>
            <FormField id="schedule-request-days" label="Preferred days" optional helperText="Use short day names separated by commas.">
              <input
                id="schedule-request-days"
                aria-describedby={fieldDescribedBy("schedule-request-days", "Use short day names separated by commas.")}
                className="min-h-10 rounded-md border border-stone-300 px-3 py-2 text-sm outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                value={requestForm.preferred_days ?? ""}
                onChange={(event) => setRequestForm((current) => ({ ...current, preferred_days: event.target.value || null }))}
                placeholder="Example: Mon, Wed"
              />
            </FormField>
            <FormField id="schedule-request-time-of-day" label="Preferred time" optional helperText="The Planner will try this window first.">
              <select
                id="schedule-request-time-of-day"
                aria-describedby={fieldDescribedBy("schedule-request-time-of-day", "The Planner will try this window first.")}
                className="min-h-10 rounded-md border border-stone-300 px-3 py-2 text-sm outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                value={requestForm.preferred_time_of_day ?? ""}
                onChange={(event) => setRequestForm((current) => ({ ...current, preferred_time_of_day: event.target.value || null }))}
              >
                <option value="">Any time</option>
                <option value="morning">Morning</option>
                <option value="afternoon">Afternoon</option>
                <option value="evening">Evening</option>
                <option value="night">Night</option>
              </select>
            </FormField>
            <button
              type="submit"
              className="inline-flex min-h-10 items-center justify-center gap-2 self-end rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white transition hover:bg-cyan-900 disabled:bg-stone-400"
              disabled={isWorking}
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              Add
            </button>
          </div>
        </form>

        <div className="mt-5 grid gap-3">
          {requests.slice(0, 8).map((request) => (
            <article key={request.id} className="rounded-lg border border-stone-200 bg-stone-50 p-4">
              <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-base font-semibold text-slate-950">{request.title}</h3>
                    <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${badgeClass(request.status)}`}>{request.status}</span>
                    <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${badgeClass(request.priority)}`}>{request.priority}</span>
                  </div>
                  <p className="mt-2 text-sm text-stone-600">
                    {request.source_module} - {request.requested_category} - {request.estimated_minutes} min - due {formatDate(request.latest_date)}
                  </p>
                </div>
                {request.status === "pending" ? (
                  <div className="flex flex-wrap gap-2">
                    <button type="button" className="rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm font-semibold text-emerald-800" onClick={() => void runAction(() => scheduleSchedulingRequest(request.id), true)}>
                      Schedule
                    </button>
                    <button type="button" className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700" onClick={() => void runAction(() => rejectSchedulingRequest(request.id))}>
                      Reject
                    </button>
                    <button type="button" className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700" onClick={() => void runAction(() => cancelSchedulingRequest(request.id))}>
                      Cancel
                    </button>
                  </div>
                ) : null}
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <h2 className="text-xl font-semibold">Schedule notes</h2>
            <p className="mt-1 text-sm text-stone-500">{conflicts.length} open note{conflicts.length === 1 ? "" : "s"}</p>
          </div>
          <button
            type="button"
            className="inline-flex min-h-10 items-center justify-center gap-2 rounded-md border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800"
            disabled={isWorking}
            onClick={() => void runAction(() => detectScheduleConflicts({ start_date: weekStart }), false)}
          >
            <AlertTriangle className="h-4 w-4" aria-hidden="true" />
            Check schedule notes
          </button>
        </div>

        <div className="mt-5 grid gap-3">
          {conflicts.length === 0 ? (
            <div className="rounded-lg border border-dashed border-stone-300 bg-stone-50 px-4 py-8 text-center text-stone-600">
              No open conflicts.
            </div>
          ) : (
            conflicts.map((conflict) => (
              <article key={conflict.id} className="rounded-lg border border-stone-200 bg-stone-50 p-4">
                <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-base font-semibold text-slate-950">{conflict.title}</h3>
                      <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${badgeClass(conflict.severity)}`}>{conflict.severity}</span>
                    </div>
                    {conflict.description ? <p className="mt-2 text-sm text-stone-600">{conflict.description}</p> : null}
                    <p className="mt-2 text-xs uppercase tracking-wide text-stone-500">{conflict.conflict_type} - {conflict.source_module}</p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button type="button" className="inline-flex min-h-9 items-center gap-2 rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm font-semibold text-emerald-800" onClick={() => void runAction(() => resolveScheduleConflict(conflict.id))}>
                      <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                      Resolve
                    </button>
                    <button type="button" className="inline-flex min-h-9 items-center gap-2 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700" onClick={() => void runAction(() => dismissScheduleConflict(conflict.id))}>
                      <XCircle className="h-4 w-4" aria-hidden="true" />
                      Dismiss
                    </button>
                  </div>
                </div>
              </article>
            ))
          )}
        </div>
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <h2 className="flex items-center gap-2 text-xl font-semibold">
            <Settings2 className="h-5 w-5" aria-hidden="true" />
            Energy Profiles
          </h2>
          <form onSubmit={handleCreateEnergyProfile} className="mt-4 grid gap-3 sm:grid-cols-5">
            <FormField id="energy-day" label="Day">
              <select id="energy-day" className="rounded-md border border-stone-300 px-3 py-2 text-sm" value={energyForm.day_of_week} onChange={(event) => setEnergyForm((current) => ({ ...current, day_of_week: Number(event.target.value) }))}>
                {dayNames.map((name, index) => <option key={name} value={index}>{name}</option>)}
              </select>
            </FormField>
            <FormField id="energy-start" label="Start time">
              <input id="energy-start" type="time" className="rounded-md border border-stone-300 px-3 py-2 text-sm" value={energyForm.start_time} onChange={(event) => setEnergyForm((current) => ({ ...current, start_time: event.target.value }))} />
            </FormField>
            <FormField id="energy-end" label="End time">
              <input id="energy-end" type="time" className="rounded-md border border-stone-300 px-3 py-2 text-sm" value={energyForm.end_time} onChange={(event) => setEnergyForm((current) => ({ ...current, end_time: event.target.value }))} />
            </FormField>
            <FormField id="energy-level" label="Energy level" helperText="The Planner favors high-energy windows for harder work.">
              <select id="energy-level" aria-describedby={fieldDescribedBy("energy-level", "The Planner favors high-energy windows for harder work.")} className="rounded-md border border-stone-300 px-3 py-2 text-sm" value={energyForm.energy_level} onChange={(event) => setEnergyForm((current) => ({ ...current, energy_level: event.target.value }))}>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
            </FormField>
            <button type="submit" className="self-end rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white">Add</button>
          </form>
          <div className="mt-4 grid gap-2">
            {energyProfiles.slice(0, 8).map((profile) => (
              <div key={profile.id} className="flex items-center justify-between rounded-md border border-stone-200 bg-stone-50 px-3 py-2 text-sm">
                <span>{dayNames[profile.day_of_week]} {profile.start_time.slice(0, 5)}-{profile.end_time.slice(0, 5)}</span>
                <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ring-1 ${badgeClass(profile.energy_level)}`}>{profile.energy_level}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <h2 className="flex items-center gap-2 text-xl font-semibold">
            <Settings2 className="h-5 w-5" aria-hidden="true" />
            Category Load Limits
          </h2>
          <form onSubmit={handleCreateLoadLimit} className="mt-4 grid gap-3 sm:grid-cols-4">
            <FormField id="load-limit-category" label="Category" helperText="Matches the category on ScheduleRequests.">
              <input id="load-limit-category" aria-describedby={fieldDescribedBy("load-limit-category", "Matches the category on ScheduleRequests.")} className="rounded-md border border-stone-300 px-3 py-2 text-sm" value={limitForm.category} onChange={(event) => setLimitForm((current) => ({ ...current, category: event.target.value }))} placeholder="Example: housework" />
            </FormField>
            <FormField id="load-limit-daily" label="Max minutes per day" helperText="Prevents the Planner from overloading a day.">
              <input id="load-limit-daily" aria-describedby={fieldDescribedBy("load-limit-daily", "Prevents the Planner from overloading a day.")} type="number" className="rounded-md border border-stone-300 px-3 py-2 text-sm" value={limitForm.max_minutes_per_day ?? ""} onChange={(event) => setLimitForm((current) => ({ ...current, max_minutes_per_day: event.target.value ? Number(event.target.value) : null }))} placeholder="Example: 60" />
            </FormField>
            <FormField id="load-limit-weekly" label="Max minutes per week" helperText="Caps a category across the planning week.">
              <input id="load-limit-weekly" aria-describedby={fieldDescribedBy("load-limit-weekly", "Caps a category across the planning week.")} type="number" className="rounded-md border border-stone-300 px-3 py-2 text-sm" value={limitForm.max_minutes_per_week ?? ""} onChange={(event) => setLimitForm((current) => ({ ...current, max_minutes_per_week: event.target.value ? Number(event.target.value) : null }))} placeholder="Example: 180" />
            </FormField>
            <button type="submit" className="self-end rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white">Add</button>
          </form>
          <div className="mt-4 grid gap-2">
            {loadLimits.map((limit) => (
              <div key={limit.id} className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2 text-sm">
                <p className="font-semibold text-slate-900">{limit.category}</p>
                <p className="mt-1 text-stone-600">
                  Day {limit.max_minutes_per_day ?? "none"} min - Week {limit.max_minutes_per_week ?? "none"} min - Blocks {limit.max_blocks_per_day ?? "none"}
                </p>
              </div>
            ))}
          </div>
        </div>
      </section>
    </section>
  );
}
