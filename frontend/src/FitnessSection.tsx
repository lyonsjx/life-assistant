import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { friendlyErrorMessage } from "./errorHandling";
import type { ReactNode } from "react";
import { Activity, AlertTriangle, CalendarPlus, CheckCircle2, Loader2, Medal, RefreshCw, SkipForward, Trophy } from "lucide-react";

import {
  clearGarminSession,
  completeLiftingWorkout,
  completeRunningWorkout,
  connectGarmin,
  createLiftingLog,
  createLiftingWorkout,
  createLiftingWorkoutFromTemplate,
  createRunLog,
  createRunningWorkout,
  disconnectGarmin,
  generateDefaultHybridFitnessPlan,
  getFitnessDashboard,
  getFitnessPlacementSmoke,
  getFitnessPlans,
  getGarminActivities,
  getGarminDailySteps,
  getGarminSleep,
  getGarminStatus,
  getGarminSummary,
  getGarminSyncRuns,
  getGarminVo2Max,
  getLiftingAllTimePrs,
  getLiftingExercises,
  getLiftingHeadlineStats,
  getLiftingProgress,
  getLiftingWorkoutSummary,
  getLiftingWeeklyTonnage,
  getLiftingTemplate,
  getLiftingTemplates,
  getLiftingWorkouts,
  getRecentLiftingPrs,
  getRunningWorkouts,
  recalculateFitnessMetrics,
  rescheduleLiftingWorkout,
  requestLiftingWorkoutSchedule,
  requestRunningWorkoutSchedule,
  runFitnessPlacementSmoke,
  skipLiftingWorkout,
  skipRunningWorkout,
  syncGarminAll,
  updateLiftingExerciseTemplate,
  uploadWorkoutPlanImport,
} from "./api";
import { DataCardList, DataToolbar } from "./components/data";
import { FormField, fieldDescribedBy } from "./components/forms";
import { EmptyState, ErrorState, LoadingState, RetryButton, StatusBadge, useConfirmDialog } from "./components/ui";
import ModuleInsightsPanel from "./ModuleInsightsPanel";
import ExerciseProgressDrawer from "./ExerciseProgressDrawer";
import PostWorkoutSummary from "./PostWorkoutSummary";
import type {
  FitnessDashboardSummary,
  FitnessPlacementSmokeResult,
  FitnessPlan,
  GarminActivityImport,
  GarminDailyStepMetric,
  GarminSleepMetric,
  GarminStatus,
  GarminSummary,
  GarminSyncRun,
  GarminVO2MaxMetric,
  AllTimePR,
  HeadlineStats,
  LiftingExerciseTemplate,
  LiftingWorkoutFromTemplateRequest,
  LiftingWorkoutRescheduleRequest,
  LiftingProgressExercise,
  LiftingProgressWeek,
  LiftingWorkout,
  LiftingWorkoutSummary,
  LiftingWorkoutTemplate,
  LiftingWorkoutTemplateDetail,
  NewLiftingSetLog,
  NewLiftingWorkout,
  NewRunLog,
  NewRunningWorkout,
  PRRecord,
  RunningWorkout,
  WorkoutPlanImportSummary,
} from "./types";

type FitnessView = "dashboard" | "running" | "lifting" | "templates" | "activity" | "plans" | "progress" | "garmin" | "review";

const today = new Date();
const localToday = new Date(today.getTime() - today.getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
const tomorrow = new Date(today);
tomorrow.setDate(today.getDate() + 1);
const localTomorrow = new Date(tomorrow.getTime() - tomorrow.getTimezoneOffset() * 60_000).toISOString().slice(0, 10);

const initialRun: NewRunningWorkout = {
  fitness_plan_id: null,
  title: "Easy Run",
  workout_type: "easy",
  planned_date: localToday,
  planned_distance: 4,
  planned_distance_unit: "mi",
  planned_duration_minutes: 40,
  planned_intensity: "easy",
  target_pace: null,
  status: "planned",
  schedule_request_id: null,
  planner_time_block_id: null,
  notes: null,
};

const initialLift: NewLiftingWorkout = {
  fitness_plan_id: null,
  workout_template_id: null,
  title: "Upper A",
  planned_date: localToday,
  planned_duration_minutes: 60,
  focus: "upper",
  status: "planned",
  schedule_request_id: null,
  planner_time_block_id: null,
  notes: null,
};

const initialAdhocLift: LiftingWorkoutFromTemplateRequest = {
  workout_template_id: 0,
  planned_date: localTomorrow,
  start_time: null,
  end_time: null,
};

const initialRunLog: NewRunLog = {
  running_workout_id: null,
  date: localToday,
  distance: 4,
  distance_unit: "mi",
  duration_minutes: 40,
  average_pace: null,
  average_heart_rate: null,
  max_heart_rate: null,
  perceived_effort: 5,
  route_name: null,
  weather: null,
  notes: null,
  source: "manual",
  garmin_activity_id: null,
  calories: null,
  cadence: null,
  elevation_gain: null,
  training_effect: null,
  vo2_max: null,
};

const initialLiftLog: NewLiftingSetLog = {
  lifting_workout_id: null,
  exercise_name: "Back Squat",
  set_number: 1,
  reps: 5,
  weight: null,
  weight_unit: "lb",
  duration_seconds: null,
  distance: null,
  distance_unit: null,
  perceived_effort: 7,
  completed: true,
  notes: null,
};

const tabs: { id: FitnessView; label: string }[] = [
  { id: "lifting", label: "Workouts" },
  { id: "templates", label: "Program" },
  { id: "activity", label: "Manual log" },
  { id: "garmin", label: "Garmin" },
];

function weekStartKey() {
  const now = new Date();
  const monday = new Date(now);
  monday.setDate(now.getDate() - ((now.getDay() + 6) % 7));
  return new Date(monday.getTime() - monday.getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
}

function numberOrNull(value: string): number | null {
  return value === "" ? null : Number(value);
}

function optionalTime(value: string | null | undefined) {
  return value ? value : null;
}

function formatDate(value: string | null | undefined) {
  if (!value) return "No date";
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" }).format(new Date(`${value}T00:00:00`));
}

function isActiveWorkoutStatus(status: string) {
  return ["planned", "scheduled"].includes(status.toLowerCase());
}

function formatDateTime(value: string | null | undefined) {
  if (!value) return "Not yet";
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }).format(new Date(value));
}

function formatDuration(seconds: number | null | undefined) {
  if (!seconds || seconds <= 0) return "duration unknown";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  const remainder = minutes % 60;
  return remainder ? `${hours}h ${remainder}m` : `${hours}h`;
}

function settledValue<T>(result: PromiseSettledResult<T>, fallback: T): T {
  return result.status === "fulfilled" ? result.value : fallback;
}

const inputClass = "min-h-11 rounded-md border border-stone-300 px-3 py-2 text-sm outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100";
const buttonClass = "inline-flex min-h-11 items-center justify-center gap-2 rounded-md bg-cyan-800 px-4 py-2 text-sm font-semibold text-white transition hover:bg-cyan-900 disabled:cursor-not-allowed disabled:bg-stone-400";
const secondaryButtonClass = "inline-flex min-h-11 items-center justify-center gap-2 rounded-md border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800 disabled:cursor-not-allowed disabled:opacity-60";

type FitnessSectionProps = {
  onStartLiftingWorkout?: (workoutId: number) => void;
  onScheduleChanged?: () => Promise<void> | void;
};

export default function FitnessSection({ onStartLiftingWorkout, onScheduleChanged }: FitnessSectionProps) {
  const { confirm, confirmationDialog } = useConfirmDialog();
  const [activeTab, setActiveTab] = useState<FitnessView>("lifting");
  const [dashboard, setDashboard] = useState<FitnessDashboardSummary | null>(null);
  const [plans, setPlans] = useState<FitnessPlan[]>([]);
  const [runs, setRuns] = useState<RunningWorkout[]>([]);
  const [lifts, setLifts] = useState<LiftingWorkout[]>([]);
  const [templates, setTemplates] = useState<LiftingWorkoutTemplate[]>([]);
  const [templateDetails, setTemplateDetails] = useState<Record<number, LiftingWorkoutTemplateDetail>>({});
  const [liftingProgress, setLiftingProgress] = useState<LiftingProgressExercise[]>([]);
  const [trackedExercises, setTrackedExercises] = useState<string[]>([]);
  const [trackedExerciseProgress, setTrackedExerciseProgress] = useState<LiftingProgressExercise[]>([]);
  const [recentPrs, setRecentPrs] = useState<PRRecord[]>([]);
  const [weeklyTonnage, setWeeklyTonnage] = useState<LiftingProgressWeek[]>([]);
  const [headlineStats, setHeadlineStats] = useState<HeadlineStats | null>(null);
  const [allTimePrs, setAllTimePrs] = useState<AllTimePR[]>([]);
  const [latestLiftSummary, setLatestLiftSummary] = useState<LiftingWorkoutSummary | null>(null);
  const [selectedExercise, setSelectedExercise] = useState<string | null>(null);
  const [garminStatus, setGarminStatus] = useState<GarminStatus | null>(null);
  const [garminSummary, setGarminSummary] = useState<GarminSummary | null>(null);
  const [garminSyncRuns, setGarminSyncRuns] = useState<GarminSyncRun[]>([]);
  const [garminActivities, setGarminActivities] = useState<GarminActivityImport[]>([]);
  const [garminSteps, setGarminSteps] = useState<GarminDailyStepMetric[]>([]);
  const [garminVo2, setGarminVo2] = useState<GarminVO2MaxMetric[]>([]);
  const [garminSleep, setGarminSleep] = useState<GarminSleepMetric[]>([]);
  const [placementSmoke, setPlacementSmoke] = useState<FitnessPlacementSmokeResult | null>(null);
  const [garminEmail, setGarminEmail] = useState("");
  const [garminPassword, setGarminPassword] = useState("");
  const [garminActivityQuery, setGarminActivityQuery] = useState("");
  const [garminActivityTypeFilter, setGarminActivityTypeFilter] = useState("");
  const [garminActivitySort, setGarminActivitySort] = useState("newest");
  const [garminSyncStatusFilter, setGarminSyncStatusFilter] = useState("");
  const [runForm, setRunForm] = useState<NewRunningWorkout>(initialRun);
  const [liftForm, setLiftForm] = useState<NewLiftingWorkout>(initialLift);
  const [showAdhocLiftForm, setShowAdhocLiftForm] = useState(false);
  const [adhocLiftForm, setAdhocLiftForm] = useState<LiftingWorkoutFromTemplateRequest>(initialAdhocLift);
  const [movingLiftId, setMovingLiftId] = useState<number | null>(null);
  const [moveLiftForm, setMoveLiftForm] = useState<LiftingWorkoutRescheduleRequest>({
    planned_date: localTomorrow,
    start_time: null,
    end_time: null,
    notes_for_change: null,
    target_date_conflict_strategy: "keep",
    swap_with_lifting_workout_id: null,
  });
  const [completedLiftSummary, setCompletedLiftSummary] = useState<LiftingWorkoutSummary | null>(null);
  const [runLogForm, setRunLogForm] = useState<NewRunLog>(initialRunLog);
  const [liftLogForm, setLiftLogForm] = useState<NewLiftingSetLog>(initialLiftLog);
  const [planImportMode, setPlanImportMode] = useState<"merge" | "replace">("merge");
  const [planImportFile, setPlanImportFile] = useState<File | null>(null);
  const [planImportResult, setPlanImportResult] = useState<WorkoutPlanImportSummary | null>(null);
  const [showPlanImport, setShowPlanImport] = useState(false);
  const [loadingTemplateId, setLoadingTemplateId] = useState<number | null>(null);
  const planImportInputRef = useRef<HTMLInputElement | null>(null);
  const garminLoadedRef = useRef(false);
  const [isLoading, setIsLoading] = useState(true);
  const [isGarminLoading, setIsGarminLoading] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [warning, setWarning] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const weekStart = useMemo(() => weekStartKey(), []);
  const plannedRuns = useMemo(
    () => runs.filter((run) => run.planned_date >= localToday && ["planned", "scheduled"].includes(run.status)).sort((first, second) => first.planned_date.localeCompare(second.planned_date)),
    [runs],
  );
  const plannedLifts = useMemo(
    () => lifts.filter((lift) => lift.planned_date >= localToday && ["planned", "scheduled"].includes(lift.status)).sort((first, second) => first.planned_date.localeCompare(second.planned_date)),
    [lifts],
  );

  async function loadFitness() {
    setIsLoading(true);
    setError(null);
    setWarning(null);
    try {
      const [liftData, templateData] = await Promise.all([
        getLiftingWorkouts(),
        getLiftingTemplates(),
      ]);
      setLifts(liftData);
      setTemplates(templateData);
      setTemplateDetails((current) => {
        const next: Record<number, LiftingWorkoutTemplateDetail> = {};
        for (const template of templateData) {
          if (current[template.id]) next[template.id] = current[template.id];
        }
        return next;
      });
      const latestCompletedLift = [...liftData]
        .filter((lift) => lift.status === "completed")
        .sort((left, right) => (right.updated_at ?? right.created_at).localeCompare(left.updated_at ?? left.created_at))[0];
      const [liftingProgressData, trackedExerciseData, recentPrData, weeklyTonnageData, headlineStatsData, allTimePrData, latestLiftSummaryData] = await Promise.allSettled([
        getLiftingProgress(12, ["Back Squat", "Deadlift", "Bench Press", "Overhead Press"]),
        getLiftingExercises(),
        getRecentLiftingPrs(),
        getLiftingWeeklyTonnage(12),
        getLiftingHeadlineStats(4),
        getLiftingAllTimePrs(10),
        latestCompletedLift ? getLiftingWorkoutSummary(latestCompletedLift.id) : Promise.resolve(null),
      ]);
      setLiftingProgress(settledValue(liftingProgressData, []));
      setTrackedExercises(settledValue(trackedExerciseData, []));
      setRecentPrs(settledValue(recentPrData, []));
      setWeeklyTonnage(settledValue(weeklyTonnageData, []));
      setHeadlineStats(settledValue(headlineStatsData, null));
      setAllTimePrs(settledValue(allTimePrData, []));
      setLatestLiftSummary(settledValue(latestLiftSummaryData, null));

      if ([liftingProgressData, trackedExerciseData, recentPrData, weeklyTonnageData, headlineStatsData, allTimePrData, latestLiftSummaryData].some((result) => result.status === "rejected")) {
        setWarning("Your workouts loaded, but part of the progress summary could not refresh.");
      }
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to load fitness data"));
    } finally {
      setIsLoading(false);
    }
  }

  async function loadGarmin() {
    setIsGarminLoading(true);
    setWarning(null);
    try {
      const [statusData, summaryData, syncRunData, activitiesData, stepsData, vo2Data, sleepData] = await Promise.allSettled([
        getGarminStatus(),
        getGarminSummary(),
        getGarminSyncRuns(),
        getGarminActivities(),
        getGarminDailySteps(),
        getGarminVo2Max(),
        getGarminSleep(),
      ]);
      setGarminStatus(settledValue(statusData, null));
      setGarminSummary(settledValue(summaryData, null));
      setGarminSyncRuns(settledValue(syncRunData, []));
      setGarminActivities(settledValue(activitiesData, []));
      setGarminSteps(settledValue(stepsData, []));
      setGarminVo2(settledValue(vo2Data, []));
      setGarminSleep(settledValue(sleepData, []));
      garminLoadedRef.current = true;
      if ([statusData, summaryData, syncRunData, activitiesData, stepsData, vo2Data, sleepData].some((result) => result.status === "rejected")) {
        setWarning("Some Garmin data could not refresh. Your saved workouts are unaffected.");
      }
    } catch (caught) {
      setWarning(friendlyErrorMessage(caught, "Unable to load Garmin data"));
    } finally {
      setIsGarminLoading(false);
    }
  }

  useEffect(() => {
    void loadFitness();
  }, []);

  useEffect(() => {
    if (activeTab !== "garmin" || garminLoadedRef.current) return;
    void loadGarmin();
  }, [activeTab]);

  useEffect(() => {
    if (!trackedExercises.length) {
      setTrackedExerciseProgress([]);
      return;
    }
    let isMounted = true;
    getLiftingProgress(12, trackedExercises.slice(0, 24))
      .then((data) => {
        if (isMounted) setTrackedExerciseProgress(data);
      })
      .catch(() => {
        if (isMounted) setTrackedExerciseProgress([]);
      });
    return () => {
      isMounted = false;
    };
  }, [trackedExercises.join("|")]);

  async function runAction(action: () => Promise<unknown>, successMessage = "Fitness action completed.") {
    setIsSaving(true);
    setError(null);
    setWarning(null);
    setMessage(null);
    try {
      await action();
      await loadFitness();
      if (activeTab === "garmin") {
        garminLoadedRef.current = false;
        await loadGarmin();
      }
      if (onScheduleChanged) {
        try {
          await onScheduleChanged();
        } catch {
          setWarning("Fitness saved, but Today or Planner did not refresh. Refresh the app if Home still looks stale.");
        }
      }
      setMessage(successMessage);
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, "Fitness could not finish that"));
    } finally {
      setIsSaving(false);
    }
  }

  async function completeLiftWithSummary(workoutId: number) {
    setIsSaving(true);
    setError(null);
    setWarning(null);
    setMessage(null);
    try {
      await completeLiftingWorkout(workoutId);
      const summary = await getLiftingWorkoutSummary(workoutId);
      await loadFitness();
      setCompletedLiftSummary(summary);
      setMessage("Lift marked complete.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to complete this lift."));
    } finally {
      setIsSaving(false);
    }
  }

  async function handleRunPlacementSmoke() {
    await runAction(async () => {
      setPlacementSmoke(await runFitnessPlacementSmoke());
    }, "Fitness placement check finished. Open Planner if any workout still needs a spot.");
  }

  async function handleDisconnectGarmin() {
    const confirmed = await confirm({
      title: "Disconnect Garmin?",
      description: "This stops future Garmin imports until you connect again. Existing imported fitness data stays in Life Assistant.",
      confirmLabel: "Disconnect",
      destructive: true,
    });
    if (confirmed) void runAction(disconnectGarmin, "Garmin disconnected. Existing imported fitness data stayed in Life Assistant.");
  }

  async function handleClearGarminSession() {
    const confirmed = await confirm({
      title: "Clear saved Garmin login?",
      description: "You will need to enter your Garmin email and password the next time Garmin requires authentication.",
      confirmLabel: "Clear saved login",
      destructive: true,
    });
    if (confirmed) void runAction(clearGarminSession, "Saved Garmin login cleared.");
  }

  async function submitRun(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await runAction(async () => {
      await createRunningWorkout(runForm);
      setRunForm(initialRun);
    }, "Run added to the plan.");
  }

  async function submitLift(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await runAction(async () => {
      await createLiftingWorkout(liftForm);
      setLiftForm(initialLift);
    }, "Lift added to the plan.");
  }

  async function submitAdhocLift(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!adhocLiftForm.workout_template_id) {
      setError("Pick a workout template first.");
      return;
    }
    await runAction(async () => {
      const workout = await createLiftingWorkoutFromTemplate({
        ...adhocLiftForm,
        start_time: optionalTime(adhocLiftForm.start_time),
        end_time: optionalTime(adhocLiftForm.end_time),
      });
      setAdhocLiftForm(initialAdhocLift);
      setShowAdhocLiftForm(false);
      if (onStartLiftingWorkout) {
        const openLogger = await confirm({
          title: "Open logger now?",
          description: `${workout.title} is on the Planner for ${formatDate(workout.planned_date)}.`,
          confirmLabel: "Open logger",
        });
        if (openLogger) onStartLiftingWorkout(workout.id);
      }
    }, "Workout added to Planner.");
  }

  function beginMoveLift(workout: LiftingWorkout) {
    setMovingLiftId(workout.id);
    setMoveLiftForm({
      planned_date: workout.planned_date,
      start_time: null,
      end_time: null,
      notes_for_change: "Moved from Fitness.",
      target_date_conflict_strategy: "keep",
      swap_with_lifting_workout_id: null,
    });
  }

  async function submitMoveLift(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (movingLiftId === null) return;
    await runAction(async () => {
      await rescheduleLiftingWorkout(movingLiftId, {
        ...moveLiftForm,
        start_time: optionalTime(moveLiftForm.start_time),
        end_time: optionalTime(moveLiftForm.end_time),
      });
      setMovingLiftId(null);
    }, "Workout moved.");
  }

  async function submitRunLog(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await runAction(async () => {
      await createRunLog(runLogForm);
      setRunLogForm(initialRunLog);
    }, "Run logged.");
  }

  async function submitLiftLog(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await runAction(async () => {
      await createLiftingLog(liftLogForm);
      setLiftLogForm(initialLiftLog);
    }, "Lift logged.");
  }

  async function submitWorkoutPlanImport(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!planImportFile) {
      planImportInputRef.current?.click();
      return;
    }
    if (planImportMode === "replace") {
      const confirmed = await confirm({
        title: "Replace lifting templates?",
        description: "This will archive current templates that are not in the uploaded plan. Historical lifting logs are preserved.",
        confirmLabel: "Replace templates",
        destructive: true,
      });
      if (!confirmed) return;
    }
    await runAction(async () => {
      const result = await uploadWorkoutPlanImport(planImportFile, planImportMode);
      setPlanImportResult(result);
      setPlanImportFile(null);
      if (planImportInputRef.current) {
        planImportInputRef.current.value = "";
      }
    }, "Workout plan imported. Planner and lifting templates were refreshed.");
  }

  async function loadTemplateDetail(templateId: number) {
    if (templateDetails[templateId]) return;
    setLoadingTemplateId(templateId);
    setError(null);
    try {
      const detail = await getLiftingTemplate(templateId);
      setTemplateDetails((current) => ({ ...current, [templateId]: detail }));
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to load template exercises."));
    } finally {
      setLoadingTemplateId(null);
    }
  }

  async function updateExerciseRest(exercise: LiftingExerciseTemplate, restSeconds: number | null) {
    await runAction(async () => {
      const updated = await updateLiftingExerciseTemplate(exercise.id, { default_rest_seconds: restSeconds });
      setTemplateDetails((current) => {
        const detail = current[exercise.workout_template_id];
        if (!detail) return current;
        return {
          ...current,
          [exercise.workout_template_id]: {
            ...detail,
            exercises: detail.exercises.map((item) => (item.id === updated.id ? updated : item)),
          },
        };
      });
    }, "Rest default saved.");
  }

  const mileagePercent = dashboard?.weekly_mileage_target ? Math.min(100, Math.round((dashboard.weekly_mileage_completed / dashboard.weekly_mileage_target) * 100)) : 0;
  const effectiveGarminSummary = garminSummary ?? dashboard?.garmin_summary ?? null;
  const latestGarminSteps = effectiveGarminSummary?.latest_steps ?? null;
  const latestGarminStepsDetail = latestGarminSteps ? `Latest imported day: ${formatDate(latestGarminSteps.date)}` : undefined;
  const garminActivityTypes = useMemo(() => Array.from(new Set(garminActivities.map((activity) => activity.activity_type).filter(Boolean) as string[])).sort(), [garminActivities]);
  const filteredGarminActivities = useMemo(() => {
    const query = garminActivityQuery.toLowerCase();
    const filtered = garminActivities.filter((activity) => {
      const queryMatches = query
        ? [activity.activity_name, activity.activity_type, activity.garmin_activity_id].some((value) => (value ?? "").toLowerCase().includes(query))
        : true;
      const typeMatches = garminActivityTypeFilter ? activity.activity_type === garminActivityTypeFilter : true;
      return queryMatches && typeMatches;
    });
    return [...filtered].sort((left, right) => {
      if (garminActivitySort === "oldest") return (left.start_time ?? "").localeCompare(right.start_time ?? "");
      if (garminActivitySort === "distance-desc") return (right.distance ?? 0) - (left.distance ?? 0);
      if (garminActivitySort === "type") return (left.activity_type ?? "").localeCompare(right.activity_type ?? "");
      return (right.start_time ?? "").localeCompare(left.start_time ?? "");
    });
  }, [garminActivities, garminActivityQuery, garminActivityTypeFilter, garminActivitySort]);
  const filteredGarminSyncRuns = useMemo(() => {
    const filtered = garminSyncRuns.filter((run) => (garminSyncStatusFilter ? run.status === garminSyncStatusFilter : true));
    return [...filtered].sort((left, right) => (right.started_at ?? "").localeCompare(left.started_at ?? ""));
  }, [garminSyncRuns, garminSyncStatusFilter]);

  return (
    <section className="grid gap-6">
      {confirmationDialog}
      {completedLiftSummary ? (
        <PostWorkoutSummary
          summary={completedLiftSummary}
          onClose={() => setCompletedLiftSummary(null)}
          onViewProgress={(exerciseName) => {
            setCompletedLiftSummary(null);
            setActiveTab("lifting");
            setSelectedExercise(exerciseName);
          }}
        />
      ) : null}
      {selectedExercise ? <ExerciseProgressDrawer exerciseName={selectedExercise} onClose={() => setSelectedExercise(null)} /> : null}
      {error ? <ErrorState title="Fitness could not refresh" message={error} actions={<RetryButton onRetry={() => void loadFitness()} isLoading={isLoading} />} /> : null}
      {warning && !error ? (
        <div className="flex w-fit max-w-3xl items-start gap-2 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-950" role="status" aria-live="polite">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{warning}</span>
          <button type="button" className="ml-2 font-semibold underline underline-offset-2" onClick={() => setWarning(null)}>Dismiss</button>
        </div>
      ) : null}
      {message && !error ? (
        <div className="inline-flex w-fit items-center gap-2 rounded-md border border-emerald-100 bg-emerald-50 px-3 py-2 text-sm text-emerald-900" role="status" aria-live="polite">
          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
          {message}
        </div>
      ) : null}

      <div className="flex flex-wrap gap-2">
        {tabs.map((tab) => (
          <button key={tab.id} type="button" className={activeTab === tab.id ? buttonClass : secondaryButtonClass} onClick={() => setActiveTab(tab.id)}>
            {tab.label}
          </button>
        ))}
      </div>

      {activeTab === "dashboard" ? (
        <>
          <section className="grid gap-4 md:grid-cols-4">
            <div className="rounded-lg border border-stone-200 bg-white p-4 shadow-sm">
              <p className="text-sm text-stone-500">Mileage</p>
              <p className="mt-1 text-2xl font-semibold">{dashboard?.weekly_mileage_completed ?? 0} / {dashboard?.weekly_mileage_target ?? 0} mi</p>
              <div className="mt-3 h-2 rounded-full bg-stone-100">
                <div className="h-2 rounded-full bg-cyan-700" style={{ width: `${mileagePercent}%` }} />
              </div>
            </div>
            <div className="rounded-lg border border-stone-200 bg-white p-4 shadow-sm">
              <p className="text-sm text-stone-500">Planned</p>
              <p className="mt-1 text-2xl font-semibold">{dashboard?.planned_workouts_this_week ?? 0}</p>
            </div>
            <div className="rounded-lg border border-stone-200 bg-white p-4 shadow-sm">
              <p className="text-sm text-stone-500">Completed</p>
              <p className="mt-1 text-2xl font-semibold">{dashboard?.completed_workouts_this_week ?? 0}</p>
            </div>
            <div className="rounded-lg border border-stone-200 bg-white p-4 shadow-sm">
              <p className="text-sm text-stone-500">Skipped</p>
              <p className="mt-1 text-2xl font-semibold">{dashboard?.skipped_workouts_this_week ?? 0}</p>
            </div>
            <MetricCard label="VO2 max" value={effectiveGarminSummary?.latest_vo2_max ? `${effectiveGarminSummary.latest_vo2_max.vo2_max}` : "No data"} />
            <MetricCard label="Latest steps" value={latestGarminSteps ? `${latestGarminSteps.steps}` : "No data"} detail={latestGarminStepsDetail} />
            <MetricCard label="7-day avg steps" value={effectiveGarminSummary?.seven_day_average_steps ? `${effectiveGarminSummary.seven_day_average_steps}` : "No data"} />
            <MetricCard label="Garmin sync" value={garminStatus?.integration?.last_successful_sync_at ? formatDateTime(garminStatus.integration.last_successful_sync_at) : garminStatus?.integration?.status ?? "Disabled"} />
          </section>

          <section className="rounded-lg border border-cyan-100 bg-cyan-50 p-5 shadow-sm">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
              <div>
                <h2 className="text-lg font-semibold text-cyan-950">Fitness placement status</h2>
                <p className="mt-1 text-sm leading-6 text-cyan-900">
                  Checks whether planned workouts have moved through the expected chain: workout, ScheduleRequest, then Planner block.
                </p>
              </div>
              <button type="button" className={secondaryButtonClass} disabled={isSaving} onClick={() => void handleRunPlacementSmoke()}>
                Run placement check
              </button>
            </div>
            <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <MetricCard label="Status" value={placementSmoke?.status ?? "Not checked"} />
              <MetricCard label="Planned workouts" value={`${placementSmoke?.planned_workouts_count ?? 0}`} />
              <MetricCard label="Schedule requests" value={`${placementSmoke?.schedule_requests_count ?? 0}`} />
              <MetricCard label="Planner blocks" value={`${placementSmoke?.time_blocks_count ?? 0}`} />
            </div>
            {placementSmoke?.failures.length || placementSmoke?.warnings.length ? (
              <div className="mt-4 grid gap-2">
                {[...(placementSmoke?.failures ?? []), ...(placementSmoke?.warnings ?? [])].slice(0, 4).map((item) => (
                  <p key={item} className="rounded-md border border-amber-200 bg-white px-3 py-2 text-sm text-amber-950">{item}</p>
                ))}
              </div>
            ) : placementSmoke ? (
              <p className="mt-3 rounded-md border border-emerald-100 bg-white px-3 py-2 text-sm text-emerald-900">Workout placement chain looks healthy.</p>
            ) : null}
          </section>

          <ModuleInsightsPanel sourceModules={["fitness", "garmin"]} title="Fitness Insights" />

          <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-lg font-semibold">Current Plan</h2>
                <p className="mt-1 text-sm text-stone-600">{dashboard?.active_plan?.name ?? "No active plan yet"}</p>
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="button" className={buttonClass} disabled={isSaving} onClick={() => void runAction(() => generateDefaultHybridFitnessPlan(weekStart), "Default hybrid plan generated and sent to Planner.")}>
                  <Activity className="h-4 w-4" aria-hidden="true" />
                  Generate Default Hybrid Plan
                </button>
                <button type="button" className={secondaryButtonClass} disabled={isSaving} onClick={() => void runAction(() => recalculateFitnessMetrics(weekStart), "Fitness metrics recalculated.")}>
                  <RefreshCw className="h-4 w-4" aria-hidden="true" />
                  Recalculate Metrics
                </button>
              </div>
            </div>
          </section>

          <section className="grid gap-4 lg:grid-cols-2">
            <ListPanel title="Next Run" empty="No run planned." items={dashboard?.next_running_workout ? [dashboard.next_running_workout] : []} render={(run) => <WorkoutRow workout={run} type="run" />} />
            <ListPanel title="Next Lift" empty="No lift planned." items={dashboard?.next_lifting_workout ? [dashboard.next_lifting_workout] : []} render={(lift) => <WorkoutRow workout={lift} type="lift" />} />
            <ListPanel title="Latest Garmin Activities" empty="No Garmin activities imported." items={garminActivities.slice(0, 4)} render={(activity) => (
              <div>
                <p className="font-semibold text-slate-950">{activity.activity_name ?? activity.activity_type ?? "Garmin activity"}</p>
                <p className="text-sm text-stone-600">{formatDateTime(activity.start_time)} - {activity.distance ?? 0} {activity.distance_unit}</p>
              </div>
            )} />
            <ListPanel title="Recovery Snapshot" empty="No Garmin recovery data." items={effectiveGarminSummary?.latest_recovery ? [effectiveGarminSummary.latest_recovery] : []} render={(recovery) => (
              <div>
                <p className="font-semibold text-slate-950">Training readiness {recovery.training_readiness ?? "unknown"}</p>
                <p className="text-sm text-stone-600">HRV {recovery.hrv_status ?? "unknown"} - recovery {recovery.recovery_time_hours ?? "unknown"}h</p>
              </div>
            )} />
          </section>
        </>
      ) : null}

      {activeTab === "running" ? (
        <section className="grid gap-6 lg:grid-cols-[22rem_1fr]">
          <form onSubmit={submitRun} className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
            <h2 className="mb-4 text-lg font-semibold">Add Run</h2>
            <div className="grid gap-3">
              <FormField id="fitness-run-title" label="Run title" helperText="Name this the way you want it to appear in Planner.">
                <input id="fitness-run-title" className={inputClass} value={runForm.title} onChange={(event) => setRunForm({ ...runForm, title: event.target.value })} placeholder="Example: Easy run" />
              </FormField>
              <FormField id="fitness-run-date" label="Planned date" helperText="Used when requesting time from the Planner.">
                <input id="fitness-run-date" className={inputClass} type="date" value={runForm.planned_date} onChange={(event) => setRunForm({ ...runForm, planned_date: event.target.value })} />
              </FormField>
              <div className="grid grid-cols-2 gap-3">
                <FormField id="fitness-run-distance" label="Distance" optional helperText="Use your preferred distance unit from Settings.">
                  <input id="fitness-run-distance" className={inputClass} type="number" value={runForm.planned_distance ?? ""} onChange={(event) => setRunForm({ ...runForm, planned_distance: numberOrNull(event.target.value) })} placeholder="Example: 5" />
                </FormField>
                <FormField id="fitness-run-type" label="Run type">
                  <select id="fitness-run-type" className={inputClass} value={runForm.workout_type} onChange={(event) => setRunForm({ ...runForm, workout_type: event.target.value })}>
                    <option value="easy">Easy</option>
                    <option value="tempo">Tempo</option>
                    <option value="intervals">Intervals</option>
                    <option value="long_run">Long run</option>
                    <option value="recovery">Recovery</option>
                  </select>
                </FormField>
              </div>
              <FormField id="fitness-run-intensity" label="Planned intensity" helperText="Hard sessions are used by recovery and scheduling conflict checks.">
                <select id="fitness-run-intensity" className={inputClass} value={runForm.planned_intensity} onChange={(event) => setRunForm({ ...runForm, planned_intensity: event.target.value })}>
                  <option value="easy">Easy</option>
                  <option value="moderate">Moderate</option>
                  <option value="hard">Hard</option>
                </select>
              </FormField>
              <button className={buttonClass} disabled={isSaving}>Add Run</button>
            </div>
          </form>
            <WorkoutList
              title="Planned Runs"
              workouts={plannedRuns}
              type="run"
            onSchedule={(id) => runAction(() => requestRunningWorkoutSchedule(id), "Run sent to Planner. If it cannot fit, Planner will show the conflict.")}
            onComplete={(id) => runAction(() => completeRunningWorkout(id), "Run marked complete.")}
            onSkip={(id) => runAction(() => skipRunningWorkout(id), "Run skipped.")}
          />
        </section>
      ) : null}

      {activeTab === "lifting" ? (
        <>
        <section className="rounded-lg border border-cyan-100 bg-cyan-50 px-4 py-3 shadow-sm">
          <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
            <div>
              <h2 className="text-lg font-semibold text-cyan-950">Upload workout plan</h2>
              <p className="mt-1 text-sm leading-6 text-cyan-900 md:max-w-3xl">
                Import an .xlsx lifting plan with Day/Workout sheets and a Log sheet, or a .csv with the same workout columns grouped by Day. Merge updates matching templates; Replace archives unmatched templates and keeps historical logs.
              </p>
            </div>
            <button type="button" className={showPlanImport ? secondaryButtonClass : buttonClass} onClick={() => setShowPlanImport((current) => !current)}>
              {showPlanImport ? "Hide import" : "Import plan"}
            </button>
          </div>
          {showPlanImport ? (
            <form onSubmit={submitWorkoutPlanImport} className="mt-4 grid gap-3 border-t border-cyan-100 pt-4 md:grid-cols-[14rem_1fr_auto] md:items-end">
              <FormField id="fitness-plan-import-mode" label="Import mode" helperText="Use Merge for normal plan updates. Replace is for starting a new program.">
                <div id="fitness-plan-import-mode" className="flex flex-wrap gap-2">
                  {(["merge", "replace"] as const).map((mode) => (
                    <label key={mode} className="inline-flex min-h-11 items-center gap-2 rounded-md border border-cyan-200 bg-white px-3 py-2 text-sm font-semibold capitalize text-cyan-950">
                      <input type="radio" name="fitness-plan-import-mode" checked={planImportMode === mode} onChange={() => setPlanImportMode(mode)} />
                      {mode}
                    </label>
                  ))}
                </div>
              </FormField>
              <FormField id="fitness-plan-import-file" label="Workout plan spreadsheet" required helperText="Upload .xlsx for multi-sheet plans, or .csv for a single exported workout/log sheet.">
                <input
                  id="fitness-plan-import-file"
                  ref={planImportInputRef}
                  className={inputClass}
                  type="file"
                  accept=".xlsx,.csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/csv"
                  onChange={(event) => setPlanImportFile(event.target.files?.[0] ?? null)}
                />
              </FormField>
              {planImportFile ? <p className="text-sm text-cyan-900">Ready: <span className="font-semibold">{planImportFile.name}</span></p> : null}
              <button className={buttonClass} disabled={isSaving}>{planImportFile ? "Upload and import" : "Choose file to import"}</button>
            </form>
          ) : null}
          {planImportResult ? <WorkoutPlanImportResult result={planImportResult} /> : null}
        </section>
        <LiftingProgressOverview
          latestSummary={latestLiftSummary}
          progress={liftingProgress}
          weeklyTonnage={weeklyTonnage}
          recentPrs={recentPrs}
          trackedExercises={trackedExercises}
          trackedExerciseProgress={trackedExerciseProgress}
          headlineStats={headlineStats}
          allTimePrs={allTimePrs}
          onSelectExercise={setSelectedExercise}
        />
        <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 className="text-lg font-semibold">Add workout from template</h2>
              <p className="mt-1 text-sm text-stone-600">Add one extra lift without changing the regular weekly pattern.</p>
            </div>
            <button type="button" className={buttonClass} onClick={() => setShowAdhocLiftForm((current) => !current)}>
              <CalendarPlus className="h-4 w-4" aria-hidden="true" />
              Add workout
            </button>
          </div>
          {showAdhocLiftForm ? (
            <form onSubmit={submitAdhocLift} className="mt-4 grid gap-3 md:grid-cols-4">
              <FormField id="fitness-adhoc-template" label="Workout template" required>
                <select id="fitness-adhoc-template" className={inputClass} value={adhocLiftForm.workout_template_id || ""} onChange={(event) => setAdhocLiftForm({ ...adhocLiftForm, workout_template_id: Number(event.target.value) })}>
                  <option value="">Choose template</option>
                  {templates.filter((template) => template.active).map((template) => <option key={template.id} value={template.id}>{template.name}</option>)}
                </select>
              </FormField>
              <FormField id="fitness-adhoc-date" label="Planned date" required>
                <input id="fitness-adhoc-date" className={inputClass} type="date" value={adhocLiftForm.planned_date} onChange={(event) => setAdhocLiftForm({ ...adhocLiftForm, planned_date: event.target.value })} />
              </FormField>
              <FormField id="fitness-adhoc-start" label="Start time" optional>
                <input id="fitness-adhoc-start" className={inputClass} type="time" value={adhocLiftForm.start_time ?? ""} onChange={(event) => setAdhocLiftForm({ ...adhocLiftForm, start_time: event.target.value })} />
              </FormField>
              <FormField id="fitness-adhoc-end" label="End time" optional>
                <input id="fitness-adhoc-end" className={inputClass} type="time" value={adhocLiftForm.end_time ?? ""} onChange={(event) => setAdhocLiftForm({ ...adhocLiftForm, end_time: event.target.value })} />
              </FormField>
              <div className="flex flex-wrap gap-2 md:col-span-4">
                <button className={buttonClass} disabled={isSaving}>Create workout</button>
                <button type="button" className={secondaryButtonClass} onClick={() => setShowAdhocLiftForm(false)}>Cancel</button>
              </div>
            </form>
          ) : null}
        </section>
        <section className="grid gap-6 lg:grid-cols-[22rem_1fr]">
          <form onSubmit={submitLift} className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
            <h2 className="mb-4 text-lg font-semibold">Add Lift</h2>
            <div className="grid gap-3">
              <FormField id="fitness-lift-title" label="Lift title" helperText="Name this the way you want it to appear in Planner.">
                <input id="fitness-lift-title" className={inputClass} value={liftForm.title} onChange={(event) => setLiftForm({ ...liftForm, title: event.target.value })} placeholder="Example: Upper A" />
              </FormField>
              <FormField id="fitness-lift-date" label="Planned date" helperText="Used when requesting time from the Planner.">
                <input id="fitness-lift-date" className={inputClass} type="date" value={liftForm.planned_date} onChange={(event) => setLiftForm({ ...liftForm, planned_date: event.target.value })} />
              </FormField>
              <FormField id="fitness-lift-focus" label="Workout focus">
                <select id="fitness-lift-focus" className={inputClass} value={liftForm.focus} onChange={(event) => setLiftForm({ ...liftForm, focus: event.target.value })}>
                  <option value="lower">Lower</option>
                  <option value="upper">Upper</option>
                  <option value="full_body">Full body</option>
                  <option value="push">Push</option>
                  <option value="pull">Pull</option>
                  <option value="legs">Legs</option>
                </select>
              </FormField>
              <FormField id="fitness-lift-template" label="Template" optional helperText="Templates prefill the intended workout structure for logging.">
                <select id="fitness-lift-template" className={inputClass} value={liftForm.workout_template_id ?? ""} onChange={(event) => setLiftForm({ ...liftForm, workout_template_id: numberOrNull(event.target.value) })}>
                  <option value="">No template</option>
                  {templates.map((template) => <option key={template.id} value={template.id}>{template.name}</option>)}
                </select>
              </FormField>
              <button className={buttonClass} disabled={isSaving}>Add Lift</button>
            </div>
          </form>
          <WorkoutList
            title="Planned Lifts"
            workouts={plannedLifts}
            type="lift"
            onSchedule={(id) => runAction(() => requestLiftingWorkoutSchedule(id), "Lift sent to Planner. If it cannot fit, Planner will show the conflict.")}
            onComplete={completeLiftWithSummary}
            onSkip={(id) => runAction(() => skipLiftingWorkout(id), "Lift skipped.")}
            onStart={onStartLiftingWorkout}
            onMove={(workout) => beginMoveLift(workout)}
            movingWorkoutId={movingLiftId}
            moveForm={moveLiftForm}
            onMoveFormChange={setMoveLiftForm}
            onMoveSubmit={submitMoveLift}
            onCancelMove={() => setMovingLiftId(null)}
          />
        </section>
        </>
      ) : null}

      {activeTab === "templates" ? (
        <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-lg font-semibold">Workout Templates</h2>
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            {templates.map((template) => (
              <article key={template.id} className="rounded-lg border border-stone-200 bg-stone-50 p-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <p className="font-semibold text-slate-950">{template.name}</p>
                    <p className="mt-1 text-sm text-stone-600">{template.focus}</p>
                  </div>
                  <button type="button" className={secondaryButtonClass} disabled={loadingTemplateId === template.id || isSaving} onClick={() => void loadTemplateDetail(template.id)}>
                    {loadingTemplateId === template.id ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
                    {templateDetails[template.id] ? "Rest defaults" : "Edit rest"}
                  </button>
                </div>
                {templateDetails[template.id] ? (
                  <div className="mt-4 grid gap-2">
                    {templateDetails[template.id].exercises.map((exercise) => (
                      <RestDefaultRow key={exercise.id} exercise={exercise} isSaving={isSaving} onChange={(seconds) => updateExerciseRest(exercise, seconds)} />
                    ))}
                  </div>
                ) : null}
              </article>
            ))}
          </div>
        </section>
      ) : null}

      {activeTab === "activity" ? (
        <section className="grid gap-6 lg:grid-cols-2">
          <form onSubmit={submitRunLog} className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
            <h2 className="mb-4 text-lg font-semibold">Log Run</h2>
            <div className="grid gap-3">
              <FormField id="fitness-run-log-workout" label="Planned run" optional helperText="Link this log to a planned run, or leave it as a manual run.">
                <select id="fitness-run-log-workout" className={inputClass} value={runLogForm.running_workout_id ?? ""} onChange={(event) => setRunLogForm({ ...runLogForm, running_workout_id: numberOrNull(event.target.value) })}>
                  <option value="">Manual run</option>
                  {runs.map((run) => <option key={run.id} value={run.id}>{run.title} - {formatDate(run.planned_date)}</option>)}
                </select>
              </FormField>
              <FormField id="fitness-run-log-date" label="Run date">
                <input id="fitness-run-log-date" className={inputClass} type="date" value={runLogForm.date} onChange={(event) => setRunLogForm({ ...runLogForm, date: event.target.value })} />
              </FormField>
              <FormField id="fitness-run-log-distance" label="Distance">
                <input id="fitness-run-log-distance" className={inputClass} type="number" value={runLogForm.distance} onChange={(event) => setRunLogForm({ ...runLogForm, distance: Number(event.target.value) })} />
              </FormField>
              <FormField id="fitness-run-log-duration" label="Duration minutes" optional>
                <input id="fitness-run-log-duration" className={inputClass} type="number" value={runLogForm.duration_minutes ?? ""} onChange={(event) => setRunLogForm({ ...runLogForm, duration_minutes: numberOrNull(event.target.value) })} placeholder="Example: 42" />
              </FormField>
              <button className={buttonClass} disabled={isSaving}>Log Run</button>
            </div>
          </form>
          <form onSubmit={submitLiftLog} className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
            <h2 className="mb-4 text-lg font-semibold">Log Lift Set</h2>
            <div className="grid gap-3">
              <FormField id="fitness-lift-log-workout" label="Planned lift" optional helperText="Link this set to a planned lift, or leave it manual.">
                <select id="fitness-lift-log-workout" className={inputClass} value={liftLogForm.lifting_workout_id ?? ""} onChange={(event) => setLiftLogForm({ ...liftLogForm, lifting_workout_id: numberOrNull(event.target.value) })}>
                  <option value="">Manual set</option>
                  {lifts.map((lift) => <option key={lift.id} value={lift.id}>{lift.title} - {formatDate(lift.planned_date)}</option>)}
                </select>
              </FormField>
              <FormField id="fitness-lift-log-exercise" label="Exercise name">
                <input id="fitness-lift-log-exercise" className={inputClass} value={liftLogForm.exercise_name} onChange={(event) => setLiftLogForm({ ...liftLogForm, exercise_name: event.target.value })} placeholder="Example: Back squat" />
              </FormField>
              <div className="grid grid-cols-3 gap-3">
                <FormField id="fitness-lift-log-set" label="Set">
                  <input id="fitness-lift-log-set" className={inputClass} type="number" value={liftLogForm.set_number} onChange={(event) => setLiftLogForm({ ...liftLogForm, set_number: Number(event.target.value) })} />
                </FormField>
                <FormField id="fitness-lift-log-reps" label="Reps" optional>
                  <input id="fitness-lift-log-reps" className={inputClass} type="number" value={liftLogForm.reps ?? ""} onChange={(event) => setLiftLogForm({ ...liftLogForm, reps: numberOrNull(event.target.value) })} placeholder="Example: 5" />
                </FormField>
                <FormField id="fitness-lift-log-weight" label="Weight" optional>
                  <input id="fitness-lift-log-weight" className={inputClass} type="number" value={liftLogForm.weight ?? ""} onChange={(event) => setLiftLogForm({ ...liftLogForm, weight: numberOrNull(event.target.value) })} placeholder="Example: 185" />
                </FormField>
              </div>
              <button className={buttonClass} disabled={isSaving}>Log Set</button>
            </div>
          </form>
        </section>
      ) : null}

      {activeTab === "plans" ? (
        <ListPanel title="Fitness Plans" empty="No plans yet." items={plans} render={(plan) => (
          <div>
            <p className="font-semibold text-slate-950">{plan.name}</p>
            <p className="text-sm text-stone-600">{plan.status} - {plan.weekly_mileage_target ?? 0} mi target - {plan.lifting_days_per_week ?? 0} lifting days</p>
          </div>
        )} />
      ) : null}

      {activeTab === "progress" ? (
        <section className="grid gap-4 md:grid-cols-3">
          <MetricCard label="Weekly mileage" value={`${dashboard?.metric_snapshot?.total_running_distance ?? 0} ${dashboard?.metric_snapshot?.total_running_distance_unit ?? "mi"}`} />
          <MetricCard label="Run minutes" value={`${dashboard?.metric_snapshot?.total_running_duration_minutes ?? 0}`} />
          <MetricCard label="Lifting volume" value={`${dashboard?.metric_snapshot?.total_lifting_volume ?? 0}`} />
          <MetricCard label="VO2 max latest" value={`${dashboard?.metric_snapshot?.vo2_max_latest ?? "No data"}`} />
          <MetricCard label="VO2 max change" value={`${dashboard?.metric_snapshot?.vo2_max_change ?? "No data"}`} />
          <MetricCard label="Weekly steps" value={`${dashboard?.metric_snapshot?.weekly_steps_total ?? 0}`} />
          <MetricCard label="Average steps" value={`${dashboard?.metric_snapshot?.weekly_steps_average ?? "No data"}`} />
          <MetricCard label="Average sleep" value={dashboard?.metric_snapshot?.average_sleep_seconds ? `${Math.round(dashboard.metric_snapshot.average_sleep_seconds / 60)} min` : "No data"} />
          <MetricCard label="Average stress" value={`${dashboard?.metric_snapshot?.average_stress ?? "No data"}`} />
          <ListPanel title="VO2 Max Trend" empty="No VO2 max data." items={garminVo2.slice(0, 8)} render={(item) => (
            <div className="flex items-center justify-between gap-3">
              <span className="font-medium">{formatDate(item.date)}</span>
              <span>{item.vo2_max} {item.sport ? `(${item.sport})` : ""}</span>
            </div>
          )} />
          <ListPanel title="Daily Steps Trend" empty="No step data." items={garminSteps.slice(0, 8)} render={(item) => (
            <div className="flex items-center justify-between gap-3">
              <span className="font-medium">{formatDate(item.date)}</span>
              <span>{item.steps}{item.step_goal ? ` / ${item.step_goal}` : ""}</span>
            </div>
          )} />
          <ListPanel title="Sleep Trend" empty="No sleep data." items={garminSleep.slice(0, 8)} render={(item) => (
            <div className="flex items-center justify-between gap-3">
              <span className="font-medium">{formatDate(item.sleep_date)}</span>
              <span>{item.duration_seconds ? `${Math.round(item.duration_seconds / 3600)}h` : "Duration unknown"}{item.sleep_score ? ` - score ${item.sleep_score}` : ""}</span>
            </div>
          )} />
        </section>
      ) : null}

      {activeTab === "garmin" ? (
        <section className="grid gap-6">
          {isGarminLoading ? <LoadingState label="Loading Garmin data" /> : null}
          <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
            <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
              <div>
                <h2 className="text-lg font-semibold">Garmin Connect</h2>
                <p className="mt-1 text-sm text-stone-600">
                  {garminStatus?.feature_enabled
                    ? `Status: ${garminStatus.integration?.status ?? "disconnected"}`
                    : "Garmin imports are disabled. Enable garmin_connect_import_enabled in Feature Flags first."}
                </p>
                <p className="mt-1 text-sm text-stone-500">Package: {garminStatus?.package_available ? "installed" : "not installed"} - Last sync: {formatDateTime(garminStatus?.integration?.last_successful_sync_at)}</p>
                {garminStatus?.integration?.auth_storage_mode === "encrypted_credentials" ? <p className="mt-1 text-sm text-stone-500">Credentials saved locally and encrypted. Leave the fields blank for future syncs.</p> : null}
                {garminStatus?.integration?.last_error ? <p className="mt-2 text-sm text-rose-700">{garminStatus.integration.last_error}</p> : null}
              </div>
              <div className="grid gap-3 sm:grid-cols-2 lg:w-[28rem]">
                <FormField id="garmin-email" label="Garmin email" optional helperText="Leave blank after a successful saved login unless Garmin asks you to reconnect.">
                  <input id="garmin-email" aria-describedby={fieldDescribedBy("garmin-email", "Leave blank after a successful saved login unless Garmin asks you to reconnect.")} className={inputClass} value={garminEmail} onChange={(event) => setGarminEmail(event.target.value)} placeholder={garminStatus?.integration?.garmin_account_email ?? "you@example.com"} />
                </FormField>
                <FormField id="garmin-password" label="Garmin password" optional helperText="Used only to connect or refresh the encrypted Garmin session. Never shown after saving.">
                  <input id="garmin-password" aria-describedby={fieldDescribedBy("garmin-password", "Used only to connect or refresh the encrypted Garmin session. Never shown after saving.")} className={inputClass} type="password" value={garminPassword} onChange={(event) => setGarminPassword(event.target.value)} placeholder="Password" />
                </FormField>
                <button type="button" className={buttonClass} disabled={isSaving || !garminStatus?.feature_enabled} onClick={() => void runAction(() => connectGarmin({ email: garminEmail || null, password: garminPassword || null, store_session: true }), "Garmin connected and login saved.")}>Save Garmin Login</button>
                <button type="button" className={buttonClass} disabled={isSaving || !garminStatus?.feature_enabled} onClick={() => void runAction(() => syncGarminAll({ email: garminEmail || null, password: garminPassword || null }), "Garmin sync finished. Latest steps, VO2 max, sleep, and activities refreshed where available.")}>Sync Garmin</button>
                <button type="button" className={secondaryButtonClass} disabled={isSaving} onClick={() => void handleDisconnectGarmin()}>Disconnect</button>
                <button type="button" className={secondaryButtonClass} disabled={isSaving} onClick={() => void handleClearGarminSession()}>Clear Saved Login</button>
              </div>
            </div>
          </section>
          <section className="grid gap-4 md:grid-cols-4">
            <MetricCard label="Latest VO2 max" value={effectiveGarminSummary?.latest_vo2_max ? `${effectiveGarminSummary.latest_vo2_max.vo2_max}` : "No data"} />
            <MetricCard label="Latest steps" value={latestGarminSteps ? `${latestGarminSteps.steps}` : "No data"} detail={latestGarminStepsDetail} />
            <MetricCard label="Weekly steps" value={`${effectiveGarminSummary?.weekly_steps_total ?? 0}`} />
            <MetricCard label="Step goal days" value={`${effectiveGarminSummary?.step_goal_days_hit ?? 0}`} />
          </section>
          <section className="grid gap-4 lg:grid-cols-2">
            <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
              <h2 className="text-lg font-semibold">Recent Sync Runs</h2>
              <DataToolbar
                filters={[
                  {
                    key: "status",
                    label: "Status",
                    value: garminSyncStatusFilter,
                    onChange: setGarminSyncStatusFilter,
                    options: [{ value: "", label: "All statuses" }, ...Array.from(new Set(garminSyncRuns.map((run) => run.status))).sort().map((status) => ({ value: status, label: status }))],
                  },
                ]}
                resultCount={filteredGarminSyncRuns.length}
                totalCount={garminSyncRuns.length}
              />
              <DataCardList
                emptyTitle="No Garmin syncs yet."
                emptyDescription="Connect Garmin and run Sync Garmin to create a sync history."
                rows={filteredGarminSyncRuns.slice(0, 12).map((run) => ({
                  id: run.id,
                  title: run.sync_type,
                  subtitle: `${run.records_imported} imported · ${formatDateTime(run.finished_at ?? run.started_at)}`,
                  meta: `${run.activities_imported} activities · ${run.step_days_imported} step days · ${run.vo2max_records_imported} VO2 max records`,
                  description: run.error_message,
                  badges: <StatusBadge status={run.status} />,
                }))}
              />
            </section>
            <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
              <h2 className="text-lg font-semibold">Imported Activities</h2>
              <DataToolbar
                searchValue={garminActivityQuery}
                onSearchChange={setGarminActivityQuery}
                searchLabel="Search activities"
                searchPlaceholder="Activity name, type, or Garmin ID"
                filters={[
                  {
                    key: "type",
                    label: "Activity type",
                    value: garminActivityTypeFilter,
                    onChange: setGarminActivityTypeFilter,
                    options: [{ value: "", label: "All types" }, ...garminActivityTypes.map((type) => ({ value: type, label: type }))],
                  },
                ]}
                sortValue={garminActivitySort}
                onSortChange={setGarminActivitySort}
                sortOptions={[
                  { value: "newest", label: "Newest" },
                  { value: "oldest", label: "Oldest" },
                  { value: "distance-desc", label: "Longest distance" },
                  { value: "type", label: "Type" },
                ]}
                resultCount={filteredGarminActivities.length}
                totalCount={garminActivities.length}
              />
              <DataCardList
                emptyTitle="No Garmin activities match these filters."
                emptyDescription="Run a Garmin sync or clear filters to see imported activities."
                rows={filteredGarminActivities.slice(0, 12).map((activity) => ({
                  id: activity.id,
                  title: activity.activity_name ?? activity.activity_type ?? "Activity",
                  subtitle: `${formatDateTime(activity.start_time)} · ${activity.distance ?? 0} ${activity.distance_unit}`,
                  meta: `${activity.duration_seconds ? Math.round(activity.duration_seconds / 60) : 0} min · avg HR ${activity.average_heart_rate ?? "n/a"} · calories ${activity.calories ?? "n/a"}`,
                  badges: activity.activity_type ? <StatusBadge status={activity.activity_type} /> : null,
                }))}
              />
            </section>
          </section>
        </section>
      ) : null}

      {activeTab === "review" ? (
        <section className="grid gap-4 lg:grid-cols-2">
          <ListPanel title="Fitness Review Items" empty="No fitness review items." items={dashboard?.review_items ?? []} render={(item) => (
            <div>
              <p className="font-semibold text-slate-950">{item.title}</p>
              <p className="text-sm text-stone-600">{item.severity} - {formatDateTime(item.created_at)}</p>
            </div>
          )} />
          <ListPanel title="Fitness schedule notes" empty="No fitness schedule notes." items={dashboard?.schedule_conflicts ?? []} render={(item) => (
            <div>
              <p className="font-semibold text-slate-950">{item.title}</p>
              <p className="text-sm text-stone-600">{item.severity}</p>
            </div>
          )} />
        </section>
      ) : null}

      {isLoading ? <LoadingState label="Loading fitness and Garmin data" /> : null}
    </section>
  );
}

function MetricCard({ label, value, detail }: { label: string; value: string; detail?: string }) {
  return (
    <div className="rounded-lg border border-stone-200 bg-white p-4 shadow-sm">
      <p className="text-sm text-stone-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold">{value}</p>
      {detail ? <p className="mt-1 text-xs text-stone-500">{detail}</p> : null}
    </div>
  );
}

function WorkoutPlanImportResult({ result }: { result: WorkoutPlanImportSummary }) {
  const rows = [
    ["Templates created", result.templates_created],
    ["Templates updated", result.templates_updated],
    ["Exercises created", result.exercises_created],
    ["Exercises updated", result.exercises_updated],
    ["Historical workouts", result.workouts_imported],
    ["Sets imported", result.sets_imported],
    ["Duplicate sets skipped", result.sets_skipped_duplicate],
    ["Upcoming workouts scheduled", result.upcoming_workouts_scheduled],
    ["Prescriptions created", result.prescriptions_created],
    ["Prescriptions updated", result.prescriptions_updated],
    ["Prescriptions resolved", result.prescriptions_resolved],
    ["Prescriptions unresolved", result.prescriptions_unresolved],
  ];
  return (
    <div className="mt-4 rounded-lg border border-cyan-200 bg-white p-4">
      <h3 className="text-sm font-semibold text-cyan-950">Import summary</h3>
      <dl className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        {rows.map(([label, value]) => (
          <div key={label} className="rounded-md bg-cyan-50 px-3 py-2">
            <dt className="text-xs text-cyan-800">{label}</dt>
            <dd className="mt-1 text-lg font-semibold text-cyan-950">{value}</dd>
          </div>
        ))}
      </dl>
      {result.warnings.length ? (
        <div className="mt-3 grid gap-2">
          {result.warnings.slice(0, 6).map((warning) => (
            <p key={warning} className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-950">{warning}</p>
          ))}
        </div>
      ) : null}
    </div>
  );
}

function restLabel(seconds: number | null | undefined) {
  if (seconds === null || seconds === undefined) return "No timer";
  const minutes = Math.floor(seconds / 60);
  const remainder = seconds % 60;
  return remainder ? `${minutes}:${String(remainder).padStart(2, "0")}` : `${minutes}:00`;
}

function RestDefaultRow({ exercise, isSaving, onChange }: { exercise: LiftingExerciseTemplate; isSaving: boolean; onChange: (seconds: number | null) => Promise<unknown> }) {
  const fieldId = `fitness-rest-default-${exercise.id}`;
  const customValue = exercise.default_rest_seconds && ![60, 90, 120, 180, 300].includes(exercise.default_rest_seconds) ? String(exercise.default_rest_seconds) : "";
  return (
    <div className="grid gap-2 rounded-lg border border-stone-200 bg-white p-3">
      <div>
        <p className="font-semibold text-slate-950">{exercise.exercise_name}</p>
        <p className="mt-1 text-xs text-stone-500">{exercise.category} · current rest {restLabel(exercise.default_rest_seconds)}</p>
      </div>
      <div className="grid gap-2 sm:grid-cols-[1fr_7rem]">
        <FormField id={fieldId} label={`Rest timer for ${exercise.exercise_name}`} helperText="Used by the workout logger after you tap Done on a set.">
          <select
            id={fieldId}
            className={inputClass}
            value={customValue ? "custom" : exercise.default_rest_seconds ?? ""}
            disabled={isSaving}
            onChange={(event) => {
              const value = event.target.value;
              if (value === "") void onChange(null);
              else if (value !== "custom") void onChange(Number(value));
            }}
          >
            <option value="">No timer</option>
            <option value="60">1:00</option>
            <option value="90">1:30</option>
            <option value="120">2:00</option>
            <option value="180">3:00</option>
            <option value="300">5:00</option>
            <option value="custom">Custom</option>
          </select>
        </FormField>
        <FormField id={`${fieldId}-custom`} label="Custom seconds" optional helperText="Only needed for unusual rest periods.">
          <input
            id={`${fieldId}-custom`}
            className={inputClass}
            type="number"
            min="0"
            max="1800"
            step="15"
            disabled={isSaving}
            value={customValue}
            onChange={(event) => void onChange(event.target.value ? Number(event.target.value) : null)}
            placeholder="180"
          />
        </FormField>
      </div>
    </div>
  );
}

function ListPanel<T>({ title, items, empty, render }: { title: string; items: T[]; empty: string; render: (item: T) => ReactNode }) {
  return (
    <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
      <h2 className="mb-4 text-lg font-semibold">{title}</h2>
      {!items.length ? (
        <EmptyState title={empty} className="py-5" />
      ) : (
        <div className="grid gap-3">
          {items.map((item, index) => (
            <article key={index} className="rounded-lg border border-stone-200 bg-stone-50 p-4">{render(item)}</article>
          ))}
        </div>
      )}
    </section>
  );
}

function LiftingProgressOverview({
  latestSummary,
  progress,
  weeklyTonnage,
  recentPrs,
  trackedExercises,
  trackedExerciseProgress,
  headlineStats,
  allTimePrs,
  onSelectExercise,
}: {
  latestSummary: LiftingWorkoutSummary | null;
  progress: LiftingProgressExercise[];
  weeklyTonnage: LiftingProgressWeek[];
  recentPrs: PRRecord[];
  trackedExercises: string[];
  trackedExerciseProgress: LiftingProgressExercise[];
  headlineStats: HeadlineStats | null;
  allTimePrs: AllTimePR[];
  onSelectExercise: (exerciseName: string) => void;
}) {
  const mainLifts = ["Back Squat", "Deadlift", "Bench Press", "Overhead Press"];
  const progressByName = new Map(progress.map((item) => [item.exercise_name.toLowerCase(), item]));
  const trackedProgressByName = new Map(trackedExerciseProgress.map((item) => [item.exercise_name.toLowerCase(), item]));
  return (
    <section className="grid gap-5 rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
      <div>
        <h2 className="text-lg font-semibold text-slate-950">Lifting progress</h2>
        <p className="mt-1 text-sm text-stone-600">e1RM, PRs, tonnage, and exercise history across all logged lifts.</p>
      </div>
      <LatestLiftSummaryCard summary={latestSummary} onSelectExercise={onSelectExercise} />
      <ProgressHeadlineStrip stats={headlineStats} />
      <section className="rounded-xl border border-stone-200 bg-gradient-to-br from-white to-stone-50 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold uppercase tracking-wide text-stone-500">Weekly tonnage</h3>
            <p className="mt-1 text-sm text-stone-600">Volume trend with the peak week called out.</p>
          </div>
          <p className="text-sm font-semibold text-slate-700">{Math.round((weeklyTonnage[weeklyTonnage.length - 1]?.tonnage ?? 0)).toLocaleString()} lb this week</p>
        </div>
        {weeklyTonnage.some((week) => week.tonnage > 0) ? <TonnageAreaChart weekly={weeklyTonnage} /> : <EmptyState title="No lifting tonnage yet." description="Complete a few logged sets and the weekly workload trend will appear." className="py-5" />}
      </section>
      <RecentPrsStrip prs={recentPrs} onSelectExercise={onSelectExercise} />
      <section className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
        {mainLifts.map((name) => {
          const item = progressByName.get(name.toLowerCase()) ?? { exercise_name: name, weekly: [] };
          return <MainLiftCard key={name} progress={item} allTimePr={findAllTimePr(allTimePrs, name)} onSelectExercise={onSelectExercise} />;
        })}
      </section>
      <AllTimePrBoard prs={allTimePrs} onSelectExercise={onSelectExercise} />
      <AllTrackedExercises exercises={trackedExercises} progressByName={trackedProgressByName} onSelectExercise={onSelectExercise} />
    </section>
  );
}

function LatestLiftSummaryCard({ summary, onSelectExercise }: { summary: LiftingWorkoutSummary | null; onSelectExercise: (exerciseName: string) => void }) {
  if (!summary) {
    return (
      <section className="rounded-xl border border-dashed border-stone-300 bg-stone-50 p-5">
        <p className="text-xs font-semibold uppercase tracking-wide text-stone-500">Latest completed lift</p>
        <h3 className="mt-2 text-xl font-semibold text-slate-950">No completed lifting workout yet.</h3>
        <p className="mt-1 text-sm leading-6 text-stone-600">Finish a workout from the logger and this card will show sets, reps, tonnage, top sets, PRs, and prescription misses.</p>
      </section>
    );
  }
  const meaningfulDeltas = summary.prescription_deltas.filter((delta) => Math.abs(delta.delta_lbs ?? 0) > 0.01);
  const mainLift = summary.per_exercise[0]?.exercise_name;
  return (
    <section className="rounded-2xl border border-slate-200 bg-slate-950 p-5 text-white shadow-sm">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-cyan-200">Latest completed lift</p>
          <h3 className="mt-2 text-2xl font-semibold tracking-tight">{summary.title}</h3>
          <p className="mt-1 text-sm text-slate-300">{formatDate(summary.planned_date)} · {summary.set_count} sets across {summary.exercise_count} exercises · {formatDuration(summary.elapsed_seconds)}</p>
        </div>
        {mainLift ? (
          <button type="button" className="inline-flex min-h-11 items-center justify-center rounded-lg bg-white px-4 py-2 text-sm font-semibold text-slate-950 transition hover:bg-cyan-50" onClick={() => onSelectExercise(mainLift)}>
            View {shortExerciseName(mainLift)} progress
          </button>
        ) : null}
      </div>
      <div className="mt-5 grid gap-3 sm:grid-cols-3">
        <div className="rounded-xl border border-white/10 bg-white/10 px-4 py-3">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-300">Total volume</p>
          <p className="mt-1 text-3xl font-semibold">{Math.round(summary.total_tonnage).toLocaleString()} lb</p>
          <p className={`mt-1 text-sm font-semibold ${summary.tonnage_vs_last_week === null || Math.abs(summary.tonnage_vs_last_week) < 1 ? "text-slate-300" : summary.tonnage_vs_last_week > 0 ? "text-emerald-300" : "text-rose-300"}`}>
            {summary.tonnage_vs_last_week === null ? "No prior week" : `${summary.tonnage_vs_last_week > 0 ? "+" : ""}${Math.round(summary.tonnage_vs_last_week).toLocaleString()} lb vs last week`}
          </p>
        </div>
        <div className="rounded-xl border border-white/10 bg-white/10 px-4 py-3">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-300">Top sets</p>
          <div className="mt-2 grid gap-1">
            {summary.top_sets.length ? summary.top_sets.map((set) => (
              <p key={`${set.exercise_name}-${set.weight}-${set.reps}`} className="text-sm font-semibold text-white">{shortExerciseName(set.exercise_name)} · {formatWhole(set.weight ?? 0)} × {set.reps ?? "?"}</p>
            )) : <p className="text-sm text-slate-300">No weighted sets logged.</p>}
          </div>
        </div>
        <div className="rounded-xl border border-white/10 bg-white/10 px-4 py-3">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-300">PRs / prescription</p>
          <p className="mt-1 text-3xl font-semibold">{summary.pr_hits.length}</p>
          <p className="mt-1 text-sm font-semibold text-slate-300">{meaningfulDeltas.length} set{meaningfulDeltas.length === 1 ? "" : "s"} off prescribed weight</p>
        </div>
      </div>
      <div className="mt-5 grid gap-3 lg:grid-cols-[1.1fr_0.9fr]">
        <div className="rounded-xl border border-white/10 bg-white/5 p-4">
          <p className="text-xs font-semibold uppercase tracking-wide text-cyan-200">Exercise rollup</p>
          <div className="mt-3 grid gap-2">
            {summary.per_exercise.slice(0, 8).map((exercise) => {
              const delta = summary.top_e1rm_vs_last_week[exercise.exercise_name];
              return (
                <button key={exercise.exercise_name} type="button" className="grid min-h-11 grid-cols-[1fr_auto] items-center gap-3 rounded-lg px-2 py-2 text-left transition hover:bg-white/10" onClick={() => onSelectExercise(exercise.exercise_name)}>
                  <span>
                    <span className="block text-sm font-semibold text-white">{exercise.exercise_name}</span>
                    <span className="block text-xs text-slate-300">Top {formatWhole(exercise.top_weight ?? 0)} × {exercise.top_reps ?? "?"}{exercise.rpe ? ` @ RPE ${exercise.rpe}` : ""}</span>
                  </span>
                  <span className="text-right">
                    <span className="block text-sm font-semibold text-white">e1RM {formatWhole(exercise.e1rm ?? 0)}</span>
                    <span className={`block text-xs font-semibold ${delta === null || delta === undefined || Math.abs(delta) < 1 ? "text-slate-300" : delta > 0 ? "text-emerald-300" : "text-rose-300"}`}>
                      {delta === null || delta === undefined ? "new" : `${delta > 0 ? "+" : ""}${formatWhole(delta)} vs last`}
                    </span>
                  </span>
                </button>
              );
            })}
          </div>
        </div>
        <div className="rounded-xl border border-white/10 bg-white/5 p-4">
          <p className="text-xs font-semibold uppercase tracking-wide text-cyan-200">Prescription check</p>
          {meaningfulDeltas.length ? (
            <div className="mt-3 grid gap-2">
              {meaningfulDeltas.slice(0, 6).map((delta) => (
                <p key={`${delta.exercise_name}-${delta.set_number}`} className="rounded-lg bg-white/10 px-3 py-2 text-sm text-slate-100">
                  <span className="font-semibold">{shortExerciseName(delta.exercise_name)} set {delta.set_number}</span>: {formatWhole(delta.actual_weight ?? 0)} vs {formatWhole(delta.prescribed_weight ?? 0)} lb prescribed ({delta.delta_pct && delta.delta_pct > 0 ? "+" : ""}{formatWhole(delta.delta_pct ?? 0)}%)
                </p>
              ))}
            </div>
          ) : (
            <p className="mt-3 rounded-lg bg-emerald-400/15 px-3 py-2 text-sm font-semibold text-emerald-100">All logged weighted sets matched prescription.</p>
          )}
        </div>
      </div>
    </section>
  );
}

function ProgressHeadlineStrip({ stats }: { stats: HeadlineStats | null }) {
  const cards = [
    {
      label: "Tonnage this week",
      value: stats ? `${formatCompactTonnage(stats.tonnage_this_week)} lb` : "--",
      subline: stats ? formatDeltaPct(stats.tonnage_delta_pct, "vs last week") : "Waiting for logged sets",
      tone: deltaTone(stats?.tonnage_delta_pct ?? null),
    },
    {
      label: "PRs this month",
      value: String(stats?.pr_count_this_window ?? 0),
      subline: stats ? `${stats.pr_count_prior_window} in the prior window` : "Achievements will land here",
      tone: (stats?.pr_count_this_window ?? 0) > 0 ? "amber" : "neutral",
    },
    {
      label: "Training streak",
      value: `${stats?.training_streak_weeks ?? 0}w`,
      subline: `Best: ${stats?.longest_streak_weeks ?? 0} weeks`,
      tone: (stats?.training_streak_weeks ?? 0) > 0 ? "emerald" : "neutral",
    },
    {
      label: "Most improved",
      value: stats?.most_improved_exercise ? shortExerciseName(stats.most_improved_exercise.exercise_name) : "--",
      subline: stats?.most_improved_exercise ? `+${formatWhole(stats.most_improved_exercise.e1rm_delta_lbs)} lb e1RM` : "Needs prior data",
      tone: stats?.most_improved_exercise ? "emerald" : "neutral",
    },
    {
      label: "Sessions this month",
      value: String(stats?.sessions_this_window ?? 0),
      subline: stats ? `${formatCompactTonnage(stats.total_tonnage_this_window)} lb total` : "This 4-week window",
      tone: (stats?.sessions_this_window ?? 0) > 0 ? "cyan" : "neutral",
    },
    {
      label: "Days since last lift",
      value: String(stats?.days_since_last_workout ?? 0),
      subline: stats?.next_planned_workout ? `Next: ${stats.next_planned_workout.title} ${formatDate(stats.next_planned_workout.planned_date)}` : "No lift scheduled",
      tone: (stats?.days_since_last_workout ?? 0) <= 3 ? "emerald" : "rose",
    },
  ];
  return (
    <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-6" aria-label="Lifting headline stats">
      {cards.map((card) => (
        <article key={card.label} className={`rounded-xl border px-4 py-4 shadow-sm ${headlineCardClass(card.tone)}`}>
          <p className="text-xs font-semibold uppercase tracking-wide text-stone-500">{card.label}</p>
          <p className="mt-2 text-3xl font-semibold tracking-tight text-slate-950">{card.value}</p>
          <p className={`mt-2 text-sm font-semibold ${headlineSublineClass(card.tone)}`}>{card.subline}</p>
        </article>
      ))}
    </section>
  );
}

function TonnageAreaChart({ weekly }: { weekly: LiftingProgressWeek[] }) {
  const values = weekly.map((week) => week.tonnage);
  const movingAverage = values.map((_, index) => {
    const slice = values.slice(Math.max(0, index - 3), index + 1);
    return slice.reduce((sum, value) => sum + value, 0) / Math.max(slice.length, 1);
  });
  const peakIndex = values.indexOf(Math.max(...values));
  const peak = weekly[peakIndex];
  return (
    <AreaChart
      weekly={weekly}
      values={values}
      label="Weekly lifting tonnage area chart"
      height={220}
      showAxis
      showEvery={4}
      movingAverage={movingAverage}
      peakIndex={peakIndex}
      peakLabel={peak ? `Peak: ${Math.round(peak.tonnage).toLocaleString()} lb · ${formatWeekLabel(peak.week_start)}` : undefined}
    />
  );
}

function RecentPrsStrip({ prs, onSelectExercise }: { prs: PRRecord[]; onSelectExercise: (exerciseName: string) => void }) {
  return (
    <section>
      <h3 className="text-sm font-semibold uppercase tracking-wide text-stone-500">Recent PRs</h3>
      {!prs.length ? (
        <p className="mt-2 rounded-lg border border-stone-200 bg-stone-50 px-3 py-3 text-sm text-stone-600">Log a workout to start tracking PRs.</p>
      ) : (
        <div className="mt-3 flex gap-3 overflow-x-auto pb-2">
          {prs.slice(0, 10).map((pr) => (
            <button key={pr.log_id} type="button" className="min-w-56 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-left shadow-sm transition hover:border-amber-400 hover:bg-amber-100" onClick={() => onSelectExercise(pr.exercise_name)}>
              <Trophy className="h-5 w-5 text-amber-600" aria-hidden="true" />
              <p className="mt-2 text-sm font-semibold text-amber-950">{pr.exercise_name}</p>
              <p className="mt-1 text-xl font-semibold text-slate-950">{formatWhole(pr.weight ?? 0)} {pr.weight_unit} × {pr.reps ?? "?"}</p>
              <p className="mt-1 text-sm font-semibold text-amber-700">First time at this rep range</p>
              <p className="mt-2 text-xs font-semibold uppercase tracking-wide text-stone-500">{formatDate(pr.date)} · e1RM {formatWhole(pr.e1rm ?? 0)}</p>
            </button>
          ))}
        </div>
      )}
    </section>
  );
}

function MainLiftCard({ progress, allTimePr, onSelectExercise }: { progress: LiftingProgressExercise; allTimePr: AllTimePR | null; onSelectExercise: (exerciseName: string) => void }) {
  const latest = [...progress.weekly].reverse().find((week) => week.top_weight !== null || week.top_e1rm !== null);
  const currentE1rm = latest?.top_e1rm ?? null;
  const priorAverage = average(progress.weekly.slice(-5, -1).map((week) => week.top_e1rm ?? 0).filter(Boolean));
  const trend = currentE1rm === null || priorAverage === null ? 0 : currentE1rm - priorAverage;
  const isAllTimeHigh = currentE1rm !== null && allTimePr !== null && currentE1rm >= allTimePr.e1rm - 0.5;
  return (
    <button type="button" className="rounded-xl border border-stone-200 bg-gradient-to-br from-white to-stone-50 p-4 text-left shadow-sm transition hover:border-cyan-700 hover:bg-cyan-50 hover:ring-2 hover:ring-cyan-100" onClick={() => onSelectExercise(progress.exercise_name)}>
      <div className="flex items-start justify-between gap-3">
        <p className="font-semibold text-slate-950">{progress.exercise_name}</p>
        <span className={`text-sm font-bold ${trend > 2 ? "text-emerald-700" : trend < -2 ? "text-rose-700" : "text-stone-500"}`}>{trend > 2 ? "↑" : trend < -2 ? "↓" : "→"}</span>
      </div>
      <p className="mt-3 text-3xl font-semibold tracking-tight text-slate-950">{currentE1rm ? `${formatWhole(currentE1rm)} lb` : "--"}</p>
      <div className="mt-2 min-h-10 text-sm text-stone-600">
        {allTimePr ? (
          <p>All-time best: {formatWhole(allTimePr.e1rm)} on {formatDate(allTimePr.achieved_on)} ({allTimePr.weeks_since}w ago)</p>
        ) : (
          <p>No all-time PR yet.</p>
        )}
        {isAllTimeHigh ? <span className="mt-2 inline-flex rounded-full bg-amber-100 px-2 py-1 text-xs font-bold text-amber-800">ALL-TIME HIGH</span> : null}
      </div>
      <AreaChart weekly={progress.weekly} values={progress.weekly.map((week) => week.top_e1rm ?? 0)} label={`${progress.exercise_name} e1RM trend`} compact />
    </button>
  );
}

function AllTimePrBoard({ prs, onSelectExercise }: { prs: AllTimePR[]; onSelectExercise: (exerciseName: string) => void }) {
  return (
    <section className="rounded-xl border border-stone-200 bg-white p-4 shadow-sm">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold uppercase tracking-wide text-stone-500">Personal records · All-time</h3>
          <p className="mt-1 text-sm text-stone-600">Highest e1RM single sets across the log.</p>
        </div>
        <Medal className="h-5 w-5 text-amber-600" aria-hidden="true" />
      </div>
      {!prs.length ? (
        <p className="mt-3 rounded-lg border border-stone-200 bg-stone-50 px-3 py-3 text-sm text-stone-600">No completed lifting sets yet.</p>
      ) : (
        <div className="mt-4 overflow-x-auto">
          <table className="min-w-full text-left text-sm">
            <thead className="text-xs uppercase tracking-wide text-stone-500">
              <tr>
                <th className="py-2 pr-3">Rank</th>
                <th className="py-2 pr-3">Exercise</th>
                <th className="py-2 pr-3">Top set</th>
                <th className="py-2 pr-3">e1RM</th>
                <th className="py-2 pr-3">Date</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-stone-100">
              {prs.map((pr, index) => (
                <tr key={`${pr.exercise_name}-${pr.achieved_on}-${index}`} className={index === 0 ? "bg-amber-50" : ""}>
                  <td className="py-2 pr-3 font-semibold text-slate-900">#{index + 1}</td>
                  <td className="py-2 pr-3">
                    <button type="button" className="font-semibold text-cyan-900 underline-offset-2 hover:underline" onClick={() => onSelectExercise(pr.exercise_name)}>{pr.exercise_name}</button>
                  </td>
                  <td className="py-2 pr-3 text-stone-700">{formatWhole(pr.weight)} × {pr.reps}</td>
                  <td className="py-2 pr-3 font-semibold text-slate-900">{formatWhole(pr.e1rm)} lb</td>
                  <td className="py-2 pr-3 text-stone-600">{formatDate(pr.achieved_on)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function AllTrackedExercises({ exercises, progressByName, onSelectExercise }: { exercises: string[]; progressByName: Map<string, LiftingProgressExercise>; onSelectExercise: (exerciseName: string) => void }) {
  const [query, setQuery] = useState("");
  const [showAll, setShowAll] = useState(false);
  const [sortKey, setSortKey] = useState<"name" | "e1rm" | "trend">("e1rm");
  const rows = exercises
    .filter((exercise) => exercise.toLowerCase().includes(query.toLowerCase()))
    .map((exercise) => {
      const progress = progressByName.get(exercise.toLowerCase());
      const weekly = progress?.weekly ?? [];
      const latest = [...weekly].reverse().find((week) => week.top_e1rm !== null || week.top_weight !== null);
      const first = weekly.find((week) => week.top_e1rm !== null);
      const trend = (latest?.top_e1rm ?? 0) - (first?.top_e1rm ?? 0);
      return { exercise, weekly, latest, trend };
    })
    .sort((left, right) => {
      if (sortKey === "name") return left.exercise.localeCompare(right.exercise);
      if (sortKey === "trend") return right.trend - left.trend;
      return (right.latest?.top_e1rm ?? 0) - (left.latest?.top_e1rm ?? 0);
    });
  const visible = showAll ? rows : rows.slice(0, 12);
  return (
    <section className="rounded-xl border border-stone-200 bg-stone-50 p-4">
      <div className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
        <div>
          <h3 className="text-sm font-semibold uppercase tracking-wide text-stone-600">All tracked exercises</h3>
          <p className="mt-1 text-sm text-stone-600">{exercises.length} exercises ordered by the signal you choose.</p>
        </div>
        <FormField id="fitness-exercise-search" label="Search exercises" optional>
          <input id="fitness-exercise-search" className={inputClass} value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Bench, row, carry..." />
        </FormField>
      </div>
      <div className="mt-3 flex flex-wrap gap-2" aria-label="Sort exercises">
        {(["e1rm", "trend", "name"] as const).map((key) => (
          <button key={key} type="button" className={sortKey === key ? `${buttonClass} min-h-9 px-3 py-1` : `${secondaryButtonClass} min-h-9 px-3 py-1`} onClick={() => setSortKey(key)}>
            {key === "e1rm" ? "Last e1RM" : key === "trend" ? "Trend" : "Name"}
          </button>
        ))}
      </div>
      <div className="mt-4 overflow-x-auto rounded-lg border border-stone-200 bg-white">
        <table className="min-w-full text-left text-sm">
          <thead className="bg-stone-50 text-xs uppercase tracking-wide text-stone-500">
            <tr>
              <th className="px-3 py-2">Exercise</th>
              <th className="px-3 py-2">Last set</th>
              <th className="px-3 py-2">Last e1RM</th>
              <th className="px-3 py-2">Trend</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-stone-100">
            {visible.map((row) => (
              <tr key={row.exercise} className="transition hover:bg-cyan-50">
                <td className="px-3 py-3">
                  <button type="button" className="font-semibold text-cyan-900 underline-offset-2 hover:underline" onClick={() => onSelectExercise(row.exercise)}>{row.exercise}</button>
                </td>
                <td className="px-3 py-3 text-stone-700">{row.latest?.top_weight ? `${formatWhole(row.latest.top_weight)} × ${row.latest.top_reps ?? "?"}` : "--"}</td>
                <td className="px-3 py-3 font-semibold text-slate-900">{row.latest?.top_e1rm ? `${formatWhole(row.latest.top_e1rm)} lb` : "--"}</td>
                <td className="px-3 py-3">
                  <div className="w-24">
                    <AreaChart weekly={row.weekly} values={row.weekly.map((week) => week.top_e1rm ?? 0)} label={`${row.exercise} sparkline`} tiny />
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length > 12 ? (
        <button type="button" className="mt-3 text-sm font-semibold text-cyan-900 underline underline-offset-2" onClick={() => setShowAll((current) => !current)}>
          {showAll ? "Show top 12" : `Show all ${rows.length}`}
        </button>
      ) : null}
    </section>
  );
}

function AreaChart({
  weekly,
  values,
  label,
  height = 130,
  showAxis = false,
  showEvery = 0,
  movingAverage,
  peakIndex,
  peakLabel,
  compact = false,
  tiny = false,
}: {
  weekly: LiftingProgressWeek[];
  values: number[];
  label: string;
  height?: number;
  showAxis?: boolean;
  showEvery?: number;
  movingAverage?: number[];
  peakIndex?: number;
  peakLabel?: string;
  compact?: boolean;
  tiny?: boolean;
}) {
  const max = Math.max(...values, 1);
  const minNonZero = Math.min(...values.filter(Boolean), max);
  const min = minNonZero === max ? 0 : minNonZero * 0.95;
  const width = tiny ? 120 : 640;
  const chartHeight = tiny ? 44 : compact ? 92 : height;
  const topPadding = tiny ? 5 : 20;
  const bottomPadding = tiny ? 8 : 26;
  const gradientId = `lift-gradient-${label.replace(/[^a-z0-9]/gi, "-")}`;
  const points = weekly.map((week, index) => {
    const x = weekly.length <= 1 ? width / 2 : (index / (weekly.length - 1)) * width;
    const raw = values[index] || min;
    const y = chartHeight - bottomPadding - ((raw - min) / Math.max(1, max - min)) * (chartHeight - topPadding - bottomPadding);
    return { x, y, week, raw };
  });
  const path = points.map((point, index) => `${index === 0 ? "M" : "L"}${point.x},${point.y}`).join(" ");
  const areaPath = points.length ? `${path} L${points[points.length - 1].x},${chartHeight - bottomPadding} L${points[0].x},${chartHeight - bottomPadding} Z` : "";
  const averagePoints = movingAverage?.map((raw, index) => {
    const x = weekly.length <= 1 ? width / 2 : (index / (weekly.length - 1)) * width;
    const y = chartHeight - bottomPadding - (((raw || min) - min) / Math.max(1, max - min)) * (chartHeight - topPadding - bottomPadding);
    return { x, y };
  });
  const averagePath = averagePoints?.map((point, index) => `${index === 0 ? "M" : "L"}${point.x},${point.y}`).join(" ") ?? "";
  const peakPoint = peakIndex !== undefined ? points[peakIndex] : undefined;
  return (
    <svg className={tiny ? "h-12 w-full overflow-visible" : compact ? "mt-3 h-24 w-full overflow-visible" : "mt-4 h-60 w-full overflow-visible"} viewBox={`0 0 ${width} ${chartHeight}`} role="img" aria-label={label}>
      <defs>
        <linearGradient id={gradientId} x1="0" x2="0" y1="0" y2="1">
          <stop offset="0%" stopColor="#bae6fd" stopOpacity="0.85" />
          <stop offset="100%" stopColor="#bae6fd" stopOpacity="0" />
        </linearGradient>
      </defs>
      {showAxis ? (
        <>
          <text x={width - 4} y={topPadding} textAnchor="end" className="fill-stone-400 text-[11px] font-semibold">{formatCompactTonnage(max)}</text>
          <text x={width - 4} y={chartHeight - bottomPadding + 12} textAnchor="end" className="fill-stone-400 text-[11px] font-semibold">0</text>
        </>
      ) : null}
      <path d={areaPath} fill={`url(#${gradientId})`} />
      {averagePath ? <path d={averagePath} fill="none" stroke="#a8a29e" strokeWidth="2" strokeDasharray="6 6" strokeLinecap="round" /> : null}
      <path d={path} fill="none" stroke="#0891b2" strokeWidth={tiny ? 2 : 3} strokeLinecap="round" strokeLinejoin="round" />
      {points.map((point, index) => {
        const showLabel = !tiny && !compact && showEvery > 0 && index % showEvery === 0;
        return (
          <g key={point.week.week_start}>
            {values[index] ? <circle cx={point.x} cy={point.y} r={tiny ? 2 : 3.5} className="fill-cyan-700" /> : null}
            {showLabel ? <text x={point.x} y={chartHeight - 3} textAnchor="middle" className="fill-stone-500 text-[10px] font-semibold">{formatWeekLabel(point.week.week_start)}</text> : null}
          </g>
        );
      })}
      {peakPoint && peakLabel ? (
        <g>
          <circle cx={peakPoint.x} cy={peakPoint.y} r="5" className="fill-amber-500" />
          <text x={Math.min(width - 8, Math.max(8, peakPoint.x))} y={Math.max(12, peakPoint.y - 12)} textAnchor={peakPoint.x > width * 0.72 ? "end" : "start"} className="fill-amber-700 text-[11px] font-bold">{peakLabel}</text>
        </g>
      ) : null}
    </svg>
  );
}

function findAllTimePr(prs: AllTimePR[], exerciseName: string) {
  const exact = prs.find((pr) => pr.exercise_name.toLowerCase() === exerciseName.toLowerCase());
  if (exact) return exact;
  return prs.find((pr) => sameExerciseFamily(pr.exercise_name, exerciseName)) ?? null;
}

function sameExerciseFamily(left: string, right: string) {
  const a = left.toLowerCase();
  const b = right.toLowerCase();
  return a.includes(b) || b.includes(a);
}

function average(values: number[]) {
  const usable = values.filter((value) => value > 0);
  if (!usable.length) return null;
  return usable.reduce((sum, value) => sum + value, 0) / usable.length;
}

function formatCompactTonnage(value: number) {
  if (Math.abs(value) >= 1000) return `${Math.round(value / 100) / 10}k`;
  return String(Math.round(value));
}

function formatDeltaPct(value: number | null, suffix: string) {
  if (value === null || Number.isNaN(value)) return `→ ${suffix}`;
  const arrow = value > 2 ? "↑" : value < -2 ? "↓" : "→";
  return `${arrow} ${value > 0 ? "+" : ""}${Math.round(value)}% ${suffix}`;
}

function deltaTone(value: number | null): "emerald" | "rose" | "neutral" {
  if (value === null || Math.abs(value) <= 2) return "neutral";
  return value > 0 ? "emerald" : "rose";
}

function headlineCardClass(tone: string) {
  if (tone === "amber") return "border-amber-200 bg-amber-50";
  if (tone === "emerald") return "border-emerald-200 bg-emerald-50";
  if (tone === "rose") return "border-rose-200 bg-rose-50";
  if (tone === "cyan") return "border-cyan-200 bg-cyan-50";
  return "border-stone-200 bg-stone-50";
}

function headlineSublineClass(tone: string) {
  if (tone === "amber") return "text-amber-700";
  if (tone === "emerald") return "text-emerald-700";
  if (tone === "rose") return "text-rose-700";
  if (tone === "cyan") return "text-cyan-800";
  return "text-stone-600";
}

function shortExerciseName(value: string) {
  return value.replace(/\b(press|barbell|dumbbell|single-arm)\b/gi, "").replace(/\s+/g, " ").trim() || value;
}

function formatWeekLabel(value: string) {
  return new Intl.DateTimeFormat(undefined, { month: "numeric", day: "numeric" }).format(new Date(`${value}T00:00:00`));
}

function formatWhole(value: number) {
  return Number.isInteger(value) ? String(value) : String(Math.round(value * 10) / 10);
}

function WorkoutRow({ workout, type }: { workout: RunningWorkout | LiftingWorkout; type: "run" | "lift" }) {
  const detail = type === "run" ? `${(workout as RunningWorkout).planned_distance ?? 0} ${(workout as RunningWorkout).planned_distance_unit}` : `${(workout as LiftingWorkout).planned_duration_minutes} min`;
  return (
    <div>
      <p className="font-semibold text-slate-950">{workout.title}</p>
      <p className="mt-1 text-sm text-stone-600">{formatDate(workout.planned_date)} - {detail} - {workout.status}</p>
    </div>
  );
}

function WorkoutList({
  title,
  workouts,
  type,
  onSchedule,
  onComplete,
  onSkip,
  onStart,
  onMove,
  movingWorkoutId,
  moveForm,
  onMoveFormChange,
  onMoveSubmit,
  onCancelMove,
}: {
  title: string;
  workouts: (RunningWorkout | LiftingWorkout)[];
  type: "run" | "lift";
  onSchedule: (id: number) => Promise<unknown>;
  onComplete: (id: number) => Promise<unknown>;
  onSkip: (id: number) => Promise<unknown>;
  onStart?: (id: number) => void;
  onMove?: (workout: LiftingWorkout) => void;
  movingWorkoutId?: number | null;
  moveForm?: LiftingWorkoutRescheduleRequest;
  onMoveFormChange?: (form: LiftingWorkoutRescheduleRequest) => void;
  onMoveSubmit?: (event: FormEvent<HTMLFormElement>) => void | Promise<void>;
  onCancelMove?: () => void;
}) {
  return (
    <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
      <h2 className="mb-4 text-lg font-semibold">{title}</h2>
      {!workouts.length ? (
        <EmptyState title="No workouts yet." description="Create a workout or generate the default hybrid plan. Planned workouts are sent to Planner automatically." className="py-5" />
      ) : (
          <div className="grid gap-3">
            {workouts.slice(0, 12).map((workout) => {
              const liftWorkout = type === "lift" ? (workout as LiftingWorkout) : null;
              const targetDateLiftConflicts =
                liftWorkout && moveForm
                  ? (workouts as LiftingWorkout[]).filter(
                      (candidate) =>
                        candidate.id !== liftWorkout.id &&
                        candidate.planned_date === moveForm.planned_date &&
                        isActiveWorkoutStatus(candidate.status),
                    )
                  : [];
              const moveConflictValue =
                moveForm?.target_date_conflict_strategy === "swap" && moveForm.swap_with_lifting_workout_id
                  ? `swap:${moveForm.swap_with_lifting_workout_id}`
                  : moveForm?.target_date_conflict_strategy === "replace"
                    ? "replace"
                    : "keep";
              return (
                <article key={workout.id} className="rounded-lg border border-stone-200 bg-stone-50 p-4">
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                    <WorkoutRow workout={workout} type={type} />
                    <div className="flex flex-wrap gap-2">
                      {type === "lift" && onStart ? (
                        <button type="button" className={buttonClass} onClick={() => onStart(workout.id)}>
                          <Activity className="h-4 w-4" aria-hidden="true" />
                          Start
                        </button>
                      ) : null}
                      {type === "lift" && onMove ? (
                        <button type="button" className={secondaryButtonClass} onClick={() => onMove(workout as LiftingWorkout)}>
                          Move...
                        </button>
                      ) : null}
                      <button type="button" className={secondaryButtonClass} onClick={() => void onSchedule(workout.id)}>
                        <CalendarPlus className="h-4 w-4" aria-hidden="true" />
                        Request Planner Time
                      </button>
                      <button type="button" className={secondaryButtonClass} onClick={() => void onComplete(workout.id)}>
                        <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                        Complete
                      </button>
                      <button type="button" className={secondaryButtonClass} onClick={() => void onSkip(workout.id)}>
                        <SkipForward className="h-4 w-4" aria-hidden="true" />
                        Skip
                      </button>
                    </div>
                  </div>
                  {type === "lift" && movingWorkoutId === workout.id && moveForm && onMoveFormChange && onMoveSubmit ? (
                    <form onSubmit={onMoveSubmit} className="mt-4 grid gap-3 border-t border-stone-200 pt-4 sm:grid-cols-3">
                      <FormField id={`fitness-move-date-${workout.id}`} label="Move to date" required>
                        <div className="grid gap-2">
                          <input
                            id={`fitness-move-date-${workout.id}`}
                            className={inputClass}
                            type="date"
                            value={moveForm.planned_date}
                            onChange={(event) =>
                              onMoveFormChange({
                                ...moveForm,
                                planned_date: event.target.value,
                                target_date_conflict_strategy: "keep",
                                swap_with_lifting_workout_id: null,
                              })
                            }
                          />
                          <button
                            type="button"
                            className={`${secondaryButtonClass} w-fit px-3`}
                            onClick={() =>
                              onMoveFormChange({
                                ...moveForm,
                                planned_date: localToday,
                                target_date_conflict_strategy: "keep",
                                swap_with_lifting_workout_id: null,
                              })
                            }
                          >
                            Move to today
                          </button>
                        </div>
                      </FormField>
                      <FormField id={`fitness-move-start-${workout.id}`} label="Start time" optional helperText="Leave blank to keep its current Planner time.">
                        <input id={`fitness-move-start-${workout.id}`} className={inputClass} type="time" value={moveForm.start_time ?? ""} onChange={(event) => onMoveFormChange({ ...moveForm, start_time: event.target.value })} />
                      </FormField>
                      <FormField id={`fitness-move-end-${workout.id}`} label="End time" optional helperText="Leave blank to keep its current Planner time.">
                        <input id={`fitness-move-end-${workout.id}`} className={inputClass} type="time" value={moveForm.end_time ?? ""} onChange={(event) => onMoveFormChange({ ...moveForm, end_time: event.target.value })} />
                      </FormField>
                      {targetDateLiftConflicts.length ? (
                        <FormField
                          id={`fitness-move-resolution-${workout.id}`}
                          label="Target day handling"
                          helperText={`${targetDateLiftConflicts.length} active lift${targetDateLiftConflicts.length === 1 ? "" : "s"} already on that date.`}
                          className="sm:col-span-3"
                        >
                          <select
                            id={`fitness-move-resolution-${workout.id}`}
                            className={`${inputClass} w-full`}
                            value={moveConflictValue}
                            onChange={(event) => {
                              const value = event.target.value;
                              if (value.startsWith("swap:")) {
                                onMoveFormChange({
                                  ...moveForm,
                                  target_date_conflict_strategy: "swap",
                                  swap_with_lifting_workout_id: Number(value.replace("swap:", "")),
                                });
                              } else if (value === "replace") {
                                onMoveFormChange({
                                  ...moveForm,
                                  target_date_conflict_strategy: "replace",
                                  swap_with_lifting_workout_id: null,
                                });
                              } else {
                                onMoveFormChange({
                                  ...moveForm,
                                  target_date_conflict_strategy: "keep",
                                  swap_with_lifting_workout_id: null,
                                });
                              }
                            }}
                          >
                            <option value="keep">Keep both workouts</option>
                            {targetDateLiftConflicts.map((candidate) => (
                              <option key={candidate.id} value={`swap:${candidate.id}`}>
                                Swap with {candidate.title}
                              </option>
                            ))}
                            <option value="replace">Replace target-day lifts</option>
                          </select>
                        </FormField>
                      ) : null}
                      <div className="flex flex-wrap gap-2 sm:col-span-3">
                        <button className={buttonClass}>Move workout</button>
                        {onCancelMove ? <button type="button" className={secondaryButtonClass} onClick={onCancelMove}>Cancel</button> : null}
                      </div>
                    </form>
                  ) : null}
                </article>
              );
            })}
          </div>
      )}
    </section>
  );
}
