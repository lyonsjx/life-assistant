import { CalendarDays, Command, Dumbbell, ListTodo, Menu, Settings, X } from "lucide-react";

import { isModuleRouteEnabled, routesByGroup } from "./routes";
import type { MealsRouteView } from "./routes";

type Props = {
  activeView: string;
  isMoreOpen: boolean;
  enabledModules: Set<string>;
  reviewCount: number;
  reminderCount: number;
  onNavigate: (view: string, options?: { mealsView?: MealsRouteView }) => void;
  onMoreOpen: () => void;
  onMoreClose: () => void;
  onCommandOpen: () => void;
};

const primaryTabs = [
  { view: "today", label: "Today", icon: ListTodo },
  { view: "planner", label: "Planner", icon: CalendarDays },
  { view: "fitness", label: "Fitness", icon: Dumbbell },
  { view: "settings", label: "Settings", icon: Settings },
];

export default function MobileNavigation({ activeView, isMoreOpen, enabledModules, reviewCount, reminderCount, onNavigate, onMoreOpen, onMoreClose, onCommandOpen }: Props) {
  const moreGroups = routesByGroup((route) => Boolean(route.showInMobileMore) && isModuleRouteEnabled(route, enabledModules));
  const hasMoreRoutes = moreGroups.some((group) => group.routes.length > 0);

  return (
    <>
      <button
        type="button"
        className="mobile-command-fab fixed bottom-24 right-4 z-40 inline-flex h-12 w-12 items-center justify-center rounded-full bg-cyan-800 text-white shadow-lg md:hidden"
        onClick={onCommandOpen}
        aria-label="Open command palette"
      >
        <Command className="h-5 w-5" aria-hidden="true" />
      </button>

      <nav className="mobile-bottom-nav fixed bottom-0 left-0 right-0 z-40 border-t border-stone-200 bg-white/95 px-2 pb-[env(safe-area-inset-bottom)] pt-2 shadow-[0_-8px_20px_rgba(15,23,42,0.08)] backdrop-blur md:hidden" aria-label="Mobile navigation">
        <div className={`grid gap-1 ${hasMoreRoutes ? "grid-cols-5" : "grid-cols-4"}`}>
          {primaryTabs.map((tab) => {
            const Icon = tab.icon;
            const active = activeView === tab.view;
            return (
              <button
                key={tab.view}
                type="button"
                className={`flex min-h-[56px] flex-col items-center justify-center gap-1 rounded-md text-xs font-semibold ${active ? "bg-cyan-50 text-cyan-900" : "text-stone-600"}`}
                onClick={() => onNavigate(tab.view)}
              >
                <Icon className="h-5 w-5" aria-hidden="true" />
                <span>{tab.label}</span>
                {tab.view === "planner" && reviewCount ? <span className="absolute mt-[-36px] ml-8 rounded-full bg-amber-500 px-1.5 text-[10px] text-white">{reviewCount > 9 ? "9+" : reviewCount}</span> : null}
              </button>
            );
          })}
          {hasMoreRoutes ? (
            <button
              type="button"
              className={`flex min-h-[56px] flex-col items-center justify-center gap-1 rounded-md text-xs font-semibold ${isMoreOpen ? "bg-cyan-50 text-cyan-900" : "text-stone-600"}`}
              onClick={isMoreOpen ? onMoreClose : onMoreOpen}
            >
              <Menu className="h-5 w-5" aria-hidden="true" />
              <span>More</span>
            </button>
          ) : null}
        </div>
      </nav>

      {isMoreOpen && hasMoreRoutes ? (
        <div className="mobile-more-overlay fixed inset-0 z-50 bg-slate-950/40 md:hidden" role="dialog" aria-modal="true">
          <div className="mobile-more-sheet absolute bottom-0 left-0 right-0 max-h-[80vh] overflow-y-auto rounded-t-2xl bg-white p-4 pb-8 shadow-xl">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-lg font-semibold">More</h2>
              <button type="button" className="rounded-md p-2 text-stone-600 hover:bg-stone-100" onClick={onMoreClose} aria-label="Close more menu">
                <X className="h-5 w-5" aria-hidden="true" />
              </button>
            </div>
            <div className="grid gap-5">
              {moreGroups.map((group) => (
                <section key={group.key}>
                  <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-stone-500">{group.label}</h3>
                  <div className="grid grid-cols-2 gap-3">
                    {group.routes.map((item) => {
                      const Icon = item.icon;
                      const count = item.key === "reminders" ? reminderCount : 0;
                      return (
                        <button
                          key={`${item.label}-${item.view}-${item.key}`}
                          type="button"
                          className="flex min-h-16 items-center gap-3 rounded-lg border border-stone-200 bg-stone-50 px-3 py-3 text-left font-semibold text-slate-800"
                          onClick={() => {
                            if (item.key === "search") {
                              onCommandOpen();
                            } else {
                              onNavigate(item.view, item.mealsView ? { mealsView: item.mealsView } : undefined);
                              if (window.location.pathname !== item.path) {
                                window.history.pushState({}, "", item.path);
                              }
                            }
                            onMoreClose();
                          }}
                        >
                          <Icon className="h-5 w-5 text-cyan-800" aria-hidden="true" />
                          <span>
                            {item.label}
                            {count ? <span className="ml-2 rounded-full bg-amber-500 px-1.5 text-xs text-white">{count > 9 ? "9+" : count}</span> : null}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </section>
              ))}
            </div>
          </div>
        </div>
      ) : null}
    </>
  );
}
