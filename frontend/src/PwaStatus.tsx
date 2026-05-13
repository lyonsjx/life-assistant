import { useEffect, useState } from "react";
import { Download, RefreshCw, WifiOff, X } from "lucide-react";

import { getMobileHealthSummary } from "./api";
import type { MobileHealthSummary } from "./types";

type BeforeInstallPromptEvent = Event & {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed"; platform: string }>;
};

export function OfflineBanner() {
  const [online, setOnline] = useState(navigator.onLine);
  const [backendReachable, setBackendReachable] = useState(true);
  const [summary, setSummary] = useState<MobileHealthSummary | null>(null);

  useEffect(() => {
    function handleOnline() {
      setOnline(true);
    }
    function handleOffline() {
      setOnline(false);
    }
    function handleApiStatus(event: Event) {
      const detail = (event as CustomEvent<{ backendReachable?: boolean }>).detail;
      if (typeof detail?.backendReachable === "boolean") setBackendReachable(detail.backendReachable);
    }

    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);
    window.addEventListener("life-assistant:api-status", handleApiStatus);
    getMobileHealthSummary().then(setSummary).catch(() => setBackendReachable(false));
    const interval = window.setInterval(() => {
      getMobileHealthSummary().then((next) => {
        setSummary(next);
        setBackendReachable(true);
      }).catch(() => setBackendReachable(false));
    }, 60_000);
    return () => {
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
      window.removeEventListener("life-assistant:api-status", handleApiStatus);
      window.clearInterval(interval);
    };
  }, []);

  if (online && backendReachable) return null;

  return (
    <div className="sticky top-0 z-40 border-b border-amber-200 bg-amber-50 px-4 py-2 text-sm text-amber-950">
      <div className="mx-auto flex max-w-6xl items-center gap-2">
        <WifiOff className="h-4 w-4 shrink-0" aria-hidden="true" />
        <span className="font-semibold">{online ? "Backend unavailable" : "Offline"}</span>
        <span className="hidden sm:inline">
          The app shell can stay open, but local changes need the backend running.
          {summary ? ` Review: ${summary.open_review_count}, reminders today: ${summary.today_reminder_count}.` : ""}
        </span>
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
          <p className="font-semibold text-slate-950">Install Life Assistant</p>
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
