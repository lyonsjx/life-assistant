import { FormEvent, useEffect, useMemo, useState } from "react";
import { Loader2, X } from "lucide-react";

import { fieldDescribedBy, FormField } from "../forms";
import { Button } from "../ui";
import type { FinancialAccount, ImportedTransactionRaw, ImportedTransactionRawUpdate, TransactionCategory } from "../../types";

type ReviewRowForm = {
  parsed_date: string;
  parsed_description: string;
  parsed_merchant: string;
  parsed_amount: string;
  parsed_currency: string;
  parsed_transaction_type: string;
  account_id: string;
  suggested_category_id: string;
};

type ReviewRowDrawerProps = {
  row: ImportedTransactionRaw;
  accounts: FinancialAccount[];
  categories: TransactionCategory[];
  accountName: string;
  categoryName: string;
  onClose: () => Promise<void> | void;
  onSavedClose: () => Promise<void> | void;
  onPatch: (update: ImportedTransactionRawUpdate) => Promise<void>;
  onApprove: () => Promise<void>;
  onExclude: () => Promise<void>;
  onCreateRule: () => Promise<void> | void;
  onDirtyChange: (dirty: boolean) => void;
  onConfirmUnsavedAction: (actionLabel: string) => Promise<boolean>;
};

const inputClass = "min-h-10 rounded-md border border-stone-300 px-3 py-2 text-sm outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100";
const transactionTypeOptions = ["expense", "income", "transfer", "payment", "refund", "fee", "interest", "unknown"];

function formFromRow(row: ImportedTransactionRaw): ReviewRowForm {
  return {
    parsed_date: row.parsed_date ?? "",
    parsed_description: row.parsed_description ?? "",
    parsed_merchant: row.parsed_merchant ?? "",
    parsed_amount: row.parsed_amount == null ? "" : String(row.parsed_amount),
    parsed_currency: row.parsed_currency ?? "",
    parsed_transaction_type: row.parsed_transaction_type ?? "unknown",
    account_id: row.account_id == null ? "" : String(row.account_id),
    suggested_category_id: row.suggested_category_id == null ? "" : String(row.suggested_category_id),
  };
}

function nullableNumber(value: string) {
  return value ? Number(value) : null;
}

function updateFromForm(form: ReviewRowForm): ImportedTransactionRawUpdate {
  return {
    parsed_date: form.parsed_date || null,
    parsed_description: form.parsed_description,
    parsed_merchant: form.parsed_merchant,
    parsed_amount: nullableNumber(form.parsed_amount),
    parsed_currency: form.parsed_currency,
    parsed_transaction_type: form.parsed_transaction_type,
    account_id: nullableNumber(form.account_id),
    suggested_category_id: nullableNumber(form.suggested_category_id),
  };
}

export function ReviewRowDrawer({
  row,
  accounts,
  categories,
  accountName,
  categoryName,
  onClose,
  onSavedClose,
  onPatch,
  onApprove,
  onExclude,
  onCreateRule,
  onDirtyChange,
  onConfirmUnsavedAction,
}: ReviewRowDrawerProps) {
  const initialForm = useMemo(() => formFromRow(row), [row]);
  const [form, setForm] = useState<ReviewRowForm>(initialForm);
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

  async function handleCreateRule() {
    if (!(await saveBeforeAction("Create rule"))) return;
    await onCreateRule();
    await onSavedClose();
  }

  return (
    <aside className="fixed inset-y-0 right-0 z-50 w-full max-w-lg overflow-y-auto border-l border-stone-200 bg-white p-5 shadow-2xl">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-wide text-cyan-700">Review import row</p>
          <h2 className="mt-1 truncate text-xl font-semibold text-slate-950">{row.parsed_description ?? row.raw_text ?? "Transaction row"}</h2>
          <p className="mt-1 text-sm text-stone-600">
            {row.parsed_date ?? "No date"} · {row.parsed_amount ?? "No amount"} {row.parsed_currency ?? ""} · {accountName} · {categoryName}
          </p>
        </div>
        <button type="button" className="rounded-md p-2 text-stone-500 hover:bg-stone-100 hover:text-slate-900" onClick={() => void onClose()} aria-label="Close transaction row review drawer">
          <X className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>

      {dirty ? <p className="mt-4 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm font-semibold text-amber-950">Edited, not saved.</p> : null}
      {error ? <p className="mt-4 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800">{error}</p> : null}

      <form onSubmit={handleSubmit} className="mt-5 grid gap-5">
        <div className="grid gap-3 rounded-lg border border-stone-200 bg-stone-50 p-4">
          <h3 className="font-semibold text-slate-900">Transaction details</h3>
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField id={`raw-${row.id}-date`} label="Parsed transaction date">
              <input id={`raw-${row.id}-date`} className={inputClass} type="date" value={form.parsed_date} onChange={(event) => setForm({ ...form, parsed_date: event.target.value })} aria-describedby={fieldDescribedBy(`raw-${row.id}-date`)} />
            </FormField>
            <FormField id={`raw-${row.id}-amount`} label="Parsed amount">
              <input id={`raw-${row.id}-amount`} className={inputClass} type="number" step="0.01" value={form.parsed_amount} onChange={(event) => setForm({ ...form, parsed_amount: event.target.value })} aria-describedby={fieldDescribedBy(`raw-${row.id}-amount`)} />
            </FormField>
          </div>
          <FormField id={`raw-${row.id}-description`} label="Parsed transaction description">
            <input id={`raw-${row.id}-description`} className={inputClass} value={form.parsed_description} onChange={(event) => setForm({ ...form, parsed_description: event.target.value })} aria-describedby={fieldDescribedBy(`raw-${row.id}-description`)} />
          </FormField>
          <FormField id={`raw-${row.id}-merchant`} label="Parsed merchant">
            <input id={`raw-${row.id}-merchant`} className={inputClass} value={form.parsed_merchant} onChange={(event) => setForm({ ...form, parsed_merchant: event.target.value })} aria-describedby={fieldDescribedBy(`raw-${row.id}-merchant`)} />
          </FormField>
        </div>

        <div className="grid gap-3 rounded-lg border border-stone-200 bg-white p-4">
          <h3 className="font-semibold text-slate-900">Posting decisions</h3>
          <FormField id={`raw-${row.id}-account`} label="Final account for transaction row" helperText="This decides which account the transaction posts to. Wrong account here means wrong balances later.">
            <select id={`raw-${row.id}-account`} className={inputClass} value={form.account_id} onChange={(event) => setForm({ ...form, account_id: event.target.value })} aria-describedby={fieldDescribedBy(`raw-${row.id}-account`, "This decides which account the transaction posts to. Wrong account here means wrong balances later.")}>
              <option value="">No account</option>
              {accounts.map((account) => (
                <option key={account.id} value={account.id}>
                  {account.name}
                </option>
              ))}
            </select>
          </FormField>
          <FormField id={`raw-${row.id}-category`} label="Suggested transaction category" helperText="Used for budgets and insights. You can leave it uncategorized if unsure.">
            <select id={`raw-${row.id}-category`} className={inputClass} value={form.suggested_category_id} onChange={(event) => setForm({ ...form, suggested_category_id: event.target.value })} aria-describedby={fieldDescribedBy(`raw-${row.id}-category`, "Used for budgets and insights. You can leave it uncategorized if unsure.")}>
              <option value="">Uncategorized</option>
              {categories.map((category) => (
                <option key={category.id} value={category.id}>
                  {category.name}
                </option>
              ))}
            </select>
          </FormField>
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField id={`raw-${row.id}-currency`} label="Parsed currency" helperText="Match the actual statement currency - converting later is harder than fixing it now.">
              <input id={`raw-${row.id}-currency`} className={inputClass} value={form.parsed_currency} onChange={(event) => setForm({ ...form, parsed_currency: event.target.value })} aria-describedby={fieldDescribedBy(`raw-${row.id}-currency`, "Match the actual statement currency - converting later is harder than fixing it now.")} />
            </FormField>
            <FormField id={`raw-${row.id}-type`} label="Parsed transaction type" helperText="Determines whether this counts as income, expense, transfer, or a payment against debt.">
              <select id={`raw-${row.id}-type`} className={inputClass} value={form.parsed_transaction_type} onChange={(event) => setForm({ ...form, parsed_transaction_type: event.target.value })} aria-describedby={fieldDescribedBy(`raw-${row.id}-type`, "Determines whether this counts as income, expense, transfer, or a payment against debt.")}>
                {transactionTypeOptions.map((option) => (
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
              <Button type="button" onClick={() => void handleCreateRule()} disabled={isSaving}>Rule</Button>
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
