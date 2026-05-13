import { FormEvent, ReactNode, useCallback, useState } from "react";
import { X } from "lucide-react";

import { Button } from "./Button";
import { ConfirmDialog } from "./ConfirmDialog";

type ConfirmOptions = {
  title: string;
  description: ReactNode;
  confirmLabel: string;
  cancelLabel?: string;
  destructive?: boolean;
};

type PendingConfirm = ConfirmOptions & {
  resolve: (confirmed: boolean) => void;
};

export function useConfirmDialog() {
  const [pendingConfirm, setPendingConfirm] = useState<PendingConfirm | null>(null);

  const confirm = useCallback((options: ConfirmOptions) => {
    return new Promise<boolean>((resolve) => {
      setPendingConfirm({ ...options, resolve });
    });
  }, []);

  const confirmationDialog = pendingConfirm ? (
    <ConfirmDialog
      open
      title={pendingConfirm.title}
      description={pendingConfirm.description}
      confirmLabel={pendingConfirm.confirmLabel}
      cancelLabel={pendingConfirm.cancelLabel}
      destructive={pendingConfirm.destructive}
      onCancel={() => {
        pendingConfirm.resolve(false);
        setPendingConfirm(null);
      }}
      onConfirm={() => {
        pendingConfirm.resolve(true);
        setPendingConfirm(null);
      }}
    />
  ) : null;

  return { confirm, confirmationDialog };
}

type PromptOptions = {
  title: string;
  description?: ReactNode;
  label: string;
  defaultValue?: string;
  placeholder?: string;
  confirmLabel?: string;
  cancelLabel?: string;
};

type PendingPrompt = PromptOptions & {
  resolve: (value: string | undefined) => void;
};

export function useTextPromptDialog() {
  const [pendingPrompt, setPendingPrompt] = useState<PendingPrompt | null>(null);
  const [value, setValue] = useState("");

  const prompt = useCallback((options: PromptOptions) => {
    setValue(options.defaultValue ?? "");
    return new Promise<string | undefined>((resolve) => {
      setPendingPrompt({ ...options, resolve });
    });
  }, []);

  function closePrompt(nextValue: string | undefined) {
    pendingPrompt?.resolve(nextValue?.trim() || undefined);
    setPendingPrompt(null);
    setValue("");
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    closePrompt(value);
  }

  const promptDialog = pendingPrompt ? (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/40 p-4" role="dialog" aria-modal="true" aria-labelledby="prompt-dialog-title">
      <form onSubmit={handleSubmit} className="w-full max-w-lg rounded-lg bg-white shadow-2xl">
        <div className="flex items-start justify-between gap-3 border-b border-stone-200 p-5">
          <div>
            <h2 id="prompt-dialog-title" className="text-lg font-semibold text-slate-950">{pendingPrompt.title}</h2>
            {pendingPrompt.description ? <div className="mt-2 text-sm leading-6 text-stone-700">{pendingPrompt.description}</div> : null}
          </div>
          <button type="button" className="rounded-md p-2 text-stone-500 hover:bg-stone-100 hover:text-slate-900" onClick={() => closePrompt(undefined)} aria-label="Close prompt dialog">
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>
        <div className="grid gap-2 p-5">
          <label htmlFor="prompt-dialog-input" className="text-sm font-semibold text-stone-800">{pendingPrompt.label}</label>
          <input
            id="prompt-dialog-input"
            autoFocus
            value={value}
            onChange={(event) => setValue(event.target.value)}
            placeholder={pendingPrompt.placeholder}
            className="min-h-11 rounded-md border border-stone-300 px-3 py-2 text-sm text-stone-950 outline-none focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
          />
        </div>
        <div className="flex flex-wrap justify-end gap-2 border-t border-stone-200 p-5">
          <Button variant="secondary" onClick={() => closePrompt(undefined)}>{pendingPrompt.cancelLabel ?? "Cancel"}</Button>
          <Button variant="primary" type="submit">{pendingPrompt.confirmLabel ?? "Continue"}</Button>
        </div>
      </form>
    </div>
  ) : null;

  return { prompt, promptDialog };
}
