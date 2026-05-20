# LLM Insights Design

Date: 2026-05-19

## Current Flow

The Insights module is deterministic today. `backend/app/insights/engine.py` runs enabled `InsightRule` records, calls local rule functions, and creates or updates `Insight` rows through `InsightPayload`. The existing routes expose active insights, rule management, trend recalculation, run history, and the standard `dismiss`, `resolve`, and `create-action` actions.

The rule runner is intentionally concrete: it checks things like low sleep before hard workouts, stale syncs, missing meal plans, finance imports needing review, open schedule conflicts, overdue housework, and backup age. It can produce useful cross-module checks, but only when the condition is already encoded as a rule.

The Assistant context builder already provides a scrubbed local summary through `backend/app/assistant/context_builder.py`. It includes Today, Weekly Review, queue counts, Garmin status, finance import status, calendar status, and core health. That is a good base, but the LLM insights runner needs an additional weekly evidence bundle with stable keys so generated hypotheses can cite what they used.

## Gap

The app needs a second pass that can notice softer cross-module patterns without replacing deterministic rules. Examples:

- skipped workouts clustering after late blocks
- meal prep repeatedly moving off Sunday
- finance review causing overloaded evenings
- grocery or housework planning slipping when the week has high scheduled load

These should be presented as hypotheses, not facts. They should be opt-in, labeled as AI-generated, low-severity, explainable, and easy to dismiss.

## Proposed Backend Runner

Add `backend/app/insights/ai_runner.py` with:

```python
run_ai_weekly_insights(session: Session, *, week_start: date) -> InsightRun
```

The runner will:

1. Check `ai_insights_enabled` and OpenAI availability. The feature flag should be seeded default-off in `backend/app/core/feature_flags.py`.
2. Rate-limit to one AI weekly run per `week_start` every 6 hours.
3. Build a safe weekly summary from `build_context(session, target_date=week_start, mode="weekly")`.
4. Add deterministic aggregate evidence with stable keys:
   - habit completion percentage by habit/area
   - scheduled/completed/skipped block counts by category and day
   - rescheduled/skipped TimeBlocks where that status data exists
   - pending ScheduleRequests and conflicts by category/severity
   - finance category totals and review counts, without raw transaction rows
   - fitness planned/completed/skipped sessions
   - Garmin sleep, steps, readiness, stress, and Body Battery aggregates where available
   - Daily Check-In mood, energy, and sleep quality summaries where present
   - meals, grocery, pantry, and housework summary counts
5. Scrub the final payload with `scrub_secrets`.
6. Call `generate_ai_response` with a constrained JSON-only prompt.
7. Validate the response with a Pydantic schema.
8. Persist validated hypotheses as `Insight` rows with:
   - `source_module="ai_insights"`
   - `insight_type="hypothesis"`
   - `severity="info"` regardless of model output
   - `confidence_score` from the schema, capped to the model-safe range
   - `data_start_date=week_start`
   - `data_end_date=week_start + 6 days`
   - `raw_context_json` containing only safe metadata such as prompt version and cited evidence keys
   - new `evidence_json` containing the cited evidence key/value objects

The deterministic `run_insights` flow should remain unchanged.

## Prompt Shape

System prompt goals:

- “Only describe patterns supported by the provided evidence.”
- “Do not invent events, diagnoses, advice, dollar details, or missing records.”
- “If the evidence is weak or ambiguous, return an empty array.”
- “Return hypotheses only; deterministic rules own warnings and critical alerts.”
- “Do not include secrets, raw tokens, raw finance rows, raw Garmin JSON, or environment values.”

Expected JSON response:

```json
{
  "hypotheses": [
    {
      "title": "Short title",
      "description": "One human-readable paragraph grounded in evidence.",
      "severity": "info",
      "source_module": "ai_insights",
      "confidence_score": 0.72,
      "evidence_keys": ["planner.skipped_blocks_by_day.thursday", "fitness.skipped_sessions"]
    }
  ]
}
```

Validation rules:

- `hypotheses` must be an array.
- `title` and `description` must be bounded strings.
- `severity` is always saved as `info`.
- `source_module` is saved as `ai_insights`.
- `evidence_keys` must match keys present in the weekly evidence bundle.
- Unknown or missing evidence keys drop the hypothesis rather than saving an unsupported claim.
- Malformed output completes the run as a no-op with a safe error summary; no raw model response is stored.

## Schema Changes

Add nullable `Insight.evidence_json` as a JSON string field. Existing deterministic insights leave it `null`.

`InsightRun` currently has no `notes` field. The implementation should add nullable `InsightRun.notes` in the same migration so the AI runner can store safe provenance such as:

```json
{
  "runner": "ai_weekly_insights",
  "prompt_version": "ai-weekly-insights-v1",
  "model": "gpt-4.1-mini"
}
```

The requested migration name is `backend/alembic/versions/0008_insight_evidence.py`; if a pending `0007` migration is present when implementation starts, keep the sequence consistent.

## Endpoint

Add:

```http
POST /insights/run-ai-weekly?week_start=YYYY-MM-DD
```

Behavior:

- Requires `ai_insights_enabled`.
- No-ops cleanly when OpenAI is unavailable.
- Returns `InsightRunRead`.
- Uses HTTP `429` for runs attempted inside the 6-hour window, with `next_available_at` in the response detail.
- Does not store raw prompt or raw LLM response.

## UI Treatment

`frontend/src/InsightsSection.tsx` should keep rule-based insights as the default voice and add a clearly labeled AI treatment:

- show a `Pattern (AI)` pill
- use a subtly different card background from deterministic rules
- keep severity visually calm because AI hypotheses are always `info`
- add an expandable `Evidence` section showing cited evidence keys and values
- add a `Run AI insights for this week` button near the existing run controls
- show rate-limit feedback with the next available time

AI insights should stay on the Insights page only. They should not appear on Today by default until the feature has proven useful.

## Safety Boundaries

- Feature flag default is off.
- AI insight generation is additive and never replaces rule-based insights.
- Hypotheses are never promoted to warning or critical.
- The prompt receives summaries and aggregates, not secrets, tokens, raw finance files, raw transaction rows, raw Garmin JSON, or full assistant debug context.
- The raw LLM request/response is not stored.
- Dismiss, resolve, and create-action use the existing Insight actions.

## Tests

Backend tests should cover:

- missing OpenAI configuration returns a completed no-op run
- mocked `generate_ai_response` persists `source_module="ai_insights"` and `insight_type="hypothesis"`
- `evidence_json` is populated only with valid cited evidence
- severity is clamped to `info`
- malformed LLM output does not crash the endpoint
- rate-limited second run returns `429` with `next_available_at`
- deterministic insight runner behavior is unchanged

Frontend checks should cover:

- AI insight cards render with `Pattern (AI)`
- evidence section expands and shows cited evidence
- rate-limit error copy is readable
- the standard dismiss, resolve, and create-action buttons still work for AI insights
