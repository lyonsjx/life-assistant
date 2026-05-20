import { FormEvent, useEffect, useMemo, useState } from "react";
import { Loader2, X } from "lucide-react";

import { fieldDescribedBy, FormField } from "../forms";
import { Button } from "../ui";
import type { StatementTransactionRaw, StatementTransactionRawUpdate } from "../../types";

type StatementReviewRowForm = {
  parsed_date: string;
  parsed_description: string;
  parsed_amount: string;
  parsed_currency: string;
  parsed_type: string;
};

type StatementReviewRowDrawerProps = {
  row: StatementTransactionRaw;
  onClose: () => Promise<void> | void;
  onSavedClose: () => Promise<void> | void;
  onPatch: (update: StatementTransactionRawUpdate) => Promise<void>;
  onApprove: () => Promise<void>;
  onExclude: () => Promise<void>;
  onDirtyChange: (dirty: boolean) => void;
  onConfirmUnsavedAction: (actionLabel: string) => Promise<boolean>;
};

const inputClass = "min-h-10 rounded-md border border-stone-300 px-3 py-2 text-sm outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100";
const statementTypeOptions = ["purchase", "payment", "credit", "refund", "fee", "interest", "unknown"];

function formFromRow(row: StatementTransactionRaw): StatementReviewRowForm {
  return {
    parsed_date: row.parsed_date ?? "",
    parsed_description: row.parsed_description ?? "",
    parsed_amount: row.parsed_amount == null ? "" : String(row.parsed_amount),
    parsed_currency: row.parsed_currency ?? "",
    parsed_type: row.parsed_type ?? "unknown",
  };
}

function nullableNumber(value: string) {
  return value ? Number(value) : null;
}

function updateFromForm(form: StatementReviewRowForm): StatementTransactionRawUpdate {
  return {
    parsed_date: form.parsed_date || null,
    parsed_description: form.parsed_description,
    parsed_amount: nullableNumber(form.parsed_amount),
    parsed_currency: form.parsed_currency,
    parsed_type: form.parsed_type,
  };
}

export function StatementReviewRowDrawer({
  row,
  onClose,
  onSavedClose,
  onPatch,
  onApprove,
  onExclude,
  onDirtyChange,
  onConfirmUnsavedAction,
}: StatementReviewRowDrawerProps) {
  const initialForm = useMemo(() => formFromRow(row), [row]);
  const [form, setForm] = useState<StatementReviewRowForm>(initialForm);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const dirty = JSON.stringify(form) !== JSON.stringify(initialForm);

  useEffect(() => {
    setForm(initialForm);
    setError(null);
  }, [initialForm]);

  useEffect(() => {
    onDirtyChange(dirty);
    return () => onDirtyChange(false);
  }, [dirty, onDirtyChange]);

  async function saveEdits() {
    setIsSaving(true);
    setError(null);
    try {
      await onPatch(updateFromForm(form));
      onDirtyChange(false);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to save this row.");
      throw caught;
    } finally {
      setIsSaving(false);
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await saveEdits();
    await onSavedClose();
  }

  async function saveBeforeAction(actionLabel: string) {
    if (!dirty) return true;
    const confirmed = await onConfirmUnsavedAction(actionLabel);
    if (!confirmed) return false;
    await saveEdits();
    return true;
  }

  async function handleApprove() {
    if (!(await saveBeforeAction("Approve"))) return;
    await onApprove();
    await onSavedClose();
  }

  async function handleExclude() {
    if (!(await saveBeforeAction("Exclude"))) return;
    await onExclude();
    await onSavedClose();
  }

  return (
    <aside className="fixed inset-y-0 right-0 z-50 w-full max-w-lg overflow-y-auto border-l border-stone-200 bg-white p-5 shadow-2xl">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-wide text-cyan-700">Review statement row</p>
          <h2 className="mt-1 truncate text-xl font-semibold text-slate-950">{row.parsed_description ?? row.raw_text ?? "Statement row"}</h2>
          <p className="mt-1 text-sm text-stone-600">
            {row.parsed_date ?? "No date"} · {row.parsed_amount ?? "No amount"} {row.parsed_currency ?? ""} · {row.parsed_type ?? "unknown"}
          </p>
        </div>
        <button type="button" className="rounded-md p-2 text-stone-500 hover:bg-stone-100 hover:text-slate-900" onClick={() => void onClose()} aria-label="Close statement row review drawer">
          <X className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>

      {dirty ? <p className="mt-4 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm font-semibold text-amber-950">Edited, not saved.</p> : null}
      {error ? <p className="mt-4 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800">{error}</p> : null}

      <form onSubmit={handleSubmit} className="mt-5 grid gap-5">
        <div className="grid gap-3 rounded-lg border border-stone-200 bg-stone-50 p-4">
          <h3 className="font-semibold text-slate-900">Statement transaction</h3>
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField id={`statement-${row.id}-date`} label="Statement transaction date">
              <input id={`statement-${row.id}-date`} className={inputClass} type="date" value={form.parsed_date} onChange={(event) => setForm({ ...form, parsed_date: event.target.value })} aria-describedby={fieldDescribedBy(`statement-${row.id}-date`)} />
            </FormField>
            <FormField id={`statement-${row.id}-amount`} label="Statement transaction amount">
              <input id={`statement-${row.id}-amount`} className={inputClass} type="number" step="0.01" value={form.parsed_amount} onChange={(event) => setForm({ ...form, parsed_amount: event.target.value })} aria-describedby={fieldDescribedBy(`statement-${row.id}-amount`)} />
            </FormField>
          </div>
          <FormField id={`statement-${row.id}-description`} label="Statement transaction description">
            <input id={`statement-${row.id}-description`} className={inputClass} value={form.parsed_description} onChange={(event) => setForm({ ...form, parsed_description: event.target.value })} aria-describedby={fieldDescribedBy(`statement-${row.id}-description`)} />
          </FormField>
        </div>

        <div className="grid gap-3 rounded-lg border border-stone-200 bg-white p-4">
          <h3 className="font-semibold text-slate-900">Posting decisions</h3>
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField id={`statement-${row.id}-currency`} label="Statement transaction currency" helperText="Match the actual statement currency - converting later is harder than fixing it now.">
              <input id={`statement-${row.id}-currency`} className={inputClass} value={form.parsed_currency} onChange={(event) => setForm({ ...form, parsed_currency: event.target.value })} aria-describedby={fieldDescribedBy(`statement-${row.id}-currency`, "Match the actual statement currency - converting later is harder than fixing it now.")} />
            </FormField>
            <FormField id={`statement-${row.id}-type`} label="Statement transaction type" helperText="Determines whether this counts as income, expense, transfer, or a payment against debt.">
              <select id={`statement-${row.id}-type`} className={inputClass} value={form.parsed_type} onChange={(event) => setForm({ ...form, parsed_type: event.target.value })} aria-describedby={fieldDescribedBy(`statement-${row.id}-type`, "Determines whether this counts as income, expense, transfer, or a payment against debt.")}>
                {statementTypeOptions.map((option) => (
                  <option key={option} value={option}>
                    {option}
                  </option>
                ))}
              </select>
            </FormField>
          </div>
        </div>

        <div className="sticky bottom-0 -mx-5 mt-2 border-t border-stone-200 bg-white/95 px-5 py-4 backdrop-blur">
          <div className="flex flex-wrap justify-between gap-2">
            <div className="flex flex-wrap gap-2">
              <Button variant="success" type="button" onClick={() => void handleApprove()} disabled={isSaving}>Approve</Button>
              <Button variant="destructive" type="button" onClick={() => void handleExclude()} disabled={isSaving}>Exclude</Button>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button type="button" onClick={() => void onClose()} disabled={isSaving}>Cancel</Button>
              <Button variant="primary" type="submit" disabled={isSaving}>
                {isSaving ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
                Save
              </Button>
            </div>
          </div>
        </div>
      </form>
    </aside>
  );
}
