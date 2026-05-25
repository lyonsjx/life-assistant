import { useEffect, useMemo, useState } from "react";
import { friendlyErrorMessage } from "./errorHandling";
import type { FormEvent, ReactNode } from "react";
import {
  AlertTriangle,
  CalendarDays,
  CheckCircle2,
  Copy,
  Heart,
  Loader2,
  Plus,
  ShoppingBasket,
  Soup,
  Trash2,
} from "lucide-react";

import {
  addLowStockPantryToNextGroceryList,
  addPantryStaplesToGroceryList,
  addRecipeTag,
  acceptRecipeLibraryBootstrap,
  approveRecipeImport,
  confirmRecipeDistinct,
  confirmRecipeDuplicate,
  createMealPrepPlannerBlock,
  createShoppingTripPlannerBlock,
  completeMealPrepSession,
  completeShoppingTrip,
  copyGroceryListText,
  createGroceryListItem,
  createGroceryStore,
  createMealPlan,
  createMealPlanEntry,
  createMealPrepSession,
  createPantryItem,
  createRecipe,
  createRecipeFeedback,
  createRecipeIngredient,
  createRecipeInstruction,
  createRecipeSiteImport,
  createRecipeTag,
  createShoppingTrip,
  deleteGroceryListItem,
  deleteMealPlanEntry,
  deletePantryItem,
  deleteRecipe,
  deleteRecipeIngredient,
  deleteRecipeInstruction,
  duplicateMealPlan,
  discoverRecipeSiteImport,
  dismissRecipeRecommendation,
  exportPlanGroceryList,
  generateMissingRecipeImages,
  generateGroceryList,
  generateMealPlan,
  generateRecipeImage,
  generateRecipeRecommendations,
  getGroceryList,
  getGroceryLists,
  getGroceryStores,
  getLowStockPantryItems,
  getMealGroceryCategories,
  getMealPlanEntrySwapOptions,
  getMealPlan,
  getMealPlans,
  getMealPrepSessions,
  getMealsDashboard,
  getPantryItems,
  getPlanGroceryList,
  getRecipe,
  getRecipeFeedback,
  getRecipeImport,
  getRecipeImports,
  getRecipePossibleDuplicates,
  getRecipeRecommendations,
  getRecipeSiteImport,
  getRecipeSiteImportCandidates,
  getRecipeSiteImportItems,
  getRecipeSiteImports,
  getRecipeSiteRecommendedSources,
  getRecipeTags,
  getRecipes,
  getShoppingTrips,
  importRecipeUrl,
  importRecipeUrls,
  importSelectedSiteRecipes,
  markMealPlanEntryMade,
  markMealPlanEntrySkipped,
  markGroceryListCompleted,
  markRecipeDoNotSuggest,
  markRecipeFavorite,
  markRecipeNeedsModification,
  parseRecipeSiteImportPreviews,
  planRecipeRecommendation,
  rateMealPlanEntry,
  rejectRecipeImport,
  resetPantry,
  removeRecipeTag,
  resolveApiAssetUrl,
  suggestRecipeImportUrls,
  setupWeeklyNutritionAutopilot,
  suggestRecipeLibraryBootstrap,
  toggleRecipeFavorite,
  updateGroceryListItem,
  updateMealPlanEntry,
  updateMealPrepSession,
  updatePantryItem,
  updateRecipe,
  updateRecipeIngredient,
  updateRecipeInstruction,
  updateShoppingTrip,
} from "./api";
import { FormField, fieldDescribedBy } from "./components/forms";
import { ErrorState, LoadingState, RetryButton, useConfirmDialog } from "./components/ui";
import ModuleInsightsPanel from "./ModuleInsightsPanel";
import type {
  GroceryList,
  GroceryListDetail,
  GroceryListItem,
  GroceryStore,
  MealPlan,
  MealPlanDetail,
  MealPlanEntry,
  MealPlanEntrySwapOption,
  MealPrepSession,
  MealsDashboardSummary,
  NewGroceryListItem,
  NewGroceryStore,
  NewMealPlan,
  NewMealPlanEntry,
  NewMealPrepSession,
  NewPantryItem,
  NewRecipe,
  NewRecipeIngredient,
  NewRecipeInstruction,
  NewRecipeTag,
  NewShoppingTrip,
  NutritionWeeklyAutopilotRequest,
  NutritionWeeklyAutopilotSummary,
  PantryItem,
  PlanGroceryList,
  AIRecipeImportSuggestion,
  BootstrapSuggestRequest,
  BootstrapSuggestion,
  BulkRecipeImportSummary,
  Recipe,
  RecipeBulkImportItem,
  RecipeDetail,
  RecipeFeedback,
  RecipeImportDetail,
  RecipeListicleImportOption,
  RecipeImportRun,
  RecipePossibleDuplicate,
  RecipeRecommendation,
  RecipeSiteCandidateUrl,
  RecipeSiteImportRun,
  RecipeSiteRecommendedSource,
  RecipeTag,
  ShoppingTrip,
} from "./types";

type MealsView = "dashboard" | "recipes" | "plan" | "grocery" | "pantry" | "shopping" | "imports" | "prep";
type ImportOperation = "single-url" | "bulk-url-import" | "site-discovery" | "site-previews" | "bulk-import" | "ai-suggestions";
type ImportProgressState = "running" | "success" | "error";
type ImportStep = {
  label: string;
  status: "pending" | "running" | "done" | "failed";
};
type ImportProgress = {
  operation: ImportOperation;
  state: ImportProgressState;
  title: string;
  detail: string;
  runId?: number;
  steps?: ImportStep[];
};

const inputClass =
  "rounded-md border border-stone-300 px-3 py-2 text-base outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100";
const buttonClass =
  "inline-flex min-h-10 items-center justify-center gap-2 rounded-md bg-cyan-800 px-4 py-2 text-sm font-semibold text-white transition hover:bg-cyan-900 disabled:cursor-not-allowed disabled:bg-stone-400";
const secondaryButtonClass =
  "inline-flex min-h-10 items-center justify-center gap-2 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800 disabled:cursor-not-allowed disabled:bg-stone-100 disabled:text-stone-400";

const mealSlots = ["breakfast", "lunch", "dinner", "snack", "meal_prep"];
const mealTypes = ["breakfast", "lunch", "dinner", "snack", "meal_prep", "dessert", "other"];
const difficultyOptions = ["easy", "medium", "hard", "unknown"];
const defaultCategories = ["Produce", "Meat & Seafood", "Dairy & Eggs", "Bakery", "Pantry", "Frozen", "Other"];
const siteImportMaxPagesLimit = 5000;
const siteImportPreviewBatchSize = 5;

function localDate(value = new Date()) {
  return new Date(value.getTime() - value.getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
}

function weekStart(value = new Date()) {
  const date = new Date(value);
  const dayOffset = (date.getDay() + 6) % 7;
  date.setDate(date.getDate() - dayOffset);
  return localDate(date);
}

function addDays(dateKey: string, days: number) {
  const date = new Date(`${dateKey}T00:00:00`);
  date.setDate(date.getDate() + days);
  return localDate(date);
}

function formatDate(value: string | null) {
  if (!value) return "No date";
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", year: "numeric" }).format(new Date(`${value}T00:00:00`));
}

function daysUntil(dateKey: string | null) {
  if (!dateKey) return null;
  const today = new Date(`${localDate()}T00:00:00`);
  const target = new Date(`${dateKey}T00:00:00`);
  return Math.round((target.getTime() - today.getTime()) / 86_400_000);
}

function pantryExpiryDate(item: PantryItem) {
  return item.expires_on ?? item.expiration_date;
}

function pantryExpiryBadge(item: PantryItem) {
  const expiry = pantryExpiryDate(item);
  const days = daysUntil(expiry);
  if (days === null) return null;
  if (days < 0) return { label: `Expired ${formatDate(expiry)}`, className: "bg-rose-100 text-rose-800 ring-rose-200" };
  if (days <= 5) return { label: days === 0 ? "Expires today" : `${days}d left`, className: "bg-amber-100 text-amber-900 ring-amber-200" };
  return null;
}

function compactDate(value: string | null) {
  if (!value) return "";
  return new Intl.DateTimeFormat(undefined, { weekday: "short", month: "short", day: "numeric" }).format(new Date(`${value}T00:00:00`));
}

function asNullableNumber(value: string) {
  return value ? Number(value) : null;
}

function toNumber(value: string, fallback = 0) {
  return value === "" ? fallback : Number(value);
}

function maybePlural(value: number | null, unit: string | null) {
  if (value === null) return unit ?? "";
  return `${value}${unit ? ` ${unit}` : ""}`;
}

const macroMetrics = [
  { key: "calories", label: "Calories", unit: "cal" },
  { key: "protein_g", label: "Protein", unit: "g" },
  { key: "carbs_g", label: "Carbs", unit: "g" },
  { key: "fat_g", label: "Fat", unit: "g" },
] as const;

function formatMacroAmount(value: number, unit: string) {
  const rounded = Math.round(value);
  return `${rounded.toLocaleString()} ${unit}`;
}

function macroBarColor(percent: number) {
  if (percent >= 90) return "bg-emerald-600";
  if (percent >= 70) return "bg-amber-500";
  return "bg-rose-500";
}

function parseRecipeIdList(value: string): number[] {
  try {
    const parsed = JSON.parse(value || "[]");
    if (!Array.isArray(parsed)) return [];
    return parsed.map((item) => Number(item)).filter((item) => Number.isFinite(item) && item > 0);
  } catch {
    return value
      .split(",")
      .map((item) => Number(item.trim()))
      .filter((item) => Number.isFinite(item) && item > 0);
  }
}

function readableError(caught: unknown, fallback: string) {
  const rawMessage = friendlyErrorMessage(caught, fallback);
  if (isBackendReachabilityMessage(rawMessage)) {
    return "The app could not reach its server for this step. Nothing was changed. Try once more in a moment, or open System if it keeps happening.";
  }
  try {
    const parsed = JSON.parse(rawMessage) as { detail?: unknown };
    if (typeof parsed.detail === "string") return parsed.detail;
  } catch {
    // The backend usually returns plain text. Keep it as-is.
  }
  return rawMessage || fallback;
}

function isBackendReachabilityMessage(message: string) {
  const lower = message.toLowerCase();
  return lower.includes("could not reach the backend") || lower.includes("cannot reach the backend") || lower.includes("cannot run until the backend is reachable");
}

function isBlockedRecipeImportMessage(message: string | null | undefined) {
  const lower = (message ?? "").toLowerCase();
  return lower.includes("refused automated access") || lower.includes("restricted") || lower.includes("blocked") || lower.includes("http 401") || lower.includes("http 403") || lower.includes("http 451");
}

function isArticleOnlyImport(run: RecipeImportRun) {
  const lower = `${run.parser_name ?? ""} ${run.error_message ?? ""}`.toLowerCase();
  return lower.includes("article") || lower.includes("no schema.org recipe json-ld") || lower.includes("recognizable article recipe");
}

function splitUrlLines(value: string) {
  return value
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
}

function siteStepProgress(active: "create" | "discover" | "load" | "done" | "failed"): ImportStep[] {
  return [
    { label: "Start recipe discovery", status: active === "create" ? "running" : active === "failed" ? "failed" : "done" },
    { label: "Check site rules and find recipe URLs", status: active === "create" ? "pending" : active === "discover" ? "running" : active === "failed" ? "failed" : "done" },
    { label: "Load recipe previews", status: active === "load" ? "running" : active === "done" ? "done" : active === "failed" ? "failed" : "pending" },
  ];
}

function failedSiteStepProgress(failedStep: "create" | "discover" | "load"): ImportStep[] {
  return [
    { label: "Start recipe discovery", status: failedStep === "create" ? "failed" : "done" },
    { label: "Check site rules and find recipe URLs", status: failedStep === "discover" ? "failed" : failedStep === "load" ? "done" : "pending" },
    { label: "Load recipe previews", status: failedStep === "load" ? "failed" : "pending" },
  ];
}

function summarizeSiteImport(run: RecipeSiteImportRun, candidates: RecipeSiteCandidateUrl[], items: RecipeBulkImportItem[]): ImportProgress {
  const failedCandidates = candidates.filter((candidate) => candidate.status === "failed");
  const blockedCandidates = failedCandidates.filter((candidate) => isBlockedRecipeImportMessage(candidate.error_message));
  const notRecipes = candidates.filter((candidate) => candidate.status === "not_recipe");
  const previewedItems = items.filter((item) => item.status === "previewed");
  const duplicateItems = items.filter((item) => item.status === "duplicate");
  const failedItems = items.filter((item) => item.status === "failed");
  const hasFailures = failedCandidates.length > 0 || failedItems.length > 0 || run.status === "failed" || run.status === "needs_review";

  let detail =
    run.error_message ||
    `${run.sitemap_total_urls_found || candidates.length} sitemap URL${(run.sitemap_total_urls_found || candidates.length) === 1 ? "" : "s"} found. ${candidates.length} candidate page${candidates.length === 1 ? "" : "s"} queued. ${previewedItems.length} validated recipe preview${previewedItems.length === 1 ? "" : "s"} ready to import.`;
  if (candidates.length === 0) {
    detail = run.error_message || "No candidate recipe URLs were found from the sitemap or submitted page.";
  } else if (previewedItems.length === 0 && blockedCandidates.length > 0) {
    detail = `${blockedCandidates.length} candidate page${blockedCandidates.length === 1 ? "" : "s"} could not be fetched because the source site refused automated access. Open the candidate list below for the exact HTTP message.`;
  } else if (previewedItems.length === 0 && failedCandidates.length > 0) {
    detail = `${failedCandidates.length} candidate page${failedCandidates.length === 1 ? "" : "s"} could not be previewed. The sitemap may be returning collection pages, or the site may be blocking automated access.`;
  } else if (previewedItems.length === 0 && notRecipes.length > 0) {
    detail = `${notRecipes.length} candidate page${notRecipes.length === 1 ? "" : "s"} did not contain schema.org Recipe metadata.`;
  } else if (previewedItems.length > 0) {
    detail = `${previewedItems.length} validated recipe preview${previewedItems.length === 1 ? "" : "s"} ready. ${run.non_recipe_urls_found || notRecipes.length ? `${run.non_recipe_urls_found || notRecipes.length} non-recipe page${(run.non_recipe_urls_found || notRecipes.length) === 1 ? "" : "s"} filtered out. ` : ""}${duplicateItems.length ? `${duplicateItems.length} duplicate${duplicateItems.length === 1 ? "" : "s"} skipped. ` : ""}${failedCandidates.length || failedItems.length ? `${failedCandidates.length + failedItems.length} item${failedCandidates.length + failedItems.length === 1 ? "" : "s"} could use a look.` : "Select recipes below to import."}`;
  }

  return {
    operation: "site-discovery",
    state: hasFailures && previewedItems.length === 0 ? "error" : "success",
    title: hasFailures && previewedItems.length === 0 ? "Recipe discovery paused" : "Recipe discovery status",
    detail,
    runId: run.id,
  };
}

function recipeImportItemTitle(item: RecipeBulkImportItem, candidate?: RecipeSiteCandidateUrl) {
  return item.parsed_title ?? candidate?.recipe_title ?? candidate?.title ?? candidate?.url ?? `Import item ${item.id}`;
}

function recipeParserLabel(parserName: string | null | undefined) {
  if (parserName === "article_heuristic") return "article heuristics";
  if (parserName === "json_ld_recipe") return "JSON-LD";
  return parserName ?? "unknown parser";
}

function recipeImportItemMeta(item: RecipeBulkImportItem, candidate?: RecipeSiteCandidateUrl) {
  const source = candidate?.discovery_source ? `from ${candidate.discovery_source.replace("_", " ")}` : null;
  if (item.status === "failed") {
    const reason = item.error_message || candidate?.error_message || "This page did not preview as a recipe.";
    return [`Not importable`, source, reason].filter(Boolean).join(" - ");
  }
  return [
    item.status,
    `${item.parsed_servings ?? "?"} servings`,
    `${item.parsed_time_minutes ?? "?"} min`,
    source,
    item.error_message,
  ]
    .filter(Boolean)
    .join(" - ");
}

function recipeImportItemSortRank(status: string) {
  if (status === "previewed" || status === "selected") return 0;
  if (status === "duplicate" || status === "imported") return 1;
  if (status === "needs_review") return 2;
  if (status === "failed") return 3;
  return 4;
}

function RecipeThumbnail({ src, title, className = "" }: { src: string | null | undefined; title: string; className?: string }) {
  const resolvedSrc = resolveApiAssetUrl(src);
  if (!resolvedSrc) {
    return (
      <div className={`flex items-center justify-center rounded-md border border-stone-200 bg-stone-100 text-xs font-semibold text-stone-400 ${className}`}>
        No image
      </div>
    );
  }
  return (
    <img
      src={resolvedSrc}
      alt=""
      loading="lazy"
      referrerPolicy="no-referrer"
      className={`rounded-md bg-stone-100 object-cover ${className}`}
      title={title}
    />
  );
}

function estimateRecipeYield(maxPages: number, run: RecipeSiteImportRun | null, items: RecipeBulkImportItem[]) {
  const validated = run?.recipe_urls_found ?? 0;
  const checked = items.filter((item) => ["previewed", "duplicate", "failed", "needs_review", "imported"].includes(item.status)).length;
  if (!run || checked === 0 || validated === 0) return null;
  const rate = validated / checked;
  return Math.max(1, Math.round(maxPages * rate));
}

function splitRecipeTagNames(value: string) {
  const seen = new Set<string>();
  return value
    .split(/[,\n]/)
    .map((name) => name.trim())
    .filter((name) => {
      const key = name.toLowerCase();
      if (!key || seen.has(key)) return false;
      seen.add(key);
      return true;
    });
}

const initialRecipe: NewRecipe = {
  title: "",
  description: "",
  source_type: "manual",
  source_url: null,
  canonical_url: null,
  source_domain: null,
  source_site_name: null,
  source_import_run_id: null,
  image_url: null,
  image_generated_at: null,
  servings: 4,
  prep_minutes: 15,
  cook_minutes: 30,
  total_minutes: 45,
  difficulty: "easy",
  cuisine: "",
  meal_type: "other",
  health_score: null,
  calories_per_serving: null,
  protein_grams: null,
  carbs_grams: null,
  fat_grams: null,
  fiber_grams: null,
  sugar_grams: null,
  sodium_mg: null,
  notes: "",
  favorite: false,
  active: true,
  user_status: "imported",
  times_planned: 0,
  times_made: 0,
  times_skipped: 0,
  last_planned_at: null,
  last_made_at: null,
  last_skipped_at: null,
  average_overall_rating: null,
  average_taste_rating: null,
  average_ease_rating: null,
  average_satiety_rating: null,
  average_meal_prep_rating: null,
  average_cost_rating: null,
  would_make_again_score: null,
  thumbs_up_count: 0,
  thumbs_down_count: 0,
  last_rated_at: null,
  recommendation_score: 0,
  do_not_suggest: false,
  needs_modification: false,
  user_notes: null,
  imported_at: null,
};

const initialPlan: NewMealPlan = {
  week_start_date: weekStart(),
  name: "Weekly Meal Plan",
  status: "draft",
  notes: "",
};

const initialEntry: NewMealPlanEntry = {
  meal_plan_id: 0,
  recipe_id: 0,
  date: localDate(),
  meal_slot: "dinner",
  servings_planned: 1,
  leftovers_expected: false,
  status: "planned",
  notes: "",
  feedback_id: null,
  was_made: false,
  was_skipped: false,
  made_at: null,
  skipped_at: null,
  pantry_synced: false,
  rating: null,
};

const initialPantryItem: NewPantryItem = {
  name: "",
  normalized_name: "",
  quantity: null,
  unit: "",
  grocery_category: "Pantry",
  expiration_date: null,
  expires_on: null,
  added_on: localDate(),
  staple: false,
  low_stock_threshold: null,
  active: true,
};

const initialGroceryItem: NewGroceryListItem = {
  grocery_list_id: 0,
  ingredient_name: "",
  normalized_ingredient_name: "",
  quantity: null,
  unit: "",
  grocery_category: "Other",
  source_recipe_ids: "[]",
  already_in_pantry: false,
  checked: false,
  pantry_synced: false,
  estimated_price: null,
  store: "",
  notes: "",
};

const initialStore: NewGroceryStore = {
  name: "",
  address: "",
  preferred: false,
  notes: "",
};

const initialShoppingTrip: NewShoppingTrip = {
  grocery_list_id: null,
  store_id: null,
  planned_date: addDays(weekStart(), 6),
  planned_start_time: "15:00",
  planned_end_time: "16:00",
  status: "planned",
  schedule_request_id: null,
  planner_time_block_id: null,
  notes: "",
};

const initialMealPrep: NewMealPrepSession = {
  meal_plan_id: null,
  planned_date: addDays(weekStart(), 6),
  planned_start_time: "16:30",
  planned_end_time: "18:00",
  recipes_to_prep: "[]",
  schedule_request_id: null,
  planner_time_block_id: null,
  status: "planned",
  notes: "",
};

const weekdayOptions = [
  { value: 0, label: "Monday" },
  { value: 1, label: "Tuesday" },
  { value: 2, label: "Wednesday" },
  { value: 3, label: "Thursday" },
  { value: 4, label: "Friday" },
  { value: 5, label: "Saturday" },
  { value: 6, label: "Sunday" },
];

const initialNutritionAutopilotForm: NutritionWeeklyAutopilotRequest = {
  week_start_date: weekStart(),
  dinners_only: false,
  include_breakfasts: true,
  include_lunches: true,
  breakfasts_count: 7,
  lunches_count: 7,
  dietary_focus: "balanced",
  shopping_day_of_week: 6,
  prep_day_of_week: 6,
  mode: "append",
};

const initialBootstrapForm: BootstrapSuggestRequest = {
  high_protein: true,
  dietary_restrictions: [],
  cooking_time_max_minutes: 45,
  preferred_cuisines: [],
  counts: {
    breakfast: 7,
    lunch: 5,
    dinner: 10,
    snack: 3,
  },
};

const bootstrapCuisineOptions = ["italian", "mexican", "asian", "mediterranean", "american"];

const initialTag: NewRecipeTag = {
  name: "",
  tag_type: "custom",
};

function parseIngredientLine(recipeId: number, line: string): NewRecipeIngredient {
  const cleaned = line.trim();
  const parts = cleaned.split(/\s+/);
  const quantity = parts.length > 1 && !Number.isNaN(Number(parts[0])) ? Number(parts[0]) : null;
  const commonUnits = new Set(["cup", "cups", "tbsp", "tsp", "lb", "lbs", "g", "kg", "oz", "can", "cans"]);
  const unit = quantity !== null && commonUnits.has(parts[1]?.toLowerCase()) ? parts[1].toLowerCase() : "";
  return {
    recipe_id: recipeId,
    ingredient_name: cleaned,
    normalized_ingredient_name: "",
    quantity,
    unit,
    preparation_note: "",
    optional: false,
    grocery_category: "Other",
    pantry_match_id: null,
  };
}

export default function MealsSection({ initialView = "dashboard" }: { initialView?: MealsView }) {
  const { confirm, confirmationDialog } = useConfirmDialog();
  const [view, setView] = useState<MealsView>(initialView);
  const [dashboard, setDashboard] = useState<MealsDashboardSummary | null>(null);
  const [recipes, setRecipes] = useState<Recipe[]>([]);
  const [recipeDetails, setRecipeDetails] = useState<Record<number, RecipeDetail>>({});
  const [possibleDuplicates, setPossibleDuplicates] = useState<RecipePossibleDuplicate[]>([]);
  const [showDuplicateReview, setShowDuplicateReview] = useState(false);
  const [selectedRecipeId, setSelectedRecipeId] = useState<number | null>(null);
  const [selectedRecipe, setSelectedRecipe] = useState<RecipeDetail | null>(null);
  const [tags, setTags] = useState<RecipeTag[]>([]);
  const [categories, setCategories] = useState<string[]>(defaultCategories);
  const [mealPlans, setMealPlans] = useState<MealPlan[]>([]);
  const [selectedPlanId, setSelectedPlanId] = useState<number | null>(null);
  const [selectedPlan, setSelectedPlan] = useState<MealPlanDetail | null>(null);
  const [openSwapEntryId, setOpenSwapEntryId] = useState<number | null>(null);
  const [swapOptions, setSwapOptions] = useState<Record<number, MealPlanEntrySwapOption[]>>({});
  const [groceryLists, setGroceryLists] = useState<GroceryList[]>([]);
  const [selectedGroceryListId, setSelectedGroceryListId] = useState<number | null>(null);
  const [selectedGroceryList, setSelectedGroceryList] = useState<GroceryListDetail | null>(null);
  const [planGroceryList, setPlanGroceryList] = useState<PlanGroceryList | null>(null);
  const [pantry, setPantry] = useState<PantryItem[]>([]);
  const [lowStock, setLowStock] = useState<PantryItem[]>([]);
  const [stores, setStores] = useState<GroceryStore[]>([]);
  const [shoppingTrips, setShoppingTrips] = useState<ShoppingTrip[]>([]);
  const [mealPrepSessions, setMealPrepSessions] = useState<MealPrepSession[]>([]);
  const [imports, setImports] = useState<RecipeImportRun[]>([]);
  const [selectedImport, setSelectedImport] = useState<RecipeImportDetail | null>(null);
  const [siteImports, setSiteImports] = useState<RecipeSiteImportRun[]>([]);
  const [recommendedSources, setRecommendedSources] = useState<RecipeSiteRecommendedSource[]>([]);
  const [selectedSiteImportRun, setSelectedSiteImportRun] = useState<RecipeSiteImportRun | null>(null);
  const [selectedSiteImportId, setSelectedSiteImportId] = useState<number | null>(null);
  const [siteCandidates, setSiteCandidates] = useState<RecipeSiteCandidateUrl[]>([]);
  const [bulkItems, setBulkItems] = useState<RecipeBulkImportItem[]>([]);
  const [selectedBulkItemIds, setSelectedBulkItemIds] = useState<number[]>([]);
  const [siteImportForm, setSiteImportForm] = useState({ source_url: "", max_pages: null as number | null, auto_max_pages: true, crawl_delay_seconds: 1.5, sitemap_only: true });
  const [recommendations, setRecommendations] = useState<RecipeRecommendation[]>([]);
  const [recipeFeedback, setRecipeFeedback] = useState<Record<number, RecipeFeedback[]>>({});
  const [feedbackDrafts, setFeedbackDrafts] = useState<Record<number, { overall_rating: string; would_make_again: string; notes: string }>>({});
  const [recipeForm, setRecipeForm] = useState<NewRecipe>(initialRecipe);
  const [ingredientLines, setIngredientLines] = useState("");
  const [instructionLines, setInstructionLines] = useState("");
  const [editingRecipeId, setEditingRecipeId] = useState<number | null>(null);
  const [ingredientEdit, setIngredientEdit] = useState<Record<number, string>>({});
  const [instructionEdit, setInstructionEdit] = useState<Record<number, string>>({});
  const [tagForm, setTagForm] = useState(initialTag);
  const [tagToAdd, setTagToAdd] = useState("");
  const [recipeTagIds, setRecipeTagIds] = useState<number[]>([]);
  const [recipeNewTagNames, setRecipeNewTagNames] = useState("");
  const [importUrl, setImportUrl] = useState("");
  const [listicleImport, setListicleImport] = useState<{ sourceUrl: string; options: RecipeListicleImportOption[] } | null>(null);
  const [showBulkUrlPanel, setShowBulkUrlPanel] = useState(false);
  const [bulkUrlText, setBulkUrlText] = useState("");
  const [bulkUrlSummary, setBulkUrlSummary] = useState<BulkRecipeImportSummary | null>(null);
  const [aiImportSuggestions, setAiImportSuggestions] = useState<AIRecipeImportSuggestion[]>([]);
  const [aiImportFilteredCount, setAiImportFilteredCount] = useState(0);
  const [recipeFilters, setRecipeFilters] = useState({
    search: "",
    mealType: "",
    tagId: "",
    maxTime: "",
    highProtein: false,
    highFiber: false,
    quick: false,
    favorites: false,
  });
  const [generatingRecipeImageIds, setGeneratingRecipeImageIds] = useState<number[]>([]);
  const [isGeneratingMissingRecipeImages, setIsGeneratingMissingRecipeImages] = useState(false);
  const [planForm, setPlanForm] = useState(initialPlan);
  const [entryForm, setEntryForm] = useState(initialEntry);
  const [generatorForm, setGeneratorForm] = useState({
    week_start_date: weekStart(),
    breakfasts: 2,
    lunches: 3,
    dinners: 5,
    snacks: 2,
    high_protein: true,
    quick_meals: false,
    meal_prep_friendly: false,
    vegetarian: false,
    max_cooking_time: "",
    avoid_repeated_recipes: true,
  });
  const [removePantryItems, setRemovePantryItems] = useState(false);
  const [hideCheckedGroceryItems, setHideCheckedGroceryItems] = useState(false);
  const [groceryItemForm, setGroceryItemForm] = useState(initialGroceryItem);
  const [copiedText, setCopiedText] = useState("");
  const [pantryForm, setPantryForm] = useState(initialPantryItem);
  const [editingPantryId, setEditingPantryId] = useState<number | null>(null);
  const [pantryFilter, setPantryFilter] = useState("all");
  const [pantrySort, setPantrySort] = useState("category");
  const [storeForm, setStoreForm] = useState(initialStore);
  const [shoppingForm, setShoppingForm] = useState(initialShoppingTrip);
  const [mealPrepForm, setMealPrepForm] = useState(initialMealPrep);
  const [showNutritionAutopilot, setShowNutritionAutopilot] = useState(false);
  const [nutritionAutopilotForm, setNutritionAutopilotForm] = useState<NutritionWeeklyAutopilotRequest>(initialNutritionAutopilotForm);
  const [nutritionAutopilotResult, setNutritionAutopilotResult] = useState<NutritionWeeklyAutopilotSummary | null>(null);
  const [showBootstrapModal, setShowBootstrapModal] = useState(false);
  const [bootstrapStep, setBootstrapStep] = useState<1 | 2 | 3>(1);
  const [bootstrapForm, setBootstrapForm] = useState<BootstrapSuggestRequest>(initialBootstrapForm);
  const [bootstrapSuggestions, setBootstrapSuggestions] = useState<BootstrapSuggestion[]>([]);
  const [bootstrapSelected, setBootstrapSelected] = useState<Record<number, boolean>>({});
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [importProgress, setImportProgress] = useState<ImportProgress | null>(null);

  async function loadRecipeImportData(options: { showError?: boolean } = {}) {
    setIsLoading(true);
    if (options.showError !== false) {
      setError(null);
    }
    try {
      const [importList, siteImportList, recommendedSourceList] = await Promise.all([getRecipeImports(), getRecipeSiteImports(), getRecipeSiteRecommendedSources()]);
      setImports(importList);
      setSiteImports(siteImportList);
      setRecommendedSources(recommendedSourceList);
    } catch (caught) {
      if (options.showError !== false) {
        const message = readableError(caught, "Unable to load recipe imports");
        setError(isBackendReachabilityMessage(message) ? null : message);
      }
    } finally {
      setIsLoading(false);
    }
  }

  async function loadMeals(preferredPlanId = selectedPlanId, preferredListId = selectedGroceryListId, preferredRecipeId = selectedRecipeId, options: { showError?: boolean } = {}) {
    setIsLoading(true);
    if (options.showError !== false) {
      setError(null);
    }

    try {
      const [summary, recipeList, duplicateList, tagList, categoryList, planList, groceryListList, pantryList, lowStockList, storeList, tripList, prepList, importList, siteImportList, recommendationList, recommendedSourceList] =
        await Promise.all([
          getMealsDashboard(weekStart()),
          getRecipes(),
          getRecipePossibleDuplicates(),
          getRecipeTags(),
          getMealGroceryCategories(),
          getMealPlans(),
          getGroceryLists(),
          getPantryItems(),
          getLowStockPantryItems(),
          getGroceryStores(),
          getShoppingTrips(),
          getMealPrepSessions(),
          getRecipeImports(),
          getRecipeSiteImports(),
          getRecipeRecommendations(),
          getRecipeSiteRecommendedSources(),
        ]);

      const detailPairs = await Promise.all(
        recipeList.slice(0, 60).map(async (recipe) => {
          try {
            return [recipe.id, await getRecipe(recipe.id)] as const;
          } catch {
            return null;
          }
        }),
      );
      const detailMap = Object.fromEntries(detailPairs.filter(Boolean) as Array<readonly [number, RecipeDetail]>);
      const planId = preferredPlanId ?? summary.active_meal_plan?.id ?? planList[0]?.id ?? null;
      const groceryListId = preferredListId ?? summary.grocery_list_id ?? groceryListList[0]?.id ?? null;
      const planDetail = planId ? await getMealPlan(planId) : null;
      const groceryDetail = groceryListId ? await getGroceryList(groceryListId) : null;
      const recipeDetail = preferredRecipeId ? await getRecipe(preferredRecipeId) : null;

      setDashboard(summary);
      setRecipes(recipeList);
      setPossibleDuplicates(duplicateList);
      setRecipeDetails(detailMap);
      setSelectedRecipe(recipeDetail);
      setTags(tagList);
      setCategories(categoryList.length ? categoryList : defaultCategories);
      setMealPlans(planList);
      setSelectedPlanId(planId);
      setSelectedPlan(planDetail);
      setGroceryLists(groceryListList);
      setSelectedGroceryListId(groceryListId);
      setSelectedGroceryList(groceryDetail);
      setPantry(pantryList);
      setLowStock(lowStockList);
      setStores(storeList);
      setShoppingTrips(tripList);
      setMealPrepSessions(prepList);
      setImports(importList);
      setSiteImports(siteImportList);
      setRecommendedSources(recommendedSourceList);
      setRecommendations(recommendationList);
    } catch (caught) {
      if (options.showError !== false) {
        const message = readableError(caught, "Unable to load meals data");
        setError(isBackendReachabilityMessage(message) ? null : message);
      }
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    if (initialView === "imports") {
      void loadRecipeImportData();
    } else {
      void loadMeals();
    }
  }, []);

  const recipeName = (recipeId: number | null) => (recipeId == null ? "No matching recipe yet" : recipes.find((recipe) => recipe.id === recipeId)?.title ?? `Recipe ${recipeId}`);
  const recipeIsMissingInstructions = (recipeId: number | null) => {
    if (recipeId == null) return false;
    const detail = recipeDetails[recipeId];
    return Boolean(detail && detail.ingredients.length > 0 && detail.instructions.length === 0);
  };
  const groceryListName = (listId: number | null) => groceryLists.find((list) => list.id === listId)?.name ?? "No grocery list";
  const storeName = (storeId: number | null) => stores.find((store) => store.id === storeId)?.name ?? "No store";
  const siteCandidateById = useMemo(() => new Map(siteCandidates.map((candidate) => [candidate.id, candidate])), [siteCandidates]);
  const sortedBulkItems = useMemo(() => {
    return [...bulkItems].sort((first, second) => {
      const rankDiff = recipeImportItemSortRank(first.status) - recipeImportItemSortRank(second.status);
      return rankDiff || first.id - second.id;
    });
  }, [bulkItems]);
  const maxPagesRecommendedPreset = selectedSiteImportRun?.sitemap_total_urls_found
    ? Math.min(siteImportMaxPagesLimit, Math.max(50, selectedSiteImportRun.sitemap_total_urls_found))
    : siteImportMaxPagesLimit;
  const maxPagesPresetValues = useMemo(() => Array.from(new Set([50, 100, maxPagesRecommendedPreset])).sort((first, second) => first - second), [maxPagesRecommendedPreset]);
  const siteImportBlockedFailure =
    siteCandidates.length > 0 &&
    siteCandidates.every((candidate) => candidate.status === "failed") &&
    siteCandidates.filter((candidate) => isBlockedRecipeImportMessage(candidate.error_message)).length >= Math.ceil(siteCandidates.length * 0.6);
  const failedRecipeImports = imports.filter((run) => run.status === "failed");
  const blockedRecipeImports = failedRecipeImports.filter((run) => isBlockedRecipeImportMessage(run.error_message));
  const articleOnlyRecipeImports = failedRecipeImports.filter((run) => !isBlockedRecipeImportMessage(run.error_message) && isArticleOnlyImport(run));
  const otherFailedRecipeImports = failedRecipeImports.filter((run) => !isBlockedRecipeImportMessage(run.error_message) && !isArticleOnlyImport(run));
  const retryableFailedRecipeImports = failedRecipeImports.filter((run) => !isBlockedRecipeImportMessage(run.error_message));

  const filteredRecipes = useMemo(() => {
    return recipes.filter((recipe) => {
      const detail = recipeDetails[recipe.id];
      const matchesSearch = recipeFilters.search ? recipe.title.toLowerCase().includes(recipeFilters.search.toLowerCase()) : true;
      const matchesType = recipeFilters.mealType ? recipe.meal_type === recipeFilters.mealType : true;
      const matchesTag = recipeFilters.tagId ? detail?.tags.some((tag) => String(tag.id) === recipeFilters.tagId) : true;
      const matchesTime = recipeFilters.maxTime ? (recipe.total_minutes ?? 999) <= Number(recipeFilters.maxTime) : true;
      const matchesProtein = recipeFilters.highProtein ? (recipe.protein_grams ?? 0) >= 25 : true;
      const matchesFiber = recipeFilters.highFiber ? (recipe.fiber_grams ?? 0) >= 8 : true;
      const matchesQuick = recipeFilters.quick ? (recipe.total_minutes ?? 999) <= 30 : true;
      const matchesFavorite = recipeFilters.favorites ? recipe.favorite : true;
      return matchesSearch && matchesType && matchesTag && matchesTime && matchesProtein && matchesFiber && matchesQuick && matchesFavorite;
    });
  }, [recipeDetails, recipeFilters, recipes]);
  const missingRecipeImageCount = useMemo(() => recipes.filter((recipe) => recipe.active && !recipe.image_url).length, [recipes]);

  const weekDays = useMemo(() => {
    const start = selectedPlan?.meal_plan.week_start_date ?? weekStart();
    return Array.from({ length: 7 }, (_, index) => addDays(start, index));
  }, [selectedPlan]);

  const entriesByDate = useMemo(() => {
    const grouped: Record<string, MealPlanEntry[]> = {};
    for (const entry of selectedPlan?.entries ?? []) {
      grouped[entry.date] = [...(grouped[entry.date] ?? []), entry];
    }
    return grouped;
  }, [selectedPlan]);
  const prepRecipeIds = useMemo(() => parseRecipeIdList(mealPrepForm.recipes_to_prep), [mealPrepForm.recipes_to_prep]);
  const prepRecipeOptions = useMemo(() => {
    const options = new Map<number, { id: number; label: string; meta: string }>();
    for (const entry of selectedPlan?.entries ?? []) {
      if (entry.recipe_id == null) continue;
      options.set(entry.recipe_id, {
        id: entry.recipe_id,
        label: recipeName(entry.recipe_id),
        meta: `${compactDate(entry.date)} - ${entry.meal_slot}`,
      });
    }
    return Array.from(options.values());
  }, [recipes, selectedPlan]);

  const groceryItemsByCategory = useMemo(() => {
    const grouped: Record<string, GroceryListItem[]> = {};
    for (const item of selectedGroceryList?.items ?? []) {
      if (hideCheckedGroceryItems && item.checked) continue;
      grouped[item.grocery_category || "Other"] = [...(grouped[item.grocery_category || "Other"] ?? []), item];
    }
    return grouped;
  }, [hideCheckedGroceryItems, selectedGroceryList]);
  const groceryProgress = useMemo(() => {
    const items = selectedGroceryList?.items ?? [];
    return { checked: items.filter((item) => item.checked).length, total: items.length };
  }, [selectedGroceryList]);
  const selectedBootstrapCount = useMemo(() => bootstrapSuggestions.filter((_, index) => bootstrapSelected[index] ?? true).length, [bootstrapSelected, bootstrapSuggestions]);

  useEffect(() => {
    setView(initialView);
  }, [initialView]);

  const filteredPantry = useMemo(() => {
    let items = pantry;
    if (pantryFilter === "staples") items = pantry.filter((item) => item.staple);
    if (pantryFilter === "low") items = lowStock;
    if (pantryFilter === "expiring") {
      const limit = addDays(localDate(), 5);
      items = pantry.filter((item) => {
        const expiry = pantryExpiryDate(item);
        return expiry !== null && expiry <= limit;
      });
    }
    const sorted = [...items];
    if (pantrySort === "expiring") {
      sorted.sort((a, b) => {
        const aExpiry = pantryExpiryDate(a) ?? "9999-12-31";
        const bExpiry = pantryExpiryDate(b) ?? "9999-12-31";
        return aExpiry.localeCompare(bExpiry) || a.name.localeCompare(b.name);
      });
    } else {
      sorted.sort((a, b) => a.grocery_category.localeCompare(b.grocery_category) || a.name.localeCompare(b.name));
    }
    return sorted;
  }, [lowStock, pantry, pantryFilter, pantrySort]);

  async function selectRecipe(recipeId: number) {
    setSelectedRecipeId(recipeId);
    const detail = await getRecipe(recipeId);
    setSelectedRecipe(detail);
    try {
      const feedback = await getRecipeFeedback(recipeId);
      setRecipeFeedback((current) => ({ ...current, [recipeId]: feedback }));
    } catch {
      // Feedback is helpful but should not block opening a recipe.
    }
  }

  async function selectPlan(planId: number) {
    setSelectedPlanId(planId);
    setSelectedPlan(await getMealPlan(planId));
  }

  async function selectGroceryList(listId: number) {
    setSelectedGroceryListId(listId);
    setSelectedGroceryList(await getGroceryList(listId));
  }

  function beginRecipeEdit(recipe: Recipe) {
    const { id, created_at, updated_at, ...editable } = recipe;
    void id;
    void created_at;
    void updated_at;
    setEditingRecipeId(recipe.id);
    setRecipeForm(editable);
    setIngredientLines("");
    setInstructionLines("");
    setRecipeTagIds([]);
    setRecipeNewTagNames("");
    setView("recipes");
  }

  function startManualRecipeCreate(overrides: Partial<NewRecipe> = {}) {
    setEditingRecipeId(null);
    setRecipeForm({ ...initialRecipe, ...overrides });
    setIngredientLines("");
    setInstructionLines("");
    setRecipeTagIds([]);
    setRecipeNewTagNames("");
    setView("recipes");
    window.setTimeout(() => {
      const titleInput = document.getElementById("meal-recipe-title") as HTMLInputElement | null;
      titleInput?.scrollIntoView({ behavior: "smooth", block: "center" });
      titleInput?.focus();
    }, 0);
  }

  function toggleRecipeCreateTag(tagId: number, checked: boolean) {
    setRecipeTagIds((current) => (checked ? Array.from(new Set([...current, tagId])) : current.filter((id) => id !== tagId)));
  }

  async function saveRecipe(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!recipeForm.title.trim()) {
      setError("Recipe title is required.");
      return;
    }
    setIsSaving(true);
    setError(null);

    try {
      const payload = {
        ...recipeForm,
        title: recipeForm.title.trim(),
        description: recipeForm.description?.trim() || null,
        cuisine: recipeForm.cuisine?.trim() || null,
        notes: recipeForm.notes?.trim() || null,
        source_url: recipeForm.source_url?.trim() || null,
        source_site_name: recipeForm.source_site_name?.trim() || null,
        image_url: recipeForm.image_url?.trim() || null,
      };
      const saved = editingRecipeId ? await updateRecipe(editingRecipeId, payload) : await createRecipe(payload);
      if (!editingRecipeId) {
        const lines = ingredientLines.split("\n").map((line) => line.trim()).filter(Boolean);
        for (const line of lines) {
          await createRecipeIngredient(saved.id, parseIngredientLine(saved.id, line));
        }
        const steps = instructionLines.split("\n").map((line) => line.trim()).filter(Boolean);
        for (const [index, step] of steps.entries()) {
          await createRecipeInstruction(saved.id, { recipe_id: saved.id, step_number: index + 1, instruction_text: step });
        }
        const createdTagIds: number[] = [];
        for (const tagName of splitRecipeTagNames(recipeNewTagNames)) {
          const tag = await createRecipeTag({ name: tagName, tag_type: "custom" });
          createdTagIds.push(tag.id);
        }
        for (const tagId of Array.from(new Set([...recipeTagIds, ...createdTagIds]))) {
          await addRecipeTag(saved.id, tagId);
        }
      }
      setRecipeForm(initialRecipe);
      setIngredientLines("");
      setInstructionLines("");
      setRecipeTagIds([]);
      setRecipeNewTagNames("");
      setEditingRecipeId(null);
      setSelectedRecipeId(saved.id);
      await loadMeals(selectedPlanId, selectedGroceryListId, saved.id);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to save recipe"));
    } finally {
      setIsSaving(false);
    }
  }

  function mergeUpdatedRecipe(updated: Recipe) {
    setRecipes((current) => current.map((recipe) => (recipe.id === updated.id ? updated : recipe)));
    setSelectedRecipe((current) => (current && current.recipe.id === updated.id ? { ...current, recipe: updated } : current));
  }

  async function generateImageForRecipe(recipe: Recipe) {
    setGeneratingRecipeImageIds((current) => Array.from(new Set([...current, recipe.id])));
    setError(null);
    setMessage(null);
    try {
      const updated = await generateRecipeImage(recipe.id);
      mergeUpdatedRecipe(updated);
      setMessage(`Generated an image for ${updated.title}.`);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to generate recipe image"));
    } finally {
      setGeneratingRecipeImageIds((current) => current.filter((id) => id !== recipe.id));
    }
  }

  async function generateAllMissingRecipeImages() {
    const missingCount = recipes.filter((recipe) => !recipe.image_url && recipe.active).length;
    if (missingCount === 0) {
      setMessage("Every active recipe already has an image.");
      return;
    }
    const batchCount = Math.min(25, missingCount);
    const estimatedCost = batchCount * 0.04;
    const confirmed = await confirm({
      title: "Generate missing recipe images?",
      description: `This will generate up to ${batchCount} image${batchCount === 1 ? "" : "s"} now. Estimated OpenAI image cost: about $${estimatedCost.toFixed(2)}.`,
      confirmLabel: "Generate images",
    });
    if (!confirmed) return;
    setIsGeneratingMissingRecipeImages(true);
    setError(null);
    setMessage(null);
    try {
      const result = await generateMissingRecipeImages();
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId, { showError: false });
      const failureNote = result.failed ? ` ${result.failed} failed.` : "";
      setMessage(`Generated ${result.generated} recipe image${result.generated === 1 ? "" : "s"}.${failureNote}`);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to generate missing recipe images"));
    } finally {
      setIsGeneratingMissingRecipeImages(false);
    }
  }

  async function confirmPossibleDuplicate(pair: RecipePossibleDuplicate) {
    const confirmed = await confirm({
      title: "Merge these recipes?",
      description: `"${pair.candidate_recipe.title}" will be archived and any missing details will be copied onto "${pair.recipe.title}". No meal plans or grocery history will be deleted.`,
      confirmLabel: "Merge recipes",
      destructive: true,
    });
    if (!confirmed) return;
    setIsSaving(true);
    setError(null);
    try {
      await confirmRecipeDuplicate(pair.id);
      setMessage("Recipe duplicate merged.");
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to merge duplicate recipes"));
    } finally {
      setIsSaving(false);
    }
  }

  async function markPossibleDuplicateDistinct(pair: RecipePossibleDuplicate) {
    setIsSaving(true);
    setError(null);
    try {
      await confirmRecipeDistinct(pair.id);
      setMessage("Recipe pair marked as distinct.");
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to mark recipes as distinct"));
    } finally {
      setIsSaving(false);
    }
  }

  async function saveIngredient(recipeId: number) {
    const value = ingredientEdit[recipeId]?.trim();
    if (!value) return;
    setIsSaving(true);
    try {
      await createRecipeIngredient(recipeId, parseIngredientLine(recipeId, value));
      setIngredientEdit((current) => ({ ...current, [recipeId]: "" }));
      await loadMeals(selectedPlanId, selectedGroceryListId, recipeId);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to add ingredient"));
    } finally {
      setIsSaving(false);
    }
  }

  async function saveInstruction(recipeId: number) {
    const value = instructionEdit[recipeId]?.trim();
    if (!value) return;
    setIsSaving(true);
    try {
      const nextStep = (selectedRecipe?.instructions.length ?? 0) + 1;
      await createRecipeInstruction(recipeId, { recipe_id: recipeId, step_number: nextStep, instruction_text: value });
      setInstructionEdit((current) => ({ ...current, [recipeId]: "" }));
      await loadMeals(selectedPlanId, selectedGroceryListId, recipeId);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to add instruction"));
    } finally {
      setIsSaving(false);
    }
  }

  async function removeRecipeIngredient(ingredientId: number) {
    if (!selectedRecipe) return;
    const confirmed = await confirm({
      title: "Remove recipe ingredient?",
      description: "Grocery lists generated later will no longer include this ingredient from this recipe.",
      confirmLabel: "Remove ingredient",
      destructive: true,
    });
    if (!confirmed) return;
    setIsSaving(true);
    try {
      await deleteRecipeIngredient(ingredientId);
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipe.recipe.id);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to remove ingredient"));
    } finally {
      setIsSaving(false);
    }
  }

  async function removeRecipeInstruction(instructionId: number) {
    if (!selectedRecipe) return;
    const confirmed = await confirm({
      title: "Remove instruction step?",
      description: "This removes the step from the recipe instructions.",
      confirmLabel: "Remove step",
      destructive: true,
    });
    if (!confirmed) return;
    setIsSaving(true);
    try {
      await deleteRecipeInstruction(instructionId);
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipe.recipe.id);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to remove instruction"));
    } finally {
      setIsSaving(false);
    }
  }

  async function archiveSelectedRecipe() {
    if (!selectedRecipe) return;
    const confirmed = await confirm({
      title: `Archive "${selectedRecipe.recipe.title}"?`,
      description: "The recipe will stop appearing in normal recipe suggestions, but existing history stays intact.",
      confirmLabel: "Archive recipe",
      destructive: true,
    });
    if (!confirmed) return;
    setIsSaving(true);
    try {
      await deleteRecipe(selectedRecipe.recipe.id);
      await loadMeals(selectedPlanId, selectedGroceryListId, null);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to archive recipe"));
    } finally {
      setIsSaving(false);
    }
  }

  async function saveTag(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!tagForm.name.trim()) return;
    setIsSaving(true);
    try {
      const tag = await createRecipeTag({ ...tagForm, name: tagForm.name.trim() });
      setTagForm(initialTag);
      setTags((current) => (current.some((item) => item.id === tag.id) ? current : [...current, tag]));
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to save tag"));
    } finally {
      setIsSaving(false);
    }
  }

  async function attachTag(recipeId: number) {
    if (!tagToAdd) return;
    setIsSaving(true);
    try {
      const detail = await addRecipeTag(recipeId, Number(tagToAdd));
      setSelectedRecipe(detail);
      setRecipeDetails((current) => ({ ...current, [recipeId]: detail }));
      setTagToAdd("");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to add tag"));
    } finally {
      setIsSaving(false);
    }
  }

  async function detachTag(recipeId: number, tagId: number) {
    setIsSaving(true);
    try {
      await removeRecipeTag(recipeId, tagId);
      await loadMeals(selectedPlanId, selectedGroceryListId, recipeId);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to remove tag"));
    } finally {
      setIsSaving(false);
    }
  }

  async function executeRecipeUrlImport(urlToImport: string, options: { clearInput?: boolean } = {}) {
    if (!urlToImport.trim()) return;
    setIsSaving(true);
    setError(null);
    setView("imports");
    setListicleImport(null);
    setImportProgress({
      operation: "single-url",
      state: "running",
      title: "Checking that recipe",
      detail: "The app is looking for structured Recipe data and will stop waiting if the source takes too long.",
    });
    try {
      const result = await importRecipeUrl(urlToImport.trim());
      if ("options" in result) {
        setListicleImport({ sourceUrl: urlToImport.trim(), options: result.options });
        if (options.clearInput) {
          setImportUrl("");
        }
        setImportProgress({
          operation: "single-url",
          state: "success",
          title: "Pick one recipe",
          detail: `That page lists multiple recipes. Choose one of ${result.options.length} detected options to import the specific recipe.`,
        });
        return;
      }
      const run = result;
      if (options.clearInput) {
        setImportUrl("");
      }
      if (run.recipe_id) {
        setSelectedRecipeId(run.recipe_id);
      }
      setImports((current) => [run, ...current.filter((item) => item.id !== run.id)]);
      try {
        setSelectedImport(await getRecipeImport(run.id));
      } catch {
        // The run summary is still visible in the import list.
      }
      setImportProgress({
        operation: "single-url",
        state: run.status === "failed" ? "error" : "success",
        title: run.status === "failed" ? "That recipe could not be imported" : "Recipe saved",
        detail: run.error_message || `${run.extracted_title ?? "Recipe"} was ${run.recipe_id ? "saved to your recipe library" : "parked for a quick look"}.`,
      });
      void loadRecipeImportData({ showError: false });
    } catch (caught) {
      const message = readableError(caught, "Unable to import recipe");
      setError(isBackendReachabilityMessage(message) ? null : message);
      setImportProgress({
        operation: "single-url",
        state: "error",
        title: "Recipe check paused",
        detail: message,
      });
    } finally {
      setIsSaving(false);
    }
  }

  async function runRecipeImport(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await executeRecipeUrlImport(importUrl.trim(), { clearInput: true });
  }

  async function runBulkUrlImport(event?: FormEvent<HTMLFormElement>, urlsOverride?: string[]) {
    event?.preventDefault();
    const urls = urlsOverride ?? splitUrlLines(bulkUrlText);
    if (!urls.length) return;
    setIsSaving(true);
    setError(null);
    setView("imports");
    setImportProgress({
      operation: "bulk-url-import",
      state: "running",
      title: "Importing recipe URLs",
      detail: `Checking ${urls.length} pasted URL${urls.length === 1 ? "" : "s"} with a small concurrency limit so this finishes quickly without hammering sites.`,
    });
    try {
      const summary = await importRecipeUrls(urls);
      setBulkUrlSummary(summary);
      if (!urlsOverride) {
        setBulkUrlText("");
      }
      await Promise.all([loadRecipeImportData({ showError: false }), loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId, { showError: false })]);
      const totalImported = summary.imported.length;
      const totalReview = summary.needs_review.length;
      const totalFailed = summary.failed.length;
      setImportProgress({
        operation: "bulk-url-import",
        state: totalFailed && !totalImported && !totalReview ? "error" : "success",
        title: "Bulk URL import complete",
        detail: `${totalImported} imported, ${totalReview} need review, ${totalFailed} failed.`,
      });
      setMessage(`${totalImported} recipe${totalImported === 1 ? "" : "s"} imported from pasted URLs.`);
    } catch (caught) {
      const message = readableError(caught, "Unable to bulk import recipe URLs");
      setError(isBackendReachabilityMessage(message) ? null : message);
      setImportProgress({
        operation: "bulk-url-import",
        state: "error",
        title: "Bulk URL import paused",
        detail: message,
      });
    } finally {
      setIsSaving(false);
    }
  }

  async function retryImportRun(run: RecipeImportRun) {
    setImportUrl(run.source_url);
    await runBulkUrlImport(undefined, [run.source_url]);
  }

  async function requestAiImportSuggestions() {
    setIsSaving(true);
    setError(null);
    setView("imports");
    setImportProgress({
      operation: "ai-suggestions",
      state: "running",
      title: "Finding recipe ideas",
      detail: "The app is asking for importable recipe URLs that fit your favorites, then filtering out blocked domains and duplicates.",
    });
    try {
      const response = await suggestRecipeImportUrls();
      setAiImportSuggestions(response.suggestions);
      setAiImportFilteredCount(response.filtered_count);
      setImportProgress({
        operation: "ai-suggestions",
        state: "success",
        title: "Recipe suggestions ready",
        detail: `${response.suggestions.length} importable suggestion${response.suggestions.length === 1 ? "" : "s"} ready. ${response.filtered_count ? `${response.filtered_count} duplicate or blocked suggestion${response.filtered_count === 1 ? "" : "s"} filtered out.` : "Nothing noisy made it through."}`,
      });
    } catch (caught) {
      const message = readableError(caught, "Unable to suggest recipe imports");
      setError(isBackendReachabilityMessage(message) ? null : message);
      setImportProgress({
        operation: "ai-suggestions",
        state: "error",
        title: "Recipe suggestions paused",
        detail: message,
      });
    } finally {
      setIsSaving(false);
    }
  }

  async function importAiSuggestion(suggestion: AIRecipeImportSuggestion) {
    await runBulkUrlImport(undefined, [suggestion.source_url]);
    setAiImportSuggestions((current) => current.filter((item) => item.source_url !== suggestion.source_url));
  }

  function skipAiSuggestion(suggestion: AIRecipeImportSuggestion, stronger = false) {
    setAiImportSuggestions((current) => current.filter((item) => item.source_url !== suggestion.source_url));
    setMessage(stronger ? "Suggestion skipped. Similar ideas will stay out of this review list." : "Suggestion skipped.");
  }

  async function inspectImport(runId: number) {
    setError(null);
    const detail = await getRecipeImport(runId);
    setSelectedImport(detail);
    if (detail.run.status === "failed") {
      setImportProgress({
        operation: "single-url",
        state: "error",
        title: "That recipe could not be imported",
        detail: detail.run.error_message || "The importer could not read structured recipe data from this URL.",
      });
    }
  }

  async function approveImport(runId: number) {
    setIsSaving(true);
    try {
      const recipe = await approveRecipeImport(runId);
      setSelectedRecipeId(recipe.id);
      await loadMeals(selectedPlanId, selectedGroceryListId, recipe.id);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to approve import"));
    } finally {
      setIsSaving(false);
    }
  }

  async function rejectImport(runId: number) {
    setIsSaving(true);
    try {
      await rejectRecipeImport(runId);
      setSelectedImport(null);
      await loadMeals();
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to reject import"));
    } finally {
      setIsSaving(false);
    }
  }

  async function refreshSiteImport(runId: number, options: { showSummary?: boolean } = {}) {
    setError(null);
    const [run, candidates, items] = await Promise.all([getRecipeSiteImport(runId), getRecipeSiteImportCandidates(runId), getRecipeSiteImportItems(runId)]);
    setSelectedSiteImportId(runId);
    setSelectedSiteImportRun(run);
    setSiteCandidates(candidates);
    setBulkItems(items);
    setSelectedBulkItemIds(items.filter((item) => item.status === "previewed").map((item) => item.id));
    setSiteImports((current) => [run, ...current.filter((item) => item.id !== run.id)]);
    if (options.showSummary) {
      setImportProgress(summarizeSiteImport(run, candidates, items));
    }
    return { run, candidates, items };
  }

  async function runSiteImport(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!siteImportForm.source_url.trim()) return;
    setIsSaving(true);
    setError(null);
    setImportProgress({
      operation: "site-discovery",
      state: "running",
      title: "Starting recipe discovery",
      detail: "Setting up a safe, limited run before any pages are checked.",
      steps: siteStepProgress("create"),
    });
    let failedStep: "create" | "discover" | "load" = "create";
    try {
      let run = await createRecipeSiteImport({
        source_url: siteImportForm.source_url.trim(),
        max_pages: siteImportForm.auto_max_pages ? null : siteImportForm.max_pages,
        auto_max_pages: siteImportForm.auto_max_pages,
        crawl_delay_seconds: siteImportForm.crawl_delay_seconds,
        discovery_method: siteImportForm.sitemap_only ? "sitemap" : "mixed",
        sitemap_only: siteImportForm.sitemap_only,
      });
      setImportProgress({
        operation: "site-discovery",
        state: "running",
        title: "Finding recipe URLs",
        detail: "Checking the site's rules and sitemaps for recipe pages the app is allowed to request.",
        runId: run.id,
        steps: siteStepProgress("discover"),
      });
      failedStep = "discover";
      run = await discoverRecipeSiteImport(run.id, siteImportForm.sitemap_only);
      setImportProgress({
        operation: "site-discovery",
        state: "running",
        title: "Loading recipe candidates",
        detail: `Found ${run.candidate_urls_found} possible recipe URL${run.candidate_urls_found === 1 ? "" : "s"}. Loading them now; previews are parsed in the next step.`,
        runId: run.id,
        steps: siteStepProgress("load"),
      });
      failedStep = "load";
      const { candidates, items } = await refreshSiteImport(run.id);
      const stopped = run.status === "failed" || run.status === "cancelled" || run.status === "needs_review";
      setImportProgress({
        operation: "site-discovery",
        state: stopped ? "error" : "success",
        title: stopped ? "Recipe discovery paused" : "Recipe discovery complete",
        detail:
          run.error_message ||
          `Found ${candidates.length} candidate URL${candidates.length === 1 ? "" : "s"} and ${items.length} parsed preview${items.length === 1 ? "" : "s"}. Parse previews before importing if none are ready yet.`,
        runId: run.id,
        steps: siteStepProgress(stopped ? "failed" : "done"),
      });
      setSiteImportForm({ ...siteImportForm, source_url: "", max_pages: run.max_pages });
    } catch (caught) {
      const message = readableError(caught, "Unable to discover recipes from site");
      setError(null);
      setImportProgress({
        operation: "site-discovery",
        state: "error",
        title: "Recipe discovery paused",
        detail: message,
        steps: failedSiteStepProgress(failedStep),
      });
    } finally {
      setIsSaving(false);
    }
  }

  async function parseSelectedSitePreviews(runId: number) {
    setIsSaving(true);
    setError(null);
    setImportProgress({
      operation: "site-previews",
      state: "running",
      title: "Building recipe previews",
      detail: `Checking candidate pages in ${siteImportPreviewBatchSize}-page batches so the app stays responsive.`,
      runId,
      steps: [
        { label: "Open candidate pages", status: "running" },
        { label: "Read recipe details", status: "pending" },
        { label: "Refresh preview list", status: "pending" },
      ],
    });
    try {
      let latestRun = await getRecipeSiteImport(runId);
      let latestItems = bulkItems;
      let pendingCandidates = siteCandidates.filter((candidate) => ["discovered", "candidate"].includes(candidate.status)).length || latestRun.candidate_urls_found;
      let checkedCount = latestItems.filter((item) => ["previewed", "duplicate", "failed", "needs_review", "imported"].includes(item.status)).length;

      while (pendingCandidates > 0) {
        setImportProgress({
          operation: "site-previews",
          state: "running",
          title: "Building recipe previews",
          detail: `Checked ${checkedCount} of ${latestRun.candidate_urls_found} possible recipe page${latestRun.candidate_urls_found === 1 ? "" : "s"}. ${pendingCandidates} left in this run.`,
          runId,
          steps: [
            { label: "Open candidate pages", status: "running" },
            { label: "Read recipe details", status: checkedCount > 0 ? "running" : "pending" },
            { label: "Refresh preview list", status: "pending" },
          ],
        });
        latestRun = await parseRecipeSiteImportPreviews(runId, siteImportPreviewBatchSize);
        const refreshed = await refreshSiteImport(runId);
        latestRun = refreshed.run;
        latestItems = refreshed.items;
        pendingCandidates = refreshed.candidates.filter((candidate) => ["discovered", "candidate"].includes(candidate.status)).length;
        checkedCount = latestItems.filter((item) => ["previewed", "duplicate", "failed", "needs_review", "imported"].includes(item.status)).length;
      }

      const failedItems = latestItems.filter((item) => item.status === "failed").length;
      const readyItems = latestItems.filter((item) => item.status === "previewed").length;
      setImportProgress({
        operation: "site-previews",
        state: latestRun.status === "failed" ? "error" : "success",
        title: latestRun.status === "failed" ? "Recipe previews paused" : "Recipe previews ready",
        detail:
          latestRun.error_message ||
          `${readyItems} importable preview${readyItems === 1 ? "" : "s"} available from ${checkedCount} checked page${checkedCount === 1 ? "" : "s"}. ${failedItems ? `${failedItems} could not be previewed and can be ignored if you have enough good recipes.` : "Select the recipes you want to save."}`,
        runId,
        steps: [
          { label: "Open candidate pages", status: "done" },
          { label: "Read recipe details", status: "done" },
          { label: "Refresh preview list", status: "done" },
        ],
      });
    } catch (caught) {
      const message = readableError(caught, "Unable to parse recipe previews");
      setError(null);
      setImportProgress({
        operation: "site-previews",
        state: "error",
        title: "Recipe previews paused",
        detail: message,
        runId,
        steps: [
          { label: "Open candidate pages", status: "failed" },
          { label: "Read recipe details", status: "pending" },
          { label: "Refresh preview list", status: "pending" },
        ],
      });
    } finally {
      setIsSaving(false);
    }
  }

  async function importSelectedBulkRecipes(runId: number) {
    setIsSaving(true);
    setError(null);
    setImportProgress({
      operation: "bulk-import",
      state: "running",
      title: "Saving selected recipes",
      detail: `Saving ${selectedBulkItemIds.length} selected recipe${selectedBulkItemIds.length === 1 ? "" : "s"} to your local recipe library.`,
      runId,
      steps: [
        { label: "Save selected recipes", status: "running" },
        { label: "Refresh recipe library", status: "pending" },
      ],
    });
    try {
      const importedItems = await importSelectedSiteRecipes(runId, { item_ids: selectedBulkItemIds });
      const { items } = await refreshSiteImport(runId);
      await loadRecipeImportData({ showError: false });
      const importedCount = importedItems.filter((item) => item.status === "imported").length;
      const duplicateCount = items.filter((item) => item.status === "duplicate").length;
      setImportProgress({
        operation: "bulk-import",
        state: "success",
        title: "Selected recipes saved",
        detail: `${importedCount} recipe${importedCount === 1 ? "" : "s"} saved. ${duplicateCount ? `${duplicateCount} duplicate${duplicateCount === 1 ? "" : "s"} skipped.` : "Duplicates were skipped if found."}`,
        runId,
        steps: [
          { label: "Save selected recipes", status: "done" },
          { label: "Refresh recipe library", status: "done" },
        ],
      });
    } catch (caught) {
      const message = readableError(caught, "Unable to import selected recipes");
      setError(null);
      setImportProgress({
        operation: "bulk-import",
        state: "error",
        title: "Selected recipes were not saved",
        detail: message,
        runId,
        steps: [
          { label: "Save selected recipes", status: "failed" },
          { label: "Refresh recipe library", status: "pending" },
        ],
      });
    } finally {
      setIsSaving(false);
    }
  }

  async function runRecipeRecommendations() {
    setIsSaving(true);
    try {
      await generateRecipeRecommendations({ week_start_date: generatorForm.week_start_date, exploration_ratio: 0.25, limit: 12 });
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to generate recipe suggestions"));
    } finally {
      setIsSaving(false);
    }
  }

  async function addRecommendationToPlan(recommendationId: number) {
    setIsSaving(true);
    setError(null);
    setMessage(null);
    try {
      await planRecipeRecommendation(recommendationId);
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId);
      setMessage("Recipe added to this week's meal plan.");
      setView("plan");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to add suggestion to the meal plan"));
    } finally {
      setIsSaving(false);
    }
  }

  async function saveRecipeFeedback(recipeId: number, entryId?: number) {
    const draft = feedbackDrafts[entryId ?? recipeId] ?? { overall_rating: "", would_make_again: "maybe", notes: "" };
    setIsSaving(true);
    try {
      await createRecipeFeedback(recipeId, {
        recipe_id: recipeId,
        meal_plan_entry_id: entryId ?? null,
        date_made: localDate(),
        overall_rating: draft.overall_rating ? Number(draft.overall_rating) : null,
        taste_rating: null,
        ease_rating: null,
        satiety_rating: null,
        meal_prep_rating: null,
        cost_rating: null,
        would_make_again: draft.would_make_again,
        good_leftovers: null,
        too_much_effort: null,
        would_modify: null,
        modification_notes: null,
        notes: draft.notes || null,
      });
      setFeedbackDrafts((current) => ({ ...current, [entryId ?? recipeId]: { overall_rating: "", would_make_again: "maybe", notes: "" } }));
      await loadMeals(selectedPlanId, selectedGroceryListId, recipeId);
      await selectRecipe(recipeId);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to save recipe feedback"));
    } finally {
      setIsSaving(false);
    }
  }

  async function saveMealPlan(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSaving(true);
    try {
      const plan = await createMealPlan(planForm);
      setPlanForm({ ...initialPlan, week_start_date: plan.week_start_date });
      await loadMeals(plan.id, selectedGroceryListId, selectedRecipeId);
      setView("plan");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to create meal plan"));
    } finally {
      setIsSaving(false);
    }
  }

  async function runMealPlanGenerator() {
    setIsSaving(true);
    try {
      const plan = await generateMealPlan({
        week_start_date: generatorForm.week_start_date,
        breakfasts: generatorForm.breakfasts,
        lunches: generatorForm.lunches,
        dinners: generatorForm.dinners,
        snacks: generatorForm.snacks,
        high_protein: generatorForm.high_protein,
        quick_meals: generatorForm.quick_meals,
        meal_prep_friendly: generatorForm.meal_prep_friendly,
        vegetarian: generatorForm.vegetarian,
        max_cooking_time: generatorForm.max_cooking_time ? Number(generatorForm.max_cooking_time) : null,
        avoid_repeated_recipes: generatorForm.avoid_repeated_recipes,
      });
      await loadMeals(plan.id, selectedGroceryListId, selectedRecipeId);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to generate meal plan"));
    } finally {
      setIsSaving(false);
    }
  }

  async function runNutritionAutopilot(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (dashboard?.active_meal_plan) {
      const shouldContinue = await confirm({
        title: "This week already has a meal plan",
        description: "Autopilot will append missing dinners, regenerate the grocery list, and reuse existing shopping/prep items where possible.",
        confirmLabel: "Append missing pieces",
      });
      if (!shouldContinue) return;
    }
    setIsSaving(true);
    setError(null);
    setMessage(null);
    try {
      const result = await setupWeeklyNutritionAutopilot(nutritionAutopilotForm);
      setNutritionAutopilotResult(result);
      await loadMeals(result.meal_plan.id, result.grocery_list.id, selectedRecipeId, { showError: false });
      setMessage("Nutrition week is set up.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to set up this nutrition week"));
    } finally {
      setIsSaving(false);
    }
  }

  function openBootstrapModal() {
    setBootstrapForm(initialBootstrapForm);
    setBootstrapSuggestions([]);
    setBootstrapSelected({});
    setBootstrapStep(1);
    setShowBootstrapModal(true);
  }

  function toggleBootstrapCuisine(cuisine: string) {
    setBootstrapForm((current) => {
      const selected = current.preferred_cuisines.includes(cuisine);
      return {
        ...current,
        preferred_cuisines: selected ? current.preferred_cuisines.filter((item) => item !== cuisine) : [...current.preferred_cuisines, cuisine],
      };
    });
  }

  async function runRecipeLibraryBootstrapSuggest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBootstrapStep(2);
    setIsSaving(true);
    setError(null);
    setMessage(null);
    try {
      const suggestions = await suggestRecipeLibraryBootstrap(bootstrapForm);
      setBootstrapSuggestions(suggestions);
      setBootstrapSelected(Object.fromEntries(suggestions.map((_, index) => [index, true])));
      setBootstrapStep(3);
    } catch (caught) {
      setBootstrapStep(1);
      setError(friendlyErrorMessage(caught, "Unable to bootstrap recipe library"));
    } finally {
      setIsSaving(false);
    }
  }

  async function acceptRecipeLibraryBootstrapSuggestions() {
    const selected = bootstrapSuggestions.filter((_, index) => bootstrapSelected[index] ?? true);
    if (!selected.length) return;
    setIsSaving(true);
    setError(null);
    setMessage(null);
    try {
      const result = await acceptRecipeLibraryBootstrap(selected);
      setShowBootstrapModal(false);
      setBootstrapSuggestions([]);
      setBootstrapSelected({});
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId, { showError: false });
      setMessage(`Imported ${result.imported_count} recipe${result.imported_count === 1 ? "" : "s"}.`);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to import suggested recipes"));
    } finally {
      setIsSaving(false);
    }
  }

  async function duplicateSelectedPlan() {
    if (!selectedPlanId) return;
    setIsSaving(true);
    try {
      const plan = await duplicateMealPlan(selectedPlanId);
      await loadMeals(plan.id, selectedGroceryListId, selectedRecipeId);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to duplicate meal plan"));
    } finally {
      setIsSaving(false);
    }
  }

  async function saveMealPlanEntry(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedPlanId || !entryForm.recipe_id) {
      setError("Choose a meal plan and recipe first.");
      return;
    }
    setIsSaving(true);
    try {
      await createMealPlanEntry(selectedPlanId, { ...entryForm, meal_plan_id: selectedPlanId });
      setEntryForm({ ...initialEntry, meal_plan_id: selectedPlanId, date: entryForm.date });
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to add meal"));
    } finally {
      setIsSaving(false);
    }
  }

  async function patchMealEntry(entryId: number, update: Partial<MealPlanEntry>) {
    setIsSaving(true);
    try {
      await updateMealPlanEntry(entryId, update);
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to update meal"));
    } finally {
      setIsSaving(false);
    }
  }

  function patchMealEntryLocally(entryId: number, patch: Partial<MealPlanEntry>) {
    setSelectedPlan((current) =>
      current
        ? { ...current, entries: current.entries.map((entry) => (entry.id === entryId ? { ...entry, ...patch } : entry)) }
        : current,
    );
    setDashboard((current) =>
      current
        ? {
            ...current,
            todays_meals: current.todays_meals.map((entry) => (entry.id === entryId ? { ...entry, ...patch } : entry)),
            upcoming_planned_meals: current.upcoming_planned_meals.map((entry) => (entry.id === entryId ? { ...entry, ...patch } : entry)),
          }
        : current,
    );
  }

  async function rateEntry(entry: MealPlanEntry, nextRating: -1 | 1) {
    if (!entry.meal_plan_id || entry.recipe_id == null) return;
    const rating: -1 | 0 | 1 = entry.rating === nextRating ? 0 : nextRating;
    const previous = entry.rating;
    patchMealEntryLocally(entry.id, { rating });
    try {
      const updated = await rateMealPlanEntry(entry.meal_plan_id, entry.id, rating);
      patchMealEntryLocally(entry.id, updated);
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId, { showError: false });
    } catch (caught) {
      patchMealEntryLocally(entry.id, { rating: previous });
      setError(friendlyErrorMessage(caught, "Unable to rate meal"));
    }
  }

  function rememberRecipe(recipe: Recipe) {
    setRecipes((current) => (current.some((item) => item.id === recipe.id) ? current.map((item) => (item.id === recipe.id ? recipe : item)) : [...current, recipe]));
  }

  async function openMealSwap(entry: MealPlanEntry) {
    if (!entry.meal_plan_id) return;
    const shouldOpen = openSwapEntryId !== entry.id;
    setOpenSwapEntryId(shouldOpen ? entry.id : null);
    if (!shouldOpen) return;
    setError(null);
    try {
      const options = await getMealPlanEntrySwapOptions(entry.meal_plan_id, entry.id);
      setSwapOptions((current) => ({ ...current, [entry.id]: options }));
      options.forEach((option) => rememberRecipe(option.recipe));
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to load meal swaps"));
      setOpenSwapEntryId(null);
    }
  }

  async function swapMealEntry(entry: MealPlanEntry, option: MealPlanEntrySwapOption) {
    const previous = entry;
    rememberRecipe(option.recipe);
    setOpenSwapEntryId(null);
    const optimistic: Partial<MealPlanEntry> = {
      recipe_id: option.recipe.id,
      servings_planned: option.recipe.servings || 1,
      status: "planned",
      notes: null,
      rating: null,
    };
    patchMealEntryLocally(entry.id, optimistic);
    try {
      const updated = await updateMealPlanEntry(entry.id, optimistic);
      patchMealEntryLocally(entry.id, updated);
      setMessage(`Swapped in ${option.recipe.title}.`);
      await loadMeals(selectedPlanId, selectedGroceryListId, option.recipe.id, { showError: false });
    } catch (caught) {
      patchMealEntryLocally(entry.id, previous);
      setError(friendlyErrorMessage(caught, "Unable to swap meal"));
    }
  }

  function togglePrepRecipe(recipeId: number, checked: boolean) {
    const nextIds = checked ? Array.from(new Set([...prepRecipeIds, recipeId])) : prepRecipeIds.filter((id) => id !== recipeId);
    setMealPrepForm({ ...mealPrepForm, recipes_to_prep: JSON.stringify(nextIds) });
  }

  async function removeMealEntry(entryId: number) {
    const confirmed = await confirm({
      title: "Remove meal from plan?",
      description: "This only removes the plan entry. The recipe stays in your library.",
      confirmLabel: "Remove meal",
      destructive: true,
    });
    if (!confirmed) return;
    setIsSaving(true);
    try {
      await deleteMealPlanEntry(entryId);
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to remove meal"));
    } finally {
      setIsSaving(false);
    }
  }

  async function generateListFromPlan() {
    if (!selectedPlanId) return;
    setIsSaving(true);
    try {
      const list = await generateGroceryList({ meal_plan_id: selectedPlanId, remove_pantry_items: removePantryItems });
      await loadMeals(selectedPlanId, list.id, selectedRecipeId);
      setView("grocery");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to generate grocery list"));
    } finally {
      setIsSaving(false);
    }
  }

  async function openPlanGroceryList(planId: number) {
    setIsSaving(true);
    setError(null);
    try {
      setPlanGroceryList(await getPlanGroceryList(planId));
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to build grocery list"));
    } finally {
      setIsSaving(false);
    }
  }

  async function copyPlanGroceryList(planId: number) {
    try {
      const result = await exportPlanGroceryList(planId);
      setCopiedText(result.text);
      await navigator.clipboard?.writeText(result.text);
      setMessage("Grocery checklist copied.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to copy grocery list"));
    }
  }

  async function saveGroceryItem(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedGroceryListId || !groceryItemForm.ingredient_name.trim()) return;
    setIsSaving(true);
    try {
      await createGroceryListItem(selectedGroceryListId, { ...groceryItemForm, grocery_list_id: selectedGroceryListId });
      setGroceryItemForm({ ...initialGroceryItem, grocery_list_id: selectedGroceryListId });
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to add grocery item"));
    } finally {
      setIsSaving(false);
    }
  }

  async function patchGroceryItem(itemId: number, update: Partial<GroceryListItem>) {
    setIsSaving(true);
    try {
      await updateGroceryListItem(itemId, update);
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to update grocery item"));
    } finally {
      setIsSaving(false);
    }
  }

  async function removeGroceryItem(itemId: number) {
    const confirmed = await confirm({
      title: "Remove grocery item?",
      description: "This removes the item from the current list. It does not change the source recipe or pantry item.",
      confirmLabel: "Remove item",
      destructive: true,
    });
    if (!confirmed) return;
    setIsSaving(true);
    try {
      await deleteGroceryListItem(itemId);
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to remove grocery item"));
    } finally {
      setIsSaving(false);
    }
  }

  async function copySelectedGroceryList() {
    if (!selectedGroceryListId) return;
    try {
      const result = await copyGroceryListText(selectedGroceryListId);
      setCopiedText(result.text);
      await navigator.clipboard?.writeText(result.text);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to copy grocery list"));
    }
  }

  async function completeSelectedGroceryList() {
    if (!selectedGroceryListId) return;
    setIsSaving(true);
    try {
      await markGroceryListCompleted(selectedGroceryListId);
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to complete grocery list"));
    } finally {
      setIsSaving(false);
    }
  }

  async function addLowStockToSelectedList() {
    if (!selectedGroceryListId) return;
    setIsSaving(true);
    try {
      await addPantryStaplesToGroceryList(selectedGroceryListId);
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to add low-stock pantry items"));
    } finally {
      setIsSaving(false);
    }
  }

  async function addLowStockToNextList() {
    setIsSaving(true);
    try {
      await addLowStockPantryToNextGroceryList();
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId);
      setView("grocery");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to add low-stock pantry items"));
    } finally {
      setIsSaving(false);
    }
  }

  async function savePantry(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!pantryForm.name.trim()) return;
    setIsSaving(true);
    try {
      editingPantryId ? await updatePantryItem(editingPantryId, pantryForm) : await createPantryItem(pantryForm);
      setPantryForm(initialPantryItem);
      setEditingPantryId(null);
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to save pantry item"));
    } finally {
      setIsSaving(false);
    }
  }

  async function removePantry(pantryId: number) {
    const confirmed = await confirm({
      title: "Remove pantry item?",
      description: "This can be added again later, but the current pantry record will be deleted.",
      confirmLabel: "Remove item",
      destructive: true,
    });
    if (!confirmed) return;
    setIsSaving(true);
    try {
      await deletePantryItem(pantryId);
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to remove pantry item"));
    } finally {
      setIsSaving(false);
    }
  }

  async function resetPantryItems() {
    const confirmed = await confirm({
      title: "Reset pantry?",
      description: "This clears the tracked pantry list so you can start fresh. It does not delete recipes, meal plans, grocery lists, or shopping history.",
      confirmLabel: "Reset pantry",
      destructive: true,
    });
    if (!confirmed) return;
    setIsSaving(true);
    try {
      await resetPantry();
      setPantryForm(initialPantryItem);
      setEditingPantryId(null);
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to reset pantry"));
    } finally {
      setIsSaving(false);
    }
  }

  async function saveStore(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!storeForm.name.trim()) return;
    setIsSaving(true);
    try {
      await createGroceryStore(storeForm);
      setStoreForm(initialStore);
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to save grocery store"));
    } finally {
      setIsSaving(false);
    }
  }

  async function saveShopping(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSaving(true);
    try {
      await createShoppingTrip(shoppingForm);
      setShoppingForm({ ...initialShoppingTrip, grocery_list_id: selectedGroceryListId });
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to save shopping trip"));
    } finally {
      setIsSaving(false);
    }
  }

  async function patchShopping(tripId: number, update: Partial<ShoppingTrip>) {
    setIsSaving(true);
    try {
      await updateShoppingTrip(tripId, update);
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to update shopping trip"));
    } finally {
      setIsSaving(false);
    }
  }

  async function requestShoppingSchedule(tripId: number) {
    setIsSaving(true);
    setError(null);
    setMessage(null);
    try {
      await createShoppingTripPlannerBlock(tripId);
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId);
      setMessage("Shopping is now on the Planner.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to place shopping on the Planner"));
    } finally {
      setIsSaving(false);
    }
  }

  async function saveMealPrep(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSaving(true);
    try {
      await createMealPrepSession(mealPrepForm);
      setMealPrepForm({ ...initialMealPrep, meal_plan_id: selectedPlanId });
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to save meal prep session"));
    } finally {
      setIsSaving(false);
    }
  }

  async function patchMealPrep(sessionId: number, update: Partial<MealPrepSession>) {
    setIsSaving(true);
    try {
      await updateMealPrepSession(sessionId, update);
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to update meal prep"));
    } finally {
      setIsSaving(false);
    }
  }

  async function requestPrepSchedule(sessionId: number) {
    setIsSaving(true);
    setError(null);
    setMessage(null);
    try {
      await createMealPrepPlannerBlock(sessionId);
      await loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId);
      setMessage("Meal prep is now on the Planner.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to place meal prep on the Planner"));
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <section className="grid gap-6">
      {confirmationDialog}
      <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <h2 className="text-xl font-semibold">Meals</h2>
            <p className="mt-1 text-sm text-stone-500">Recipes, weekly meal plans, groceries, pantry, shopping, and prep.</p>
          </div>
          <form onSubmit={runRecipeImport} className="flex flex-col gap-2 sm:flex-row sm:items-center">
            <label className="sr-only" htmlFor="recipe-import-shortcut-url">
              Recipe URL
            </label>
            <input
              id="recipe-import-shortcut-url"
              className={`${inputClass} min-w-0 sm:w-80`}
              value={importUrl}
              onChange={(event) => setImportUrl(event.target.value)}
              placeholder="Import recipe URL"
            />
            <button type="submit" className={buttonClass} disabled={isSaving}>
              {isSaving ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <Plus className="h-4 w-4" aria-hidden="true" />}
              {importProgress?.operation === "single-url" && importProgress.state === "running" ? "Importing" : "Import"}
            </button>
            <button
              type="button"
              className={secondaryButtonClass}
              onClick={() => {
                setShowBulkUrlPanel(true);
                setView("imports");
              }}
            >
              Bulk import URLs
            </button>
            <button type="button" className={secondaryButtonClass} onClick={() => void requestAiImportSuggestions()} disabled={isSaving}>
              AI suggestions
            </button>
          </form>
        </div>

        <nav className="mt-5 flex flex-wrap gap-2">
          {[
            ["dashboard", "Dashboard"],
            ["recipes", "Recipes"],
            ["plan", "Meal Plan"],
            ["grocery", "Grocery List"],
            ["pantry", "Pantry"],
            ["shopping", "Shopping"],
            ["imports", "Recipe Imports"],
            ["prep", "Meal Prep"],
          ].map(([value, label]) => (
            <button
              key={value}
              type="button"
              className={`rounded-md px-3 py-2 text-sm font-semibold transition ${
                view === value ? "bg-cyan-800 text-white" : "border border-stone-300 bg-white text-slate-700 hover:border-cyan-700 hover:text-cyan-800"
              }`}
              onClick={() => setView(value as MealsView)}
            >
              {label}
            </button>
          ))}
        </nav>
      </section>

      {error ? (
        <ErrorState
          title="Meals could not finish that"
          message={error}
          actions={
            <>
              <RetryButton onRetry={() => void (view === "imports" ? loadRecipeImportData({ showError: true }) : loadMeals(undefined, undefined, undefined, { showError: true }))} isLoading={isLoading} />
              <button type="button" className="rounded-md border border-rose-300 bg-white px-3 py-2 text-sm font-semibold text-rose-800 hover:border-rose-500" onClick={() => setError(null)}>
                Dismiss
              </button>
            </>
          }
        />
      ) : null}
      {message && !error ? (
        <div className="inline-flex w-fit rounded-md border border-emerald-100 bg-emerald-50 px-3 py-2 text-sm font-medium text-emerald-900" role="status" aria-live="polite">
          {message}
        </div>
      ) : null}

      {recipes.length < 15 ? (
        <section className="rounded-lg border border-cyan-100 bg-cyan-50 p-4 text-sm text-cyan-950">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h3 className="text-base font-semibold text-slate-950">Bootstrap your recipe library</h3>
              <p className="mt-1 text-cyan-900">Answer four quick preferences and import a balanced starter set across breakfast, lunch, dinner, and snacks.</p>
            </div>
            <button type="button" className={buttonClass} onClick={openBootstrapModal}>
              <Soup className="h-4 w-4" aria-hidden="true" />
              Bootstrap recipes
            </button>
          </div>
        </section>
      ) : null}

      {view === "dashboard" ? (
        <section className="grid gap-6">
          <div className="flex flex-col gap-3 rounded-lg border border-cyan-100 bg-cyan-50 p-4 text-sm text-cyan-950 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h3 className="text-base font-semibold text-slate-950">Need to add one by hand?</h3>
              <p className="mt-1 text-cyan-900">Paste ingredients and steps into a fast manual recipe form when a site import is blocked or you are working from a cookbook.</p>
            </div>
            <button type="button" className={buttonClass} onClick={() => startManualRecipeCreate()}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              Add recipe
            </button>
          </div>

          <div className="rounded-lg border border-emerald-100 bg-emerald-50 p-4 text-sm text-emerald-950">
            <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
              <div>
                <h3 className="text-base font-semibold text-slate-950">Set up this week's nutrition</h3>
                <p className="mt-1 text-emerald-900">One run creates the meal plan, grocery list, shopping trip, meal prep session, and Planner blocks.</p>
              </div>
              <button type="button" className={buttonClass} onClick={() => setShowNutritionAutopilot((current) => !current)}>
                {showNutritionAutopilot ? "Hide setup" : "Set up this week's nutrition"}
              </button>
            </div>
            {showNutritionAutopilot ? (
              <form onSubmit={runNutritionAutopilot} className="mt-4 grid gap-3 rounded-lg border border-emerald-100 bg-white p-3">
                <div className="grid gap-3 md:grid-cols-2">
                  <FormField id="nutrition-autopilot-week" label="Week start" helperText="The Monday of the week to plan.">
                    <input
                      id="nutrition-autopilot-week"
                      className={inputClass}
                      type="date"
                      value={nutritionAutopilotForm.week_start_date}
                      onChange={(event) => setNutritionAutopilotForm({ ...nutritionAutopilotForm, week_start_date: event.target.value })}
                    />
                  </FormField>
                  <FormField id="nutrition-autopilot-focus" label="Dietary focus" helperText="Weights recipe choice without hiding everything else.">
                    <select
                      id="nutrition-autopilot-focus"
                      className={inputClass}
                      value={nutritionAutopilotForm.dietary_focus ?? "balanced"}
                      onChange={(event) => setNutritionAutopilotForm({ ...nutritionAutopilotForm, dietary_focus: event.target.value as NutritionWeeklyAutopilotRequest["dietary_focus"] })}
                    >
                      <option value="balanced">Balanced</option>
                      <option value="high_protein">High protein</option>
                      <option value="low_carb">Low carb</option>
                      <option value="general">General</option>
                    </select>
                  </FormField>
                  <FormField id="nutrition-autopilot-shopping-day" label="Shopping day" helperText="Autopilot will request a Planner block for this day.">
                    <select
                      id="nutrition-autopilot-shopping-day"
                      className={inputClass}
                      value={nutritionAutopilotForm.shopping_day_of_week ?? 6}
                      onChange={(event) => setNutritionAutopilotForm({ ...nutritionAutopilotForm, shopping_day_of_week: Number(event.target.value) })}
                    >
                      {weekdayOptions.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                  </FormField>
                  <FormField id="nutrition-autopilot-prep-day" label="Meal prep day" helperText="Autopilot will request a Planner block for this day.">
                    <select
                      id="nutrition-autopilot-prep-day"
                      className={inputClass}
                      value={nutritionAutopilotForm.prep_day_of_week ?? 6}
                      onChange={(event) => setNutritionAutopilotForm({ ...nutritionAutopilotForm, prep_day_of_week: Number(event.target.value) })}
                    >
                      {weekdayOptions.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                  </FormField>
                </div>
                <Checkbox label="Plan seven dinners instead of five dinners plus leftover nights" checked={Boolean(nutritionAutopilotForm.dinners_only)} onChange={(checked) => setNutritionAutopilotForm({ ...nutritionAutopilotForm, dinners_only: checked })} />
                <div className="grid gap-2 rounded-lg border border-stone-200 bg-stone-50 p-3">
                  <Checkbox label="Include breakfasts" checked={nutritionAutopilotForm.include_breakfasts ?? true} onChange={(checked) => setNutritionAutopilotForm({ ...nutritionAutopilotForm, include_breakfasts: checked })} />
                  <Checkbox label="Include lunches" checked={nutritionAutopilotForm.include_lunches ?? true} onChange={(checked) => setNutritionAutopilotForm({ ...nutritionAutopilotForm, include_lunches: checked })} />
                </div>
                <button type="submit" className={buttonClass} disabled={isSaving}>
                  {isSaving ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <ShoppingBasket className="h-4 w-4" aria-hidden="true" />}
                  Set up week
                </button>
              </form>
            ) : null}
            {nutritionAutopilotResult ? (
              <div className="mt-4 rounded-lg border border-emerald-100 bg-white p-3">
                <p className="font-semibold text-slate-950">
                  {nutritionAutopilotResult.setup_status === "created" ? "Nutrition week created." : "Nutrition week updated."}
                </p>
                <p className="mt-1 text-emerald-900">
                  Meal plan ready. Grocery list created. Shopping {compactDate(nutritionAutopilotResult.shopping_trip.planned_date)}. Prep {compactDate(nutritionAutopilotResult.meal_prep_session.planned_date)}. {nutritionAutopilotResult.scheduled_blocks.length} Planner block{nutritionAutopilotResult.scheduled_blocks.length === 1 ? "" : "s"} placed.
                </p>
                {nutritionAutopilotResult.warnings.length ? (
                  <ul className="mt-2 grid gap-1 text-amber-900">
                    {nutritionAutopilotResult.warnings.map((warning) => (
                      <li key={warning}>- {warning}</li>
                    ))}
                  </ul>
                ) : null}
                <div className="mt-3 flex flex-wrap gap-2">
                  <button type="button" className={secondaryButtonClass} onClick={() => { setView("plan"); void selectPlan(nutritionAutopilotResult.meal_plan.id); }}>
                    Open meal plan
                  </button>
                  <button type="button" className={secondaryButtonClass} onClick={() => { setView("grocery"); void selectGroceryList(nutritionAutopilotResult.grocery_list.id); }}>
                    Open grocery list
                  </button>
                  <button type="button" className={secondaryButtonClass} onClick={() => setView("shopping")}>
                    Open shopping
                  </button>
                  <button type="button" className={secondaryButtonClass} onClick={() => setView("prep")}>
                    Open prep
                  </button>
                </div>
              </div>
            ) : null}
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
            <MetricCard label="Planned today" value={String(dashboard?.todays_meals.length ?? 0)} />
            <MetricCard label="Upcoming meals" value={String(dashboard?.upcoming_planned_meals.length ?? 0)} />
            <MetricCard label="Grocery list" value={dashboard?.grocery_list_status ?? "none"} />
            <MetricCard label="Low stock" value={String(dashboard?.pantry_low_stock_count ?? 0)} />
            <MetricCard label="Shopping" value={dashboard?.shopping_trip_status ?? "none"} />
            <MetricCard label="Meal prep" value={dashboard?.meal_prep_status ?? "none"} />
          </div>

          <ModuleInsightsPanel sourceModule="meals" title="Meal Planning Insights" />

          <div className="grid gap-6 lg:grid-cols-2">
            <Panel title="Today's Meals">
              <MealEntryList
                entries={dashboard?.todays_meals ?? []}
                recipeName={recipeName}
                empty="No meals planned today."
                onRate={rateEntry}
                openSwapEntryId={openSwapEntryId}
                swapOptions={swapOptions}
                onOpenSwap={openMealSwap}
                onSwap={swapMealEntry}
                onStatus={(entry, status) =>
                  status === "cooked"
                    ? markMealPlanEntryMade(entry.id).then(() => loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId))
                    : status === "skipped"
                      ? markMealPlanEntrySkipped(entry.id).then(() => loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId))
                      : patchMealEntry(entry.id, { status })
                }
              />
            </Panel>
            <Panel title="This Week's Meal Plan">
              <SimpleList
                empty="No active meal plan yet."
                rows={(dashboard?.upcoming_planned_meals ?? []).slice(0, 6).map((entry) => ({
                  key: String(entry.id),
                  title: `${compactDate(entry.date)} - ${entry.meal_slot.replace("_", " ")}`,
                  meta: `${recipeName(entry.recipe_id)} - ${entry.servings_planned} serving${entry.servings_planned === 1 ? "" : "s"} - ${entry.status}`,
                  actionLabel: "Open meal plan",
                  action: () => {
                    setView("plan");
                    if (entry.meal_plan_id) void selectPlan(entry.meal_plan_id);
                  },
                  secondaryActionLabel: "Grocery list",
                  secondaryAction: () => {
                    if (entry.meal_plan_id) void openPlanGroceryList(entry.meal_plan_id);
                  },
                }))}
              />
            </Panel>
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <Panel title="Favorite Recipes">
              <SimpleList
                empty="No favorites yet."
                rows={(dashboard?.favorite_recipes ?? []).map((recipe) => ({
                  key: String(recipe.id),
                  title: recipe.title,
                  meta: `${recipe.meal_type} - ${recipe.total_minutes ?? "?"} min - ${recipe.protein_grams ?? 0}g protein`,
                  actionLabel: "Open recipe",
                  action: () => {
                    setView("recipes");
                    void selectRecipe(recipe.id);
                  },
                }))}
              />
            </Panel>
            <Panel title="Recent Imports">
              <SimpleList
                empty="No recipe imports yet."
                rows={(dashboard?.recent_recipe_imports ?? []).map((run) => ({
                  key: String(run.id),
                  title: run.extracted_title ?? run.source_url,
                  meta: `${run.status} - ${run.detected_site_name ?? "unknown site"}`,
                  actionLabel: "Review",
                  action: () => {
                    setView("imports");
                    void inspectImport(run.id);
                  },
                }))}
              />
            </Panel>
            <Panel title="Recipe Ideas">
              <div className="grid gap-3">
                <button type="button" className={secondaryButtonClass} onClick={runRecipeRecommendations} disabled={isSaving}>
                  Generate recipe suggestions
                </button>
                <SimpleList
                  empty="No suggestions generated yet."
                  rows={recommendations.slice(0, 5).map((recommendation) => {
                    const recipe = recipes.find((item) => item.id === recommendation.recipe_id);
                    const reasons = recommendation.reason_json ? JSON.parse(recommendation.reason_json) : null;
                    return {
                      key: String(recommendation.id),
                      title: recipe?.title ?? `Recipe ${recommendation.recipe_id}`,
                      meta: `${Math.round(recommendation.recommendation_score)} score${reasons?.positive?.length ? ` - ${reasons.positive.slice(0, 2).join(", ")}` : ""}`,
                      actionLabel: recommendation.status === "planned" ? undefined : "Add to plan",
                      action: recommendation.status === "planned" ? undefined : () => void addRecommendationToPlan(recommendation.id),
                      secondaryActionLabel: "Open recipe",
                      secondaryAction: () => {
                        setView("recipes");
                        void selectRecipe(recommendation.recipe_id);
                      },
                      tertiaryActionLabel: "Dismiss",
                      tertiaryAction: () => dismissRecipeRecommendation(recommendation.id).then(() => loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId)),
                    };
                  })}
                />
              </div>
            </Panel>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <Panel title="Needs Review">
              <SimpleList
                empty="No meal items need review."
                rows={(dashboard?.review_items ?? []).map((item) => ({
                  key: String(item.id),
                  title: item.title,
                  meta: `${item.severity} - ${item.description ?? "review item"}`,
                }))}
              />
            </Panel>
            <Panel title="Schedule Requests">
              <SimpleList
                empty="No meal schedule requests."
                rows={(dashboard?.schedule_requests ?? []).map((request) => ({
                  key: String(request.id),
                  title: request.title,
                  meta: `${request.status} - ${request.estimated_minutes} min - ${request.preferred_time_of_day ?? "any time"}`,
                }))}
              />
            </Panel>
          </div>
        </section>
      ) : null}

      {view === "recipes" ? (
        <section className="grid gap-6 xl:grid-cols-[420px_1fr]">
          <Panel title={editingRecipeId ? "Edit Recipe" : "Add Recipe Manually"}>
            {!editingRecipeId ? (
              <p className="mb-4 text-sm leading-6 text-stone-600">
                Fast fallback for blocked imports, cookbook recipes, and quick ideas. Defaults are prefilled so you can paste the useful parts and move on.
              </p>
            ) : null}
            <form onSubmit={saveRecipe} className="grid gap-3">
              <FormField id="meal-recipe-title" label="Recipe title" required>
                <input id="meal-recipe-title" className={inputClass} placeholder="Example: Turkey chili" value={recipeForm.title} onChange={(event) => setRecipeForm({ ...recipeForm, title: event.target.value })} />
              </FormField>
              <FormField id="meal-recipe-description" label="Description" optional helperText="A short note about why this recipe is useful.">
                <textarea id="meal-recipe-description" className={inputClass} placeholder="Example: freezer-friendly weeknight dinner" value={recipeForm.description ?? ""} onChange={(event) => setRecipeForm({ ...recipeForm, description: event.target.value })} />
              </FormField>
              <div className="grid gap-3 sm:grid-cols-2">
                <FormField id="meal-recipe-servings" label="Servings">
                  <input id="meal-recipe-servings" className={inputClass} type="number" step="0.5" value={recipeForm.servings} onChange={(event) => setRecipeForm({ ...recipeForm, servings: toNumber(event.target.value, 1) })} />
                </FormField>
                <FormField id="meal-recipe-type" label="Meal type">
                  <Select id="meal-recipe-type" value={recipeForm.meal_type} onChange={(value) => setRecipeForm({ ...recipeForm, meal_type: value })} options={mealTypes} />
                </FormField>
                <FormField id="meal-recipe-difficulty" label="Difficulty">
                  <Select id="meal-recipe-difficulty" value={recipeForm.difficulty} onChange={(value) => setRecipeForm({ ...recipeForm, difficulty: value })} options={difficultyOptions} />
                </FormField>
                <FormField id="meal-recipe-cuisine" label="Cuisine" optional>
                  <input id="meal-recipe-cuisine" className={inputClass} placeholder="Example: Mexican" value={recipeForm.cuisine ?? ""} onChange={(event) => setRecipeForm({ ...recipeForm, cuisine: event.target.value })} />
                </FormField>
              </div>
              <div className="grid gap-3 sm:grid-cols-3">
                <NumberInput label="Prep min" value={recipeForm.prep_minutes} onChange={(value) => setRecipeForm({ ...recipeForm, prep_minutes: value })} />
                <NumberInput label="Cook min" value={recipeForm.cook_minutes} onChange={(value) => setRecipeForm({ ...recipeForm, cook_minutes: value })} />
                <NumberInput label="Total min" value={recipeForm.total_minutes} onChange={(value) => setRecipeForm({ ...recipeForm, total_minutes: value })} />
              </div>
              <div className="grid gap-3 sm:grid-cols-3">
                <NumberInput label="Calories" value={recipeForm.calories_per_serving} onChange={(value) => setRecipeForm({ ...recipeForm, calories_per_serving: value })} />
                <NumberInput label="Protein g" value={recipeForm.protein_grams} onChange={(value) => setRecipeForm({ ...recipeForm, protein_grams: value })} />
                <NumberInput label="Fiber g" value={recipeForm.fiber_grams} onChange={(value) => setRecipeForm({ ...recipeForm, fiber_grams: value })} />
              </div>
              <div className="grid gap-3 sm:grid-cols-3">
                <NumberInput label="Carbs g" value={recipeForm.carbs_grams} onChange={(value) => setRecipeForm({ ...recipeForm, carbs_grams: value })} />
                <NumberInput label="Fat g" value={recipeForm.fat_grams} onChange={(value) => setRecipeForm({ ...recipeForm, fat_grams: value })} />
                <NumberInput label="Sodium mg" value={recipeForm.sodium_mg} onChange={(value) => setRecipeForm({ ...recipeForm, sodium_mg: value })} />
              </div>
              <FormField id="meal-recipe-source-url" label="Source URL" optional helperText="Stored for attribution and duplicate detection.">
                <input id="meal-recipe-source-url" aria-describedby={fieldDescribedBy("meal-recipe-source-url", "Stored for attribution and duplicate detection.")} className={inputClass} placeholder="https://example.com/recipe" value={recipeForm.source_url ?? ""} onChange={(event) => setRecipeForm({ ...recipeForm, source_url: event.target.value })} />
              </FormField>
              <FormField id="meal-recipe-image-url" label="Image URL" optional helperText="Imported automatically from recipe metadata when the source provides one.">
                <input id="meal-recipe-image-url" aria-describedby={fieldDescribedBy("meal-recipe-image-url", "Imported automatically from recipe metadata when the source provides one.")} className={inputClass} placeholder="https://example.com/recipe-photo.jpg" value={recipeForm.image_url ?? ""} onChange={(event) => setRecipeForm({ ...recipeForm, image_url: event.target.value })} />
              </FormField>
              {!editingRecipeId ? (
                <>
                  <FormField id="meal-recipe-ingredients" label="Ingredients" helperText="Enter one ingredient per line so grocery lists can use them.">
                    <textarea id="meal-recipe-ingredients" className={`${inputClass} min-h-28`} placeholder="Example: 1 can black beans" value={ingredientLines} onChange={(event) => setIngredientLines(event.target.value)} />
                  </FormField>
                  <FormField id="meal-recipe-instructions" label="Instructions" helperText="Enter one step per line.">
                    <textarea id="meal-recipe-instructions" className={`${inputClass} min-h-28`} placeholder="Example: Simmer for 20 minutes" value={instructionLines} onChange={(event) => setInstructionLines(event.target.value)} />
                  </FormField>
                  <FormField id="meal-recipe-tags" label="Recipe tags" optional helperText="Pick existing tags now, or create simple custom tags with the recipe.">
                    <div id="meal-recipe-tags" className="grid gap-3 rounded-md border border-stone-200 bg-stone-50 p-3" aria-describedby={fieldDescribedBy("meal-recipe-tags", "Pick existing tags now, or create simple custom tags with the recipe.")}>
                      {tags.length ? (
                        <div className="flex flex-wrap gap-2">
                          {tags.map((tag) => (
                            <label key={tag.id} className="inline-flex min-h-10 items-center gap-2 rounded-full border border-stone-200 bg-white px-3 py-2 text-sm font-medium text-slate-700">
                              <input
                                type="checkbox"
                                className="h-4 w-4 rounded border-stone-300 text-cyan-800 focus:ring-cyan-700"
                                checked={recipeTagIds.includes(tag.id)}
                                onChange={(event) => toggleRecipeCreateTag(tag.id, event.target.checked)}
                              />
                              {tag.name}
                            </label>
                          ))}
                        </div>
                      ) : (
                        <p className="text-sm text-stone-500">No saved tags yet. Add a couple below and they will be created with this recipe.</p>
                      )}
                      <textarea
                        className={`${inputClass} min-h-20 bg-white`}
                        aria-label="New recipe tags"
                        placeholder="New tags, separated by commas or lines. Example: freezer, high protein"
                        value={recipeNewTagNames}
                        onChange={(event) => setRecipeNewTagNames(event.target.value)}
                      />
                    </div>
                  </FormField>
                </>
              ) : null}
              <Checkbox label="Favorite" checked={recipeForm.favorite} onChange={(checked) => setRecipeForm({ ...recipeForm, favorite: checked })} />
              <div className="flex flex-wrap gap-2">
                <SaveButton isSaving={isSaving} label={editingRecipeId ? "Save recipe" : "Create recipe"} />
                {editingRecipeId ? (
                  <button
                    type="button"
                    className={secondaryButtonClass}
                    onClick={() => {
                      setEditingRecipeId(null);
                      setRecipeForm(initialRecipe);
                      setRecipeTagIds([]);
                      setRecipeNewTagNames("");
                    }}
                  >
                    Cancel
                  </button>
                ) : null}
              </div>
            </form>

            <form onSubmit={saveTag} className="mt-6 grid gap-3 border-t border-stone-200 pt-5">
              <h4 className="font-semibold text-slate-900">Tags</h4>
              <input className={inputClass} placeholder="Tag name" value={tagForm.name} onChange={(event) => setTagForm({ ...tagForm, name: event.target.value })} />
              <Select value={tagForm.tag_type} onChange={(value) => setTagForm({ ...tagForm, tag_type: value })} options={["diet", "cuisine", "goal", "prep_style", "custom"]} />
              <button type="submit" className={secondaryButtonClass} disabled={isSaving}>
                Add tag
              </button>
            </form>
          </Panel>

          <section className="grid gap-6">
            <Panel title="Recipes">
              {possibleDuplicates.length > 0 ? (
                <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <h3 className="font-semibold text-slate-900">Possible duplicates</h3>
                      <p className="mt-1">
                        {possibleDuplicates.length} recipe pair{possibleDuplicates.length === 1 ? "" : "s"} look similar. Review them when you have a minute so meal plans stay tidy.
                      </p>
                    </div>
                    <button type="button" className={secondaryButtonClass} onClick={() => setShowDuplicateReview((current) => !current)}>
                      {showDuplicateReview ? "Hide pairs" : "Review pairs"}
                    </button>
                  </div>
                  {showDuplicateReview ? (
                    <div className="mt-4 grid gap-3">
                      {possibleDuplicates.map((pair) => (
                        <article key={pair.id} className="rounded-lg border border-amber-200 bg-white p-3">
                          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                            <p className="text-sm font-semibold text-slate-900">{Math.round(pair.similarity_score * 100)}% title match</p>
                            <div className="flex flex-wrap gap-2">
                              <button type="button" className={secondaryButtonClass} disabled={isSaving} onClick={() => void markPossibleDuplicateDistinct(pair)}>
                                Confirm distinct
                              </button>
                              <button type="button" className={buttonClass} disabled={isSaving} onClick={() => void confirmPossibleDuplicate(pair)}>
                                Confirm duplicate
                              </button>
                            </div>
                          </div>
                          <div className="grid gap-3 md:grid-cols-2">
                            <DuplicateRecipeCard label="Keep" recipe={pair.recipe} />
                            <DuplicateRecipeCard label="Candidate" recipe={pair.candidate_recipe} />
                          </div>
                        </article>
                      ))}
                    </div>
                  ) : null}
                </div>
              ) : null}
              <div className="mb-4 grid gap-3 md:grid-cols-4">
                <input className={inputClass} placeholder="Search recipes" value={recipeFilters.search} onChange={(event) => setRecipeFilters({ ...recipeFilters, search: event.target.value })} />
                <select className={inputClass} value={recipeFilters.mealType} onChange={(event) => setRecipeFilters({ ...recipeFilters, mealType: event.target.value })}>
                  <option value="">All meal types</option>
                  {mealTypes.map((type) => (
                    <option key={type} value={type}>
                      {type.replace("_", " ")}
                    </option>
                  ))}
                </select>
                <select className={inputClass} value={recipeFilters.tagId} onChange={(event) => setRecipeFilters({ ...recipeFilters, tagId: event.target.value })}>
                  <option value="">All tags</option>
                  {tags.map((tag) => (
                    <option key={tag.id} value={tag.id}>
                      {tag.name}
                    </option>
                  ))}
                </select>
                <input className={inputClass} type="number" placeholder="Max minutes" value={recipeFilters.maxTime} onChange={(event) => setRecipeFilters({ ...recipeFilters, maxTime: event.target.value })} />
              </div>
              <div className="mb-4 flex flex-wrap gap-3">
                <Checkbox label="High protein" checked={recipeFilters.highProtein} onChange={(checked) => setRecipeFilters({ ...recipeFilters, highProtein: checked })} />
                <Checkbox label="High fiber" checked={recipeFilters.highFiber} onChange={(checked) => setRecipeFilters({ ...recipeFilters, highFiber: checked })} />
                <Checkbox label="Quick meals" checked={recipeFilters.quick} onChange={(checked) => setRecipeFilters({ ...recipeFilters, quick: checked })} />
                <Checkbox label="Favorites" checked={recipeFilters.favorites} onChange={(checked) => setRecipeFilters({ ...recipeFilters, favorites: checked })} />
              </div>
              <div className="mb-4 flex flex-col gap-2 rounded-lg border border-stone-200 bg-white p-3 text-sm text-stone-600 sm:flex-row sm:items-center sm:justify-between">
                <p>
                  {missingRecipeImageCount} active recipe{missingRecipeImageCount === 1 ? "" : "s"} missing image{missingRecipeImageCount === 1 ? "" : "s"}. Batch generation is capped at 25 at a time.
                </p>
                <button type="button" className={secondaryButtonClass} disabled={isGeneratingMissingRecipeImages || missingRecipeImageCount === 0} onClick={() => void generateAllMissingRecipeImages()}>
                  {isGeneratingMissingRecipeImages ? "Generating..." : "Generate all missing"}
                </button>
              </div>
              {filteredRecipes.length === 0 ? (
                <p className="text-sm text-stone-500">No recipes match these filters.</p>
              ) : (
                <div className="grid gap-3 md:grid-cols-2">
                  {filteredRecipes.map((recipe) => (
                    <article key={recipe.id} className="overflow-hidden rounded-lg border border-stone-200 bg-stone-50">
                      <RecipeThumbnail src={recipe.image_url} title={recipe.title} className="h-40 w-full rounded-none" />
                      <div className="p-4">
                        <div className="flex items-start justify-between gap-3">
                          <div>
                            <h3 className="font-semibold text-slate-900">{recipe.title}</h3>
                            {recipeIsMissingInstructions(recipe.id) ? <div className="mt-2"><MissingInstructionsBadge /></div> : null}
                            <p className="mt-1 text-sm capitalize text-stone-500">
                              {recipe.meal_type.replace("_", " ")} - {recipe.total_minutes ?? "?"} min - {recipe.servings} servings
                            </p>
                          </div>
                          <button type="button" className={secondaryButtonClass} aria-label={recipe.favorite ? `Remove ${recipe.title} from favorites` : `Mark ${recipe.title} as favorite`} onClick={() => void toggleRecipeFavorite(recipe.id).then(() => loadMeals(selectedPlanId, selectedGroceryListId, recipe.id))}>
                            <Heart className={`h-4 w-4 ${recipe.favorite ? "fill-rose-500 text-rose-500" : ""}`} aria-hidden="true" />
                          </button>
                        </div>
                        <div className="mt-3 flex flex-wrap gap-2 text-xs">
                          <Pill>{recipe.protein_grams ?? 0}g protein</Pill>
                          <Pill>{recipe.fiber_grams ?? 0}g fiber</Pill>
                          <Pill>{recipe.calories_per_serving ?? "?"} cal</Pill>
                          <Pill>{recipe.user_status}</Pill>
                          {recipe.average_overall_rating ? <Pill>{recipe.average_overall_rating}/5</Pill> : null}
                          {recipe.do_not_suggest ? <Pill>do not suggest</Pill> : null}
                          {(recipeDetails[recipe.id]?.tags ?? []).slice(0, 3).map((tag) => (
                            <Pill key={tag.id}>{tag.name}</Pill>
                          ))}
                        </div>
                        <div className="mt-4 flex flex-wrap gap-2">
                          <button type="button" className={secondaryButtonClass} onClick={() => void selectRecipe(recipe.id)}>
                            Open
                          </button>
                          <button type="button" className={secondaryButtonClass} onClick={() => beginRecipeEdit(recipe)}>
                            Edit
                          </button>
                          {!recipe.image_url ? (
                            <button type="button" className={secondaryButtonClass} disabled={generatingRecipeImageIds.includes(recipe.id)} onClick={() => void generateImageForRecipe(recipe)}>
                              {generatingRecipeImageIds.includes(recipe.id) ? "Generating..." : "Generate image"}
                            </button>
                          ) : null}
                          <button type="button" className={secondaryButtonClass} onClick={() => markRecipeDoNotSuggest(recipe.id).then(() => loadMeals(selectedPlanId, selectedGroceryListId, recipe.id))}>
                            Do not suggest
                          </button>
                          <button
                            type="button"
                            className={secondaryButtonClass}
                            onClick={() => {
                              setEntryForm({ ...entryForm, recipe_id: recipe.id });
                              setView("plan");
                            }}
                          >
                            Add to plan
                          </button>
                        </div>
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </Panel>

            {selectedRecipe ? (
              <RecipeDetailPanel
                detail={selectedRecipe}
                tags={tags}
                tagToAdd={tagToAdd}
                ingredientDraft={ingredientEdit[selectedRecipe.recipe.id] ?? ""}
                instructionDraft={instructionEdit[selectedRecipe.recipe.id] ?? ""}
                onTagChange={setTagToAdd}
                onAddTag={() => attachTag(selectedRecipe.recipe.id)}
                onRemoveTag={(tagId) => detachTag(selectedRecipe.recipe.id, tagId)}
                onIngredientDraft={(value) => setIngredientEdit((current) => ({ ...current, [selectedRecipe.recipe.id]: value }))}
                onInstructionDraft={(value) => setInstructionEdit((current) => ({ ...current, [selectedRecipe.recipe.id]: value }))}
                onAddIngredient={() => saveIngredient(selectedRecipe.recipe.id)}
                onDeleteIngredient={(ingredientId) => void removeRecipeIngredient(ingredientId)}
                onUpdateIngredient={(ingredientId, ingredientName) => updateRecipeIngredient(ingredientId, { ingredient_name: ingredientName }).then(() => loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipe.recipe.id))}
                onAddInstruction={() => saveInstruction(selectedRecipe.recipe.id)}
                onDeleteInstruction={(instructionId) => void removeRecipeInstruction(instructionId)}
                onUpdateInstruction={(instructionId, instructionText) => updateRecipeInstruction(instructionId, { instruction_text: instructionText }).then(() => loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipe.recipe.id))}
                feedback={recipeFeedback[selectedRecipe.recipe.id] ?? []}
                feedbackDraft={feedbackDrafts[selectedRecipe.recipe.id] ?? { overall_rating: "", would_make_again: "maybe", notes: "" }}
                onFeedbackDraft={(draft) => setFeedbackDrafts((current) => ({ ...current, [selectedRecipe.recipe.id]: draft }))}
                onSaveFeedback={() => saveRecipeFeedback(selectedRecipe.recipe.id)}
                onMarkFavorite={() => markRecipeFavorite(selectedRecipe.recipe.id).then(() => loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipe.recipe.id))}
                onDoNotSuggest={() => markRecipeDoNotSuggest(selectedRecipe.recipe.id).then(() => loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipe.recipe.id))}
                onNeedsModification={() => markRecipeNeedsModification(selectedRecipe.recipe.id).then(() => loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipe.recipe.id))}
                onDeleteRecipe={() => void archiveSelectedRecipe()}
              />
            ) : null}
          </section>
        </section>
      ) : null}

      {view === "plan" ? (
        <section className="grid gap-6">
          <div className="grid gap-6 xl:grid-cols-3">
            <Panel title="Create Meal Plan">
              <form onSubmit={saveMealPlan} className="grid gap-3">
                <FormField id="meal-plan-week-start" label="Week start date" helperText="The week this meal plan belongs to.">
                  <input id="meal-plan-week-start" className={inputClass} type="date" value={planForm.week_start_date} onChange={(event) => setPlanForm({ ...planForm, week_start_date: event.target.value })} />
                </FormField>
                <FormField id="meal-plan-name" label="Plan name" helperText="Use a name you will recognize later.">
                  <input id="meal-plan-name" className={inputClass} value={planForm.name} onChange={(event) => setPlanForm({ ...planForm, name: event.target.value })} placeholder="Example: Weeknight dinners" />
                </FormField>
                <FormField id="meal-plan-status" label="Plan status" helperText="Draft plans can be edited before becoming the active week.">
                  <Select id="meal-plan-status" value={planForm.status} onChange={(value) => setPlanForm({ ...planForm, status: value })} options={["draft", "active", "completed", "archived"]} />
                </FormField>
                <FormField id="meal-plan-notes" label="Plan notes" optional helperText="Optional notes for constraints, leftovers, or prep ideas.">
                  <textarea id="meal-plan-notes" className={inputClass} placeholder="Example: keep Thursday quick" value={planForm.notes ?? ""} onChange={(event) => setPlanForm({ ...planForm, notes: event.target.value })} />
                </FormField>
                <SaveButton isSaving={isSaving} label="Create plan" />
              </form>
            </Panel>

            <Panel title="Generate Meal Plan">
              <div className="grid gap-3">
                <FormField id="meal-generator-week" label="Week start date" helperText="The generator fills this meal planning week.">
                  <input id="meal-generator-week" className={inputClass} type="date" value={generatorForm.week_start_date} onChange={(event) => setGeneratorForm({ ...generatorForm, week_start_date: event.target.value })} />
                </FormField>
                <div className="grid grid-cols-2 gap-3">
                  <NumberInput label="Breakfasts" value={generatorForm.breakfasts} onChange={(value) => setGeneratorForm({ ...generatorForm, breakfasts: value ?? 0 })} />
                  <NumberInput label="Lunches" value={generatorForm.lunches} onChange={(value) => setGeneratorForm({ ...generatorForm, lunches: value ?? 0 })} />
                  <NumberInput label="Dinners" value={generatorForm.dinners} onChange={(value) => setGeneratorForm({ ...generatorForm, dinners: value ?? 0 })} />
                  <NumberInput label="Snacks" value={generatorForm.snacks} onChange={(value) => setGeneratorForm({ ...generatorForm, snacks: value ?? 0 })} />
                </div>
                <FormField id="meal-generator-max-time" label="Max cooking minutes" optional helperText="Keeps suggestions within the time you want to spend cooking.">
                  <input id="meal-generator-max-time" className={inputClass} type="number" placeholder="Example: 35" value={generatorForm.max_cooking_time} onChange={(event) => setGeneratorForm({ ...generatorForm, max_cooking_time: event.target.value })} />
                </FormField>
                <Checkbox label="High protein" checked={generatorForm.high_protein} onChange={(checked) => setGeneratorForm({ ...generatorForm, high_protein: checked })} />
                <Checkbox label="Quick meals" checked={generatorForm.quick_meals} onChange={(checked) => setGeneratorForm({ ...generatorForm, quick_meals: checked })} />
                <Checkbox label="Meal prep friendly" checked={generatorForm.meal_prep_friendly} onChange={(checked) => setGeneratorForm({ ...generatorForm, meal_prep_friendly: checked })} />
                <Checkbox label="Vegetarian" checked={generatorForm.vegetarian} onChange={(checked) => setGeneratorForm({ ...generatorForm, vegetarian: checked })} />
                <button type="button" className={buttonClass} onClick={runMealPlanGenerator} disabled={isSaving}>
                  Generate Meal Plan
                </button>
              </div>
            </Panel>

            <Panel title="Add Meal">
              <form onSubmit={saveMealPlanEntry} className="grid gap-3">
                <select
                  className={inputClass}
                  value={selectedPlanId ?? ""}
                  onChange={(event) => {
                    const value = event.target.value;
                    if (value) {
                      void selectPlan(Number(value));
                    } else {
                      setSelectedPlanId(null);
                      setSelectedPlan(null);
                    }
                  }}
                >
                  <option value="">Choose plan</option>
                  {mealPlans.map((plan) => (
                    <option key={plan.id} value={plan.id}>
                      {plan.name} - {plan.week_start_date}
                    </option>
                  ))}
                </select>
                <select className={inputClass} value={entryForm.recipe_id || ""} onChange={(event) => setEntryForm({ ...entryForm, recipe_id: Number(event.target.value) })}>
                  <option value="">Choose recipe</option>
                  {recipes.map((recipe) => (
                    <option key={recipe.id} value={recipe.id}>
                      {recipe.title}{recipeIsMissingInstructions(recipe.id) ? " - missing instructions" : ""}
                    </option>
                  ))}
                </select>
                {entryForm.recipe_id && recipeIsMissingInstructions(entryForm.recipe_id) ? <MissingInstructionsBadge /> : null}
                <input className={inputClass} type="date" value={entryForm.date} onChange={(event) => setEntryForm({ ...entryForm, date: event.target.value })} />
                <Select value={entryForm.meal_slot} onChange={(value) => setEntryForm({ ...entryForm, meal_slot: value })} options={mealSlots} />
                <NumberInput label="Servings" value={entryForm.servings_planned} onChange={(value) => setEntryForm({ ...entryForm, servings_planned: value ?? 1 })} />
                <Checkbox label="Leftovers expected" checked={entryForm.leftovers_expected} onChange={(checked) => setEntryForm({ ...entryForm, leftovers_expected: checked })} />
                <SaveButton isSaving={isSaving} label="Add meal" />
              </form>
            </Panel>
          </div>

          <Panel title={selectedPlan ? selectedPlan.meal_plan.name : "Weekly Calendar"}>
            <div className="mb-4 flex flex-wrap gap-2">
              <button type="button" className={secondaryButtonClass} onClick={duplicateSelectedPlan} disabled={!selectedPlanId || isSaving}>
                Duplicate Last Week
              </button>
              <button type="button" className={buttonClass} onClick={generateListFromPlan} disabled={!selectedPlanId || isSaving}>
                <ShoppingBasket className="h-4 w-4" aria-hidden="true" />
                Generate Grocery List
              </button>
              <button type="button" className={secondaryButtonClass} onClick={() => selectedPlanId && void openPlanGroceryList(selectedPlanId)} disabled={!selectedPlanId || isSaving}>
                Grocery list
              </button>
              <Checkbox label="Remove pantry items" checked={removePantryItems} onChange={setRemovePantryItems} />
            </div>
            {selectedPlan ? (
              <section className="mb-4 rounded-lg border border-stone-200 bg-white p-3">
                <div className="flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <h3 className="text-sm font-semibold text-slate-950">Macros this week</h3>
                    <p className="text-xs text-stone-500">Totals are based on planned servings and recipe macro data.</p>
                  </div>
                  {!selectedPlan.weekly_macro_totals.targets_configured ? (
                    <a href="/settings" className="text-sm font-semibold text-cyan-800 underline underline-offset-2">
                      Set nutrition targets
                    </a>
                  ) : null}
                </div>
                {selectedPlan.weekly_macro_totals.targets_configured ? (
                  <div className="mt-3 grid gap-3 md:grid-cols-4">
                    {macroMetrics.map((metric) => {
                      const comparison = selectedPlan.weekly_macro_totals.vs_target[metric.key];
                      const percent = comparison?.percent_of_target ?? 0;
                      return (
                        <div key={metric.key} className="rounded-md border border-stone-200 bg-stone-50 p-3">
                          <div className="flex items-center justify-between gap-2 text-xs">
                            <span className="font-semibold text-slate-800">{metric.label}</span>
                            <span className="text-stone-500">{Math.round(percent)}%</span>
                          </div>
                          <div className="mt-2 h-2 rounded-full bg-stone-200">
                            <div className={`h-2 rounded-full ${macroBarColor(percent)}`} style={{ width: `${Math.min(100, Math.max(0, percent))}%` }} />
                          </div>
                          <p className="mt-2 text-xs text-stone-600">
                            {comparison ? `${formatMacroAmount(comparison.actual, metric.unit)} / ${formatMacroAmount(comparison.target, metric.unit)}` : "No target"}
                          </p>
                        </div>
                      );
                    })}
                  </div>
                ) : null}
              </section>
            ) : null}
            <div className="grid gap-4 xl:grid-cols-7">
              {weekDays.map((day) => (
                <article key={day} className="rounded-lg border border-stone-200 bg-stone-50 p-3">
                  <h3 className="mb-3 text-sm font-semibold text-slate-900">{compactDate(day)}</h3>
                  {selectedPlan?.daily_macros[day] ? (
                    <p className="mb-3 rounded-md bg-white px-2 py-1 text-[11px] font-medium text-stone-600">
                      {formatMacroAmount(selectedPlan.daily_macros[day].calories, "cal")} · P {Math.round(selectedPlan.daily_macros[day].protein_g)}g · C {Math.round(selectedPlan.daily_macros[day].carbs_g)}g · F {Math.round(selectedPlan.daily_macros[day].fat_g)}g
                    </p>
                  ) : null}
                  <div className="grid gap-2">
                    {mealSlots.map((slot) => {
                      const slotEntries = (entriesByDate[day] ?? []).filter((entry) => entry.meal_slot === slot);
                      return (
                        <div key={slot} className="rounded-md border border-stone-200 bg-white p-2">
                          <p className="mb-2 text-xs font-semibold capitalize text-stone-500">{slot.replace("_", " ")}</p>
                          {slotEntries.length === 0 ? <p className="text-xs text-stone-400">Open</p> : null}
                          {slotEntries.map((entry) => (
                            <div key={entry.id} className="mb-2 rounded-md bg-stone-50 p-2 text-sm last:mb-0">
                              <div className="flex flex-wrap items-center gap-2">
                                <p className="font-medium text-slate-900">{recipeName(entry.recipe_id)}</p>
                                {recipeIsMissingInstructions(entry.recipe_id) ? <MissingInstructionsBadge /> : null}
                              </div>
                              {entry.recipe_id == null && entry.notes ? <p className="mt-1 text-xs text-amber-700">{entry.notes}</p> : null}
                              <p className="mt-1 text-xs text-stone-500">{entry.status} - {entry.servings_planned} serving{entry.servings_planned === 1 ? "" : "s"}</p>
                              {entry.recipe_id != null ? (
                                <div className="mt-2 flex flex-wrap items-start gap-2">
                                  <MealRatingButtons entry={entry} onRate={rateEntry} />
                                  <MealSwapMenu
                                    entry={entry}
                                    isOpen={openSwapEntryId === entry.id}
                                    options={swapOptions[entry.id]}
                                    onToggle={openMealSwap}
                                    onSwap={swapMealEntry}
                                  />
                                </div>
                              ) : null}
                              <div className="mt-2 flex flex-wrap gap-1">
                                {(entry.recipe_id == null ? ["skipped", "moved"] : ["cooked", "skipped", "moved"]).map((status) => (
                                  <button
                                    key={status}
                                    type="button"
                                    className="rounded border border-stone-300 px-2 py-1 text-xs capitalize"
                                    onClick={() =>
                                      status === "cooked"
                                        ? markMealPlanEntryMade(entry.id).then(() => loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId))
                                        : status === "skipped"
                                          ? markMealPlanEntrySkipped(entry.id).then(() => loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId))
                                          : patchMealEntry(entry.id, { status })
                                    }
                                  >
                                    {status}
                                  </button>
                                ))}
                                <button type="button" className="rounded border border-stone-300 px-2 py-1 text-xs" onClick={() => removeMealEntry(entry.id)}>
                                  Remove
                                </button>
                              </div>
                            </div>
                          ))}
                        </div>
                      );
                    })}
                  </div>
                </article>
              ))}
            </div>
          </Panel>
        </section>
      ) : null}

      {view === "grocery" ? (
        <section className="grid gap-6 lg:grid-cols-[360px_1fr]">
          <Panel title="Grocery List Controls">
            <div className="grid gap-3">
              <select
                className={inputClass}
                value={selectedGroceryListId ?? ""}
                onChange={(event) => {
                  const value = event.target.value;
                  if (value) {
                    void selectGroceryList(Number(value));
                  } else {
                    setSelectedGroceryListId(null);
                    setSelectedGroceryList(null);
                  }
                }}
              >
                <option value="">Choose grocery list</option>
                {groceryLists.map((list) => (
                  <option key={list.id} value={list.id}>
                    {list.name} - {list.week_start_date}
                  </option>
                ))}
              </select>
              <button type="button" className={buttonClass} onClick={generateListFromPlan} disabled={!selectedPlanId || isSaving}>
                Generate From Meal Plan
              </button>
              <button type="button" className={secondaryButtonClass} onClick={addLowStockToSelectedList} disabled={!selectedGroceryListId || isSaving}>
                Add Low-Stock Items
              </button>
              <button type="button" className={secondaryButtonClass} onClick={copySelectedGroceryList} disabled={!selectedGroceryListId}>
                <Copy className="h-4 w-4" aria-hidden="true" />
                Copy as Text
              </button>
              <button type="button" className={secondaryButtonClass} onClick={completeSelectedGroceryList} disabled={!selectedGroceryListId || isSaving}>
                Mark Shopping Complete
              </button>
              {copiedText ? <textarea className={`${inputClass} min-h-36`} readOnly value={copiedText} /> : null}
            </div>
          </Panel>

          <section className="grid gap-6">
            <Panel title={selectedGroceryList ? selectedGroceryList.grocery_list.name : "Grocery List"}>
              <div className="sticky top-2 z-10 mb-4 rounded-lg border border-cyan-100 bg-white/95 p-3 shadow-sm backdrop-blur">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <p className="font-semibold text-slate-950">
                      {groceryProgress.checked}/{groceryProgress.total} checked
                    </p>
                    <div className="mt-2 h-2 overflow-hidden rounded-full bg-stone-100">
                      <div
                        className="h-full rounded-full bg-cyan-700"
                        style={{ width: groceryProgress.total ? `${Math.round((groceryProgress.checked / groceryProgress.total) * 100)}%` : "0%" }}
                      />
                    </div>
                  </div>
                  <button type="button" className={secondaryButtonClass} onClick={() => setHideCheckedGroceryItems((current) => !current)}>
                    {hideCheckedGroceryItems ? "Show checked" : "Hide checked"}
                  </button>
                </div>
              </div>
              <form onSubmit={saveGroceryItem} className="mb-5 grid gap-3 md:grid-cols-[2fr_1fr_1fr_auto] md:items-end">
                <FormField id="grocery-item-name" label="Grocery item" helperText="Add anything missing from the generated list.">
                  <input id="grocery-item-name" className={inputClass} placeholder="Example: sparkling water" value={groceryItemForm.ingredient_name} onChange={(event) => setGroceryItemForm({ ...groceryItemForm, ingredient_name: event.target.value })} />
                </FormField>
                <FormField id="grocery-item-quantity" label="Quantity" optional helperText="Leave blank if it is a one-off item.">
                  <input id="grocery-item-quantity" className={inputClass} type="number" step="0.01" placeholder="2" value={groceryItemForm.quantity ?? ""} onChange={(event) => setGroceryItemForm({ ...groceryItemForm, quantity: asNullableNumber(event.target.value) })} />
                </FormField>
                <FormField id="grocery-item-unit" label="Unit" optional helperText="Use the package or measure you will shop by.">
                  <input id="grocery-item-unit" className={inputClass} placeholder="bag" value={groceryItemForm.unit ?? ""} onChange={(event) => setGroceryItemForm({ ...groceryItemForm, unit: event.target.value })} />
                </FormField>
                <button type="submit" className={`${buttonClass} md:mb-7`} disabled={!selectedGroceryListId || isSaving}>
                  Add
                </button>
              </form>
              {Object.keys(groceryItemsByCategory).length === 0 ? (
                <p className="text-sm text-stone-500">No grocery items yet.</p>
              ) : (
                <div className="grid gap-5">
                  {Object.entries(groceryItemsByCategory).map(([category, items]) => (
                    <div key={category}>
                      <h3 className="mb-2 font-semibold text-slate-900">{category}</h3>
                      <div className="grid gap-2">
                        {items.map((item) => (
                          <div key={item.id} className="flex min-h-16 flex-col gap-3 rounded-md border border-stone-200 bg-stone-50 px-3 py-3 sm:flex-row sm:items-center sm:justify-between">
                            <label className="flex min-w-0 items-start gap-3 text-base">
                              <input type="checkbox" checked={item.checked} onChange={(event) => void patchGroceryItem(item.id, { checked: event.target.checked })} className="mt-0.5 h-6 w-6 rounded border-stone-300 text-cyan-800" />
                              <span className={item.checked ? "text-stone-400 line-through" : "text-slate-900"}>
                                <span className="font-medium">{item.ingredient_name}</span>
                                <span className="ml-2 text-stone-500">{maybePlural(item.quantity, item.unit)}</span>
                                {item.already_in_pantry ? <span className="ml-2 text-emerald-700">pantry</span> : null}
                              </span>
                            </label>
                            <button type="button" className={secondaryButtonClass} onClick={() => removeGroceryItem(item.id)}>
                              <Trash2 className="h-4 w-4" aria-hidden="true" />
                              Remove
                            </button>
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Panel>
          </section>
        </section>
      ) : null}

      {view === "pantry" ? (
        <section className="grid gap-6 lg:grid-cols-[360px_1fr]">
          <Panel title={editingPantryId ? "Edit Pantry Item" : "Add Pantry Item"}>
            <form onSubmit={savePantry} className="grid gap-3">
              <input className={inputClass} placeholder="Item name" value={pantryForm.name} onChange={(event) => setPantryForm({ ...pantryForm, name: event.target.value })} />
              <div className="grid grid-cols-2 gap-3">
                <input className={inputClass} type="number" step="0.01" placeholder="Quantity" value={pantryForm.quantity ?? ""} onChange={(event) => setPantryForm({ ...pantryForm, quantity: asNullableNumber(event.target.value) })} />
                <input className={inputClass} placeholder="Unit" value={pantryForm.unit ?? ""} onChange={(event) => setPantryForm({ ...pantryForm, unit: event.target.value })} />
              </div>
              <select className={inputClass} value={pantryForm.grocery_category} onChange={(event) => setPantryForm({ ...pantryForm, grocery_category: event.target.value })}>
                {categories.map((category) => (
                  <option key={category} value={category}>
                    {category}
                  </option>
                ))}
              </select>
              <input
                className={inputClass}
                type="date"
                value={pantryForm.expires_on ?? pantryForm.expiration_date ?? ""}
                onChange={(event) => setPantryForm({ ...pantryForm, expiration_date: event.target.value || null, expires_on: event.target.value || null })}
              />
              <input className={inputClass} type="number" step="0.01" placeholder="Low-stock threshold" value={pantryForm.low_stock_threshold ?? ""} onChange={(event) => setPantryForm({ ...pantryForm, low_stock_threshold: asNullableNumber(event.target.value) })} />
              <Checkbox label="Staple" checked={pantryForm.staple} onChange={(checked) => setPantryForm({ ...pantryForm, staple: checked })} />
              <SaveButton isSaving={isSaving} label={editingPantryId ? "Save pantry item" : "Add pantry item"} />
            </form>
            <div className="mt-4 rounded-md border border-rose-100 bg-rose-50 p-3">
              <p className="text-sm font-semibold text-rose-900">Pantry drifted?</p>
              <p className="mt-1 text-xs text-rose-800">Reset tracking when reality and the app no longer match. Your recipes and grocery history stay intact.</p>
              <button type="button" className="mt-3 rounded-md border border-rose-200 bg-white px-3 py-2 text-sm font-semibold text-rose-800" onClick={() => void resetPantryItems()}>
                Reset pantry
              </button>
            </div>
          </Panel>
          <Panel title="Pantry">
            {lowStock.length > 0 ? (
              <div className="mb-4 rounded-md border border-amber-200 bg-amber-50 p-3">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <p className="text-sm font-semibold text-amber-950">Running low</p>
                    <p className="mt-1 text-xs text-amber-900">
                      {lowStock.length} pantry item{lowStock.length === 1 ? "" : "s"} at or below threshold.
                    </p>
                  </div>
                  <button type="button" className={buttonClass} disabled={isSaving} onClick={() => void addLowStockToNextList()}>
                    Add to next grocery list
                  </button>
                </div>
                <div className="mt-3 flex flex-wrap gap-2">
                  {lowStock.slice(0, 5).map((item) => (
                    <span key={item.id} className="rounded-full bg-white px-2 py-1 text-xs font-medium text-amber-900 ring-1 ring-amber-200">
                      {item.name}: {maybePlural(item.quantity, item.unit)}
                    </span>
                  ))}
                  {lowStock.length > 5 ? <span className="rounded-full bg-white px-2 py-1 text-xs font-medium text-amber-900 ring-1 ring-amber-200">+{lowStock.length - 5} more</span> : null}
                </div>
              </div>
            ) : null}
            <div className="mb-4 flex flex-wrap items-center gap-2">
              {["all", "staples", "low", "expiring"].map((filter) => (
                <button key={filter} type="button" className={pantryFilter === filter ? buttonClass : secondaryButtonClass} onClick={() => setPantryFilter(filter)}>
                  {filter === "low" ? "Low stock" : filter === "expiring" ? "Expiring" : filter}
                </button>
              ))}
              <label className="flex min-h-11 items-center gap-2 rounded-md border border-stone-200 bg-white px-3 text-sm text-stone-700">
                Sort
                <select className="bg-transparent font-semibold text-slate-900 outline-none" value={pantrySort} onChange={(event) => setPantrySort(event.target.value)}>
                  <option value="category">Category</option>
                  <option value="expiring">Expiring soon</option>
                </select>
              </label>
            </div>
            <SimpleList
              empty="No pantry items yet."
              rows={filteredPantry.map((item) => {
                const expiry = pantryExpiryDate(item);
                const badge = pantryExpiryBadge(item);
                return {
                  key: String(item.id),
                  title: item.name,
                  badge,
                  meta: `${maybePlural(item.quantity, item.unit)} - ${item.grocery_category}${expiry ? ` - expires ${formatDate(expiry)}` : ""}${item.staple ? " - staple" : ""}`,
                  actionLabel: "Edit",
                  action: () => {
                    setEditingPantryId(item.id);
                    const { id, created_at, updated_at, ...editable } = item;
                    void id;
                    void created_at;
                    void updated_at;
                    setPantryForm({ ...editable, expires_on: editable.expires_on ?? editable.expiration_date });
                  },
                  secondaryActionLabel: "Remove",
                  secondaryAction: () => removePantry(item.id),
                };
              })}
            />
          </Panel>
        </section>
      ) : null}

      {view === "shopping" ? (
        <section className="grid gap-6 lg:grid-cols-[380px_1fr]">
          <div className="grid gap-6">
            <Panel title="Create Shopping Trip">
              <form onSubmit={saveShopping} className="grid gap-3">
                <FormField id="shopping-trip-list" label="Grocery list" helperText="Pick the list this shopping trip is for.">
                  <select id="shopping-trip-list" className={inputClass} value={shoppingForm.grocery_list_id ?? ""} onChange={(event) => setShoppingForm({ ...shoppingForm, grocery_list_id: asNullableNumber(event.target.value) })}>
                    <option value="">No grocery list</option>
                    {groceryLists.map((list) => (
                      <option key={list.id} value={list.id}>
                        {list.name}
                      </option>
                    ))}
                  </select>
                </FormField>
                <FormField id="shopping-trip-store" label="Store" helperText="Optional, but useful if you shop from different lists at different stores.">
                  <select id="shopping-trip-store" className={inputClass} value={shoppingForm.store_id ?? ""} onChange={(event) => setShoppingForm({ ...shoppingForm, store_id: asNullableNumber(event.target.value) })}>
                    <option value="">No store</option>
                    {stores.map((store) => (
                      <option key={store.id} value={store.id}>
                        {store.name}
                      </option>
                    ))}
                  </select>
                </FormField>
                <FormField id="shopping-trip-date" label="Planned shopping date" helperText="Used if you request time from Planner.">
                  <input id="shopping-trip-date" className={inputClass} type="date" value={shoppingForm.planned_date} onChange={(event) => setShoppingForm({ ...shoppingForm, planned_date: event.target.value })} />
                </FormField>
                <div className="grid grid-cols-2 gap-3">
                  <FormField id="shopping-trip-start" label="Start time" helperText="Preferred start.">
                    <input id="shopping-trip-start" className={inputClass} type="time" value={shoppingForm.planned_start_time ?? ""} onChange={(event) => setShoppingForm({ ...shoppingForm, planned_start_time: event.target.value || null })} />
                  </FormField>
                  <FormField id="shopping-trip-end" label="End time" helperText="Preferred finish.">
                    <input id="shopping-trip-end" className={inputClass} type="time" value={shoppingForm.planned_end_time ?? ""} onChange={(event) => setShoppingForm({ ...shoppingForm, planned_end_time: event.target.value || null })} />
                  </FormField>
                </div>
                <FormField id="shopping-trip-notes" label="Shopping notes" optional helperText="Optional notes such as store constraints or errands to combine.">
                  <textarea id="shopping-trip-notes" className={inputClass} placeholder="Example: combine with pharmacy" value={shoppingForm.notes ?? ""} onChange={(event) => setShoppingForm({ ...shoppingForm, notes: event.target.value })} />
                </FormField>
                <SaveButton isSaving={isSaving} label="Schedule shopping" />
              </form>
            </Panel>

            <Panel title="Grocery Store">
              <form onSubmit={saveStore} className="grid gap-3">
                <input className={inputClass} placeholder="Store name" value={storeForm.name} onChange={(event) => setStoreForm({ ...storeForm, name: event.target.value })} />
                <input className={inputClass} placeholder="Address" value={storeForm.address ?? ""} onChange={(event) => setStoreForm({ ...storeForm, address: event.target.value })} />
                <Checkbox label="Preferred store" checked={storeForm.preferred} onChange={(checked) => setStoreForm({ ...storeForm, preferred: checked })} />
                <button type="submit" className={secondaryButtonClass} disabled={isSaving}>
                  Add store
                </button>
              </form>
            </Panel>
          </div>

          <Panel title="Upcoming Shopping Trips">
            <SimpleList
              empty="No shopping trips scheduled."
              rows={shoppingTrips.map((trip) => ({
                key: String(trip.id),
                title: `${compactDate(trip.planned_date)} - ${trip.planned_start_time ?? ""}`,
                meta: `${groceryListName(trip.grocery_list_id)} - ${storeName(trip.store_id)} - ${trip.status}${trip.planner_time_block_id ? " - scheduled" : trip.schedule_request_id ? " - schedule requested" : ""}`,
                actionLabel: trip.status === "completed" ? "Completed" : "Complete",
                action: () => (trip.status === "completed" ? undefined : completeShoppingTrip(trip.id).then(() => loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId))),
                secondaryActionLabel: trip.planner_time_block_id ? undefined : "Place on Planner",
                secondaryAction: trip.planner_time_block_id ? undefined : () => requestShoppingSchedule(trip.id),
              }))}
            />
          </Panel>
        </section>
      ) : null}

      {view === "imports" ? (
        <section className="grid gap-6 lg:grid-cols-[420px_1fr]">
          <ImportProgressPanel progress={importProgress} />

          <Panel title="Import Recipe URL">
            <form onSubmit={runRecipeImport} className="grid gap-3">
              <FormField id="recipe-import-url" label="Recipe URL" required helperText="Paste an individual recipe URL. The importer looks for structured schema.org Recipe data.">
                <input id="recipe-import-url" aria-describedby={fieldDescribedBy("recipe-import-url", "Paste an individual recipe URL. The importer looks for structured schema.org Recipe data.")} className={inputClass} placeholder="https://example.com/recipe" value={importUrl} onChange={(event) => setImportUrl(event.target.value)} />
              </FormField>
              <button type="submit" className={buttonClass} disabled={isSaving}>
                {importProgress?.operation === "single-url" && importProgress.state === "running" ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    Importing URL
                  </>
                ) : (
                  "Import URL"
                )}
              </button>
            </form>
            <div className="mt-5 rounded-md border border-stone-200 bg-stone-50 p-4 text-sm text-stone-600">
              The importer fetches one URL, looks for schema.org Recipe JSON-LD, stores the source URL, and sends low-confidence parses to review. It does not crawl, bypass login, bypass paywalls, or use AI.
            </div>
          </Panel>

          <Panel title="Bulk Import URLs">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
              <p className="text-sm leading-6 text-stone-600">Paste one recipe URL per line. The app imports each URL and parks low-confidence parses for review.</p>
              <button type="button" className={secondaryButtonClass} onClick={() => setShowBulkUrlPanel((current) => !current)}>
                {showBulkUrlPanel ? "Hide bulk paste" : "Bulk import URLs"}
              </button>
            </div>
            {showBulkUrlPanel ? (
              <form onSubmit={(event) => void runBulkUrlImport(event)} className="grid gap-3">
                <FormField id="recipe-bulk-url-list" label="Recipe URLs" helperText="One URL per line. Duplicates in the same paste are skipped.">
                  <textarea
                    id="recipe-bulk-url-list"
                    aria-describedby={fieldDescribedBy("recipe-bulk-url-list", "One URL per line. Duplicates in the same paste are skipped.")}
                    className={`${inputClass} min-h-40`}
                    placeholder={"https://www.bbcgoodfood.com/recipes/example\nhttps://smittenkitchen.com/example/"}
                    value={bulkUrlText}
                    onChange={(event) => setBulkUrlText(event.target.value)}
                  />
                </FormField>
                <button type="submit" className={buttonClass} disabled={isSaving || splitUrlLines(bulkUrlText).length === 0}>
                  {importProgress?.operation === "bulk-url-import" && importProgress.state === "running" ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      Importing URLs
                    </>
                  ) : (
                    `Import ${splitUrlLines(bulkUrlText).length || ""} URL${splitUrlLines(bulkUrlText).length === 1 ? "" : "s"}`
                  )}
                </button>
              </form>
            ) : null}
            {bulkUrlSummary ? (
              <div className="mt-4 rounded-md border border-stone-200 bg-stone-50 p-3 text-sm text-stone-700">
                <p className="font-semibold text-slate-900">
                  Last bulk run: {bulkUrlSummary.imported.length} imported · {bulkUrlSummary.needs_review.length} review · {bulkUrlSummary.failed.length} failed
                </p>
                {bulkUrlSummary.failed.length ? (
                  <ul className="mt-2 grid gap-1">
                    {bulkUrlSummary.failed.slice(0, 4).map((item) => (
                      <li key={item.url} className="break-all text-rose-800">
                        {item.url}: {item.error}
                      </li>
                    ))}
                  </ul>
                ) : null}
              </div>
            ) : null}
          </Panel>

          <Panel title="AI Recipe Suggestions">
            <div className="grid gap-3">
              <p className="text-sm leading-6 text-stone-600">Ask for importable recipe URLs based on favorites and feedback. Suggestions are filtered to known-working domains before you import anything.</p>
              <button type="button" className={secondaryButtonClass} onClick={() => void requestAiImportSuggestions()} disabled={isSaving}>
                {importProgress?.operation === "ai-suggestions" && importProgress.state === "running" ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    Finding suggestions
                  </>
                ) : (
                  "Suggest recipe imports"
                )}
              </button>
              {aiImportFilteredCount ? <p className="text-xs text-stone-500">{aiImportFilteredCount} duplicate or blocked suggestion{aiImportFilteredCount === 1 ? "" : "s"} filtered out.</p> : null}
              {aiImportSuggestions.length ? (
                <div className="grid gap-3">
                  {aiImportSuggestions.map((suggestion) => (
                    <article key={suggestion.source_url} className="rounded-lg border border-stone-200 bg-stone-50 p-3">
                      <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
                        <div className="min-w-0">
                          <h3 className="font-semibold text-slate-900">{suggestion.title}</h3>
                          <p className="mt-1 text-sm text-stone-600">{suggestion.rationale}</p>
                          <p className="mt-1 break-all text-xs text-stone-500">{suggestion.source_url}</p>
                          {suggestion.tags.length ? (
                            <div className="mt-2 flex flex-wrap gap-1">
                              {suggestion.tags.map((tag) => (
                                <Pill key={`${suggestion.source_url}-${tag}`}>{tag}</Pill>
                              ))}
                            </div>
                          ) : null}
                        </div>
                        <div className="flex flex-wrap gap-2">
                          <button type="button" className={buttonClass} onClick={() => void importAiSuggestion(suggestion)} disabled={isSaving}>
                            Import
                          </button>
                          <button type="button" className={secondaryButtonClass} onClick={() => skipAiSuggestion(suggestion)}>
                            Skip
                          </button>
                          <button type="button" className={secondaryButtonClass} onClick={() => skipAiSuggestion(suggestion, true)}>
                            Skip similar
                          </button>
                        </div>
                      </div>
                    </article>
                  ))}
                </div>
              ) : (
                <p className="text-sm text-stone-500">No AI suggestions loaded yet.</p>
              )}
            </div>
          </Panel>

          <Panel title="Recipe Site Import">
            <form onSubmit={runSiteImport} className="grid gap-3">
              <FormField id="recipe-site-url" label="Recipe site URL" required helperText="Paste a recipe site, category page, sitemap, or individual recipe URL.">
                <input id="recipe-site-url" aria-describedby={fieldDescribedBy("recipe-site-url", "Paste a recipe site, category page, sitemap, or individual recipe URL.")} className={inputClass} placeholder="https://example.com/recipes" value={siteImportForm.source_url} onChange={(event) => setSiteImportForm({ ...siteImportForm, source_url: event.target.value })} />
              </FormField>
              <KnownWorkingSitesHint
                sources={recommendedSources}
                onPick={(source) => setSiteImportForm({ ...siteImportForm, source_url: source.url })}
              />
              <Checkbox label="Auto-count pages from sitemap" checked={siteImportForm.auto_max_pages} onChange={(checked) => setSiteImportForm({ ...siteImportForm, auto_max_pages: checked, max_pages: checked ? null : siteImportForm.max_pages ?? 100 })} />
              <div className="grid gap-3 sm:grid-cols-2">
                <NumberInput
                  label="Max pages"
                  helperText={
                    siteImportForm.auto_max_pages
                      ? "Auto mode fills this from the sitemap during discovery. Limits how many pages the importer will check."
                      : "Limits how many pages the importer will check. Manual mode is useful for test runs or very noisy sites."
                  }
                  value={siteImportForm.max_pages}
                  disabled={siteImportForm.auto_max_pages}
                  placeholder={siteImportForm.auto_max_pages ? "Auto" : undefined}
                  onChange={(value) => setSiteImportForm({ ...siteImportForm, max_pages: Math.min(siteImportMaxPagesLimit, Math.max(1, value ?? 50)) })}
                />
                <NumberInput label="Crawl delay seconds" helperText="Delay between requests so the app does not hammer the site." value={siteImportForm.crawl_delay_seconds} onChange={(value) => setSiteImportForm({ ...siteImportForm, crawl_delay_seconds: value ?? 1.5 })} />
              </div>
              <div className="rounded-md border border-stone-200 bg-stone-50 p-3 text-sm text-stone-600">
                <p className="font-medium text-slate-800">{siteImportForm.auto_max_pages ? "Automatic page count" : "Manual max pages"}</p>
                <p className="mt-1">
                  {siteImportForm.auto_max_pages
                    ? "Discovery will inspect the sitemap, count eligible candidate pages, and fill Max pages automatically so the run is not artificially capped."
                    : "Max pages controls how many candidate pages this run will validate. Manual mode is useful for test runs or very noisy sites."}
                </p>
                {!siteImportForm.auto_max_pages ? (
                  <div className="mt-3 flex flex-wrap gap-2">
                    {maxPagesPresetValues.map((value) => (
                      <button
                        key={value}
                        type="button"
                        className={secondaryButtonClass}
                        onClick={() => setSiteImportForm({ ...siteImportForm, max_pages: value })}
                      >
                        {value === 50 ? "Test 50" : value === 100 ? "Normal 100" : `Large ${value}`}
                      </button>
                    ))}
                  </div>
                ) : null}
                <MaxPagesGuidance run={selectedSiteImportRun} items={bulkItems} currentMaxPages={siteImportForm.max_pages} />
              </div>
              <Checkbox label="Sitemap only" checked={siteImportForm.sitemap_only} onChange={(checked) => setSiteImportForm({ ...siteImportForm, sitemap_only: checked })} />
              <button type="submit" className={buttonClass} disabled={isSaving}>
                {importProgress?.operation === "site-discovery" && importProgress.state === "running" ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    Discovering recipes
                  </>
                ) : (
                  "Discover recipes"
                )}
              </button>
            </form>
            <div className="mt-5 rounded-md border border-stone-200 bg-stone-50 p-4 text-sm text-stone-600">
              This uses robots.txt and sitemaps first, stays on the same domain, imports only pages with structured Recipe data, and previews everything before saving.
            </div>
          </Panel>

          <Panel title="Recipe Imports">
            {failedRecipeImports.length ? (
              <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">
                <div className="flex flex-col gap-2 md:flex-row md:items-start md:justify-between">
                  <div>
                    <h3 className="font-semibold text-slate-900">Failed imports need a quick decision</h3>
                    <p className="mt-1">
                      {failedRecipeImports.length} failed import{failedRecipeImports.length === 1 ? "" : "s"}: {blockedRecipeImports.length} blocked site{blockedRecipeImports.length === 1 ? "" : "s"}, {articleOnlyRecipeImports.length} article-only page{articleOnlyRecipeImports.length === 1 ? "" : "s"}, {otherFailedRecipeImports.length} other.
                    </p>
                  </div>
                  {retryableFailedRecipeImports.length ? (
                    <button type="button" className={`${secondaryButtonClass} bg-white`} onClick={() => void retryImportRun(retryableFailedRecipeImports[0])} disabled={isSaving}>
                      Retry first recoverable
                    </button>
                  ) : null}
                </div>
                <div className="mt-3 grid gap-2">
                  {[
                    ["Blocked sites", blockedRecipeImports],
                    ["Article-only pages", articleOnlyRecipeImports],
                    ["Other failures", otherFailedRecipeImports],
                  ].map(([label, runs]) => {
                    const groupedRuns = runs as RecipeImportRun[];
                    if (!groupedRuns.length) return null;
                    return (
                      <details key={String(label)} className="rounded-md border border-amber-200 bg-white p-3">
                        <summary className="cursor-pointer font-semibold text-amber-950">
                          {String(label)} ({groupedRuns.length})
                        </summary>
                        <div className="mt-3 grid gap-2">
                          {groupedRuns.slice(0, 8).map((run) => (
                            <div key={run.id} className="flex flex-col gap-2 rounded-md border border-stone-200 bg-stone-50 p-2 md:flex-row md:items-center md:justify-between">
                              <div className="min-w-0">
                                <p className="break-all text-xs font-semibold text-slate-800">{run.source_url}</p>
                                <p className="mt-1 text-xs text-stone-600">{run.error_message ?? "Import failed."}</p>
                              </div>
                              {!isBlockedRecipeImportMessage(run.error_message) ? (
                                <button type="button" className={secondaryButtonClass} onClick={() => void retryImportRun(run)} disabled={isSaving}>
                                  Retry
                                </button>
                              ) : null}
                            </div>
                          ))}
                        </div>
                      </details>
                    );
                  })}
                </div>
              </div>
            ) : null}
            <SimpleList
              empty="No recipe imports yet."
              rows={imports.map((run) => ({
                key: String(run.id),
                title: run.extracted_title ?? run.source_url,
                meta: `${run.status} - ${recipeParserLabel(run.parser_name)} - ${run.detected_site_name ?? "unknown"}${run.error_message ? ` - ${run.error_message}` : ""}`,
                actionLabel: "Open import review",
                action: () => inspectImport(run.id),
              }))}
            />
          </Panel>

          <Panel title="Site Import Runs">
            <SimpleList
              empty="No site imports yet."
              rows={siteImports.map((run) => ({
                key: String(run.id),
                title: run.normalized_domain,
                meta: `${run.status} - ${run.candidate_urls_found} candidates - ${run.recipes_imported} imported${run.error_message ? ` - ${run.error_message}` : ""}`,
                actionLabel: "Open site run",
                action: () => refreshSiteImport(run.id, { showSummary: true }),
                secondaryActionLabel: "Parse previews",
                secondaryAction: () => parseSelectedSitePreviews(run.id),
              }))}
            />
          </Panel>

          {selectedSiteImportId ? (
            <Panel title="Bulk Recipe Preview">
              {selectedSiteImportRun ? <SiteImportRunSummary run={selectedSiteImportRun} candidates={siteCandidates} items={bulkItems} /> : null}
              {siteImportBlockedFailure ? (
                <div className="mb-4 rounded-md border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">
                  <p className="font-semibold">This site is blocking automated import.</p>
                  <p className="mt-1">Try the suggested sites below or import individual recipes by URL.</p>
                  <KnownWorkingSitesHint
                    sources={recommendedSources}
                    compact
                    onPick={(source) => {
                      setSiteImportForm({ ...siteImportForm, source_url: source.url });
                      setSelectedSiteImportId(null);
                    }}
                  />
                </div>
              ) : null}
              <div className="mb-4 flex flex-wrap gap-2">
                <button type="button" className={secondaryButtonClass} onClick={() => parseSelectedSitePreviews(selectedSiteImportId)} disabled={isSaving}>
                  {importProgress?.operation === "site-previews" && importProgress.state === "running" ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      Parsing previews
                    </>
                  ) : (
                    "Parse previews"
                  )}
                </button>
                <button type="button" className={buttonClass} onClick={() => importSelectedBulkRecipes(selectedSiteImportId)} disabled={isSaving || selectedBulkItemIds.length === 0}>
                  {importProgress?.operation === "bulk-import" && importProgress.state === "running" ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      Importing selected
                    </>
                  ) : (
                    `Import selected (${selectedBulkItemIds.length})`
                  )}
                </button>
              </div>
              {bulkItems.length === 0 ? (
                <SimpleList
                  empty="No previews parsed yet."
                  rows={siteCandidates.slice(0, 12).map((candidate) => ({
                    key: String(candidate.id),
                    title: candidate.recipe_title ?? candidate.title ?? candidate.url,
                    meta: `${candidate.status} - ${candidate.discovery_source}${candidate.error_message ? ` - ${candidate.error_message}` : ""}`,
                  }))}
                />
              ) : (
                <div className="grid gap-3">
                  {sortedBulkItems.map((item) => {
                    const candidate = item.candidate_url_id ? siteCandidateById.get(item.candidate_url_id) : undefined;
                    return (
                      <label key={item.id} className="flex gap-3 rounded-lg border border-stone-200 bg-stone-50 p-3">
                        <input
                          type="checkbox"
                          className="mt-1 h-5 w-5"
                          checked={selectedBulkItemIds.includes(item.id)}
                          disabled={item.status === "duplicate" || item.status === "imported" || item.status === "failed" || item.status === "excluded"}
                          onChange={(event) =>
                            setSelectedBulkItemIds((current) => (event.target.checked ? [...current, item.id] : current.filter((id) => id !== item.id)))
                          }
                        />
                        <RecipeThumbnail src={item.parsed_image_url} title={recipeImportItemTitle(item, candidate)} className="h-20 w-24 shrink-0" />
                        <span className="min-w-0">
                          <span className="block break-words font-semibold text-slate-900">{recipeImportItemTitle(item, candidate)}</span>
                          <span className="mt-1 block text-sm text-stone-500">{recipeImportItemMeta(item, candidate)}</span>
                          {item.status === "failed" && candidate?.url ? <span className="mt-1 block break-all text-xs text-stone-400">{candidate.url}</span> : null}
                        </span>
                      </label>
                    );
                  })}
                </div>
              )}
            </Panel>
          ) : null}

          {selectedImport ? (
            <Panel title="Import Review">
              <div className="grid gap-3 text-sm">
                <StatusLine label="URL" value={selectedImport.run.source_url} />
                <StatusLine label="Status" value={selectedImport.run.status} />
                <StatusLine label="Parser" value={recipeParserLabel(selectedImport.run.parser_name)} />
                <StatusLine label="Site" value={selectedImport.run.detected_site_name ?? "unknown"} />
                <StatusLine label="Title" value={selectedImport.run.extracted_title ?? selectedImport.raw?.parsed_title ?? "unknown"} />
                {selectedImport.run.parser_name === "article_heuristic" ? (
                  <div className="rounded-md border border-amber-200 bg-amber-50 p-3 text-amber-950">
                    Imported via article heuristics. Please review the ingredients and instructions before relying on this recipe in meal plans.
                  </div>
                ) : null}
                {selectedImport.run.error_message ? <StatusLine label="Error" value={selectedImport.run.error_message} /> : null}
                {selectedImport.run.status === "failed" ? (
                  <div className="rounded-md border border-amber-200 bg-amber-50 p-3 text-amber-950">
                    <p>This import did not produce parsed recipe metadata, so there is nothing to approve. If the error says the site refused automated access, the source site blocked the backend fetch even though the page may open in your browser.</p>
                    <button
                      type="button"
                      className={`${secondaryButtonClass} mt-3 border-amber-300 bg-white text-amber-950 hover:border-amber-500 hover:text-amber-950`}
                      onClick={() => startManualRecipeCreate({ source_url: selectedImport.run.source_url, title: selectedImport.run.extracted_title ?? "" })}
                    >
                      Add recipe manually instead
                    </button>
                  </div>
                ) : null}
                {selectedImport.raw?.parsed_ingredients_json ? <JsonPreview title="Parsed ingredients" value={selectedImport.raw.parsed_ingredients_json} /> : null}
                {selectedImport.raw?.parsed_instructions_json ? <JsonPreview title="Parsed instructions" value={selectedImport.raw.parsed_instructions_json} /> : null}
                <div className="flex flex-wrap gap-2">
                  {selectedImport.run.status !== "failed" ? (
                    <button type="button" className={buttonClass} onClick={() => approveImport(selectedImport.run.id)} disabled={isSaving || selectedImport.run.status === "imported"}>
                      Approve
                    </button>
                  ) : null}
                  <button type="button" className={secondaryButtonClass} onClick={() => rejectImport(selectedImport.run.id)} disabled={isSaving}>
                    {selectedImport.run.status === "failed" ? "Dismiss failed import" : "Reject"}
                  </button>
                </div>
              </div>
            </Panel>
          ) : null}
        </section>
      ) : null}

      {view === "prep" ? (
        <section className="grid gap-6 lg:grid-cols-[380px_1fr]">
          <Panel title="Schedule Meal Prep">
            <form onSubmit={saveMealPrep} className="grid gap-3">
              <FormField id="meal-prep-plan" label="Meal plan" helperText="The plan this prep session supports.">
                <select id="meal-prep-plan" className={inputClass} value={mealPrepForm.meal_plan_id ?? ""} onChange={(event) => setMealPrepForm({ ...mealPrepForm, meal_plan_id: asNullableNumber(event.target.value) })}>
                  <option value="">No meal plan</option>
                  {mealPlans.map((plan) => (
                    <option key={plan.id} value={plan.id}>
                      {plan.name}
                    </option>
                  ))}
                </select>
              </FormField>
              <FormField id="meal-prep-date" label="Planned prep date" helperText="Used if you request time from Planner.">
                <input id="meal-prep-date" className={inputClass} type="date" value={mealPrepForm.planned_date} onChange={(event) => setMealPrepForm({ ...mealPrepForm, planned_date: event.target.value })} />
              </FormField>
              <div className="grid grid-cols-2 gap-3">
                <FormField id="meal-prep-start" label="Start time" helperText="Preferred start.">
                  <input id="meal-prep-start" className={inputClass} type="time" value={mealPrepForm.planned_start_time ?? ""} onChange={(event) => setMealPrepForm({ ...mealPrepForm, planned_start_time: event.target.value || null })} />
                </FormField>
                <FormField id="meal-prep-end" label="End time" helperText="Preferred finish.">
                  <input id="meal-prep-end" className={inputClass} type="time" value={mealPrepForm.planned_end_time ?? ""} onChange={(event) => setMealPrepForm({ ...mealPrepForm, planned_end_time: event.target.value || null })} />
                </FormField>
              </div>
              <FormField id="meal-prep-recipes" label="Recipes to prep" helperText="Pick meals from the selected plan so prep stays tied to real recipes instead of IDs.">
                <div id="meal-prep-recipes" className="grid gap-2 rounded-md border border-stone-200 bg-stone-50 p-3">
                  {prepRecipeOptions.length === 0 ? (
                    <p className="text-sm text-stone-500">Choose a meal plan with meals first, then select the recipes you want to prep.</p>
                  ) : (
                    prepRecipeOptions.map((option) => (
                      <label key={option.id} className="flex min-h-11 items-start gap-3 rounded-md bg-white px-3 py-2 text-sm text-slate-700">
                        <input type="checkbox" className="mt-1 h-4 w-4 rounded border-stone-300 text-cyan-800 focus:ring-cyan-700" checked={prepRecipeIds.includes(option.id)} onChange={(event) => togglePrepRecipe(option.id, event.target.checked)} />
                        <span>
                          <span className="block font-medium text-slate-900">{option.label}</span>
                          <span className="block text-stone-500">{option.meta}</span>
                        </span>
                      </label>
                    ))
                  )}
                </div>
              </FormField>
              <FormField id="meal-prep-notes" label="Meal prep notes" optional helperText="Optional reminders for containers, leftovers, or batching.">
                <textarea id="meal-prep-notes" className={inputClass} placeholder="Example: make extra rice" value={mealPrepForm.notes ?? ""} onChange={(event) => setMealPrepForm({ ...mealPrepForm, notes: event.target.value })} />
              </FormField>
              <SaveButton isSaving={isSaving} label="Schedule meal prep" />
            </form>
          </Panel>

          <Panel title="Meal Prep Sessions">
            <SimpleList
              empty="No meal prep sessions scheduled."
              rows={mealPrepSessions.map((session) => ({
                key: String(session.id),
                title: `${compactDate(session.planned_date)} - ${session.planned_start_time ?? ""}`,
                meta: `${mealPlans.find((plan) => plan.id === session.meal_plan_id)?.name ?? "No meal plan"} - ${session.status}${session.planner_time_block_id ? " - scheduled" : session.schedule_request_id ? " - schedule requested" : ""}`,
                actionLabel: session.status === "completed" ? "Completed" : "Complete",
                action: () => (session.status === "completed" ? undefined : completeMealPrepSession(session.id).then(() => loadMeals(selectedPlanId, selectedGroceryListId, selectedRecipeId))),
                secondaryActionLabel: session.planner_time_block_id ? undefined : "Place on Planner",
                secondaryAction: session.planner_time_block_id ? undefined : () => requestPrepSchedule(session.id),
              }))}
            />
          </Panel>
        </section>
      ) : null}

      {planGroceryList ? (
        <PlanGroceryListModal
          groceryList={planGroceryList}
          onClose={() => setPlanGroceryList(null)}
          onCopy={() => void copyPlanGroceryList(planGroceryList.meal_plan_id)}
        />
      ) : null}

      {listicleImport ? (
        <div className="fixed inset-0 z-50 flex items-end bg-slate-950/40 p-0 sm:items-center sm:justify-center sm:p-4" role="dialog" aria-modal="true" aria-labelledby="recipe-listicle-title">
          <div className="max-h-[88vh] w-full overflow-auto rounded-t-2xl bg-white p-4 shadow-xl sm:max-w-2xl sm:rounded-2xl sm:p-6">
            <div className="flex items-start justify-between gap-4">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-cyan-700">Multiple recipes found</p>
                <h3 id="recipe-listicle-title" className="mt-1 text-xl font-semibold text-slate-950">
                  Pick one recipe to import
                </h3>
                <p className="mt-1 text-sm leading-6 text-stone-600">
                  This page looks like a roundup, so the app stopped before mixing several recipes together.
                </p>
              </div>
              <button type="button" className={secondaryButtonClass} onClick={() => setListicleImport(null)}>
                Close
              </button>
            </div>
            <div className="mt-4 grid gap-3">
              {listicleImport.options.map((option) => (
                <div key={option.url} className="flex items-center gap-3 rounded-lg border border-stone-200 bg-stone-50 p-3">
                  {option.image ? <img src={option.image} alt="" className="h-16 w-16 rounded-md object-cover" loading="lazy" /> : null}
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-semibold text-slate-950">{option.title}</p>
                    <p className="truncate text-xs text-stone-500">{option.url}</p>
                  </div>
                  <button type="button" className={buttonClass} disabled={isSaving} onClick={() => void executeRecipeUrlImport(option.url, { clearInput: false })}>
                    Import
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>
      ) : null}

      {showBootstrapModal ? (
        <div className="fixed inset-0 z-50 flex items-end bg-slate-950/40 p-0 sm:items-center sm:justify-center sm:p-4" role="dialog" aria-modal="true" aria-labelledby="recipe-bootstrap-title">
          <div className="max-h-[92vh] w-full overflow-auto rounded-t-2xl bg-white p-4 shadow-xl sm:max-w-5xl sm:rounded-2xl sm:p-6">
            <div className="flex items-start justify-between gap-4">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-cyan-700">Recipe library bootstrap</p>
                <h3 id="recipe-bootstrap-title" className="mt-1 text-xl font-semibold text-slate-950">
                  {bootstrapStep === 1 ? "Tune the starter library" : bootstrapStep === 2 ? "Suggesting recipes..." : "Review suggested recipes"}
                </h3>
                <p className="mt-1 text-sm text-stone-600">
                  {bootstrapStep === 1
                    ? "Four quick preferences, then the app drafts a complete local recipe set."
                    : bootstrapStep === 2
                      ? "This usually takes a moment because each recipe includes ingredients and steps."
                      : `${selectedBootstrapCount} of ${bootstrapSuggestions.length} suggestion${bootstrapSuggestions.length === 1 ? "" : "s"} selected.`}
                </p>
              </div>
              <button type="button" className={secondaryButtonClass} onClick={() => setShowBootstrapModal(false)}>
                Close
              </button>
            </div>

            {bootstrapStep === 1 ? (
              <form onSubmit={runRecipeLibraryBootstrapSuggest} className="mt-5 grid gap-5">
                <div className="grid gap-4 md:grid-cols-2">
                  <div className="rounded-lg border border-stone-200 bg-stone-50 p-3">
                    <Checkbox label="Prioritize high-protein recipes" checked={bootstrapForm.high_protein} onChange={(checked) => setBootstrapForm({ ...bootstrapForm, high_protein: checked })} />
                  </div>
                  <FormField id="recipe-bootstrap-max-time" label="Max cooking time" helperText="Default is 45 minutes so weeknight meals stay realistic.">
                    <input
                      id="recipe-bootstrap-max-time"
                      className={inputClass}
                      type="range"
                      min="15"
                      max="90"
                      step="5"
                      value={bootstrapForm.cooking_time_max_minutes}
                      onChange={(event) => setBootstrapForm({ ...bootstrapForm, cooking_time_max_minutes: Number(event.target.value) })}
                    />
                    <p className="text-sm font-semibold text-slate-800">{bootstrapForm.cooking_time_max_minutes} minutes</p>
                  </FormField>
                </div>

                <FormField id="recipe-bootstrap-cuisines" label="Preferred cuisines" helperText="Pick a few, or leave Any selected.">
                  <div id="recipe-bootstrap-cuisines" className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      className={`min-h-11 rounded-md px-3 py-2 text-sm font-semibold ${bootstrapForm.preferred_cuisines.length === 0 ? "bg-cyan-800 text-white" : "border border-stone-300 bg-white text-slate-700"}`}
                      onClick={() => setBootstrapForm({ ...bootstrapForm, preferred_cuisines: [] })}
                    >
                      Any
                    </button>
                    {bootstrapCuisineOptions.map((cuisine) => {
                      const selected = bootstrapForm.preferred_cuisines.includes(cuisine);
                      return (
                        <button
                          key={cuisine}
                          type="button"
                          className={`min-h-11 rounded-md px-3 py-2 text-sm font-semibold capitalize ${selected ? "bg-cyan-800 text-white" : "border border-stone-300 bg-white text-slate-700"}`}
                          onClick={() => toggleBootstrapCuisine(cuisine)}
                        >
                          {cuisine}
                        </button>
                      );
                    })}
                  </div>
                </FormField>

                <fieldset className="grid gap-3 rounded-lg border border-stone-200 bg-stone-50 p-3">
                  <legend className="px-1 text-sm font-semibold text-slate-800">Recipes per slot</legend>
                  <div className="grid gap-3 sm:grid-cols-4">
                    {(["breakfast", "lunch", "dinner", "snack"] as const).map((slot) => (
                      <FormField key={slot} id={`recipe-bootstrap-count-${slot}`} label={slot[0].toUpperCase() + slot.slice(1)}>
                        <input
                          id={`recipe-bootstrap-count-${slot}`}
                          className={inputClass}
                          type="number"
                          min="0"
                          max={slot === "dinner" ? 30 : 20}
                          value={bootstrapForm.counts[slot]}
                          onChange={(event) => setBootstrapForm({ ...bootstrapForm, counts: { ...bootstrapForm.counts, [slot]: Number(event.target.value) } })}
                        />
                      </FormField>
                    ))}
                  </div>
                </fieldset>

                <div className="flex flex-wrap justify-end gap-2">
                  <button type="button" className={secondaryButtonClass} onClick={() => setShowBootstrapModal(false)}>
                    Cancel
                  </button>
                  <button type="submit" className={buttonClass} disabled={isSaving}>
                    {isSaving ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <Soup className="h-4 w-4" aria-hidden="true" />}
                    Suggest recipes
                  </button>
                </div>
              </form>
            ) : null}

            {bootstrapStep === 2 ? (
              <div className="mt-6 rounded-lg border border-cyan-100 bg-cyan-50 p-4 text-cyan-950">
                <div className="flex items-center gap-3">
                  <Loader2 className="h-5 w-5 animate-spin" aria-hidden="true" />
                  <p className="font-semibold">Building a balanced starter library...</p>
                </div>
                <p className="mt-2 text-sm text-cyan-900">The result is local recipes, not URL imports, so the library is useful immediately.</p>
              </div>
            ) : null}

            {bootstrapStep === 3 ? (
              <div className="mt-5 grid gap-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap gap-2">
                    <button type="button" className={secondaryButtonClass} onClick={() => setBootstrapSelected(Object.fromEntries(bootstrapSuggestions.map((_, index) => [index, true])))}>
                      Select all
                    </button>
                    <button type="button" className={secondaryButtonClass} onClick={() => setBootstrapSelected(Object.fromEntries(bootstrapSuggestions.map((_, index) => [index, false])))}>
                      Clear all
                    </button>
                  </div>
                  <button type="button" className={buttonClass} disabled={isSaving || selectedBootstrapCount === 0} onClick={acceptRecipeLibraryBootstrapSuggestions}>
                    {isSaving ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <CheckCircle2 className="h-4 w-4" aria-hidden="true" />}
                    Import {selectedBootstrapCount} recipe{selectedBootstrapCount === 1 ? "" : "s"}
                  </button>
                </div>
                <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                  {bootstrapSuggestions.map((suggestion, index) => {
                    const selected = bootstrapSelected[index] ?? true;
                    const totalMinutes = (suggestion.prep_minutes ?? 0) + (suggestion.cook_minutes ?? 0);
                    return (
                      <article key={`${suggestion.title}-${index}`} className={`rounded-lg border p-3 ${selected ? "border-cyan-200 bg-white" : "border-stone-200 bg-stone-50 opacity-75"}`}>
                        <label className="flex min-h-11 items-start gap-3">
                          <input
                            type="checkbox"
                            className="mt-1 h-4 w-4 rounded border-stone-300 text-cyan-800 focus:ring-cyan-700"
                            aria-label={`Import ${suggestion.title}`}
                            checked={selected}
                            onChange={(event) => setBootstrapSelected((current) => ({ ...current, [index]: event.target.checked }))}
                          />
                          <span>
                            <span className="block font-semibold text-slate-950">{suggestion.title}</span>
                            <span className="mt-1 inline-flex rounded-full bg-cyan-50 px-2 py-1 text-xs font-semibold capitalize text-cyan-900 ring-1 ring-cyan-100">{suggestion.meal_type}</span>
                          </span>
                        </label>
                        <p className="mt-3 text-sm text-stone-600">
                          {suggestion.calories_per_serving ?? "?"} cal · {suggestion.protein_grams ?? "?"}g protein · {totalMinutes || "?"} min
                        </p>
                        <ul className="mt-3 grid gap-1 text-sm text-slate-700">
                          {suggestion.ingredients.slice(0, 5).map((ingredient, ingredientIndex) => (
                            <li key={`${ingredient.name}-${ingredientIndex}`}>- {ingredient.quantity ?? ""} {ingredient.unit ?? ""} {ingredient.name}</li>
                          ))}
                        </ul>
                      </article>
                    );
                  })}
                </div>
              </div>
            ) : null}
          </div>
        </div>
      ) : null}

      {isLoading ? <LoadingState label={view === "imports" ? "Loading recipe import data" : "Loading meals data"} /> : null}
    </section>
  );
}

function RecipeDetailPanel({
  detail,
  tags,
  tagToAdd,
  ingredientDraft,
  instructionDraft,
  onTagChange,
  onAddTag,
  onRemoveTag,
  onIngredientDraft,
  onInstructionDraft,
  onAddIngredient,
  onDeleteIngredient,
  onUpdateIngredient,
  onAddInstruction,
  onDeleteInstruction,
  onUpdateInstruction,
  feedback,
  feedbackDraft,
  onFeedbackDraft,
  onSaveFeedback,
  onMarkFavorite,
  onDoNotSuggest,
  onNeedsModification,
  onDeleteRecipe,
}: {
  detail: RecipeDetail;
  tags: RecipeTag[];
  tagToAdd: string;
  ingredientDraft: string;
  instructionDraft: string;
  onTagChange: (value: string) => void;
  onAddTag: () => void;
  onRemoveTag: (tagId: number) => void;
  onIngredientDraft: (value: string) => void;
  onInstructionDraft: (value: string) => void;
  onAddIngredient: () => void;
  onDeleteIngredient: (ingredientId: number) => void;
  onUpdateIngredient: (ingredientId: number, ingredientName: string) => void;
  onAddInstruction: () => void;
  onDeleteInstruction: (instructionId: number) => void;
  onUpdateInstruction: (instructionId: number, instructionText: string) => void;
  feedback: RecipeFeedback[];
  feedbackDraft: { overall_rating: string; would_make_again: string; notes: string };
  onFeedbackDraft: (draft: { overall_rating: string; would_make_again: string; notes: string }) => void;
  onSaveFeedback: () => void;
  onMarkFavorite: () => void;
  onDoNotSuggest: () => void;
  onNeedsModification: () => void;
  onDeleteRecipe: () => void;
}) {
  const recipe = detail.recipe;
  return (
    <Panel title="Recipe Detail">
      <div className="grid gap-5">
        <div className="flex flex-col gap-4 md:flex-row md:items-start md:justify-between">
          <div>
            <h3 className="text-xl font-semibold text-slate-900">{recipe.title}</h3>
            <p className="mt-1 text-sm capitalize text-stone-500">
              {recipe.meal_type.replace("_", " ")} - {recipe.servings} servings - {recipe.total_minutes ?? "?"} min
            </p>
            <p className="mt-1 text-sm text-stone-500">
              {recipe.source_domain ?? recipe.source_site_name ?? "manual"} - {recipe.user_status} - planned {recipe.times_planned} / made {recipe.times_made} / skipped {recipe.times_skipped}
            </p>
            {recipe.source_url ? (
              <a className="mt-2 inline-block text-sm font-semibold text-cyan-800 hover:text-cyan-900" href={recipe.source_url} target="_blank" rel="noreferrer">
                Original recipe
              </a>
            ) : null}
          </div>
          <div className="grid grid-cols-3 gap-2 text-sm">
            <MetricCard label="Calories" value={String(recipe.calories_per_serving ?? "?")} />
            <MetricCard label="Protein" value={`${recipe.protein_grams ?? 0}g`} />
            <MetricCard label="Rating" value={recipe.average_overall_rating ? `${recipe.average_overall_rating}/5` : "unrated"} />
          </div>
        </div>

        {recipe.image_url ? <RecipeThumbnail src={recipe.image_url} title={recipe.title} className="max-h-80 w-full" /> : null}

        <div className="flex flex-wrap gap-2">
          {detail.tags.map((tag) => (
            <button key={tag.id} type="button" className="rounded-full bg-stone-100 px-3 py-1 text-sm font-medium text-slate-700 ring-1 ring-stone-200" onClick={() => onRemoveTag(tag.id)}>
              {tag.name}
            </button>
          ))}
        </div>
        <div className="flex flex-col gap-2 sm:flex-row">
          <select className={inputClass} value={tagToAdd} onChange={(event) => onTagChange(event.target.value)}>
            <option value="">Add tag</option>
            {tags.map((tag) => (
              <option key={tag.id} value={tag.id}>
                {tag.name}
              </option>
            ))}
          </select>
          <button type="button" className={secondaryButtonClass} onClick={onAddTag}>
            Add tag
          </button>
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          <div>
            <h4 className="mb-3 font-semibold text-slate-900">Ingredients</h4>
            <div className="grid gap-2">
              {detail.ingredients.map((ingredient) => (
                <EditableRow
                  key={ingredient.id}
                  value={ingredient.ingredient_name}
                  meta={`${maybePlural(ingredient.quantity, ingredient.unit)} - ${ingredient.grocery_category}`}
                  onSave={(value) => onUpdateIngredient(ingredient.id, value)}
                  onDelete={() => onDeleteIngredient(ingredient.id)}
                />
              ))}
            </div>
            <div className="mt-3 flex gap-2">
              <input className={inputClass} value={ingredientDraft} onChange={(event) => onIngredientDraft(event.target.value)} placeholder="Add ingredient" />
              <button type="button" className={secondaryButtonClass} onClick={onAddIngredient}>
                Add
              </button>
            </div>
          </div>
          <div>
            <h4 className="mb-3 font-semibold text-slate-900">Instructions</h4>
            <div className="grid gap-2">
              {detail.instructions.map((instruction) => (
                <EditableRow
                  key={instruction.id}
                  value={instruction.instruction_text}
                  meta={`Step ${instruction.step_number}`}
                  onSave={(value) => onUpdateInstruction(instruction.id, value)}
                  onDelete={() => onDeleteInstruction(instruction.id)}
                />
              ))}
            </div>
            <div className="mt-3 flex gap-2">
              <input className={inputClass} value={instructionDraft} onChange={(event) => onInstructionDraft(event.target.value)} placeholder="Add instruction" />
              <button type="button" className={secondaryButtonClass} onClick={onAddInstruction}>
                Add
              </button>
            </div>
          </div>
        </div>

        <div className="grid gap-4 rounded-lg border border-stone-200 bg-stone-50 p-4">
          <div className="flex flex-wrap gap-2">
            <button type="button" className={secondaryButtonClass} onClick={onMarkFavorite}>
              Mark favorite
            </button>
            <button type="button" className={secondaryButtonClass} onClick={onDoNotSuggest}>
              Do not suggest
            </button>
            <button type="button" className={secondaryButtonClass} onClick={onNeedsModification}>
              Needs modification
            </button>
          </div>
          <div className="grid gap-3 md:grid-cols-[120px_160px_1fr_auto]">
            <select className={inputClass} value={feedbackDraft.overall_rating} onChange={(event) => onFeedbackDraft({ ...feedbackDraft, overall_rating: event.target.value })}>
              <option value="">Rating</option>
              {[5, 4, 3, 2, 1].map((rating) => (
                <option key={rating} value={rating}>
                  {rating}/5
                </option>
              ))}
            </select>
            <select className={inputClass} value={feedbackDraft.would_make_again} onChange={(event) => onFeedbackDraft({ ...feedbackDraft, would_make_again: event.target.value })}>
              <option value="yes">Make again</option>
              <option value="maybe">Maybe</option>
              <option value="no">No</option>
            </select>
            <input className={inputClass} placeholder="Notes after making it" value={feedbackDraft.notes} onChange={(event) => onFeedbackDraft({ ...feedbackDraft, notes: event.target.value })} />
            <button type="button" className={buttonClass} onClick={onSaveFeedback}>
              Add feedback
            </button>
          </div>
          <SimpleList
            empty="No feedback yet."
            rows={feedback.slice(0, 5).map((item) => ({
              key: String(item.id),
              title: `${item.overall_rating ?? "?"}/5 - ${item.would_make_again ?? "maybe"}`,
              meta: `${item.date_made ?? item.created_at.slice(0, 10)}${item.notes ? ` - ${item.notes}` : ""}`,
            }))}
          />
        </div>

        <button type="button" className="inline-flex min-h-10 w-fit items-center gap-2 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-sm font-semibold text-rose-800 transition hover:bg-rose-100" onClick={onDeleteRecipe}>
          <Trash2 className="h-4 w-4" aria-hidden="true" />
          Archive recipe
        </button>
      </div>
    </Panel>
  );
}

function MealEntryList({
  entries,
  recipeName,
  empty,
  onRate,
  openSwapEntryId,
  swapOptions,
  onOpenSwap,
  onSwap,
  onStatus,
}: {
  entries: MealPlanEntry[];
  recipeName: (recipeId: number | null) => string;
  empty: string;
  onRate: (entry: MealPlanEntry, rating: -1 | 1) => void;
  openSwapEntryId: number | null;
  swapOptions: Record<number, MealPlanEntrySwapOption[]>;
  onOpenSwap: (entry: MealPlanEntry) => void;
  onSwap: (entry: MealPlanEntry, option: MealPlanEntrySwapOption) => void;
  onStatus: (entry: MealPlanEntry, status: string) => void;
}) {
  if (entries.length === 0) return <p className="text-sm text-stone-500">{empty}</p>;
  return (
    <div className="grid gap-3">
      {entries.map((entry) => (
        <div key={entry.id} className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2">
          <p className="font-medium text-slate-900">{recipeName(entry.recipe_id)}</p>
          {entry.recipe_id == null && entry.notes ? <p className="mt-1 text-xs text-amber-700">{entry.notes}</p> : null}
          <p className="mt-1 text-sm capitalize text-stone-500">
            {entry.meal_slot.replace("_", " ")} - {entry.status}
          </p>
          {entry.recipe_id != null ? (
            <div className="mt-2 flex flex-wrap items-start gap-2">
              <MealRatingButtons entry={entry} onRate={onRate} />
              <MealSwapMenu
                entry={entry}
                isOpen={openSwapEntryId === entry.id}
                options={swapOptions[entry.id]}
                onToggle={onOpenSwap}
                onSwap={onSwap}
              />
            </div>
          ) : null}
          <div className="mt-2 flex flex-wrap gap-1">
            {(entry.recipe_id == null ? ["skipped", "moved"] : ["cooked", "skipped", "moved"]).map((status) => (
              <button key={status} type="button" className="rounded border border-stone-300 bg-white px-2 py-1 text-xs capitalize" onClick={() => onStatus(entry, status)}>
                {status}
              </button>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

function MealRatingButtons({ entry, onRate }: { entry: MealPlanEntry; onRate: (entry: MealPlanEntry, rating: -1 | 1) => void }) {
  return (
    <div className="mt-2 flex items-center gap-1" aria-label={`Meal rating for entry ${entry.id}`}>
      <button
        type="button"
        className={`min-h-11 min-w-11 rounded border px-2 text-xs font-semibold ${entry.rating === 1 ? "border-emerald-300 bg-emerald-50 text-emerald-800" : "border-stone-300 bg-white text-stone-600"}`}
        aria-label="Thumbs up this meal"
        aria-pressed={entry.rating === 1}
        onClick={() => onRate(entry, 1)}
      >
        👍
      </button>
      <button
        type="button"
        className={`min-h-11 min-w-11 rounded border px-2 text-xs font-semibold ${entry.rating === -1 ? "border-rose-300 bg-rose-50 text-rose-800" : "border-stone-300 bg-white text-stone-600"}`}
        aria-label="Thumbs down this meal"
        aria-pressed={entry.rating === -1}
        onClick={() => onRate(entry, -1)}
      >
        👎
      </button>
    </div>
  );
}

function MealSwapMenu({
  entry,
  isOpen,
  options,
  onToggle,
  onSwap,
}: {
  entry: MealPlanEntry;
  isOpen: boolean;
  options: MealPlanEntrySwapOption[] | undefined;
  onToggle: (entry: MealPlanEntry) => void;
  onSwap: (entry: MealPlanEntry, option: MealPlanEntrySwapOption) => void;
}) {
  return (
    <div className="relative">
      <button
        type="button"
        className="min-h-11 rounded-md border border-stone-300 bg-white px-3 py-2 text-xs font-semibold text-cyan-800 shadow-sm hover:bg-cyan-50"
        aria-expanded={isOpen}
        aria-haspopup="menu"
        onClick={() => onToggle(entry)}
      >
        Swap
      </button>
      {isOpen ? (
        <div className="absolute right-0 z-30 mt-2 w-72 rounded-lg border border-stone-200 bg-white p-2 shadow-xl" role="menu">
          <p className="px-2 pb-2 text-xs font-semibold uppercase tracking-wide text-stone-500">Best alternatives</p>
          {options === undefined ? <p className="px-2 py-3 text-sm text-stone-500">Finding swaps...</p> : null}
          {options?.length === 0 ? <p className="px-2 py-3 text-sm text-stone-500">No other recipes match this slot yet.</p> : null}
          {options?.map((option) => (
            <button
              key={option.recipe.id}
              type="button"
              role="menuitem"
              className="block min-h-11 w-full rounded-md px-2 py-2 text-left text-sm hover:bg-stone-50 focus:bg-stone-50"
              onClick={() => onSwap(entry, option)}
            >
              <span className="block font-semibold text-slate-900">{option.recipe.title}</span>
              <span className="block text-xs text-stone-500">
                {option.recipe.meal_type} · {option.recipe.total_minutes ? `${option.recipe.total_minutes} min · ` : ""}score {Math.round(option.score)}
              </span>
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}

function PlanGroceryListModal({ groceryList, onClose, onCopy }: { groceryList: PlanGroceryList; onClose: () => void; onCopy: () => void }) {
  const grouped = groceryList.items.reduce<Record<string, typeof groceryList.items>>((current, item) => {
    const category = item.grocery_category || "Other";
    current[category] = [...(current[category] ?? []), item];
    return current;
  }, {});
  return (
    <div className="fixed inset-0 z-50 flex items-end bg-slate-950/40 p-0 sm:items-center sm:justify-center sm:p-4" role="dialog" aria-modal="true" aria-labelledby="plan-grocery-list-title">
      <div className="max-h-[88vh] w-full overflow-auto rounded-t-2xl bg-white p-4 shadow-xl sm:max-w-2xl sm:rounded-2xl sm:p-6">
        <div className="flex items-start justify-between gap-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-cyan-700">Meal plan grocery list</p>
            <h3 id="plan-grocery-list-title" className="mt-1 text-xl font-semibold text-slate-950">
              {groceryList.meal_plan_name}
            </h3>
            <p className="mt-1 text-sm text-stone-600">
              {groceryList.items.length} item{groceryList.items.length === 1 ? "" : "s"} aggregated from planned recipes.
            </p>
          </div>
          <button type="button" className={secondaryButtonClass} onClick={onClose}>
            Close
          </button>
        </div>
        <div className="mt-4 flex flex-wrap gap-2">
          <button type="button" className={buttonClass} onClick={onCopy}>
            <Copy className="h-4 w-4" aria-hidden="true" />
            Copy checklist
          </button>
        </div>
        <div className="mt-5 grid gap-5">
          {Object.entries(grouped).map(([category, items]) => (
            <section key={category}>
              <h4 className="mb-2 text-sm font-semibold text-slate-900">{category}</h4>
              <div className="grid gap-2">
                {items.map((item) => (
                  <div key={`${item.normalized_ingredient_name}-${item.unit ?? "unitless"}`} className="rounded-md border border-stone-200 bg-stone-50 p-3">
                    <div className="flex flex-col gap-1 sm:flex-row sm:items-start sm:justify-between">
                      <div className={item.in_pantry ? "text-stone-500 line-through" : "text-slate-950"}>
                        <span className="font-semibold">{item.ingredient_name}</span>
                        <span className="ml-2 text-sm">{maybePlural(item.quantity, item.unit)}</span>
                      </div>
                      {item.in_pantry ? (
                        <span className="rounded-full bg-emerald-50 px-2 py-1 text-xs font-semibold text-emerald-800">
                          Pantry: {maybePlural(item.pantry_quantity, item.pantry_unit)}
                        </span>
                      ) : null}
                    </div>
                    {item.source_recipe_titles.length ? (
                      <p className="mt-2 text-xs text-stone-500">For {item.source_recipe_titles.join(", ")}</p>
                    ) : null}
                  </div>
                ))}
              </div>
            </section>
          ))}
          {groceryList.items.length === 0 ? <p className="text-sm text-stone-500">No recipe ingredients found for this plan.</p> : null}
        </div>
      </div>
    </div>
  );
}

function EditableRow({ value, meta, onSave, onDelete }: { value: string; meta: string; onSave: (value: string) => void; onDelete: () => void }) {
  const [draft, setDraft] = useState(value);
  useEffect(() => setDraft(value), [value]);
  return (
    <div className="rounded-md border border-stone-200 bg-stone-50 p-3">
      <input className={`${inputClass} w-full bg-white`} value={draft} onChange={(event) => setDraft(event.target.value)} />
      <p className="mt-1 text-xs text-stone-500">{meta}</p>
      <div className="mt-2 flex gap-2">
        <button type="button" className={secondaryButtonClass} onClick={() => onSave(draft)}>
          Save
        </button>
        <button type="button" className={secondaryButtonClass} onClick={onDelete}>
          Remove
        </button>
      </div>
    </div>
  );
}

function KnownWorkingSitesHint({ sources, onPick, compact = false }: { sources: RecipeSiteRecommendedSource[]; onPick: (source: RecipeSiteRecommendedSource) => void; compact?: boolean }) {
  if (sources.length === 0) return null;
  return (
    <div className={compact ? "mt-3" : "rounded-md border border-stone-200 bg-stone-50 p-3 text-sm"}>
      <p className={compact ? "text-xs font-semibold uppercase tracking-wide text-amber-900" : "font-medium text-slate-800"}>Sites known to work</p>
      <div className="mt-2 flex flex-wrap gap-2">
        {sources.map((source) => (
          <button
            key={source.url}
            type="button"
            className="min-h-10 rounded-full border border-stone-300 bg-white px-3 py-1 text-sm font-medium text-slate-700 hover:border-cyan-700 hover:text-cyan-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700"
            onClick={() => onPick(source)}
          >
            {source.name}
          </button>
        ))}
      </div>
    </div>
  );
}

function SiteImportRunSummary({ run, candidates, items }: { run: RecipeSiteImportRun; candidates: RecipeSiteCandidateUrl[]; items: RecipeBulkImportItem[] }) {
  const failedCandidates = candidates.filter((candidate) => candidate.status === "failed");
  const blockedCandidates = failedCandidates.filter((candidate) => isBlockedRecipeImportMessage(candidate.error_message));
  const previewedItems = items.filter((item) => item.status === "previewed");
  const duplicateItems = items.filter((item) => item.status === "duplicate");
  const failedItems = items.filter((item) => item.status === "failed");
  const nonRecipeCount = run.non_recipe_urls_found || candidates.filter((candidate) => candidate.status === "not_recipe").length;

  return (
    <div className="mb-4 rounded-md border border-stone-200 bg-stone-50 p-4 text-sm">
      <div className="grid gap-3 sm:grid-cols-4">
        <StatusLine label="Run status" value={run.status} />
        <StatusLine label="Sitemap URLs" value={String(run.sitemap_total_urls_found || "unknown")} />
        <StatusLine label="Candidates queued" value={String(candidates.length)} />
        <StatusLine label="Validated recipes" value={String(run.recipe_urls_found || previewedItems.length + duplicateItems.length)} />
        <StatusLine label="Non-recipes filtered" value={String(nonRecipeCount)} />
        <StatusLine label="Skipped sitemap URLs" value={String(run.sitemap_urls_skipped)} />
        <StatusLine label="Ready previews" value={String(previewedItems.length)} />
        <StatusLine label="Imported" value={String(run.recipes_imported)} />
      </div>
      <p className="mt-3 text-stone-600">
        {blockedCandidates.length > 0
          ? "The source site refused automated access for these pages. That means the app cannot import them with the normal local-first fetcher."
          : failedCandidates.length + failedItems.length > 0
            ? "Some pages could not be previewed. The exact reason is shown on each candidate row below."
            : nonRecipeCount > 0
              ? "The importer checked candidate pages and filtered out pages without schema.org Recipe metadata."
            : duplicateItems.length > 0
              ? "Some recipes were already in your library and were skipped as duplicates."
              : previewedItems.length > 0
                ? "Select the previews you want to save to your recipe library."
                : "Parse previews to check whether these candidate pages contain structured Recipe data."}
      </p>
    </div>
  );
}

function MaxPagesGuidance({ run, items, currentMaxPages }: { run: RecipeSiteImportRun | null; items: RecipeBulkImportItem[]; currentMaxPages: number | null }) {
  if (!run || run.sitemap_total_urls_found === 0) {
    return <p className="mt-3 text-xs leading-5">No sitemap inventory yet. With auto-count enabled, discovery will inspect the sitemap and choose the candidate page count for this run. If the backend times out on a huge site, switch auto-count off and retry a smaller manual batch.</p>;
  }

  const totalUrls = run.sitemap_total_urls_found;
  const queued = run.candidate_urls_found;
  const validated = run.recipe_urls_found;
  const checked = items.filter((item) => ["previewed", "duplicate", "failed", "needs_review", "imported"].includes(item.status)).length;
  const displayedMaxPages = currentMaxPages ?? run.max_pages;
  const currentEstimate = estimateRecipeYield(displayedMaxPages, run, items);
  const largeEstimate = estimateRecipeYield(siteImportMaxPagesLimit, run, items);
  const capHit = queued >= run.max_pages && totalUrls > queued;

  return (
    <div className="mt-3 rounded-md border border-cyan-100 bg-white p-3 text-xs leading-5 text-stone-600">
      <p>
        Last opened run found <strong className="text-slate-800">{totalUrls}</strong> sitemap URL{totalUrls === 1 ? "" : "s"} and queued{" "}
        <strong className="text-slate-800">{queued}</strong> candidate page{queued === 1 ? "" : "s"}.
      </p>
      {checked > 0 ? (
        <p className="mt-1">
          Preview validation found <strong className="text-slate-800">{validated}</strong> recipe page{validated === 1 ? "" : "s"} from{" "}
          <strong className="text-slate-800">{checked}</strong> checked page{checked === 1 ? "" : "s"}.
          {currentEstimate ? ` At the current ${displayedMaxPages}-page batch size, expect about ${currentEstimate} importable recipes.` : ""}
          {largeEstimate ? ` A ${siteImportMaxPagesLimit}-page batch would estimate about ${largeEstimate}.` : ""}
        </p>
      ) : (
        <p className="mt-1">Parse previews to learn what fraction of queued pages are actual recipes.</p>
      )}
      {capHit ? <p className="mt-1 font-medium text-cyan-900">This run hit the Max pages cap. Use 250 for a larger batch from this catalogue.</p> : null}
    </div>
  );
}

function importProgressTips(progress: ImportProgress) {
  if (progress.state === "running") {
    if (progress.operation === "site-discovery") return ["You can leave this page open while discovery runs.", "Large sitemaps can take a bit, but this should not spin forever."];
    if (progress.operation === "site-previews") return ["Previews are checked in batches to keep the app responsive.", "Save only the recipes that actually preview cleanly."];
    return ["The app is fetching the page and reading structured Recipe metadata."];
  }

  const lower = progress.detail.toLowerCase();
  if (progress.state === "success") {
    if (progress.operation === "site-discovery") return ["Next: build previews, then select the recipes you actually want to save.", "Rows that do not preview can be ignored if enough recipes are ready."];
    if (progress.operation === "bulk-import") return ["Imported recipes now appear in the recipe library and can feed meal plans and grocery lists."];
    return ["Open the recipe or import review below to check what was saved."];
  }

  if (lower.includes("timed out") || lower.includes("request did not finish")) {
    return ["Refresh the import run before retrying; the server may have saved partial progress.", "For large recipe catalogues, import the ready recipes first instead of waiting for every page."];
  }
  if (isBackendReachabilityMessage(progress.detail)) {
    return ["Try again once the server connection is back.", "For large recipe sites, switch auto-count off and try a smaller manual Max pages batch first."];
  }
  if (lower.includes("refused automated access") || lower.includes("restricted") || lower.includes("blocked") || lower.includes("login")) {
    return ["This site is not accessible to the normal importer. The app will not bypass login, paywalls, CAPTCHAs, or bot protections.", "Try a site with public schema.org Recipe metadata, or import individual recipes from another source."];
  }
  if (lower.includes("schema.org") || lower.includes("metadata") || lower.includes("not contain")) {
    return ["The page did not expose structured Recipe data the importer can trust.", "Try a different page from the same site, or add the recipe manually."];
  }
  return ["Open the import run below for details, then retry with a smaller page limit or a more specific recipe/category URL."];
}

function ImportProgressPanel({ progress }: { progress: ImportProgress | null }) {
  if (!progress) return null;

  const tone =
    progress.state === "error"
      ? "border-rose-200 bg-rose-50 text-rose-900"
      : progress.state === "success"
        ? "border-emerald-200 bg-emerald-50 text-emerald-950"
        : "border-cyan-200 bg-cyan-50 text-cyan-950";
  const Icon = progress.state === "error" ? AlertTriangle : progress.state === "success" ? CheckCircle2 : Loader2;
  const tips = importProgressTips(progress);

  return (
    <section className={`rounded-lg border p-4 shadow-sm lg:col-span-2 ${tone}`} role={progress.state === "error" ? "alert" : "status"} aria-live="polite">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex gap-3">
          <Icon className={`mt-0.5 h-5 w-5 shrink-0 ${progress.state === "running" ? "animate-spin" : ""}`} aria-hidden="true" />
          <div>
            <p className="font-semibold">{progress.title}</p>
            <p className="mt-1 text-sm leading-5 opacity-85">{progress.detail}</p>
            {progress.runId ? <p className="mt-2 text-xs font-medium opacity-70">Import run #{progress.runId}</p> : null}
          </div>
        </div>
        <span className="rounded-full border border-current/20 px-2.5 py-1 text-xs font-semibold uppercase tracking-wide">{progress.state}</span>
      </div>
      {progress.steps?.length ? (
        <ol className="mt-4 grid gap-2 sm:grid-cols-3">
          {progress.steps.map((step) => (
            <li key={step.label} className="rounded-md border border-current/15 bg-white/55 px-3 py-2 text-sm">
              <span className="block font-semibold">{step.label}</span>
              <span className="mt-1 block text-xs capitalize opacity-75">{step.status}</span>
            </li>
          ))}
        </ol>
      ) : null}
      {tips.length ? (
        <div className="mt-4 rounded-md border border-current/15 bg-white/60 px-3 py-2 text-sm">
          <p className="font-semibold">What to do next</p>
          <ul className="mt-2 grid gap-1">
            {tips.map((tip) => (
              <li key={tip} className="leading-5">- {tip}</li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}

function Panel({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
      <h3 className="mb-4 text-lg font-semibold text-slate-900">{title}</h3>
      {children}
    </section>
  );
}

function MetricCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-stone-200 bg-white px-4 py-3 shadow-sm">
      <p className="text-sm text-stone-500">{label}</p>
      <p className="mt-1 text-xl font-semibold text-slate-900">{value}</p>
    </div>
  );
}

function DuplicateRecipeCard({ label, recipe }: { label: string; recipe: Recipe }) {
  return (
    <div className="rounded-lg border border-stone-200 bg-stone-50 p-3">
      <p className="text-xs font-semibold uppercase tracking-wide text-stone-500">{label}</p>
      <h4 className="mt-1 font-semibold text-slate-900">{recipe.title}</h4>
      <p className="mt-1 text-sm text-stone-600">
        {recipe.meal_type.replace("_", " ")} - {recipe.total_minutes ?? "?"} min - {recipe.servings} servings
      </p>
      <p className="mt-2 break-words text-xs text-stone-500">{recipe.source_url || recipe.source_domain || recipe.source_type}</p>
    </div>
  );
}

function SimpleList({
  empty,
  rows,
}: {
  empty: string;
  rows: Array<{
    key: string;
    title: string;
    badge?: { label: string; className: string } | null;
    meta: string;
    actionLabel?: string;
    action?: () => void;
    secondaryActionLabel?: string;
    secondaryAction?: () => void;
    tertiaryActionLabel?: string;
    tertiaryAction?: () => void;
  }>;
}) {
  if (rows.length === 0) return <p className="text-sm text-stone-500">{empty}</p>;
  return (
    <div className="grid gap-3">
      {rows.map((row) => (
        <div key={row.key} className="flex flex-col gap-3 rounded-md border border-stone-200 bg-stone-50 px-3 py-2 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <p className="font-medium text-slate-900">{row.title}</p>
              {row.badge ? <span className={`rounded-full px-2 py-1 text-xs font-semibold ring-1 ${row.badge.className}`}>{row.badge.label}</span> : null}
            </div>
            <p className="mt-1 text-sm text-stone-500">{row.meta}</p>
          </div>
          <div className="flex shrink-0 flex-wrap gap-2">
            {row.action ? (
              <button type="button" className={secondaryButtonClass} onClick={row.action}>
                {row.actionLabel ?? "Open"}
              </button>
            ) : null}
            {row.secondaryAction ? (
              <button type="button" className={secondaryButtonClass} onClick={row.secondaryAction}>
                {row.secondaryActionLabel ?? "More"}
              </button>
            ) : null}
            {row.tertiaryAction ? (
              <button type="button" className={secondaryButtonClass} onClick={row.tertiaryAction}>
                {row.tertiaryActionLabel ?? "More"}
              </button>
            ) : null}
          </div>
        </div>
      ))}
    </div>
  );
}

function Select({ id, value, options, onChange }: { id?: string; value: string; options: string[]; onChange: (value: string) => void }) {
  return (
    <select id={id} className={inputClass} value={value} onChange={(event) => onChange(event.target.value)}>
      {options.map((option) => (
        <option key={option} value={option}>
          {option.replace("_", " ")}
        </option>
      ))}
    </select>
  );
}

function Checkbox({ label, checked, onChange }: { label: string; checked: boolean; onChange: (checked: boolean) => void }) {
  return (
    <label className="flex items-center gap-2 text-sm font-medium text-slate-700">
      <input type="checkbox" checked={checked} onChange={(event) => onChange(event.target.checked)} className="h-4 w-4 rounded border-stone-300 text-cyan-800 focus:ring-cyan-700" />
      {label}
    </label>
  );
}

function NumberInput({
  label,
  helperText,
  value,
  onChange,
  disabled = false,
  placeholder,
}: {
  label: string;
  helperText?: string;
  value: number | null;
  onChange: (value: number | null) => void;
  disabled?: boolean;
  placeholder?: string;
}) {
  const id = `number-${label.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`;
  return (
    <label className="grid gap-1 text-sm font-medium text-slate-700">
      {label}
      <input
        className={inputClass}
        type="number"
        step="0.01"
        value={value ?? ""}
        disabled={disabled}
        placeholder={placeholder}
        aria-describedby={helperText ? `${id}-help` : undefined}
        onChange={(event) => onChange(asNullableNumber(event.target.value))}
      />
      {helperText ? <span id={`${id}-help`} className="text-xs leading-5 text-stone-500">{helperText}</span> : null}
    </label>
  );
}

function SaveButton({ isSaving, label }: { isSaving: boolean; label: string }) {
  return (
    <button type="submit" className={buttonClass} disabled={isSaving}>
      {isSaving ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <CheckCircle2 className="h-4 w-4" aria-hidden="true" />}
      {label}
    </button>
  );
}

function Pill({ children }: { children: ReactNode }) {
  return <span className="rounded-full bg-white px-2 py-1 text-xs font-medium text-slate-700 ring-1 ring-stone-200">{children}</span>;
}

function MissingInstructionsBadge() {
  return (
    <span className="inline-flex rounded-full bg-amber-50 px-2 py-1 text-xs font-semibold text-amber-900 ring-1 ring-amber-200">
      Recipe is missing instructions
    </span>
  );
}

function StatusLine({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2">
      <p className="text-xs font-semibold text-stone-500">{label}</p>
      <p className="mt-1 break-words text-slate-900">{value}</p>
    </div>
  );
}

function JsonPreview({ title, value }: { title: string; value: string }) {
  let preview = value;
  try {
    preview = JSON.stringify(JSON.parse(value), null, 2);
  } catch {
    preview = value;
  }
  return (
    <div>
      <h4 className="mb-2 font-semibold text-slate-900">{title}</h4>
      <pre className="max-h-64 overflow-auto rounded-md border border-stone-200 bg-stone-50 p-3 text-xs text-slate-700">{preview}</pre>
    </div>
  );
}
