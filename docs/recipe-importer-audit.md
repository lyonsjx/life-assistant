# Recipe Importer Audit

Date: 2026-05-19

Phase 1 audited the deterministic recipe importer against real recipe pages, then ran a small meal-plan-to-grocery-list check. The audit used `backend/scripts/recipe_audit.py`, a disposable SQLite database, and temporary artifacts under `.dev/recipe-audit/`. It did not touch the app database.

## Per-URL Results

| Site | URL | Recipe JSON-LD | Confidence | Status | Ingredients | Instructions | Problems |
| --- | --- | --- | ---: | --- | ---: | ---: | --- |
| NYT Cooking | `https://cooking.nytimes.com/recipes/1018731-buttermilk-brined-roast-chicken` | yes | 1.00 | imported | 3 | 8 | None found in the importer path. |
| Bon Appetit | `https://www.bonappetit.com/recipe/bas-best-chocolate-chip-cookies` | yes | 1.00 | imported | 10 | 4 | Imports cleanly, but ingredients expose fraction/unit parsing problems in grocery output. |
| Serious Eats | `https://www.seriouseats.com/the-best-chili-recipe` | yes | 1.00 | imported | 37 | 8 | Imports cleanly, but long ingredient lines expose quantity/range and pantry-match weaknesses. |
| Smitten Kitchen | `https://smittenkitchen.com/2019/02/chocolate-puddle-cakes/` | no | n/a | failed | 0 | 0 | Page has Jetpack/microdata recipe markup (`itemprop="recipeIngredient"`) but no JSON-LD Recipe. |
| Allrecipes | `https://www.allrecipes.com/recipe/24074/alysias-basic-meat-lasagna/` | yes | 1.00 | imported | 16 | 5 | Title was stored with HTML entity text: `Alysia&#39;s Basic Meat Lasagna`. |
| BBC Good Food | `https://www.bbcgoodfood.com/recipes/easy-chicken-curry` | yes | 1.00 | imported | 11 | 2 | Imports cleanly. |
| King Arthur Baking | `https://www.kingarthurbaking.com/recipes/banana-bread-recipe` | yes | 1.00 | imported | 14 | 8 | Imports cleanly. |
| Half Baked Harvest | `https://www.halfbakedharvest.com/one-pan-chicken-zucchini-rice-pilaf/` | yes | 1.00 | imported | 16 | 1 | Instructions are a single combined numbered blob instead of separate steps. |
| America's Test Kitchen | `https://www.americastestkitchen.com/recipes/14550-pan-seared-thick-cut-bone-in-pork-chops` | yes | 1.00 | imported wrong recipe | 6 | 2 | Importer chose `Toaster-Oven Roasted Brussels Sprouts`, likely from a related recipe JSON-LD object. |
| Substack recipe blog | `https://anewsletter.alisoneroman.com/p/dilly-bean-stew-with-cabbage-and-frizzled-onions` | no Recipe object | n/a | failed | 0 | 0 | Final page has Article JSON-LD, not Recipe JSON-LD or recipe microdata. Needs manual import or a separate article parser. |

## Ranked Root Causes

1. **Ingredient parsing is the highest-impact usability gap.** Eight of ten pages imported, but the grocery list had bad quantities, bad names, and missed pantry matches. Unicode fractions, mixed numbers, ranges, parenthetical package sizes, and leading punctuation are not handled well enough.
2. **Grocery aggregation uses units too literally.** `cup` and `cups`, `tbsp` and `tablespoons`, and similar aliases can split one ingredient into multiple grocery rows.
3. **Recipe JSON-LD selection can choose the wrong recipe.** America's Test Kitchen exposed this: the page contains multiple Recipe objects, and the importer picked the first valid-looking one instead of the one matching the requested URL/page.
4. **Non-JSON-LD recipe cards have no fallback.** Smitten Kitchen exposes usable Jetpack/microdata recipe ingredients and directions, but the importer fails because it only accepts JSON-LD Recipe metadata.
5. **Instruction flattening misses numbered blobs.** Half Baked Harvest stores all directions in one HowToStep text field with embedded numbered steps; the importer saves it as one step.
6. **HTML entity decoding is incomplete.** Allrecipes imported a title containing `&#39;`.
7. **Article-only recipe newsletters remain structurally unsupported.** The Substack-hosted page does not expose structured recipe fields. A deterministic importer should keep this as explicit manual review unless a future article parser is intentionally added.

## Grocery-List Eval

The audit imported the first three successful recipes, created a disposable meal plan, and generated a grocery list with pantry removal enabled.

- Result: completed.
- Imported recipes used: NYT Cooking, Bon Appetit, Serious Eats.
- Grocery item count: 50.
- Exact multi-unit duplicate detected: `dark brown sugar` split across `cup` and `tablespoons`.
- Sanity check: **failed for practical use**. The list is generated, but ingredient rows are messy enough that shopping would be annoying.

Examples from the generated list:

- `½ cups plus 1 Tbsp. (200 g) all-purpose flour...` became quantity `1`, no unit, and ingredient name beginning with `cups plus`.
- `¼ tsp. ... kosher salt` became quantity `1`, no unit.
- `¾ tsp. baking soda` lost the quantity.
- `1/2 tablespoons whole cumin seeds` became quantity `1`, no unit.
- `1 chicken, 3 1/2 to 4 pounds` normalized into the ingredient name.
- Pantry `Kosher salt` did not match lines like `kosher salt or fine sea salt`.

## Fix List

1. Harden ingredient parsing: decode HTML entities, normalize Unicode fractions, parse mixed fractions and ranges, ignore parenthetical metric/package sizes when they are secondary, and avoid pushing leftover quantity text into ingredient names. **Fixed in Phase 2.**
2. Normalize unit aliases before grocery aggregation and pantry matching. **Fixed in Phase 2.**
3. Rank Recipe JSON-LD candidates by URL/canonical/page title/mainEntityOfPage instead of accepting the first Recipe object. **Fixed in Phase 2.**
4. Split single instruction blobs that contain numbered steps into separate RecipeInstruction rows. **Fixed in Phase 2.**
5. Add a conservative microdata/Jetpack fallback for pages with explicit `recipeIngredient` and recipe direction markup. **Fixed in Phase 2.**
6. Keep Article-only newsletter pages as failed/manual-review with clearer wording, not silent broken imports.

## Phase 2 Fixes

Phase 2 addressed the top deterministic importer gaps without adding AI or a broad scraper:

- Ingredient parsing now decodes HTML entities, handles Unicode vulgar fractions, mixed fractions, unit aliases, and common parenthetical package-size clutter.
- Grocery generation now canonicalizes unit aliases before aggregation and pantry matching, so `cup` and `cups` combine.
- JSON-LD extraction now ranks multiple Recipe candidates against the requested/final URL instead of blindly using the first Recipe object.
- Instruction flattening now splits single numbered blobs into separate steps.
- The URL importer now has a conservative fallback for explicit recipe microdata/Jetpack-style recipe cards with `recipeIngredient` and recipe direction markup.

Still deferred:

- Article-only newsletter pages without Recipe JSON-LD or explicit recipe microdata still fail intentionally. They need either manual entry or a separately designed article-to-recipe parser.
- Phase 3 should re-run the same 10 live URLs and regenerate the grocery sanity check to confirm the fixes hold outside fixtures.

## Phase 3 After Fixes

Phase 3 re-ran the same 10 original URLs with substitutions disabled:

`backend/.venv/bin/python backend/scripts/recipe_audit.py --output-dir .dev/recipe-audit-phase3-originals --json-out .dev/recipe-audit-phase3-originals/latest.json --delay 1.5 --no-substitute-blocked`

| Site | Before | After | Result |
| --- | --- | --- | --- |
| NYT Cooking | imported, 3 ingredients, 8 steps | imported, 3 ingredients, 8 steps | Still works. |
| Bon Appetit | imported, 10 ingredients, 4 steps | imported, 10 ingredients, 6 steps | Instruction splitting improved. |
| Serious Eats | imported in Phase 1 | blocked with HTTP 403 in Phase 3 | Site access changed during the audit window; importer now reports the block honestly. |
| Smitten Kitchen | failed, no JSON-LD | imported, 7 ingredients, 5 steps | Microdata/Jetpack fallback fixed this path. |
| Allrecipes | imported with `Alysia&#39;s` title entity | imported with `Alysia's` title, 16 ingredients, 5 steps | Entity decoding and unified fetch user agent fixed this path. |
| BBC Good Food | imported, 11 ingredients, 2 steps | imported, 11 ingredients, 2 steps | Still works. |
| King Arthur Baking | imported, 14 ingredients, 8 steps | imported, 14 ingredients, 8 steps | Still works. |
| Half Baked Harvest | imported, 16 ingredients, 1 step | imported, 16 ingredients, 5 steps | Numbered instruction blob splitting fixed this path. |
| America's Test Kitchen | imported the wrong Brussels sprouts recipe | failed instead of importing the wrong recipe | Safer behavior: public metadata does not match the requested pork chop URL. |
| Substack recipe blog | failed, Article JSON-LD only | failed, Article JSON-LD only | Still structurally unsupported without a separate article parser. |

Summary:

- Correct live imports: 7/10.
- Safe failures: 3/10.
- Silent wrong imports: 0/10.
- Structural failures remaining: Substack-style Article pages without recipe metadata, ATK pages that expose only mismatched/paywalled metadata, and any site that actively blocks the importer with HTTP 403.

Phase 3 also tightened two additional gaps found during re-test:

- `fetch_url` now uses the same user agent and private-target guard as the site discovery fetcher.
- Explicit Recipe JSON-LD URLs that do not plausibly match the requested recipe URL are rejected instead of imported.

Grocery re-test:

- The live audit grocery eval completed with 16 items from the first three successfully imported recipes.
- A same-three metadata eval for NYT Cooking, Bon Appetit, and Serious Eats completed with 47 items.
- Fraction parsing, unit alias handling, and major ingredient names are substantially improved: examples such as `½ cups flour`, `¼ tsp salt`, `1/2 tablespoons cumin`, `1 chicken, 3 1/2 to 4 pounds`, and `1 quart broth` now parse into usable grocery rows.
- Remaining separate multi-unit rows, such as `granulated sugar` in `cup` and `tbsp`, reflect true different units. The app still does not do unit conversion, which is intentionally deferred.

## Audit Artifacts

The raw run output and excerpts are intentionally local-only:

- `.dev/recipe-audit/latest.json`
- `.dev/recipe-audit-phase3-originals/latest.json`
- `.dev/recipe-audit/artifacts/*.html-excerpt.txt`
- `.dev/recipe-audit/artifacts/*.recipe-jsonld.json`

These files are not committed because they are generated network artifacts.

## Site Importer Hardening

The site importer now filters obvious aggregate/listicle URLs before preview parsing, including plural `-recipes-NNNN` slugs, recipe category landing pages, and common listicle phrases such as `best-*recipes` and `quick-*recipes`. Single-recipe URLs such as `/recipe/...` and normal recipe slugs under `/recipes/...` remain eligible.

Aggregate pages that expose schema.org `ItemList` data are no longer treated as failed recipes. The preview step marks the aggregate candidate as skipped/excluded, extracts same-domain linked recipe URLs, deduplicates them, and queues them as new candidates for a later preview pass.

The recipe fetchers now use browser-shaped request headers and clearer blocked-site copy. HTTP 401/403/451 responses say the domain refused automated access and suggest trying a specific recipe URL or a different source, instead of implying the user did something wrong.

The Meals import UI now fetches a backend-maintained "Sites known to work" list and shows clickable starter chips. When a bulk preview batch fails mostly because a site blocks automated access, the UI shows an honest blocked-site banner and links the user back to those suggested sources.

## Article-Only Recipe Support

Substack-style and newsletter-style recipe posts that expose only Article JSON-LD now have a deterministic fallback. When JSON-LD Recipe and explicit recipe microdata are both absent, the importer looks for article sections such as "Ingredients", "What you'll need", "Method", "Instructions", and "Directions", then extracts nearby list items or short paragraphs as ingredients and steps.

Article imports are tagged with `parser_name=article_heuristic` and the UI labels them as imported via article heuristics so the user knows to review ingredients and instructions before relying on the recipe in meal planning. This closes the Phase 1 deferred Article-only page gap for predictable recipe article layouts; freeform prose-only recipes remain intentionally unsupported.

## Smarter Dedup Follow-Up

Recipe duplicate detection now normalizes titles more aggressively before comparing them: HTML entities are decoded, common recipe boilerplate such as "Best Ever" and "How to Make" is stripped, and trailing site/brand suffixes are ignored.

The importer now checks fuzzy title similarity across active recipes after strict URL/domain matching. High-confidence title matches are treated as duplicates during URL and site imports, while medium-confidence matches create pending possible-duplicate pairs for user review. The Meals recipes view surfaces those pairs with confirm-duplicate and confirm-distinct actions, so manual recipes and imported recipes can be cleaned up without deleting history.
