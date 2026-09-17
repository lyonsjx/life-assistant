import { useEffect, useRef, useState } from "react";
import { Download, RefreshCw, WifiOff, X } from "lucide-react";

import { getApiBaseUrl, getApiConfigurationIssue, getMobileHealthSummary } from "./api";
import type { MobileHealthSummary } from "./types";

type BeforeInstallPromptEvent = Event & {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed"; platform: string }>;
};

export function OfflineBanner() {
  const [online, setOnline] = useState(navigator.onLine);
  const [backendReachable, setBackendReachable] = useState(true);
  const [summary, setSummary] = useState<MobileHealthSummary | null>(null);
  const [lastCheckedAt, setLastCheckedAt] = useState<string | null>(null);
  const [isChecking, setIsChecking] = useState(false);
  const [showDetails, setShowDetails] = useState(false);
  const [configurationError, setConfigurationError] = useState<string | null>(() => getApiConfigurationIssue());
  const failedHealthChecksRef = useRef(0);

  useEffect(() => {
    let cancelled = false;

    async function checkBackend() {
      setIsChecking(true);
      const issue = getApiConfigurationIssue();
      if (issue) {
        setConfigurationError(issue);
        setBackendReachable(false);
        setLastCheckedAt(new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }));
        setIsChecking(false);
        return;
      }
      setConfigurationError(null);
      try {
        const next = await getMobileHealthSummary();
        if (cancelled) return;
        setSummary(next);
        failedHealthChecksRef.current = 0;
        setBackendReachable(true);
      } catch (caught) {
        if (cancelled) return;
        const message = caught instanceof Error ? caught.message : "";
        const nextIssue = getApiConfigurationIssue();
        setConfigurationError(nextIssue || null);
        if (nextIssue) {
          failedHealthChecksRef.current = 0;
          setBackendReachable(false);
        } else if (message.includes("could not reach the backend")) {
          failedHealthChecksRef.current += 1;
          setBackendReachable(failedHealthChecksRef.current < 2);
        } else {
          setBackendReachable(true);
        }
      } finally {
        if (!cancelled) {
          setLastCheckedAt(new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }));
          setIsChecking(false);
        }
      }
    }

    function handleOnline() {
      setOnline(true);
      void checkBackend();
    }
    function handleOffline() {
      setOnline(false);
    }
    function handleApiStatus(event: Event) {
      const detail = (event as CustomEvent<{ backendReachable?: boolean; configurationError?: string | null }>).detail;
      if (typeof detail?.backendReachable === "boolean") {
        if (detail.backendReachable) {
          failedHealthChecksRef.current = 0;
          setBackendReachable(true);
        } else {
          failedHealthChecksRef.current += 1;
          setBackendReachable(failedHealthChecksRef.current < 2);
        }
      }
      if ("configurationError" in (detail ?? {})) setConfigurationError(detail.configurationError || null);
    }

    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);
    window.addEventListener("life-assistant:api-status", handleApiStatus);
    void checkBackend();
    const interval = window.setInterval(() => void checkBackend(), 60_000);
    return () => {
      cancelled = true;
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
      window.removeEventListener("life-assistant:api-status", handleApiStatus);
      window.clearInterval(interval);
    };
  }, []);

  if (online && backendReachable && !configurationError) return null;

  const label = configurationError ? "Connection setup" : online ? "Server connection paused" : "Offline";
  const shortMessage = configurationError
    ? "The app is open, but it cannot reach the configured API yet."
    : online
      ? "Read-only views may stay open; changes need the server."
      : "You are offline. Changes need the server connection.";
  const details = configurationError || (online ? `Frontend: ${window.location.origin}. API: ${getApiBaseUrl()}.` : "The app shell can stay open, but changes need a connection to the server.");

  return (
    <div className="fixed bottom-20 left-3 right-3 z-40 md:bottom-4 md:left-auto md:right-4 md:max-w-lg">
      <div className="flex flex-wrap items-center gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-950 shadow-lg">
        <WifiOff className="h-4 w-4 shrink-0" aria-hidden="true" />
        <span className="font-semibold">{label}</span>
        <span className="min-w-0 flex-1">{shortMessage}</span>
        <button
          type="button"
          className="rounded-md px-2 py-1 text-xs font-semibold text-amber-950 underline-offset-2 hover:bg-amber-100 hover:underline"
          onClick={() => setShowDetails((current) => !current)}
        >
          {showDetails ? "Hide details" : "Details"}
        </button>
        {online ? (
          <button
            type="button"
            onClick={() => {
              setIsChecking(true);
              const issue = getApiConfigurationIssue();
              if (issue) {
                setConfigurationError(issue);
                setBackendReachable(false);
                setLastCheckedAt(new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }));
                setIsChecking(false);
                return;
              }
              setConfigurationError(null);
              getMobileHealthSummary()
                .then((next) => {
                  setSummary(next);
                  failedHealthChecksRef.current = 0;
                  setBackendReachable(true);
                  setLastCheckedAt(new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }));
                })
                .catch((caught) => {
                  const message = caught instanceof Error ? caught.message : "";
                  const nextIssue = getApiConfigurationIssue();
                  setConfigurationError(nextIssue || null);
                  if (nextIssue) {
                    failedHealthChecksRef.current = 0;
                    setBackendReachable(false);
                  } else if (message.includes("could not reach the backend")) {
                    failedHealthChecksRef.current += 1;
                    setBackendReachable(failedHealthChecksRef.current < 2);
                  } else {
                    setBackendReachable(true);
                  }
                  setLastCheckedAt(new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }));
                })
                .finally(() => setIsChecking(false));
            }}
            disabled={isChecking}
            className="rounded-md border border-amber-300 bg-amber-100 px-2 py-1 text-xs font-semibold text-amber-950 disabled:opacity-60"
          >
            {isChecking ? "Checking..." : "Retry"}
          </button>
        ) : null}
        {showDetails ? (
          <div className="basis-full rounded-md border border-amber-200 bg-white/60 px-3 py-2 text-xs leading-5 text-amber-950">
            <p>{details}</p>
            {summary ? <p>Last known: {summary.open_review_count} items waiting for review, {summary.today_reminder_count} nudges today.</p> : null}
            {lastCheckedAt ? <p>Checked {lastCheckedAt}.</p> : null}
          </div>
        ) : null}
      </div>
    </div>
  );
}

export function InstallPrompt() {
  const [promptEvent, setPromptEvent] = useState<BeforeInstallPromptEvent | null>(null);
  const [dismissed, setDismissed] = useState(() => localStorage.getItem("life-assistant-install-dismissed") === "true");

  useEffect(() => {
    function handleBeforeInstallPrompt(event: Event) {
      event.preventDefault();
      setPromptEvent(event as BeforeInstallPromptEvent);
    }
    window.addEventListener("beforeinstallprompt", handleBeforeInstallPrompt);
    return () => window.removeEventListener("beforeinstallprompt", handleBeforeInstallPrompt);
  }, []);

  if (!promptEvent || dismissed) return null;

  async function install() {
    if (!promptEvent) return;
    await promptEvent.prompt();
    await promptEvent.userChoice;
    setPromptEvent(null);
  }

  function dismiss() {
    localStorage.setItem("life-assistant-install-dismissed", "true");
    setDismissed(true);
  }

  return (
    <div className="fixed bottom-24 left-4 right-4 z-40 mx-auto max-w-md rounded-lg border border-cyan-200 bg-white p-4 shadow-xl md:bottom-6 md:left-auto md:right-6">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="font-semibold text-slate-950">Install Fitness Planner</p>
          <p className="mt-1 text-sm leading-5 text-stone-600">Adds the frontend to your home screen. Full functionality still needs the local backend.</p>
        </div>
        <button type="button" onClick={dismiss} className="rounded-md p-1 text-stone-500 hover:bg-stone-100" aria-label="Dismiss install prompt">
          <X className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>
      <button type="button" onClick={() => void install()} className="mt-3 inline-flex min-h-10 items-center gap-2 rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white">
        <Download className="h-4 w-4" aria-hidden="true" />
        Install
      </button>
    </div>
  );
}

export function UpdateAvailablePrompt() {
  const [available, setAvailable] = useState(false);

  useEffect(() => {
    function handleUpdate() {
      setAvailable(true);
    }
    window.addEventListener("life-assistant:sw-update", handleUpdate);
    return () => window.removeEventListener("life-assistant:sw-update", handleUpdate);
  }, []);

  if (!available) return null;

  return (
    <div className="fixed bottom-24 left-4 right-4 z-40 mx-auto max-w-md rounded-lg border border-stone-200 bg-white p-4 shadow-xl md:bottom-6 md:left-auto md:right-6">
      <p className="font-semibold text-slate-950">Update available</p>
      <p className="mt-1 text-sm text-stone-600">Refresh when you are ready to load the latest app shell.</p>
      <button type="button" onClick={() => window.location.reload()} className="mt-3 inline-flex min-h-10 items-center gap-2 rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white">
        <RefreshCw className="h-4 w-4" aria-hidden="true" />
        Refresh
      </button>
    </div>
  );
}
