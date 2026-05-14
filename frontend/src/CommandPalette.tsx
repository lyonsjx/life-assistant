import { FormEvent, KeyboardEvent, useEffect, useMemo, useState } from "react";
import { friendlyErrorMessage } from "./errorHandling";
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

type ParameterField = {
  key: string;
  label: string;
  helper: string;
  type?: "text" | "number";
  placeholder?: string;
  defaultValue?: string;
};

function parameterFields(command: CommandRegistryItem): ParameterField[] {
  if (command.command_key === "action.add") {
    return [{ key: "title", label: "Action title", helper: "What should be added to your action list?", placeholder: "Review Nashville travel details" }];
  }
  if (command.command_key === "schedule_request.add") {
    return [
      { key: "title", label: "Schedule request title", helper: "What should the Planner find time for?", placeholder: "Finance review" },
      { key: "estimated_minutes", label: "Estimated minutes", helper: "How long this usually takes. The Planner uses this to find a slot.", type: "number", defaultValue: "30" },
    ];
  }
  if (command.command_key === "reminder.add") {
    return [{ key: "title", label: "Reminder title", helper: "What should Life Assistant remind you about?", placeholder: "Take out recycling" }];
  }
  if (command.command_key === "meals.generate_grocery_list") {
    return [{ key: "meal_plan_id", label: "Meal plan ID", helper: "Open a meal plan first if you are not sure which ID to use.", type: "number", placeholder: "1" }];
  }
  return [];
}

function initialParameterValues(command: CommandRegistryItem): Record<string, string> {
  return Object.fromEntries(parameterFields(command).map((field) => [field.key, field.defaultValue ?? ""]));
}

function buildCommandParameters(command: CommandRegistryItem, values: Record<string, string>): Record<string, unknown> {
  if (command.command_key === "action.add") {
    return { title: values.title.trim() };
  }
  if (command.command_key === "schedule_request.add") {
    return {
      title: values.title.trim(),
      source_module: "assistant",
      requested_category: "admin",
      estimated_minutes: Number(values.estimated_minutes || 30),
      priority: "medium",
      rigidity: "flexible",
    };
  }
  if (command.command_key === "reminder.add") {
    return { title: values.title.trim() };
  }
  if (command.command_key === "meals.generate_grocery_list") {
    return { meal_plan_id: Number(values.meal_plan_id) };
  }
  return {};
}

function validateCommandParameters(command: CommandRegistryItem, values: Record<string, string>): string | null {
  const fields = parameterFields(command);
  for (const field of fields) {
    if (!values[field.key]?.trim()) return `${field.label} is required.`;
  }
  if (command.command_key === "schedule_request.add" && Number(values.estimated_minutes) <= 0) {
    return "Estimated minutes must be greater than 0.";
  }
  if (command.command_key === "meals.generate_grocery_list" && Number(values.meal_plan_id) <= 0) {
    return "Enter a valid meal plan ID.";
  }
  return null;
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
  const [pendingParameters, setPendingParameters] = useState<Record<string, unknown>>({});
  const [parameterCommand, setParameterCommand] = useState<CommandRegistryItem | null>(null);
  const [parameterValues, setParameterValues] = useState<Record<string, string>>({});
  const [result, setResult] = useState<CommandRunResult | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    setError(null);
    setResult(null);
    setPending(null);
    setParameterCommand(null);
    getAssistantCommands().then(setCommands).catch((caught) => setError(friendlyErrorMessage(caught, "Unable to load commands")));
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) return;
    const timeout = window.setTimeout(() => {
      const trimmed = query.trim();
      searchAssistantCommands(query).then(setCommands).catch((caught) => setError(friendlyErrorMessage(caught, "Unable to search commands")));
      if (trimmed.length >= 2) {
        searchGlobal(trimmed).then(setSearchResponse).catch((caught) => setError(friendlyErrorMessage(caught, "Unable to search app data")));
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

  async function execute(command: CommandRegistryItem, confirmed = false, providedParameters?: Record<string, unknown>) {
    if (!command.available) return;
    const hasParameterForm = parameterFields(command).length > 0;
    if (hasParameterForm && providedParameters === undefined) {
      setParameterCommand(command);
      setParameterValues(initialParameterValues(command));
      setPending(null);
      setError(null);
      return;
    }
    const parameters = providedParameters ?? {};
    if (command.requires_confirmation && !confirmed) {
      setPending(command);
      setPendingParameters(parameters);
      setParameterCommand(null);
      return;
    }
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
      setPendingParameters({});
      setParameterCommand(null);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Command failed"));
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

  function submitParameterForm(event: FormEvent) {
    event.preventDefault();
    if (!parameterCommand) return;
    const validationError = validateCommandParameters(parameterCommand, parameterValues);
    if (validationError) {
      setError(validationError);
      return;
    }
    void execute(parameterCommand, false, buildCommandParameters(parameterCommand, parameterValues));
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

        {error ? <ErrorState title="Command Palette could not refresh" message={error} className="rounded-none border-x-0 border-t-0" /> : null}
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

        {parameterCommand ? (
          <form onSubmit={submitParameterForm} className="border-t border-stone-200 bg-stone-50 px-4 py-3">
            <div className="mb-3">
              <p className="text-sm font-semibold text-stone-950">{parameterCommand.title}</p>
              <p className="text-xs text-stone-600">Add the details needed to run this command. You will still confirm before anything changes.</p>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              {parameterFields(parameterCommand).map((field) => {
                const fieldId = `command-param-${parameterCommand.command_key}-${field.key}`;
                return (
                  <label key={field.key} htmlFor={fieldId} className="grid gap-1 text-sm font-semibold text-stone-800">
                    {field.label}
                    <input
                      id={fieldId}
                      type={field.type ?? "text"}
                      min={field.type === "number" ? 1 : undefined}
                      value={parameterValues[field.key] ?? ""}
                      onChange={(event) => setParameterValues((current) => ({ ...current, [field.key]: event.target.value }))}
                      placeholder={field.placeholder}
                      className="min-h-11 rounded-md border border-stone-300 px-3 py-2 text-sm font-normal text-stone-950 outline-none focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                    />
                    <span className="text-xs font-normal text-stone-500">{field.helper}</span>
                  </label>
                );
              })}
            </div>
            <div className="mt-3 flex justify-end gap-2">
              <button type="button" className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold" onClick={() => setParameterCommand(null)}>
                Cancel
              </button>
              <button type="submit" className="rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white">
                Continue
              </button>
            </div>
          </form>
        ) : null}

        {pending ? (
          <div className="flex flex-col gap-3 border-t border-stone-200 bg-stone-50 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <p className="text-sm font-semibold text-stone-950">Confirm {pending.title}</p>
              <p className="mt-1 text-xs leading-5 text-stone-600">{pending.description || "This command will make a local app change."} Nothing changes until you confirm.</p>
            </div>
            <div className="flex gap-2">
              <button type="button" className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold" onClick={() => setPending(null)}>
                Cancel
              </button>
              <button type="button" className="inline-flex items-center gap-2 rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white" onClick={() => void execute(pending, true, pendingParameters)}>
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
