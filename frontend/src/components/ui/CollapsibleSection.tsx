import { useEffect, useId, useState, type ReactNode } from "react";
import { ChevronDown } from "lucide-react";

import { cn } from "./utils";

type CollapsibleSectionProps = {
  storageKey: string;
  title: ReactNode;
  summary: ReactNode;
  children: ReactNode;
  defaultOpen?: boolean;
  className?: string;
  bodyClassName?: string;
  id?: string;
};

function readStoredState(storageKey: string, defaultOpen: boolean) {
  try {
    const stored = window.localStorage.getItem(`lifeAssistant.todaySection.${storageKey}`);
    if (stored === "open") return true;
    if (stored === "closed") return false;
  } catch {
    return defaultOpen;
  }
  return defaultOpen;
}

export function CollapsibleSection({
  storageKey,
  title,
  summary,
  children,
  defaultOpen = false,
  className,
  bodyClassName,
  id,
}: CollapsibleSectionProps) {
  const panelId = useId();
  const [isOpen, setIsOpen] = useState(() => readStoredState(storageKey, defaultOpen));

  useEffect(() => {
    try {
      window.localStorage.setItem(`lifeAssistant.todaySection.${storageKey}`, isOpen ? "open" : "closed");
    } catch {
      // Local persistence is a convenience, not a blocker.
    }
  }, [isOpen, storageKey]);

  useEffect(() => {
    function handleOpenSection(event: Event) {
      const detail = (event as CustomEvent<{ storageKey?: string; id?: string; scrollTo?: string }>).detail;
      if (!detail || (detail.storageKey !== storageKey && detail.id !== id)) return;
      setIsOpen(true);
      window.setTimeout(() => {
        const target = document.getElementById(detail.scrollTo ?? id ?? panelId);
        target?.scrollIntoView({ behavior: "smooth", block: "start" });
      }, 0);
    }

    window.addEventListener("lifeAssistant:openTodaySection", handleOpenSection);
    return () => window.removeEventListener("lifeAssistant:openTodaySection", handleOpenSection);
  }, [id, panelId, storageKey]);

  return (
    <section id={id} className={cn("rounded-lg border border-stone-200 bg-white shadow-sm", className)}>
      <button
        type="button"
        className="flex min-h-14 w-full items-center justify-between gap-3 rounded-lg px-4 py-3 text-left transition hover:bg-stone-50 focus:outline-none focus:ring-2 focus:ring-cyan-200 sm:px-5"
        aria-expanded={isOpen}
        aria-controls={panelId}
        onClick={() => setIsOpen((current) => !current)}
      >
        <span className="min-w-0">
          <span className="block text-base font-semibold text-slate-950 sm:text-lg">{title}</span>
          <span className="mt-0.5 block text-sm leading-5 text-stone-600">{summary}</span>
        </span>
        <span className="inline-flex shrink-0 items-center gap-2 text-xs font-semibold uppercase tracking-wide text-stone-500">
          {isOpen ? "Hide" : "Open"}
          <ChevronDown className={cn("h-4 w-4 transition-transform", isOpen ? "rotate-180" : "")} aria-hidden="true" />
        </span>
      </button>
      {isOpen ? (
        <div id={panelId} className={cn("border-t border-stone-100 p-4 sm:p-5", bodyClassName)}>
          {children}
        </div>
      ) : null}
    </section>
  );
}
