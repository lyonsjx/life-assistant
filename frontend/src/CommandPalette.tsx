import { FormEvent, KeyboardEvent, useEffect, useMemo, useState } from "react";
import { Check, Command, Loader2, Search, X } from "lucide-react";

import { getAssistantCommands, runAssistantCommand, searchAssistantCommands, searchGlobal } from "./api";
import { ErrorState, LoadingState } from "./components/ui";
import { isModuleRouteEnabled, routePathIsKnown, routesByGroup, viewForPath } from "./routes";
import type { CommandRegistryItem, CommandRunResult, GlobalSearchResponse, GlobalSearchResult } from "./types";
import type { MealsRouteView, RouteMeta } from "./routes";

type Props = {
  isOpen: boolean;
  onClose: () => void;
  enabledModules: Set<string>;
  onNavigate: (view: string, options?: { mealsView?: MealsRouteView }) => void;
};

function collectParameters(command: CommandRegistryItem): Record<string, unknown> | null {
  if (command.command_key === "action.add") {
    const title = window.prompt("Action title");
    return title ? { title } : null;
  }
  if (command.command_key === "schedule_request.add") {
    const title = window.prompt("Schedule request title");
    if (!title) return null;
    const estimated = window.prompt("Estimated minutes", "30");
    return { title, source_module: "assistant", requested_category: "admin", estimated_minutes: Number(estimated || 30), priority: "medium", rigidity: "flexible" };
  }
  if (command.command_key === "reminder.add") {
    const title = window.prompt("Reminder title");
    return title ? { title } : null;
  }
  if (command.command_key === "meals.generate_grocery_list") {
    const mealPlanId = window.prompt("Meal plan ID");
    return mealPlanId ? { meal_plan_id: Number(mealPlanId) } : null;
  }
  return {};
}

function moduleLabel(module: string) {
  const labels: Record<string, string> = {
    core: "Core",
    finance: "Finance",
    fitness: "Fitness",
    garmin: "Garmin",
    housework: "Housework",
    insights: "Insights",
    planner: "Planner",
    reminders: "Reminders",
    review: "Review",
    settings: "Settings",
    system: "System",
  };
  return labels[module] ?? module;
}

export default function CommandPalette({ isOpen, onClose, enabledModules, onNavigate }: Props) {
  const [query, setQuery] = useState("");
  const [commands, setCommands] = useState<CommandRegistryItem[]>([]);
  const [searchResponse, setSearchResponse] = useState<GlobalSearchResponse | null>(null);
  const [selectedSearchIndex, setSelectedSearchIndex] = useState(-1);
  const [pending, setPending] = useState<CommandRegistryItem | null>(null);
  const [result, setResult] = useState<CommandRunResult | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    setError(null);
    setResult(null);
    getAssistantCommands().then(setCommands).catch((caught) => setError(caught instanceof Error ? caught.message : "Unable to load commands"));
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) return;
    const timeout = window.setTimeout(() => {
      const trimmed = query.trim();
      searchAssistantCommands(query).then(setCommands).catch((caught) => setError(caught instanceof Error ? caught.message : "Unable to search commands"));
      if (trimmed.length >= 2) {
        searchGlobal(trimmed).then(setSearchResponse).catch((caught) => setError(caught instanceof Error ? caught.message : "Unable to search app data"));
      } else {
        setSearchResponse(null);
      }
    }, 120);
    return () => window.clearTimeout(timeout);
  }, [isOpen, query]);

  const grouped = useMemo(() => {
    return commands.reduce<Record<string, CommandRegistryItem[]>>((groups, command) => {
      groups[command.category] = groups[command.category] ?? [];
      groups[command.category].push(command);
      return groups;
    }, {});
  }, [commands]);

  const searchResults = (searchResponse?.results ?? []).filter((item) => routePathIsKnown(item.route));
  const navigationGroups = useMemo(() => {
    const trimmed = query.trim().toLowerCase();
    return routesByGroup((route) => {
      if (!route.showInCommandPalette || !isModuleRouteEnabled(route, enabledModules)) return false;
      if (!trimmed) return true;
      return `${route.label} ${route.module} ${route.path}`.toLowerCase().includes(trimmed);
    });
  }, [enabledModules, query]);
  const groupedSearchResults = useMemo(() => {
    return searchResults.reduce<Record<string, GlobalSearchResult[]>>((groups, item) => {
      groups[item.source_module] = groups[item.source_module] ?? [];
      groups[item.source_module].push(item);
      return groups;
    }, {});
  }, [searchResults]);

  useEffect(() => {
    setSelectedSearchIndex(searchResults.length > 0 ? 0 : -1);
  }, [searchResults.length]);

  async function execute(command: CommandRegistryItem, confirmed = false) {
    if (!command.available) return;
    if (command.requires_confirmation && !confirmed) {
      setPending(command);
      return;
    }
    const parameters = collectParameters(command);
    if (parameters === null) return;
    setIsLoading(true);
    setError(null);
    try {
      const response = await runAssistantCommand(command.command_key, { confirmed: confirmed || command.requires_confirmation, parameters });
      setResult(response);
      const navigate = response.result_json?.navigate;
      if (response.status === "completed" && typeof navigate === "string") {
        onNavigate(navigate);
        onClose();
      }
      setPending(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Command failed");
    } finally {
      setIsLoading(false);
    }
  }

  function handleSearchSubmit(event: FormEvent) {
    event.preventDefault();
    if (selectedSearchIndex >= 0 && searchResults[selectedSearchIndex]) {
      openSearchResult(searchResults[selectedSearchIndex]);
      return;
    }
    const first = commands.find((command) => command.available);
    if (first) void execute(first);
  }

  function handleInputKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Escape") {
      event.preventDefault();
      onClose();
      return;
    }
    if (!searchResults.length) return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setSelectedSearchIndex((current) => (current + 1) % searchResults.length);
    }
    if (event.key === "ArrowUp") {
      event.preventDefault();
      setSelectedSearchIndex((current) => (current <= 0 ? searchResults.length - 1 : current - 1));
    }
    if (event.key === "Enter" && selectedSearchIndex >= 0) {
      event.preventDefault();
      openSearchResult(searchResults[selectedSearchIndex]);
    }
  }

  function openSearchResult(item: GlobalSearchResult) {
    const next = viewForPath(item.route);
    onNavigate(next.view, next.mealsView ? { mealsView: next.mealsView } : undefined);
    if (window.location.pathname !== item.route) {
      window.history.pushState({}, "", item.route);
    }
    onClose();
  }

  function openRoute(route: RouteMeta) {
    onNavigate(route.view, route.mealsView ? { mealsView: route.mealsView } : undefined);
    if (window.location.pathname !== route.path) {
      window.history.pushState({}, "", route.path);
    }
    onClose();
  }

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 bg-slate-950/40 px-4 py-16 backdrop-blur-sm" role="dialog" aria-modal="true">
      <div className="mx-auto max-h-[82vh] w-full max-w-2xl overflow-hidden rounded-lg border border-stone-200 bg-white shadow-xl">
        <div className="flex items-center gap-3 border-b border-stone-200 px-4 py-3">
          <Command className="h-5 w-5 text-cyan-800" aria-hidden="true" />
          <form onSubmit={handleSearchSubmit} className="flex flex-1 items-center gap-2">
            <Search className="h-4 w-4 text-stone-400" aria-hidden="true" />
            <input
              autoFocus
              aria-label="Search Life Assistant"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              onKeyDown={handleInputKeyDown}
              placeholder="Search commands and app data"
              className="min-h-10 flex-1 bg-transparent text-base outline-none"
            />
          </form>
          <button type="button" onClick={onClose} className="rounded-md p-2 text-stone-500 hover:bg-stone-100" aria-label="Close command palette">
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>

        {error ? <ErrorState title="Command Palette request failed" message={error} className="rounded-none border-x-0 border-t-0" /> : null}
        {result ? <div className="border-b border-cyan-100 bg-cyan-50 px-4 py-3 text-sm text-cyan-900">{result.message}</div> : null}

        <div className="max-h-[58vh] overflow-y-auto p-3">
          {navigationGroups.length ? (
            <section className="mb-5">
              <h2 className="mb-2 px-2 text-xs font-semibold uppercase text-stone-500">Navigation</h2>
              <div className="grid gap-3">
                {navigationGroups.map((group) => (
                  <div key={group.key}>
                    <h3 className="mb-2 px-2 text-xs font-semibold text-stone-500">{group.label}</h3>
                    <div className="grid gap-2">
                      {group.routes.map((route) => {
                        const Icon = route.icon;
                        return (
                          <button
                            key={route.key}
                            type="button"
                            onClick={() => openRoute(route)}
                            className="flex min-h-12 items-center gap-3 rounded-md border border-stone-200 bg-white px-3 py-2 text-left transition hover:border-cyan-700 hover:bg-cyan-50"
                          >
                            <Icon className="h-4 w-4 text-cyan-800" aria-hidden="true" />
                            <span>
                              <span className="block text-sm font-semibold text-stone-950">{route.label}</span>
                              <span className="block text-xs text-stone-500">{route.path}</span>
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
            </section>
          ) : null}

          {searchResponse ? (
            searchResults.length > 0 ? (
              <section className="mb-5">
                <h2 className="mb-2 px-2 text-xs font-semibold uppercase text-stone-500">Search Results</h2>
                <div className="grid gap-3">
                  {Object.entries(groupedSearchResults).map(([module, items]) => (
                    <div key={module}>
                      <h3 className="mb-2 px-2 text-xs font-semibold text-stone-500">{moduleLabel(module)}</h3>
                      <div className="grid gap-2">
                        {items.map((item) => {
                          const absoluteIndex = searchResults.indexOf(item);
                          const isSelected = absoluteIndex === selectedSearchIndex;
                          return (
                            <button
                              key={`${item.source_module}-${item.source_object_type}-${item.source_object_id ?? item.title}`}
                              type="button"
                              onMouseEnter={() => setSelectedSearchIndex(absoluteIndex)}
                              onClick={() => openSearchResult(item)}
                              className={`flex min-h-14 items-start justify-between gap-3 rounded-md border px-3 py-2 text-left transition ${
                                isSelected ? "border-cyan-700 bg-cyan-50" : "border-stone-200 bg-white hover:border-cyan-700 hover:bg-cyan-50"
                              }`}
                            >
                              <span>
                                <span className="block text-sm font-semibold text-stone-950">{item.title}</span>
                                <span className="block text-xs text-stone-500">{item.subtitle ?? item.source_object_type}</span>
                              </span>
                              <span className="flex shrink-0 flex-col items-end gap-1">
                                <span className="rounded-full bg-stone-100 px-2 py-1 text-xs font-semibold text-stone-700">{item.source_object_type}</span>
                                {item.status ? <span className="text-xs text-stone-500">{item.status}</span> : null}
                              </span>
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            ) : (
              <div className="mb-5 rounded-md border border-stone-200 bg-stone-50 px-3 py-4 text-sm text-stone-600">No matching items found. Try a broader word or check the spelling.</div>
            )
          ) : null}

          {query.trim().length >= 2 && !searchResponse && !error ? <LoadingState label="Searching app data" className="mb-5 py-4" /> : null}

          {Object.entries(grouped).map(([category, items]) => (
            <section key={category} className="mb-4">
              <h2 className="mb-2 px-2 text-xs font-semibold uppercase text-stone-500">{category}</h2>
              <div className="grid gap-2">
                {items.map((command) => (
                  <button
                    key={command.command_key}
                    type="button"
                    disabled={!command.available || isLoading}
                    onClick={() => void execute(command)}
                    className="flex min-h-12 items-center justify-between rounded-md border border-stone-200 bg-white px-3 py-2 text-left transition hover:border-cyan-700 hover:bg-cyan-50 disabled:cursor-not-allowed disabled:bg-stone-50 disabled:text-stone-400"
                  >
                    <span>
                      <span className="block text-sm font-semibold">{command.title}</span>
                      <span className="block text-xs text-stone-500">{command.available ? command.description : command.disabled_reason}</span>
                    </span>
                    {command.requires_confirmation ? <span className="rounded-full bg-amber-50 px-2 py-1 text-xs font-semibold text-amber-800">confirm</span> : null}
                  </button>
                ))}
              </div>
            </section>
          ))}
        </div>

        {pending ? (
          <div className="flex items-center justify-between gap-3 border-t border-stone-200 bg-stone-50 px-4 py-3">
            <p className="text-sm text-stone-700">{pending.title} will make a local change.</p>
            <div className="flex gap-2">
              <button type="button" className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold" onClick={() => setPending(null)}>
                Cancel
              </button>
              <button type="button" className="inline-flex items-center gap-2 rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white" onClick={() => void execute(pending, true)}>
                {isLoading ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <Check className="h-4 w-4" aria-hidden="true" />}
                Confirm
              </button>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
