import type { ReactNode } from "react";
import { AlertTriangle, X } from "lucide-react";

import { Button } from "./Button";

type ConfirmDialogProps = {
  open: boolean;
  title: string;
  description: ReactNode;
  confirmLabel: string;
  cancelLabel?: string;
  destructive?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
};

export function ConfirmDialog({ open, title, description, confirmLabel, cancelLabel = "Cancel", destructive, onConfirm, onCancel }: ConfirmDialogProps) {
  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/40 p-4" role="dialog" aria-modal="true" aria-labelledby="confirm-dialog-title">
      <div className="w-full max-w-lg rounded-lg bg-white shadow-2xl">
        <div className="flex items-start justify-between gap-3 border-b border-stone-200 p-5">
          <div className="flex gap-3">
            {destructive ? <AlertTriangle className="mt-1 h-5 w-5 shrink-0 text-rose-700" aria-hidden="true" /> : null}
            <div>
              <h2 id="confirm-dialog-title" className="text-lg font-semibold text-slate-950">{title}</h2>
              <div className="mt-2 text-sm leading-6 text-stone-700">{description}</div>
            </div>
          </div>
          <button type="button" className="rounded-md p-2 text-stone-500 hover:bg-stone-100 hover:text-slate-900" onClick={onCancel} aria-label="Close confirmation dialog">
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>
        <div className="flex flex-wrap justify-end gap-2 p-5">
          <Button variant="secondary" onClick={onCancel}>{cancelLabel}</Button>
          <Button variant={destructive ? "destructive" : "primary"} onClick={onConfirm}>{confirmLabel}</Button>
        </div>
      </div>
    </div>
  );
}
