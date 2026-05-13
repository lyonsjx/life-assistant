import type { FormEvent } from "react";
import { X } from "lucide-react";

import { Button } from "../ui";
import type { TimeBlock } from "../../types";

export type TimeBlockEditForm = {
  title: string;
  category: string;
  date: string;
  start_time: string;
  end_time: string;
  status: string;
  sync_to_google_calendar: boolean;
};

export function TimeBlockEditDrawer({
  block,
  form,
  isSaving,
  onClose,
  onSubmit,
  onChange,
}: {
  block: TimeBlock;
  form: TimeBlockEditForm;
  isSaving: boolean;
  onClose: () => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  onChange: (form: TimeBlockEditForm) => void;
}) {
  const inputClass = "min-h-10 rounded-md border border-stone-300 px-3 py-2 text-sm outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100";
  return (
    <aside className="fixed inset-y-0 right-0 z-50 w-full max-w-md overflow-y-auto border-l border-stone-200 bg-white p-5 shadow-2xl">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-cyan-700">Edit TimeBlock</p>
          <h2 className="mt-1 text-xl font-semibold text-slate-950">{block.title}</h2>
        </div>
        <button type="button" className="rounded-md p-2 text-stone-500 hover:bg-stone-100 hover:text-slate-900" onClick={onClose} aria-label="Close edit drawer">
          <X className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>
      <form onSubmit={onSubmit} className="mt-5 grid gap-4">
        <label className="grid gap-1 text-sm font-semibold text-slate-700">
          Title
          <input className={inputClass} value={form.title} onChange={(event) => onChange({ ...form, title: event.target.value })} />
        </label>
        <label className="grid gap-1 text-sm font-semibold text-slate-700">
          Category
          <input className={inputClass} value={form.category} onChange={(event) => onChange({ ...form, category: event.target.value })} />
        </label>
        <label className="grid gap-1 text-sm font-semibold text-slate-700">
          Date
          <input className={inputClass} type="date" value={form.date} onChange={(event) => onChange({ ...form, date: event.target.value })} />
        </label>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="grid gap-1 text-sm font-semibold text-slate-700">
            Start time
            <input className={inputClass} type="time" value={form.start_time} onChange={(event) => onChange({ ...form, start_time: event.target.value })} />
          </label>
          <label className="grid gap-1 text-sm font-semibold text-slate-700">
            End time
            <input className={inputClass} type="time" value={form.end_time} onChange={(event) => onChange({ ...form, end_time: event.target.value })} />
          </label>
        </div>
        <label className="grid gap-1 text-sm font-semibold text-slate-700">
          Status
          <select className={inputClass} value={form.status} onChange={(event) => onChange({ ...form, status: event.target.value })}>
            {["scheduled", "planned", "completed", "skipped", "cancelled"].map((status) => <option key={status} value={status}>{status}</option>)}
          </select>
        </label>
        <label className="flex items-center gap-3 rounded-md border border-stone-200 bg-stone-50 p-3 text-sm font-semibold text-slate-700">
          <input type="checkbox" checked={form.sync_to_google_calendar} onChange={(event) => onChange({ ...form, sync_to_google_calendar: event.target.checked })} />
          Sync to Google Calendar
        </label>
        <div className="flex gap-2">
          <Button variant="primary" type="submit" disabled={isSaving}>{isSaving ? "Saving" : "Save"}</Button>
          <Button type="button" onClick={onClose}>Cancel</Button>
        </div>
      </form>
    </aside>
  );
}
