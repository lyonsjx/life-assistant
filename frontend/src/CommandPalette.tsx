import { FormEvent, useEffect, useMemo, useState } from "react";
import { Check, Command, Loader2, Search, X } from "lucide-react";

import { getAssistantCommands, runAssistantCommand, searchAssistantCommands } from "./api";
import type { CommandRegistryItem, CommandRunResult } from "./types";

type Props = {
  isOpen: boolean;
  onClose: () => void;
  onNavigate: (view: string) => void;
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

export default function CommandPalette({ isOpen, onClose, onNavigate }: Props) {
  const [query, setQuery] = useState("");
  const [commands, setCommands] = useState<CommandRegistryItem[]>([]);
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
      searchAssistantCommands(query).then(setCommands).catch((caught) => setError(caught instanceof Error ? caught.message : "Unable to search commands"));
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
    const first = commands.find((command) => command.available);
    if (first) void execute(first);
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
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search commands"
              className="min-h-10 flex-1 bg-transparent text-base outline-none"
            />
          </form>
          <button type="button" onClick={onClose} className="rounded-md p-2 text-stone-500 hover:bg-stone-100" aria-label="Close command palette">
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>

        {error ? <div className="border-b border-rose-100 bg-rose-50 px-4 py-3 text-sm text-rose-800">{error}</div> : null}
        {result ? <div className="border-b border-cyan-100 bg-cyan-50 px-4 py-3 text-sm text-cyan-900">{result.message}</div> : null}

        <div className="max-h-[58vh] overflow-y-auto p-3">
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
