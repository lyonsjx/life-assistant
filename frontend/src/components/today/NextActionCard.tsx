import { useMemo, useState } from "react";

import type { DashboardWeeklyReviewSummary, TodayDashboardSummary } from "../../types";
import { getNextActions, nextActionDateKey, type NextAction, type NextActionTarget } from "./nextActionRules";

type NextActionCardProps = {
  todayDashboard: TodayDashboardSummary | null;
  dashboardWeeklyReview: DashboardWeeklyReviewSummary | null;
  now?: Date;
  onAction: (target: NextActionTarget, action: NextAction) => void;
};

function dismissalKey(ruleKey: string, dateKey: string) {
  return `lifeAssistant.nextAction.dismissed.${ruleKey}.${dateKey}`;
}

function readDismissed(dateKey: string) {
  const dismissed = new Set<string>();
  try {
    for (let index = 0; index < window.localStorage.length; index += 1) {
      const key = window.localStorage.key(index);
      if (!key?.startsWith("lifeAssistant.nextAction.dismissed.") || !key.endsWith(`.${dateKey}`)) continue;
      const ruleKey = key.replace("lifeAssistant.nextAction.dismissed.", "").replace(`.${dateKey}`, "");
      dismissed.add(ruleKey);
    }
  } catch {
    return dismissed;
  }
  return dismissed;
}

export function NextActionCard({ todayDashboard, dashboardWeeklyReview, now = new Date(), onAction }: NextActionCardProps) {
  const dateKey = nextActionDateKey(now);
  const [dismissedVersion, setDismissedVersion] = useState(0);

  const actions = useMemo(() => {
    if (!todayDashboard) return [];
    const dismissed = readDismissed(dateKey);
    return getNextActions({ todayDashboard, dashboardWeeklyReview, now }).filter((action) => action.ruleKey === "all_caught_up" || !dismissed.has(action.ruleKey));
  }, [dashboardWeeklyReview, dateKey, dismissedVersion, now, todayDashboard]);

  const action = actions[0] ?? null;
  if (!action) return null;

  function showAnother() {
    if (action?.ruleKey && action.ruleKey !== "all_caught_up") {
      try {
        window.localStorage.setItem(dismissalKey(action.ruleKey, dateKey), "1");
      } catch {
        // The cycle is helpful, but local persistence should never block the card.
      }
    }
    setDismissedVersion((current) => current + 1);
  }

  return (
    <section className="rounded-xl border border-stone-200 bg-[#fffdf8] px-5 py-4 shadow-sm">
      <p className="text-xl font-bold text-slate-950 sm:text-sm sm:font-semibold sm:uppercase sm:tracking-wide sm:text-stone-500">Right now</p>
      <p className="mt-2 text-lg font-semibold leading-7 text-slate-950">{action.prompt}</p>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <button
          type="button"
          className="inline-flex min-h-11 items-center justify-center rounded-md bg-cyan-800 px-4 py-2 text-sm font-semibold text-white transition hover:bg-cyan-900 focus:outline-none focus:ring-2 focus:ring-cyan-200"
          onClick={() => onAction(action.target, action)}
        >
          {action.ctaLabel}
        </button>
        {actions.length > 1 ? (
          <button type="button" className="min-h-11 rounded-md px-2 py-2 text-sm font-semibold text-cyan-800 hover:text-cyan-950 focus:outline-none focus:ring-2 focus:ring-cyan-200" onClick={showAnother}>
            Show me another →
          </button>
        ) : null}
      </div>
    </section>
  );
}
