import { FormEvent, useEffect, useMemo, useState } from "react";
import { friendlyErrorMessage } from "./errorHandling";
import { Bot, CheckCircle2, Loader2, MessageSquarePlus, ShieldCheck, Trash2, XCircle } from "lucide-react";

import {
  approveAssistantProposal,
  createAssistantConversation,
  deleteAssistantConversation,
  getAssistantConversation,
  getAssistantConversations,
  patchAssistantProposalParameters,
  rejectAssistantProposal,
  sendAssistantMessage,
} from "./api";
import { EmptyState, ErrorState, LoadingState, RetryButton, useConfirmDialog } from "./components/ui";
import type { AssistantConversation, AssistantConversationDetail, AssistantProposal } from "./types";

const suggestedPrompts = [
  "What do I need to deal with today?",
  "What needs review?",
  "Why is my schedule overloaded?",
  "Summarize my Garmin data this week.",
  "Do I have a meal plan and grocery list for next week?",
  "What housework is piling up?",
  "What finance items need attention?",
];

function parseActions(proposal: AssistantProposal): unknown[] {
  try {
    const parsed = JSON.parse(proposal.proposed_actions_json || "[]");
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function firstActionInput(proposal: AssistantProposal): Record<string, unknown> {
  const first = parseActions(proposal)[0];
  if (!first || typeof first !== "object" || Array.isArray(first)) return {};
  const input = (first as { input?: unknown }).input;
  if (!input || typeof input !== "object" || Array.isArray(input)) return {};
  return input as Record<string, unknown>;
}

function editableValue(value: unknown): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

function coerceEditValue(value: string): unknown {
  const trimmed = value.trim();
  if (trimmed === "") return null;
  if (trimmed === "true") return true;
  if (trimmed === "false") return false;
  if (/^-?\d+(\.\d+)?$/.test(trimmed)) return Number(trimmed);
  if ((trimmed.startsWith("[") && trimmed.endsWith("]")) || (trimmed.startsWith("{") && trimmed.endsWith("}"))) {
    try {
      return JSON.parse(trimmed);
    } catch {
      return value;
    }
  }
  return value;
}

export default function AssistantSection() {
  const [conversations, setConversations] = useState<AssistantConversation[]>([]);
  const [detail, setDetail] = useState<AssistantConversationDetail | null>(null);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [isLoadingConversations, setIsLoadingConversations] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [editingProposalId, setEditingProposalId] = useState<number | null>(null);
  const [editValues, setEditValues] = useState<Record<string, string>>({});
  const { confirm, confirmationDialog } = useConfirmDialog();

  async function loadConversations(selectId?: number) {
    setIsLoadingConversations(true);
    setError(null);
    try {
      const rows = await getAssistantConversations();
      setConversations(rows);
      const selectedId = selectId ?? detail?.id ?? rows[0]?.id;
      if (selectedId) {
        setDetail(await getAssistantConversation(selectedId));
      } else {
        setDetail(null);
      }
    } finally {
      setIsLoadingConversations(false);
    }
  }

  useEffect(() => {
    loadConversations().catch((caught) => setError(friendlyErrorMessage(caught, "Unable to load assistant")));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const activeProposals = useMemo(() => detail?.proposals.filter((proposal) => ["proposed", "failed"].includes(proposal.status)) ?? [], [detail]);

  async function ensureConversation(): Promise<AssistantConversationDetail> {
    if (detail) return detail;
    const conversation = await createAssistantConversation();
    const nextDetail = await getAssistantConversation(conversation.id);
    setConversations((current) => [conversation, ...current]);
    setDetail(nextDetail);
    return nextDetail;
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!input.trim()) return;
    setIsLoading(true);
    setError(null);
    setMessage(null);
    try {
      const conversation = await ensureConversation();
      const response = await sendAssistantMessage(conversation.id, input.trim());
      setInput("");
      setDetail(await getAssistantConversation(response.conversation.id));
      await loadConversations(response.conversation.id);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "The assistant could not answer that request"));
    } finally {
      setIsLoading(false);
    }
  }

  async function handlePrompt(prompt: string) {
    setInput(prompt);
    const conversation = await ensureConversation();
    setIsLoading(true);
    setError(null);
    setMessage(null);
    try {
      const response = await sendAssistantMessage(conversation.id, prompt);
      setDetail(await getAssistantConversation(response.conversation.id));
      await loadConversations(response.conversation.id);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "The assistant could not answer that prompt"));
    } finally {
      setIsLoading(false);
    }
  }

  async function handleNewConversation() {
    setError(null);
    setMessage(null);
    const conversation = await createAssistantConversation();
    await loadConversations(conversation.id);
    setMessage("New assistant conversation started.");
  }

  async function handleDeleteConversation(conversation: AssistantConversation) {
    const confirmed = await confirm({
      title: "Delete assistant conversation?",
      description: (
        <>
          This removes the saved assistant messages for <strong>{conversation.title}</strong>. It does not delete app data, proposals that were already applied, or audit logs.
        </>
      ),
      confirmLabel: "Delete conversation",
      destructive: true,
    });
    if (!confirmed) return;
    setError(null);
    setMessage(null);
    try {
      await deleteAssistantConversation(conversation.id);
      setDetail(null);
      await loadConversations();
      setMessage("Assistant conversation deleted.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "The assistant conversation could not be deleted"));
    }
  }

  async function handleProposal(proposal: AssistantProposal, action: "approve" | "reject") {
    setIsLoading(true);
    setError(null);
    setMessage(null);
    try {
      if (action === "approve") {
        await approveAssistantProposal(proposal.id);
        setMessage("Proposal approved. The assistant applied the approved action through app services.");
      } else {
        await rejectAssistantProposal(proposal.id);
        setMessage("Proposal rejected. No app data was changed.");
      }
      if (detail) setDetail(await getAssistantConversation(detail.id));
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "The assistant proposal could not be updated"));
    } finally {
      setIsLoading(false);
    }
  }

  function beginEdit(proposal: AssistantProposal) {
    const input = firstActionInput(proposal);
    setEditingProposalId(proposal.id);
    setEditValues(Object.fromEntries(Object.entries(input).map(([key, value]) => [key, editableValue(value)])));
  }

  async function saveProposalEdits(proposal: AssistantProposal) {
    setIsLoading(true);
    setError(null);
    setMessage(null);
    try {
      const parameters = Object.fromEntries(Object.entries(editValues).map(([key, value]) => [key, coerceEditValue(value)]));
      await patchAssistantProposalParameters(proposal.id, parameters);
      setEditingProposalId(null);
      setEditValues({});
      if (detail) setDetail(await getAssistantConversation(detail.id));
      setMessage("Proposal updated. Review the preview before approving.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "The assistant proposal could not be edited"));
    } finally {
      setIsLoading(false);
    }
  }

  return (
    <section className="grid gap-6 lg:grid-cols-[280px_1fr]">
      {confirmationDialog}
      <aside className="rounded-lg border border-stone-200 bg-white p-4 shadow-sm">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold">Conversations</h2>
          <button type="button" onClick={() => void handleNewConversation()} className="rounded-md border border-stone-300 p-2 text-stone-700 hover:border-cyan-700 hover:text-cyan-800" aria-label="New conversation">
            <MessageSquarePlus className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
        <div className="grid gap-2">
          {conversations.map((conversation) => (
            <button
              key={conversation.id}
              type="button"
              className={`rounded-md border px-3 py-2 text-left text-sm ${detail?.id === conversation.id ? "border-cyan-700 bg-cyan-50 text-cyan-950" : "border-stone-200 bg-white text-slate-700 hover:border-cyan-700"}`}
              onClick={() => loadConversations(conversation.id)}
            >
              <span className="block font-semibold">{conversation.title}</span>
              <span className="text-xs text-stone-500">{conversation.status}</span>
            </button>
          ))}
          {isLoadingConversations ? <LoadingState label="Loading conversations" className="py-4" /> : null}
          {!isLoadingConversations && !conversations.length ? <EmptyState title="No assistant conversations yet." description="Start a conversation to ask about local app data." className="py-5" /> : null}
        </div>
      </aside>

      <div className="flex min-h-[640px] flex-col rounded-lg border border-stone-200 bg-white shadow-sm">
        <div className="border-b border-stone-200 px-5 py-4">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 className="flex items-center gap-2 text-xl font-semibold">
                <Bot className="h-5 w-5 text-cyan-800" aria-hidden="true" />
                Assistant Console
              </h2>
              <p className="mt-1 text-sm text-stone-500">Read-only by default. Write proposals require approval and use existing app services.</p>
            </div>
            {detail ? (
              <button type="button" className="inline-flex items-center gap-2 rounded-md border border-stone-300 px-3 py-2 text-sm font-semibold text-stone-700 hover:border-rose-400 hover:text-rose-700" onClick={() => void handleDeleteConversation(detail)}>
                <Trash2 className="h-4 w-4" aria-hidden="true" />
                Delete
              </button>
            ) : null}
          </div>
        </div>

        {error ? <ErrorState title="Assistant could not refresh" message={error} actions={<RetryButton onRetry={() => void loadConversations()} isLoading={isLoadingConversations} />} className="rounded-none border-x-0 border-t-0" /> : null}
        {message ? <div className="border-b border-emerald-100 bg-emerald-50 px-5 py-3 text-sm font-medium text-emerald-900">{message}</div> : null}

        <div className="flex-1 overflow-y-auto px-5 py-4">
          {isLoadingConversations && !detail ? (
            <LoadingState label="Loading assistant console" />
          ) : !detail ? (
            <EmptyState
              title="Ask from one place"
              description="The local deterministic assistant can summarize Today, Review, Garmin, Meals, Housework, Finance, and System status."
              actions={
                <button type="button" className="rounded-md bg-cyan-800 px-4 py-2 text-sm font-semibold text-white hover:bg-cyan-900" onClick={() => void handleNewConversation()}>
                  New conversation
                </button>
              }
            />
          ) : (
            <div className="grid gap-3">
              {detail.messages.map((message) => (
                <article key={message.id} className={`max-w-[90%] rounded-lg px-4 py-3 ${message.role === "user" ? "ml-auto bg-cyan-800 text-white" : "bg-stone-100 text-slate-800"}`}>
                  <p className="whitespace-pre-wrap text-sm leading-6">{message.content}</p>
                </article>
              ))}
            </div>
          )}

          {activeProposals.length ? (
            <div className="mt-5 grid gap-3">
              <h3 className="text-sm font-semibold uppercase text-stone-500">Proposal Review</h3>
              {activeProposals.map((proposal) => (
                <article key={proposal.id} className="rounded-lg border border-amber-200 bg-amber-50 p-4">
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                    <div>
                      <div className="mb-2 flex flex-wrap items-center gap-2">
                        <span className="rounded-full bg-white px-2 py-0.5 text-xs font-semibold uppercase text-amber-800 ring-1 ring-amber-200">{proposal.risk_level}</span>
                        <span className="rounded-full bg-white px-2 py-0.5 text-xs font-semibold uppercase text-stone-600 ring-1 ring-stone-200">{proposal.status}</span>
                      </div>
                      <h4 className="font-semibold text-slate-950">{proposal.title}</h4>
                      <p className="mt-2 rounded-md bg-white px-3 py-2 text-sm font-medium leading-6 text-slate-900 ring-1 ring-amber-100">
                        {proposal.human_preview || proposal.description || "Review this assistant proposal before approving it."}
                      </p>
                      {proposal.description && proposal.description !== proposal.human_preview ? <p className="mt-2 text-sm leading-6 text-stone-700">{proposal.description}</p> : null}
                      {proposal.status === "proposed" ? <p className="mt-2 text-sm font-medium text-amber-900">Nothing changes until you approve this proposal.</p> : null}
                      {editingProposalId === proposal.id ? (
                        <form className="mt-3 grid gap-3 rounded-md bg-white p-3 ring-1 ring-amber-100" onSubmit={(event) => { event.preventDefault(); void saveProposalEdits(proposal); }}>
                          <p className="text-sm font-semibold text-slate-900">Edit proposal fields</p>
                          {Object.entries(editValues).map(([key, value]) => {
                            const fieldId = `assistant-proposal-${proposal.id}-${key}`;
                            return (
                              <label key={key} htmlFor={fieldId} className="grid gap-1 text-sm font-medium text-slate-800">
                                <span>{key.replace(/_/g, " ")}</span>
                                <input
                                  id={fieldId}
                                  value={value}
                                  onChange={(event) => setEditValues((current) => ({ ...current, [key]: event.target.value }))}
                                  className="min-h-11 rounded-md border border-stone-300 px-3 py-2 text-sm outline-none focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                                />
                              </label>
                            );
                          })}
                          {!Object.keys(editValues).length ? <p className="text-sm text-stone-600">This proposal does not expose editable parameters.</p> : null}
                          <div className="flex flex-wrap gap-2">
                            <button type="submit" disabled={isLoading || !Object.keys(editValues).length} className="rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white disabled:bg-stone-400">
                              Save edits
                            </button>
                            <button type="button" disabled={isLoading} onClick={() => { setEditingProposalId(null); setEditValues({}); }} className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-stone-700">
                              Cancel
                            </button>
                          </div>
                        </form>
                      ) : null}
                      <details className="mt-3">
                        <summary className="cursor-pointer text-sm font-semibold text-cyan-800">Show details</summary>
                        <pre className="mt-2 max-h-40 overflow-auto rounded-md bg-white p-3 text-xs text-stone-700">{JSON.stringify(parseActions(proposal), null, 2)}</pre>
                      </details>
                      {proposal.validation_errors_json ? <p className="mt-2 text-sm text-rose-700">{proposal.validation_errors_json}</p> : null}
                    </div>
                    <div className="flex shrink-0 flex-wrap gap-2">
                      <button type="button" disabled={isLoading || proposal.status !== "proposed"} onClick={() => void handleProposal(proposal, "approve")} className="inline-flex items-center gap-2 rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white disabled:bg-stone-400">
                        <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                        Approve
                      </button>
                      <button type="button" disabled={isLoading || proposal.status !== "proposed"} onClick={() => beginEdit(proposal)} className="inline-flex items-center gap-2 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-stone-700 disabled:text-stone-400">
                        Edit
                      </button>
                      <button type="button" disabled={isLoading || proposal.status !== "proposed"} onClick={() => void handleProposal(proposal, "reject")} className="inline-flex items-center gap-2 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-stone-700 disabled:text-stone-400">
                        <XCircle className="h-4 w-4" aria-hidden="true" />
                        Reject
                      </button>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          ) : null}
        </div>

        <div className="border-t border-stone-200 p-4">
          <div className="mb-3 flex flex-wrap gap-2">
            {suggestedPrompts.slice(0, 4).map((prompt) => (
              <button key={prompt} type="button" className="rounded-full border border-stone-300 bg-white px-3 py-1.5 text-xs font-semibold text-stone-700 hover:border-cyan-700 hover:text-cyan-800" onClick={() => void handlePrompt(prompt)}>
                {prompt}
              </button>
            ))}
          </div>
          <form onSubmit={handleSubmit} className="flex gap-3">
            <label className="sr-only" htmlFor="assistant-message">
              Ask assistant
            </label>
            <input
              id="assistant-message"
              value={input}
              onChange={(event) => setInput(event.target.value)}
              placeholder="Ask about today, review items, Garmin, schedule, meals, finance, or housework"
              className="min-h-11 flex-1 rounded-md border border-stone-300 px-3 py-2 text-base outline-none focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
            />
            <button type="submit" disabled={isLoading || !input.trim()} className="inline-flex min-h-11 items-center gap-2 rounded-md bg-cyan-800 px-4 py-2 text-sm font-semibold text-white disabled:bg-stone-400">
              {isLoading ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <ShieldCheck className="h-4 w-4" aria-hidden="true" />}
              Ask
            </button>
          </form>
        </div>
      </div>
    </section>
  );
}
