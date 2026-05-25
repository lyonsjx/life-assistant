import { useCallback, useEffect, useState } from "react";
import { getTodaysMeals, resolveApiAssetUrl } from "./api";
import { friendlyErrorMessage } from "./errorHandling";
import type { TodayMealsDaySummary, TodayMealsSummary, TodayMealSlotSummary } from "./types";

const mealSlots: Array<{ key: keyof TodayMealsDaySummary; label: string }> = [
  { key: "breakfast", label: "Breakfast" },
  { key: "lunch", label: "Lunch" },
  { key: "dinner", label: "Dinner" },
  { key: "snack", label: "Snack" },
];

type TodaysMealsWidgetProps = {
  onOpenFullPlan: () => void;
  onPickOne?: (day: "today" | "tomorrow", slot: keyof TodayMealsDaySummary) => void;
};

export default function TodaysMealsWidget({ onOpenFullPlan, onPickOne }: TodaysMealsWidgetProps) {
  const [summary, setSummary] = useState<TodayMealsSummary | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadMeals = useCallback(async (quiet = false) => {
    if (!quiet) setIsLoading(true);
    try {
      setSummary(await getTodaysMeals());
      setError(null);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to load today's meals"));
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadMeals();
    const handleFocus = () => void loadMeals(true);
    window.addEventListener("focus", handleFocus);
    return () => window.removeEventListener("focus", handleFocus);
  }, [loadMeals]);

  return (
    <section className="rounded-xl border border-stone-200 bg-white px-5 py-4 shadow-sm" aria-labelledby="todays-meals-heading">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-cyan-700">Meals at a glance</p>
          <h2 id="todays-meals-heading" className="mt-1 text-lg font-semibold text-slate-950">Today and tomorrow</h2>
        </div>
        <button type="button" className="min-h-10 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 hover:border-cyan-700 hover:text-cyan-800" onClick={onOpenFullPlan}>
          Open full plan
        </button>
      </div>

      {error ? <p className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</p> : null}

      <div className="mt-4 grid gap-3 md:grid-cols-2" aria-live="polite">
        <MealDayCard day="today" title="Today" meals={summary?.today ?? null} isLoading={isLoading} onPickOne={onPickOne ?? ((_day, _slot) => onOpenFullPlan())} />
        <MealDayCard day="tomorrow" title="Tomorrow" meals={summary?.tomorrow ?? null} isLoading={isLoading} onPickOne={onPickOne ?? ((_day, _slot) => onOpenFullPlan())} />
      </div>
    </section>
  );
}

function MealDayCard({
  day,
  title,
  meals,
  isLoading,
  onPickOne,
}: {
  day: "today" | "tomorrow";
  title: string;
  meals: TodayMealsDaySummary | null;
  isLoading: boolean;
  onPickOne: (day: "today" | "tomorrow", slot: keyof TodayMealsDaySummary) => void;
}) {
  return (
    <article className="rounded-lg border border-stone-200 bg-stone-50 p-3">
      <h3 className="text-sm font-semibold text-slate-950">{title}</h3>
      <div className="mt-3 grid gap-2">
        {mealSlots.map((slot) => (
          <MealSlotRow
            key={slot.key}
            day={day}
            label={slot.label}
            slot={slot.key}
            meal={meals?.[slot.key] ?? null}
            isLoading={isLoading && meals === null}
            onPickOne={onPickOne}
          />
        ))}
      </div>
    </article>
  );
}

function MealSlotRow({
  day,
  label,
  slot,
  meal,
  isLoading,
  onPickOne,
}: {
  day: "today" | "tomorrow";
  label: string;
  slot: keyof TodayMealsDaySummary;
  meal: TodayMealSlotSummary | null;
  isLoading: boolean;
  onPickOne: (day: "today" | "tomorrow", slot: keyof TodayMealsDaySummary) => void;
}) {
  if (isLoading) {
    return (
      <div className="flex min-h-14 items-center justify-between gap-3 rounded-md bg-white px-3 py-2">
        <span className="h-3 w-20 rounded-full bg-stone-200" />
        <span className="h-3 w-28 rounded-full bg-stone-200" />
      </div>
    );
  }

  if (!meal) {
    return (
      <div className="flex min-h-14 items-center justify-between gap-3 rounded-md bg-white px-3 py-2">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-stone-500">{label}</p>
          <p className="mt-0.5 text-sm text-stone-400">No meal planned</p>
        </div>
        <button type="button" className="min-h-10 rounded-md px-2 py-2 text-sm font-semibold text-cyan-800 underline underline-offset-2" onClick={() => onPickOne(day, slot)}>
          + Pick one
        </button>
      </div>
    );
  }

  const imageSrc = resolveApiAssetUrl(meal.image_url);
  return (
    <div className="flex min-h-14 items-center gap-3 rounded-md bg-white px-3 py-2">
      {imageSrc ? <img src={imageSrc} alt="" className="h-11 w-11 shrink-0 rounded-md object-cover" loading="lazy" referrerPolicy="no-referrer" /> : null}
      <div className="min-w-0 flex-1">
        <p className="text-xs font-semibold uppercase tracking-wide text-stone-500">{label}</p>
        <p className="mt-0.5 truncate text-sm font-semibold text-slate-900">{meal.recipe_title}</p>
      </div>
      <span className="shrink-0 text-xs font-medium text-stone-500">{meal.total_minutes ? `${meal.total_minutes} min` : "time ?"}</span>
    </div>
  );
}
