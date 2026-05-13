import type { ReactNode } from "react";
import { AlertTriangle, Loader2, RotateCw, Settings } from "lucide-react";

import { cn } from "./utils";

type EmptyStateProps = {
  title: string;
  description?: ReactNode;
  actions?: ReactNode;
  className?: string;
};

export function EmptyState({ title, description, actions, className }: EmptyStateProps) {
  return (
    <div className={cn("rounded-lg border border-dashed border-stone-300 bg-stone-50 px-4 py-8 text-center", className)}>
      <p className="font-semibold text-slate-900">{title}</p>
      {description ? <div className="mx-auto mt-1 max-w-xl text-sm leading-6 text-stone-600">{description}</div> : null}
      {actions ? <div className="mt-4 flex flex-wrap justify-center gap-2">{actions}</div> : null}
    </div>
  );
}

export function LoadingState({ label = "Loading", className }: { label?: string; className?: string }) {
  return (
    <div className={cn("flex items-center gap-2 rounded-md border border-stone-200 bg-stone-50 px-4 py-6 text-sm text-stone-600", className)}>
      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
      {label}
    </div>
  );
}

export function RetryButton({ onRetry, label = "Retry", isLoading = false }: { onRetry: () => void; label?: string; isLoading?: boolean }) {
  return (
    <button
      type="button"
      className="inline-flex min-h-10 items-center gap-2 rounded-md border border-rose-300 bg-white px-3 py-2 text-sm font-semibold text-rose-800 transition hover:border-rose-500 disabled:cursor-not-allowed disabled:text-stone-400"
      onClick={onRetry}
      disabled={isLoading}
    >
      {isLoading ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <RotateCw className="h-4 w-4" aria-hidden="true" />}
      {label}
    </button>
  );
}

export function ErrorState({
  title = "Something went wrong",
  message,
  actions,
  className,
}: {
  title?: string;
  message: ReactNode;
  actions?: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800", className)} role="alert">
      <div className="flex gap-2">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
        <div>
          <p className="font-semibold">{title}</p>
          <div className="mt-1 leading-6">{message}</div>
          {actions ? <div className="mt-3 flex flex-wrap gap-2">{actions}</div> : null}
        </div>
      </div>
    </div>
  );
}

export function BackendUnavailableBanner({ message, onRetry, isRetrying = false }: { message?: ReactNode; onRetry?: () => void; isRetrying?: boolean }) {
  return (
    <ErrorState
      title="Backend unavailable"
      message={message ?? "Life Assistant could not reach the backend. The app shell can stay open, but data and write actions need the backend."}
      actions={onRetry ? <RetryButton onRetry={onRetry} isLoading={isRetrying} /> : null}
      className="border-amber-300 bg-amber-50 text-amber-950"
    />
  );
}

export function ModuleDisabledState({
  moduleName,
  description,
  onOpenSettings,
  onBack,
}: {
  moduleName: string;
  description?: ReactNode;
  onOpenSettings?: () => void;
  onBack?: () => void;
}) {
  return (
    <EmptyState
      title={`${moduleName} is disabled.`}
      description={description ?? "This page is available, but its module is currently hidden from navigation and inactive."}
      actions={
        <>
          {onOpenSettings ? (
            <button type="button" className="inline-flex min-h-10 items-center gap-2 rounded-md bg-cyan-800 px-4 py-2 text-sm font-semibold text-white hover:bg-cyan-900" onClick={onOpenSettings}>
              <Settings className="h-4 w-4" aria-hidden="true" />
              Open Settings
            </button>
          ) : null}
          {onBack ? (
            <button type="button" className="rounded-md border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:border-cyan-700 hover:text-cyan-800" onClick={onBack}>
              Back to Today
            </button>
          ) : null}
        </>
      }
      className="border-amber-300 bg-amber-50"
    />
  );
}
