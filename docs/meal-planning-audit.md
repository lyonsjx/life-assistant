# Meal Planning Flow Audit

Date: 2026-05-19

Phase 1 walked the path from recipe library to meal plan, grocery list, shopping/prep scheduling, and feedback loop using a disposable smoke backend. It did not touch the app database.

## Audit Context

- Backend URL: `http://127.0.0.1:52913`
- Disposable database: `/var/folders/_7/pgr9d0hn63jdd7_71gsn2n0h0000gn/T/life-assistant-smoke-87t8yehj/life_assistant_smoke.db`
- Local artifacts: `/Users/jameslyons/projects/life-assistant/.dev/meal-planning-audit`
- Week under audit: `2026-05-25`

## Seed the recipe library

**What worked**
- Imported `chocolate puddle cakes`.
- Imported `Easy chicken curry`.
- Imported `Banana Bread`.
- Imported `BA’s Best Chocolate Chip Cookies`.
- Imported `One Pan Herb Butter Chicken and Zucchini Rice Pilaf`.
- Imported `Buttermilk-Brined Roast Chicken`.
- Recipe library now has 12 recipes; 2 favorites marked; 3 pantry staples created.

**What broke or surprised me**
- **medium: Recipe import failed during seed.** `https://www.allrecipes.com/recipe/24074/alysias-basic-meat-lasagna/` returned status `failed`: Recipe page appears restricted or login-required. HTTP 403.

**Silently dropped or hidden data**
- None found.

## Pick recipes for the week

**What worked**
- Browse path works: `/meals/recipes` returned 12 recipes and 5 favorites to choose from.
- Recommendation path works: generated 8 suggestions; top score is 45.0.
- Auto-generate path works: created `Meal Plan 2026-05-25` with 8 entries.

**What broke or surprised me**
- **high: Accepting a recipe recommendation does not put it on a meal plan.** POST `/meals/recommendations/{id}/plan` only marks the recommendation as `planned`; it does not create or attach a `MealPlanEntry`, so the user still has to manually place the recipe.

**Silently dropped or hidden data**
- Recommendation approval increments recipe planning metadata but does not surface a concrete next step in the meal plan.

## Build the meal plan

**What worked**
- Manual plan assembly works: same recipe twice, imported recipes, and edge-case recipes produced 6 entries.

**What broke or surprised me**
- **medium: Ingredient-only recipes can enter meal plans without warning.** The backend allows a recipe with ingredients but no instructions to be planned and used in groceries; this is flexible, but the UI should call out incomplete recipes.

**Silently dropped or hidden data**
- A recipe created without a servings field is silently normalized to `1`, so the app cannot distinguish unknown yield from single-serving.

## Generate and adjust the grocery list

**What worked**
- Grocery generation works: 32 items across 6 categories.
- Generated grocery rows preserve `source_recipe_ids` for recipe traceability.
- Manual item add, item check-off, and item removal endpoints work.
- Low-stock pantry staples can be pushed into the list (3 added).
- Text export is grouped and checkbox-friendly for a phone.

**What broke or surprised me**
- **medium: Pantry matching did not flag any generated rows.** Seeded pantry staples did not match the generated list. This may be recipe-dependent, but it leaves the user to manually remove known staples.

**Silently dropped or hidden data**
- The grocery API returns recipe IDs, not recipe names; the text export also omits source recipes, so the phone list is not self-explanatory when an item looks odd.

## Hand grocery shopping and meal prep to Planner

**What worked**
- Shopping trip can become a meals ScheduleRequest and then a Planner TimeBlock after processing pending requests.
- Meal prep can become a meals ScheduleRequest and then a Planner TimeBlock after processing pending requests.
- Conflict detection sees meal workflow gaps such as orphan shopping/prep requests.

**What broke or surprised me**
- **high: `create-planner-block` does not create a TimeBlock.** For shopping trips and meal prep, the endpoint named `create-planner-block` returns the existing ScheduleRequest. The user still has to run Planner processing before a calendar block appears.

**Silently dropped or hidden data**
- None found.

## Use the grocery list

**What worked**
- Checking items and completing the whole grocery list works; completion marks every item checked.

**What broke or surprised me**
- No issues found.

**Silently dropped or hidden data**
- Completing the grocery list does not complete the related ShoppingTrip; the user must mark both separately.
- Completing grocery items does not adjust pantry quantities. That may be correct for safety, but it is not surfaced to the user.

## Close the loop with made/skipped meals

**What worked**
- Mark-made with feedback updates the MealPlanEntry and recipe feedback aggregates.
- Mark-skipped updates the MealPlanEntry and recipe skip counters.
- Recommendation generation still works after made/skipped feedback.
- Meals dashboard reflects the active meal plan after planning and feedback.

**What broke or surprised me**
- No issues found.

**Silently dropped or hidden data**
- None found.

## Frontend walk-through

**What worked**
- `Dashboard` view is present in `MealsSection.tsx`.
- `Recipes` view is present in `MealsSection.tsx`.
- `Meal Plan` view is present in `MealsSection.tsx`.
- `Grocery List` view is present in `MealsSection.tsx`.
- `Pantry` view is present in `MealsSection.tsx`.
- `Shopping` view is present in `MealsSection.tsx`.
- `Recipe Imports` view is present in `MealsSection.tsx`.
- `Meal Prep` view is present in `MealsSection.tsx`.
- The major CTAs are present, but they are spread across separate tabs rather than a single guided handoff.

**What broke or surprised me**
- **high: Meal Prep recipe selection is still ID/manual-note based.** The prep form asks the user to type recipe IDs instead of choosing recipes from the week, which breaks the otherwise guided workflow.
- **medium: Grocery quick item form still uses placeholder-only labels.** The grocery item add row uses bare inputs for item, quantity, and unit. That is fast on desktop but weak for mobile/accessibility.

**Silently dropped or hidden data**
- The frontend has enough views to complete the flow, but the user must know the order: generate plan -> generate grocery list -> create shopping trip -> process Planner requests -> schedule prep.

## Grocery List Text Sample

```text
Audit Week Meal Plan Grocery List

Bakery:
- [ ] 0.75 small bunch of coriander leaves chopped

Beverages:
- [x] 1 case Sparkling water

Dairy & Eggs:
- [ ] 75 g Greek yogurt
- [ ] 3 egg yolk
- [ ] 3.22222 large egg

Meat & Seafood:
- [ ] 4.5 chicken thighs boneless and skinless

Other:
- [ ] 0.111111 tsp King Arthur Pure Vanilla Extract
- [ ] 0.25 cup King Arthur Unbleached All-Purpose Flour
- [ ] 0.333333 tbsp apricot jam or orange marmalade, optional but tasty
- [ ] 0.111111 tsp baking powder
- [ ] 0.111111 tsp baking soda
- [ ] 9 oz bittersweet chocolate, roughly chopped
- [ ] 300 g can chopped tomatoes
- [ ] 0.0555556 cup chopped walnuts, optional
- [ ] 6 tsp cocoa powder, plus more for dusting
- [ ] 3 tbsp granulated sugar
- [ ] 37.5 g ground almonds
- [ ] 0.111111 tsp ground cinnamon
- [ ] 0.0277778 tsp ground nutmeg
- [ ] 0.0277778 cup honey
- [ ] 0.0740741 cup light brown sugar or dark brown sugar, packed
- [ ] 1.5 tbsp sunflower oil
- [ ] thumb-sized piece of ginger grated

Pantry:
- [ ] 1 box Kosher salt
- [ ] 0.5 bottle Olive oil
- [ ] 1 cup Rice

Produce:
- [ ] 1 cup 2 cup spinach
- [ ] 0.166667 cup bananas, mashed
- [ ] 1.5 garlic cloves crushed
- [ ] 0.75 onion thinly sliced

Spices & Seasonings:
- [ ] 0.375 tsp fine sea salt or a couple pinches of flaky salt
- [ ] 2.25 tbsp medium spice paste
- [ ] 0.111111 tsp table salt
- [ ] 0.888889 tbsp unsalted butter, at cool room temperature
- [ ] 12 tbsp unsalted butter, cut into chunks, plus more for dishes
```

## Ranked Fix List

1. **high: `create-planner-block` does not create a TimeBlock.** For shopping trips and meal prep, the endpoint named `create-planner-block` returns the existing ScheduleRequest. The user still has to run Planner processing before a calendar block appears.
2. **high: Accepting a recipe recommendation does not put it on a meal plan.** POST `/meals/recommendations/{id}/plan` only marks the recommendation as `planned`; it does not create or attach a `MealPlanEntry`, so the user still has to manually place the recipe.
3. **high: Meal Prep recipe selection is still ID/manual-note based.** The prep form asks the user to type recipe IDs instead of choosing recipes from the week, which breaks the otherwise guided workflow.
4. **medium: Grocery quick item form still uses placeholder-only labels.** The grocery item add row uses bare inputs for item, quantity, and unit. That is fast on desktop but weak for mobile/accessibility.
5. **medium: Ingredient-only recipes can enter meal plans without warning.** The backend allows a recipe with ingredients but no instructions to be planned and used in groceries; this is flexible, but the UI should call out incomplete recipes.
6. **medium: Pantry matching did not flag any generated rows.** Seeded pantry staples did not match the generated list. This may be recipe-dependent, but it leaves the user to manually remove known staples.
7. **medium: Recipe import failed during seed.** `https://www.allrecipes.com/recipe/24074/alysias-basic-meat-lasagna/` returned status `failed`: Recipe page appears restricted or login-required. HTTP 403.

## Phase 1 Summary

The backend pieces are present and most core endpoints work, but the workflow is not yet coherent enough for a normal user to go from recipes to store-ready plan without knowing hidden ordering rules.
The highest-impact fixes should focus on making recommendation acceptance create real plan entries, making shopping/prep handoff honestly create or clearly request Planner blocks, and replacing ID/manual recipe entry in meal prep with actual recipe selection.

## Phase 2 Fix Status

- **Fixed:** `/meals/shopping-trips/{id}/create-planner-block` and `/meals/meal-prep/{id}/create-planner-block` now run the existing Planner placement logic and return a real TimeBlock or a clear 409 when no slot fits.
- **Fixed:** accepting a recipe recommendation now creates a concrete MealPlanEntry in the active/draft week plan, then marks the recommendation planned.
- **Fixed:** the Meals UI now exposes "Add to plan" for recommendations, "Place on Planner" for shopping/prep, checkbox recipe selection for Meal Prep, and labeled grocery quick-add fields.
- **Fixed in medium follow-up:** ingredient-only recipes now show a gentle "Recipe is missing instructions" warning in the recipe list, add-meal picker, and planned meal cards.
- **Fixed in medium follow-up:** pantry matching now matches normalized names across units and catches simple substring cases such as "kosher salt" versus "kosher salt or fine sea salt."
- **Fixed in medium follow-up:** grocery-list text export now includes source recipe names for generated items.
- **Fixed in medium follow-up:** completing a grocery list now completes any associated ShoppingTrip and audit-logs the cascade. Pantry quantity updates remain deferred for safety.

## Phase 3 After Fixes

Re-ran `backend/scripts/meal_planning_audit.py --delay 1.0 --doc-out .dev/meal-planning-audit/phase3.md` against a fresh disposable smoke backend after Phase 2. The same workflow was re-walked from recipe import through meal planning, grocery generation, shopping/prep scheduling, list use, and made/skipped feedback.

### Before / After By Step

- **Seed the recipe library:** Still works for 6 of 7 live URLs. AllRecipes still returns HTTP 403 and remains a safe importer failure rather than a meal-planning flow bug.
- **Pick recipes for the week:** Fixed. Browse, recommendations, and auto-generate all work; accepting a recommendation no longer silently stops at `status=planned`.
- **Build the meal plan:** Mostly unchanged. Manual assembly works, including duplicate recipes and imported recipes. Ingredient-only recipes can still enter plans without a warning.
- **Generate and adjust the grocery list:** Mostly unchanged. Grocery generation, manual item add/remove, check-off, low-stock staples, and phone text export all work. Pantry matching still did not flag generated rows in this data set, and recipe source names are still not shown in the text export.
- **Hand grocery shopping and meal prep to Planner:** Fixed. The explicit `create-planner-block` endpoints now return real meals TimeBlocks, and both shopping and meal prep appeared as visible Planner blocks.
- **Use the grocery list:** Works. Item check-off and whole-list completion work. Completing the list still does not complete the related ShoppingTrip or update pantry quantities.
- **Close the loop:** Works. Mark-made with feedback updates recipe aggregates; mark-skipped updates skip counters; recommendations still run afterward.
- **Frontend walk-through:** Improved. The previous Meal Prep ID/manual-entry issue and grocery placeholder-only quick-add issue are fixed. The eight-tab Meals flow is still dense, but the main weekly planning path is now discoverable from the visible CTAs.

### Remaining Ranked Issues

1. **fixed: Ingredient-only recipes can enter meal plans without warning.** The UI now surfaces a non-blocking missing-instructions warning.
2. **fixed: Pantry matching did not flag any generated rows.** Matching now handles normalized substring cases across units.
3. **fixed: Grocery text export lacks recipe names.** Text export now appends source recipe titles to generated rows.
4. **fixed: Grocery/list completion is not linked to shopping trip.** Grocery completion now completes the associated ShoppingTrip and audit-logs the cascade; pantry quantity updates remain deferred for safety.
5. **medium: AllRecipes import failed with HTTP 403.** This is an expected restricted-site behavior and should remain documented as a source limitation.

### 10-Minute UI Sanity Check

Yes, a user starting from a fresh recipe library can now plan a real week in under 10 minutes if they use the happy path: generate or choose recipes, add recommendations to the plan, generate the grocery list, create shopping/prep, and place both on Planner. The biggest remaining drag is cognitive, not mechanical: Meals still spans eight tabs, and grocery source traceability could be clearer while shopping.

## Quantity Rounding Follow-Up

Fixed after Phase 3. Generated grocery lists now round scaled recipe quantities into practical shopping units before saving `GroceryListItem` rows. Exact `RecipeIngredient` quantities remain unchanged, but the aggregate list no longer asks for values such as `3.22222 large egg`, `0.111111 tsp baking powder`, or `0.0740741 cup light brown sugar`.

The text export now renders common grocery fractions such as `¼`, `½`, and `⅛`, so phone/store output reads like a real list instead of raw serving-ratio math.
