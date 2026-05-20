# Assistant Conversational Design

Date: 2026-05-19

## Current Flow

The Assistant module already has the safety rails needed for a useful conversational layer:

- `command_registry.py` seeds about 30 deterministic commands with feature-flag and production availability checks.
- `command_service.py` executes command keys through existing module services and returns structured command results.
- `context_builder.py` builds a scrubbed local context summary from Today, Weekly Review, ReviewItems, ScheduleRequests, Garmin, Finance, Calendar, Insights, and System health.
- `openai_client.py` optionally calls OpenAI when `OPENAI_API_KEY` is configured, using JSON output and `scrub_secrets`.
- `assistant_console.py` stores user/assistant messages, calls deterministic or AI summary paths, stores proposals, validates them, and keeps AI failure non-fatal.
- `proposal_schema.py`, `proposal_validator.py`, and `proposal_executor.py` gate write actions through `AssistantProposal`, allowed action types, validation, explicit approval, action logs, audit logs, and module services.
- `AssistantSection.tsx` is a real conversation UI that shows messages, proposals, and approve/reject controls.

The important existing contract is: the assistant may read and suggest freely, but writes must become proposals and only apply after approval.

## Gap

The natural-language bridge is thin. AI output currently returns `{"summary": string, "proposals": [...]}` and deterministic fallback only recognizes a small "create action" pattern. The command registry can run concrete operations, but `handle_message` does not reliably classify a request like "move my gym workouts to mornings next week" into a known command key, resolve names to IDs, fill command parameters, preview the result in human terms, and then store one approval-gated proposal.

The current UI also shows proposal action JSON as the main artifact. That is technically transparent, but it is not the human preview the user needs before approving a change.

## Planned Change

Add an interpretation layer in front of the existing proposal pipeline:

1. **AI response schema wrapper**
   - Keep `generate_ai_response` as the OpenAI boundary, but validate its result with a Pydantic model before using it.
   - Expected shape:
     - `summary`
     - `intent.command_key`
     - `intent.parameters`
     - optional `intent.confidence`
     - optional `proposals`
   - Pass the available command registry keys, titles, and descriptions into the system/user prompt so the model can only choose known commands.
   - If parsing, command lookup, throttling, or validation fails, fall back to deterministic handling without crashing the conversation.
   - Enforce one OpenAI call per conversation per 30 seconds by checking recent assistant/user messages.

2. **Name resolution**
   - Add `backend/app/assistant/name_resolver.py`.
   - Implement `resolve_named_reference(session, kind, query) -> ResolvedReference | None`.
   - Supported kinds for this pass:
     - `meal_plan`
     - `recipe`
     - `financial_account`
     - `transaction_category`
     - `schedule_request`
     - `time_block`
     - `action_item`
   - Use simple deterministic fuzzy matching over names/titles/descriptions/status/date context. No external search service.
   - For ambiguous matches, put the top candidate into the proposal and include alternatives in preview/details instead of failing hard.

3. **Conversational command-to-proposal adapter**
   - Convert the validated `command_key + parameters` into a single `AssistantProposal`.
   - Continue using `proposed_actions_json`; do not let LLM output mutate records directly.
   - Prefer existing allowed action types where possible:
     - create/update `ScheduleRequest`
     - create ActionItem
     - generate grocery list
     - run existing sync/scan/check operations
   - Commands that only navigate or summarize should produce a `query_result` style proposal or assistant message rather than a write proposal.

4. **New high-value commands**
   - `planner.move_blocks_to_window`: propose moving matching blocks by category/title/date range into morning/afternoon/evening.
   - `planner.find_slot_for`: use existing planner slot finding for conversational requests like "find 30 minutes for a call this week."
   - `meals.plan_by_name`: resolve a meal plan by name, then run existing meal-plan/grocery-list behavior against the resolved ID.
   - `finance.review_summary_for_account`: resolve an account by name and navigate/open finance review filtered to that account.
   - Each command gets registry metadata, parameter validation, tests, and a clear missing-parameter response.

5. **Proposal human preview**
   - Add `human_preview: str | None` to `AssistantProposal`.
   - Generate it at proposal creation time from command/action parameters and resolved names.
   - Example: "Move 3 gym blocks next week to the morning window."
   - Add Alembic migration and frontend type/API updates.
   - In `AssistantSection.tsx`, show the preview as the primary proposal text and collapse JSON details behind "Show details."

6. **Editable proposal parameters**
   - Add `PATCH /assistant/proposals/{id}/parameters`.
   - Patch the input payloads inside `proposed_actions_json`, rerun validation, and regenerate `human_preview`.
   - Frontend "Edit" opens a small inline form for the proposal's editable fields. It should not replace the approval flow.

## Safety Notes

- AI remains optional and disabled unless feature flags and API key allow it.
- Deterministic mode must keep working without OpenAI.
- `scrub_secrets` remains on context and stored structured data.
- Unknown, malformed, or unsafe AI output becomes a deterministic answer or invalid proposal, not a runtime error.
- All writes still go through validation, approval, `proposal_executor.py`, existing services, and audit/action logs.
- Quick Capture AI routing is explicitly optional and should stay behind a new `ai_quick_capture` feature flag if implemented later.

## Implementation Commits After This Note

1. Backend: schema wrapper, name resolver, new commands, proposal preview field/migration, patch endpoint, tests.
2. Frontend: human preview display, collapsible details, edit form, type/API wiring.
3. Optional: Quick Capture AI routing behind `ai_quick_capture`.
