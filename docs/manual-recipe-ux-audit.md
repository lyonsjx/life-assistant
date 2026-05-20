# Manual Recipe Creation UX Audit

Date: 2026-05-20

Branch: `manual-recipe-create-ux`

Scope: frontend manual recipe creation flow in `frontend/src/MealsSection.tsx`, plus the follow-on detail/tag edit flow.

## Entry Point

From Today, the path is:

1. Click `Meals` in the main navigation.
2. Click the `Recipes` tab.
3. Start typing into the left-side `Manual Recipe` panel.

There is no explicit `Add recipe` button on the Meals dashboard or Recipes list. The create form is always present once the user reaches the Recipes tab, but the panel title is `Manual Recipe`, not an action-oriented CTA. This is discoverable after exploration, but not obvious when the user has just hit a blocked import and wants the fallback path.

Clicks from Today to first field: 2.

## Current Form Walkthrough

Required:

- `Recipe title`

Optional or defaulted:

- Description
- Servings
- Meal type
- Difficulty
- Cuisine
- Prep minutes
- Cook minutes
- Total minutes
- Calories
- Protein
- Fiber
- Carbs
- Fat
- Sodium
- Source URL
- Image URL
- Ingredients
- Instructions
- Favorite

Current defaults:

- `servings`: 2
- `meal_type`: dinner
- `difficulty`: unknown
- prep/cook/total minutes: blank
- nutrition fields: blank
- favorite: false

Ingredient entry:

- Good: bulk textarea already exists.
- User enters one ingredient per line.
- On create, each line is passed through `parseIngredientLine` and saved as a `RecipeIngredient`.
- No preview shows how the parser interpreted quantity/unit/name before save.

Instruction entry:

- Good: bulk textarea already exists.
- User enters one step per line.
- On create, each line becomes one `RecipeInstruction`.
- There is no automatic splitting of numbered paste blobs in the frontend create flow. Backend import parsing can split some numbered blobs, but manual textarea save currently uses newline splitting only.

Tags:

- Tags cannot be assigned inside the initial create form.
- There is a separate global tag creation form below the recipe create form.
- After saving the recipe, the user must use the selected recipe detail panel to attach an existing tag.
- Creating and attaching two new tags requires a create-tag step and attach-tag step for each tag.

## Representative Recipe Trial

Recipe shape:

- Title: Turkey chili
- 3 ingredients
- 4 instructions
- 2 tags
- Default dinner meal type
- Set servings and time fields

Estimated interactions from Today:

- 2 navigation clicks to reach Recipes.
- 1 title field.
- 1 optional description field.
- 1 servings field.
- 2-3 time fields.
- 1 ingredients textarea paste.
- 1 instructions textarea paste.
- 1 create click.
- 2 tag name entries.
- 2 tag type selections if not using the default.
- 2 add-tag clicks to create tags.
- 2 dropdown selections in detail panel.
- 2 add-tag clicks to attach tags.

Approximate total: 17-19 field/click interactions, depending on whether tag type is changed.

Estimated time for a careful user: 3-5 minutes for a short recipe. Most of that is not typing the actual recipe; it is finding the form, setting basic metadata, and handling tags after save.

What worked:

- Bulk ingredient paste is already possible.
- Bulk instruction paste is already possible.
- Fractional ingredients should flow through the existing `parseIngredientLine` backend path.
- The saved recipe opens in detail after creation.

What was annoying:

- The create affordance does not say `Add recipe`.
- Servings default to 2, which is not the common cookbook default.
- Time fields are blank, so quick manual entry still asks the user to make several decisions.
- Tags are a separate two-step workflow after save.
- No parser preview for pasted ingredients.
- No autosplitting for numbered instructions copied from articles or cookbooks unless the user inserts line breaks first.

## Edge Recipe Trial

Recipe shape:

- Ingredient with fractional quantity: `1 1/2 cups flour`
- Instruction with sub-list: `Make topping: 1. Mix oats. 2. Add butter.`
- No specified servings

Findings:

- Fractional ingredient entry should persist through the existing parser once saved.
- A sub-list instruction remains one instruction if pasted as one line. This preserves the text, but it does not become separate checklist steps.
- "No specified servings" is not really supported. The form starts at `2`, and clearing the input falls back to `1`. The user cannot leave servings unknown.

## Ranked Friction List

1. **High: No clear Add Recipe fallback CTA.** The flow works, but after a failed import the user has to know that `Meals → Recipes → Manual Recipe` is the fallback path.
2. **High: Defaults are not optimized for quick manual entry.** `servings=2`, blank times, and `difficulty=unknown` make the user do extra thinking before they can save a normal recipe.
3. **High: Tags are not part of initial creation.** Adding a couple of tags requires separate tag creation and attachment after save, which makes a short recipe feel much slower.
4. **Medium: Instruction paste is newline-only.** Common copied recipes with numbered blobs need manual line breaks to become useful steps.
5. **Medium: Ingredient paste has no parse preview.** The backend parser is good, but the user cannot see whether `1 1/2 cups flour` became the right quantity/unit/name until after saving.
6. **Medium: No "unknown servings" state.** Recipes from handwritten or article sources often omit servings; the form silently imposes 2 or 1.
7. **Low: Nutrition fields dominate visual space.** They are useful, but manual fallback creation usually needs title, servings, ingredients, and instructions first.

## Recommended Phase 2 Fixes

1. Add a clear `Add recipe` entry point and make the create panel title/action language match the fallback use case.
2. Change manual-create defaults to a normal quick recipe baseline: servings 4, prep 15, cook 30, total 45 or auto-derived if simple, difficulty easy/unknown based on existing conventions, meal type other or dinner with clearer copy.
3. Improve paste handling for instructions by splitting numbered blobs into steps before save, mirroring the backend importer behavior.

Deferred but important:

- Let users attach existing tags during initial create, and create a new tag inline only when needed.
- Add a lightweight ingredient parse preview for bulk pasted ingredients.
- Move nutrition/source/image fields behind an advanced/details section for faster fallback entry.

## Phase 2 Fix Status

- Fixed: Added an explicit `Add recipe` fallback CTA on the Meals dashboard and a manual fallback button on failed import reviews.
- Fixed: Updated manual recipe defaults to a faster baseline: 4 servings, 15 minutes prep, 30 minutes cook, 45 minutes total, easy difficulty, and other meal type.
- Fixed: Added initial recipe tagging to the create form, including existing tag selection and simple custom tags created during save.

Deferred:

- Instruction paste is still newline-based; numbered blob splitting remains the next manual-entry improvement.
- Ingredient parse preview remains deferred.
