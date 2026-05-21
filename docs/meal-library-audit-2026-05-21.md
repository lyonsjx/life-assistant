# Meal Library Audit - 2026-05-21

Generated at: 2026-05-21T17:21:06
Database anchor date: 2026-05-21

## Recipe Counts By Meal Type

| Meal type | Count | Gap vs 7-day target |
| --- | ---: | ---: |
| breakfast | 2 | 5 |
| lunch | 1 | 6 |
| dinner | 2 | 5 |
| snack | 0 | 7 |
| unknown | 1 |  |

## Dinner Recipes With Breakfast-y Titles

No dinner-tagged recipes with breakfast-y titles found.

## Slot Availability

| Slot | Distinct active recipes | Gap vs 7-day target |
| --- | ---: | ---: |
| breakfast | 2 | 5 |
| lunch | 1 | 6 |
| dinner | 2 | 5 |
| snack | 0 | 7 |

## Last 3 Meal Plans - Repeats

No meal plans found.
## Findings

- Breakfast/lunch/snack gaps are the key risk if their counts are below seven; the current generator can fill those slots with dinner recipes because it falls back to the broad pool.
- Repeated recipe IDs in recent plans indicate whether variety enforcement needs to look beyond the current week.
- Dinner recipes with breakfast-y titles should be reclassified before changing planner behavior, otherwise the stricter planner will expose avoidable gaps.

## Post-Fix Audit

Re-run at: 2026-05-21T17:32:20

The local library counts are unchanged because the fix is deterministic behavior, not automatic data creation:

| Slot | Distinct active recipes | Gap vs 7-day target |
| --- | ---: | ---: |
| breakfast | 2 | 5 |
| lunch | 1 | 6 |
| dinner | 2 | 5 |
| snack | 0 | 7 |

What changed in the app:

- New imports are classified by deterministic breakfast/lunch/snack/dinner cues before they enter the library.
- Existing recipes can be reclassified through `backend/scripts/reclassify_existing_recipes.py` or the guarded admin endpoint.
- Weekly nutrition autopilot no longer fills missing breakfast/lunch/dinner slots with the wrong meal type. Empty slots become explicit “needs recipe” entries and Review Queue items.
- The generator penalizes recipes used in the previous 14 days and avoids same-week repeats unless there is literally no other recipe for that slot.
