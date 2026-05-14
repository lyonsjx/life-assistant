import { useEffect, useState } from "react";
import { friendlyErrorMessage } from "../../errorHandling";
import { Loader2, X } from "lucide-react";

import SchedulingPanel from "../../SchedulingPanel";
import { getCategoryLoadLimits, getEnergyProfiles } from "../../api";
import type { CategoryLoadLimit, EnergyProfile } from "../../types";
import { Button, EmptyState, ErrorState, StatusBadge } from "../ui";
import type { PlannerViewName } from "./plannerUtils";
import { viewLabels } from "./plannerUtils";

export function PlannerSettingsDrawer({
  open,
  weekStart,
  defaultView,
  dayStart,
  dayEnd,
  slotDuration,
  showWeekends,
  onClose,
  onDefaultViewChange,
  onDayStartChange,
  onDayEndChange,
  onSlotDurationChange,
  onShowWeekendsChange,
  onScheduleChanged,
}: {
  open: boolean;
  weekStart: string;
  defaultView: PlannerViewName;
  dayStart: string;
  dayEnd: string;
  slotDuration: string;
  showWeekends: boolean;
  onClose: () => void;
  onDefaultViewChange: (view: PlannerViewName) => void;
  onDayStartChange: (value: string) => void;
  onDayEndChange: (value: string) => void;
  onSlotDurationChange: (value: string) => void;
  onShowWeekendsChange: (value: boolean) => void;
  onScheduleChanged: () => Promise<void>;
}) {
  const [tab, setTab] = useState<"display" | "energy" | "limits" | "advanced">("display");
  const [profiles, setProfiles] = useState<EnergyProfile[]>([]);
  const [limits, setLimits] = useState<CategoryLoadLimit[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setIsLoading(true);
    setError(null);
    Promise.all([getEnergyProfiles(), getCategoryLoadLimits()])
      .then(([profileRows, limitRows]) => {
        setProfiles(profileRows);
        setLimits(limitRows);
      })
      .catch((caught) => setError(friendlyErrorMessage(caught, "Unable to load planner settings.")))
      .finally(() => setIsLoading(false));
  }, [open]);

  if (!open) return null;

  const inputClass = "min-h-10 rounded-md border border-stone-300 px-3 py-2 text-sm outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100";

  return (
    <aside className="fixed inset-y-0 right-0 z-40 w-full max-w-3xl overflow-y-auto border-l border-stone-200 bg-white p-5 shadow-2xl">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-cyan-700">Planner</p>
          <h2 className="mt-1 text-2xl font-semibold text-slate-950">Planner Settings</h2>
          <p className="mt-1 text-sm text-stone-600">Display preferences, energy profiles, load limits, and advanced scheduling controls.</p>
        </div>
        <button type="button" className="rounded-md p-2 text-stone-500 hover:bg-stone-100 hover:text-slate-900" onClick={onClose} aria-label="Close planner settings">
          <X className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>

      <div className="mt-5 flex flex-wrap gap-2">
        {[
          ["display", "Calendar display"],
          ["energy", "Energy Profiles"],
          ["limits", "Load Limits"],
          ["advanced", "Advanced"],
        ].map(([key, label]) => (
          <button
            key={key}
            type="button"
            className={`rounded-md px-3 py-2 text-sm font-semibold transition ${tab === key ? "bg-cyan-800 text-white" : "border border-stone-300 bg-white text-slate-700 hover:border-cyan-700 hover:text-cyan-800"}`}
            onClick={() => setTab(key as typeof tab)}
          >
            {label}
          </button>
        ))}
      </div>

      {error ? <ErrorState title="Planner settings could not refresh" message={error} className="mt-5" /> : null}
      {isLoading ? <div className="mt-5 flex items-center gap-2 text-sm text-stone-600"><Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> Loading settings</div> : null}

      {tab === "display" ? (
        <section className="mt-5 grid gap-4 rounded-lg border border-stone-200 bg-stone-50 p-4">
          <label className="grid gap-1 text-sm font-semibold text-slate-700">
            Default view
            <select className={inputClass} value={defaultView} onChange={(event) => onDefaultViewChange(event.target.value as PlannerViewName)}>
              {(Object.keys(viewLabels) as PlannerViewName[]).map((view) => <option key={view} value={view}>{viewLabels[view]}</option>)}
            </select>
          </label>
          <div className="grid gap-3 sm:grid-cols-3">
            <label className="grid gap-1 text-sm font-semibold text-slate-700">
              Day start
              <input className={inputClass} type="time" value={dayStart} onChange={(event) => onDayStartChange(event.target.value)} />
              <span className="text-xs font-normal leading-5 text-stone-500">The grid can open earlier when real sleep or calendar blocks start before this.</span>
            </label>
            <label className="grid gap-1 text-sm font-semibold text-slate-700">
              Day end
              <input className={inputClass} type="time" value={dayEnd} onChange={(event) => onDayEndChange(event.target.value)} />
            </label>
            <label className="grid gap-1 text-sm font-semibold text-slate-700">
              Slot duration
              <select className={inputClass} value={slotDuration} onChange={(event) => onSlotDurationChange(event.target.value)}>
                <option value="00:15:00">15 minutes</option>
                <option value="00:30:00">30 minutes</option>
                <option value="01:00:00">1 hour</option>
              </select>
              <span className="text-xs font-normal leading-5 text-stone-500">One-hour rows keep busy weeks readable; dragging still snaps to 15 minutes.</span>
            </label>
          </div>
          <label className="flex items-center gap-3 rounded-md border border-stone-200 bg-white p-3 text-sm font-semibold text-slate-700">
            <input type="checkbox" checked={showWeekends} onChange={(event) => onShowWeekendsChange(event.target.checked)} />
            Show weekends
          </label>
        </section>
      ) : null}

      {tab === "energy" ? (
        <section className="mt-5 grid gap-3">
          {profiles.length === 0 ? <EmptyState title="No energy profiles configured." description="Use the advanced scheduling controls if you need to seed or edit energy profiles." /> : null}
          {profiles.map((profile) => (
            <article key={profile.id} className="rounded-lg border border-stone-200 bg-stone-50 p-3 text-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="font-semibold text-slate-950">Day {profile.day_of_week} · {profile.start_time}-{profile.end_time}</p>
                <StatusBadge status={profile.energy_level} />
              </div>
              {profile.notes ? <p className="mt-1 text-stone-600">{profile.notes}</p> : null}
            </article>
          ))}
        </section>
      ) : null}

      {tab === "limits" ? (
        <section className="mt-5 grid gap-3">
          {limits.length === 0 ? <EmptyState title="No category load limits configured." description="Use the advanced scheduling controls if you need to seed or edit load limits." /> : null}
          {limits.map((limit) => (
            <article key={limit.id} className="rounded-lg border border-stone-200 bg-stone-50 p-3 text-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="font-semibold capitalize text-slate-950">{limit.category}</p>
                <StatusBadge status={limit.active ? "active" : "disabled"} />
              </div>
              <p className="mt-1 text-stone-600">Daily {limit.max_minutes_per_day ?? "no"} min · Weekly {limit.max_minutes_per_week ?? "no"} min</p>
            </article>
          ))}
        </section>
      ) : null}

      {tab === "advanced" ? (
        <section className="mt-5">
          <div className="mb-4 rounded-md border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">
            Advanced controls preserve the previous scheduler forms inside this settings drawer. They are no longer part of the main Planner calendar.
          </div>
          <SchedulingPanel weekStart={weekStart} onScheduleChanged={onScheduleChanged} />
        </section>
      ) : null}

      <div className="mt-5">
        <Button onClick={onClose}>Close Settings</Button>
      </div>
    </aside>
  );
}
