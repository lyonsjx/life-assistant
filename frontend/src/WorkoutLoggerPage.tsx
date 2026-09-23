import { useEffect, useMemo, useRef, useState } from "react";
import { CheckCircle2, ChevronLeft, ChevronRight, Loader2, MoreVertical, Plus, XCircle } from "lucide-react";

import {
  completeLiftingWorkout,
  createLiftingLog,
  deleteLiftingLog,
  getFitnessSettings,
  getLiftingLogs,
  getLiftingTemplate,
  getLiftingWorkout,
  getLiftingWorkoutSummary,
  getLiftingWorkouts,
  skipLiftingWorkout,
  updateLiftingLog,
} from "./api";
import { friendlyErrorMessage } from "./errorHandling";
import { EmptyState, ErrorState, LoadingState, StatusBadge } from "./components/ui";
import PostWorkoutSummary from "./PostWorkoutSummary";
import {
  clearWorkoutLoggerResume,
  clearWorkoutLoggerSession,
  getWorkoutLoggerDraft,
  markWorkoutLoggerForResume,
  saveWorkoutLoggerDraft,
  setActiveWorkoutLogger,
  type WorkoutLoggerDraft,
} from "./workoutLoggerSession";
import type { FitnessSettings, LiftingExerciseTemplate, LiftingSetLog, LiftingWorkout, LiftingWorkoutSummary, LiftingWorkoutTemplateDetail, NewLiftingSetLog } from "./types";

type SetInput = {
  reps: string;
  weight: string;
  perceivedEffort: string;
  logId: number | null;
};

type RestTimerState = {
  exerciseName: string;
  durationSeconds: number;
  remainingSeconds: number;
  paused: boolean;
  finishedAt: number | null;
} | null;

type LoggerHistoryStatus = "idle" | "loading" | "ready" | "failed";

type Props = {
  workoutId: number | null;
  onBackToPlanner: () => void;
  onBackToFitness: () => void;
};

const inputClass =
  "min-h-12 w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-base font-semibold text-slate-950 outline-none transition focus:border-cyan-800 focus:ring-2 focus:ring-cyan-100";
const buttonClass =
  "inline-flex min-h-11 items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold transition disabled:cursor-not-allowed disabled:opacity-60";
const restOptions = [90, 120, 180, 300];

function makeBeepDataUrl() {
  const sampleRate = 8000;
  const seconds = 0.18;
  const sampleCount = Math.floor(sampleRate * seconds);
  const headerSize = 44;
  const buffer = new ArrayBuffer(headerSize + sampleCount * 2);
  const view = new DataView(buffer);
  const writeString = (offset: number, value: string) => {
    for (let index = 0; index < value.length; index += 1) view.setUint8(offset + index, value.charCodeAt(index));
  };
  writeString(0, "RIFF");
  view.setUint32(4, 36 + sampleCount * 2, true);
  writeString(8, "WAVE");
  writeString(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeString(36, "data");
  view.setUint32(40, sampleCount * 2, true);
  for (let index = 0; index < sampleCount; index += 1) {
    const envelope = 1 - index / sampleCount;
    const sample = Math.sin((2 * Math.PI * 880 * index) / sampleRate) * envelope;
    view.setInt16(headerSize + index * 2, sample * 0x7fff, true);
  }
  const bytes = new Uint8Array(buffer);
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return `data:audio/wav;base64,${btoa(binary)}`;
}

function formatDate(value?: string | null) {
  if (!value) return "No date";
  return new Intl.DateTimeFormat(undefined, { weekday: "short", month: "short", day: "numeric" }).format(new Date(`${value}T00:00:00`));
}

function formatNumber(value: number | null | undefined) {
  if (value === null || value === undefined) return "";
  return Number.isInteger(value) ? String(value) : String(Math.round(value * 10) / 10);
}

function toNumberOrNull(value: string) {
  if (value.trim() === "") return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function toIntegerOrNull(value: string) {
  const parsed = toNumberOrNull(value);
  return parsed === null ? null : Math.round(parsed);
}

function setKey(exerciseName: string, setNumber: number) {
  return `${exerciseName}::${setNumber}`;
}

function prescription(exercise: LiftingExerciseTemplate, prescribedWeight?: number, prescriptionWeek?: number | null, source?: string) {
  const sets = exercise.default_sets ?? 1;
  const reps = exercise.default_reps ? String(exercise.default_reps) : "?";
  const targetWeight = prescribedWeight ?? exercise.default_weight;
  const weight = targetWeight !== null && targetWeight !== undefined ? ` @ ${formatNumber(targetWeight)} ${exercise.default_weight_unit || "lb"}` : "";
  const week =
    prescribedWeight !== undefined && source === "auto_progression"
      ? " · auto progression"
      : prescribedWeight !== undefined && prescriptionWeek
        ? ` · W${prescriptionWeek} prescription`
        : "";
  return `${sets} x ${reps}${weight}${week}`;
}

function formatRestTime(seconds: number) {
  const safeSeconds = Math.max(0, Math.round(seconds));
  const minutes = Math.floor(safeSeconds / 60);
  const remainder = safeSeconds % 60;
  return `${minutes}:${String(remainder).padStart(2, "0")}`;
}

function defaultRestForExercise(exercise: LiftingExerciseTemplate) {
  if (exercise.default_rest_seconds !== null && exercise.default_rest_seconds !== undefined) return exercise.default_rest_seconds;
  const category = exercise.category.toLowerCase();
  const name = exercise.exercise_name.toLowerCase();
  if (category.includes("conditioning") || name.includes("carry")) return 60;
  if (category.includes("compound") || ["squat", "deadlift", "bench", "press", "row", "pull-up", "pulldown"].some((term) => name.includes(term))) return 180;
  return 90;
}

function logSummary(logs: LiftingSetLog[]) {
  return logs
    .sort((a, b) => a.set_number - b.set_number)
    .map((log) => `${formatNumber(log.weight)}x${log.reps ?? "?"}`)
    .join(", ");
}

function previousExerciseSummary(
  exerciseName: string,
  currentWorkoutId: number,
  workouts: LiftingWorkout[],
  logs: LiftingSetLog[],
  historyStatus: LoggerHistoryStatus,
) {
  if (historyStatus === "loading") return "Recent history is loading...";
  if (historyStatus === "failed") return "Recent history could not load, but logging still works.";
  const logsByWorkout = new Map<number, LiftingSetLog[]>();
  for (const log of logs) {
    if (!log.lifting_workout_id || log.lifting_workout_id === currentWorkoutId || log.exercise_name !== exerciseName) continue;
    logsByWorkout.set(log.lifting_workout_id, [...(logsByWorkout.get(log.lifting_workout_id) ?? []), log]);
  }

  const previousWorkout = workouts
    .filter((workout) => workout.id !== currentWorkoutId && logsByWorkout.has(workout.id))
    .sort((a, b) => b.planned_date.localeCompare(a.planned_date))[0];

  if (!previousWorkout) return "First time logging this.";
  return `Last: ${logSummary(logsByWorkout.get(previousWorkout.id) ?? [])} (${formatDate(previousWorkout.planned_date)})`;
}

function currentWorkoutLogs(workoutId: number | null, logs: LiftingSetLog[]) {
  return workoutId ? logs.filter((log) => log.lifting_workout_id === workoutId) : [];
}

function mergeLogs(current: LiftingSetLog[], incoming: LiftingSetLog[]) {
  const byId = new Map<number, LiftingSetLog>();
  for (const log of incoming) byId.set(log.id, log);
  for (const log of current) byId.set(log.id, log);
  return Array.from(byId.values()).sort((left, right) => right.created_at.localeCompare(left.created_at));
}

function canResumeWorkout(status: string) {
  return !["completed", "skipped", "cancelled"].includes(status.toLowerCase());
}

function draftHasUnsavedWork(draft: WorkoutLoggerDraft | null) {
  if (!draft) return false;
  return Object.keys(draft.setInputs).length > 0 || Object.keys(draft.extraSets).length > 0;
}

function draftInput(row: WorkoutLoggerDraft["setInputs"][string]): SetInput {
  return { ...row, logId: null };
}

export default function WorkoutLoggerPage({ workoutId, onBackToPlanner, onBackToFitness }: Props) {
  const [workout, setWorkout] = useState<LiftingWorkout | null>(null);
  const [templateDetail, setTemplateDetail] = useState<LiftingWorkoutTemplateDetail | null>(null);
  const [fitnessSettings, setFitnessSettings] = useState<FitnessSettings | null>(null);
  const [allWorkouts, setAllWorkouts] = useState<LiftingWorkout[]>([]);
  const [logs, setLogs] = useState<LiftingSetLog[]>([]);
  const [setInputs, setSetInputs] = useState<Record<string, SetInput>>({});
  const [extraSets, setExtraSets] = useState<Record<number, number>>({});
  const [restOverrides, setRestOverrides] = useState<Record<string, number>>({});
  const [openRestPicker, setOpenRestPicker] = useState<string | null>(null);
  const [expandedRpe, setExpandedRpe] = useState<Record<string, boolean>>({});
  const [restTimer, setRestTimer] = useState<RestTimerState>(null);
  const [currentExerciseIndex, setCurrentExerciseIndex] = useState(0);
  const [restoredDraft, setRestoredDraft] = useState<WorkoutLoggerDraft | null>(null);
  const [inputsReady, setInputsReady] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [historyStatus, setHistoryStatus] = useState<LoggerHistoryStatus>("idle");
  const [savingSetKey, setSavingSetKey] = useState<string | null>(null);
  const [isFinishing, setIsFinishing] = useState(false);
  const [finishSummary, setFinishSummary] = useState<LiftingWorkoutSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const restFinishCueRef = useRef<number | null>(null);
  const loggerLoadIdRef = useRef(0);
  const sessionSnapshotRef = useRef<WorkoutLoggerDraft | null>(null);
  const exerciseTabsRef = useRef<HTMLDivElement | null>(null);
  const activeExerciseTabRef = useRef<HTMLButtonElement | null>(null);
  const [exerciseTabFades, setExerciseTabFades] = useState({ left: false, right: false });

  const exercises = templateDetail?.exercises ?? [];
  const activeExercise = exercises[currentExerciseIndex] ?? null;
  const workoutLogs = useMemo(() => currentWorkoutLogs(workoutId, logs), [logs, workoutId]);
  const hasLoggedAnySet = workoutLogs.length > 0;

  const logsByKey = useMemo(() => {
    const lookup = new Map<string, LiftingSetLog>();
    for (const log of workoutLogs) {
      lookup.set(setKey(log.exercise_name, log.set_number), log);
    }
    return lookup;
  }, [workoutLogs]);

  function prescribedWeightForExercise(exercise: LiftingExerciseTemplate) {
    return workout?.prescribed_weights?.[exercise.id];
  }

  function progressionForExercise(exercise: LiftingExerciseTemplate) {
    return workout?.progression_suggestions?.[exercise.id] ?? null;
  }

  function updateExerciseTabFades() {
    const scroller = exerciseTabsRef.current;
    if (!scroller) return;
    const maxScrollLeft = scroller.scrollWidth - scroller.clientWidth;
    setExerciseTabFades({
      left: scroller.scrollLeft > 4,
      right: scroller.scrollLeft < maxScrollLeft - 4,
    });
  }

  async function loadWorkoutLogger() {
    const loadId = loggerLoadIdRef.current + 1;
    loggerLoadIdRef.current = loadId;
    if (!workoutId) {
      setWorkout(null);
      setTemplateDetail(null);
      setFitnessSettings(null);
      setAllWorkouts([]);
      setLogs([]);
      setSetInputs({});
      setExtraSets({});
      setRestOverrides({});
      setRestoredDraft(null);
      setInputsReady(false);
      setHistoryStatus("idle");
      setIsLoading(false);
      return;
    }

    const savedDraft = getWorkoutLoggerDraft(workoutId);
    setIsLoading(true);
    setError(null);
    setNotice(null);
    setInputsReady(false);
    setRestoredDraft(null);
    setHistoryStatus("idle");
    setAllWorkouts([]);
    setLogs([]);
    setSetInputs({});
    setExtraSets({});
    setRestOverrides({});
    try {
      const loadedWorkout = await getLiftingWorkout(workoutId);
      const [loadedLogs, loadedTemplate, loadedSettings] = await Promise.all([
        getLiftingLogs({
          liftingWorkoutId: workoutId,
          timeoutMs: 12_000,
          timeoutMessage: "This workout is taking too long to load. Refresh Fitness and try opening it again.",
        }),
        loadedWorkout.workout_template_id ? getLiftingTemplate(loadedWorkout.workout_template_id) : Promise.resolve(null),
        getFitnessSettings().catch(() => null),
      ]);
      if (loggerLoadIdRef.current !== loadId) return;
      setWorkout(loadedWorkout);
      setLogs(loadedLogs);
      setTemplateDetail(loadedTemplate);
      setFitnessSettings(loadedSettings);
      setFinishSummary(null);
      setRestoredDraft(savedDraft);
      setExtraSets(savedDraft?.extraSets ?? {});
      setRestOverrides(savedDraft?.restOverrides ?? {});
      setCurrentExerciseIndex(Math.min(savedDraft?.currentExerciseIndex ?? 0, Math.max(0, (loadedTemplate?.exercises.length ?? 1) - 1)));
      if (canResumeWorkout(loadedWorkout.status)) {
        setActiveWorkoutLogger(workoutId);
        clearWorkoutLoggerResume(workoutId);
      } else {
        clearWorkoutLoggerSession(workoutId);
      }
      if (draftHasUnsavedWork(savedDraft)) {
        setNotice("Workout resumed. Unfinished set entries are restored.");
      }
      setIsLoading(false);

      setHistoryStatus("loading");
      Promise.all([
        getLiftingLogs({
          timeoutMs: 20_000,
          timeoutMessage: "Recent lifting history timed out.",
        }),
        getLiftingWorkouts(),
      ])
        .then(([historyLogs, loadedWorkouts]) => {
          if (loggerLoadIdRef.current !== loadId) return;
          setLogs((current) => mergeLogs(current, historyLogs));
          setAllWorkouts(loadedWorkouts);
          setHistoryStatus("ready");
        })
        .catch(() => {
          if (loggerLoadIdRef.current !== loadId) return;
          setHistoryStatus("failed");
        });
    } catch (caught) {
      if (loggerLoadIdRef.current !== loadId) return;
      setError(friendlyErrorMessage(caught, "Unable to load this workout."));
      setIsLoading(false);
    }
  }

  useEffect(() => {
    void loadWorkoutLogger();
    return () => {
      loggerLoadIdRef.current += 1;
    };
  }, [workoutId]);

  useEffect(() => {
    const frame = window.requestAnimationFrame(() => {
      updateExerciseTabFades();
      activeExerciseTabRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest", inline: "center" });
    });
    window.addEventListener("resize", updateExerciseTabFades);
    return () => {
      window.cancelAnimationFrame(frame);
      window.removeEventListener("resize", updateExerciseTabFades);
    };
  }, [currentExerciseIndex, exercises.length]);

  useEffect(() => {
    function persistForBackground() {
      if (workoutId) {
        if (sessionSnapshotRef.current) saveWorkoutLoggerDraft(sessionSnapshotRef.current);
        markWorkoutLoggerForResume(workoutId);
      }
    }

    function handleVisibilityChange() {
      if (document.hidden) {
        persistForBackground();
      } else if (workoutId) {
        clearWorkoutLoggerResume(workoutId);
      }
      setRestTimer((current) => {
        if (!current || current.remainingSeconds <= 0) return current;
        return { ...current, paused: document.hidden };
      });
    }

    document.addEventListener("visibilitychange", handleVisibilityChange);
    return () => {
      document.removeEventListener("visibilitychange", handleVisibilityChange);
    };
  }, [workoutId]);

  useEffect(() => {
    if (!restTimer || restTimer.paused || restTimer.remainingSeconds <= 0) return;
    const timerId = window.setInterval(() => {
      setRestTimer((current) => {
        if (!current || current.paused) return current;
        const nextRemaining = Math.max(0, current.remainingSeconds - 1);
        return { ...current, remainingSeconds: nextRemaining, finishedAt: nextRemaining === 0 ? Date.now() : null };
      });
    }, 1000);
    return () => window.clearInterval(timerId);
  }, [restTimer?.paused, restTimer?.remainingSeconds]);

  useEffect(() => {
    if (!restTimer || restTimer.remainingSeconds !== 0 || !restTimer.finishedAt || restFinishCueRef.current === restTimer.finishedAt) return;
    restFinishCueRef.current = restTimer.finishedAt;
    navigator.vibrate?.(200);
    if (fitnessSettings?.rest_timer_audio_enabled ?? true) {
      const audio = new Audio(makeBeepDataUrl());
      audio.play().catch(() => undefined);
    }
    const timeoutId = window.setTimeout(() => {
      setRestTimer((current) => (current?.finishedAt === restTimer.finishedAt ? null : current));
    }, 5000);
    return () => window.clearTimeout(timeoutId);
  }, [restTimer?.finishedAt, restTimer?.remainingSeconds, fitnessSettings?.rest_timer_audio_enabled]);

  useEffect(() => {
    if (!templateDetail || !workoutId) return;
    const currentLogs = currentWorkoutLogs(workoutId, logs);
    const savedInputs = restoredDraft?.setInputs ?? {};
    setSetInputs((current) => {
      const nextInputs: Record<string, SetInput> = {};
      for (const exercise of templateDetail.exercises) {
        const exerciseLogs = currentLogs.filter((log) => log.exercise_name === exercise.exercise_name);
        const highestLoggedSet = exerciseLogs.reduce((highest, log) => Math.max(highest, log.set_number), 0);
        const totalSets = Math.max(exercise.default_sets ?? 1, highestLoggedSet, (exercise.default_sets ?? 1) + (extraSets[exercise.id] ?? 0));
        for (let setNumber = 1; setNumber <= totalSets; setNumber += 1) {
          const key = setKey(exercise.exercise_name, setNumber);
          const existing = exerciseLogs.find((log) => log.set_number === setNumber);
          const prior = current[key] ?? (savedInputs[key] ? draftInput(savedInputs[key]) : undefined);
          const defaultInput: SetInput = {
            reps: String(exercise.default_reps ?? ""),
            weight: formatNumber(prescribedWeightForExercise(exercise) ?? exercise.default_weight),
            perceivedEffort: "",
            logId: null,
          };
          const loggedInput: SetInput = {
            reps: existing?.reps !== null && existing?.reps !== undefined ? String(existing.reps) : defaultInput.reps,
            weight: existing?.weight !== null && existing?.weight !== undefined ? formatNumber(existing.weight) : defaultInput.weight,
            perceivedEffort: existing?.perceived_effort ? String(existing.perceived_effort) : "",
            logId: existing?.id ?? null,
          };
          nextInputs[key] = existing && (!prior || !isSetDirty({ ...prior, logId: existing.id }, existing)) ? loggedInput : { ...(prior ?? defaultInput), logId: existing?.id ?? null };
        }
      }
      return nextInputs;
    });
    setInputsReady(true);
  }, [templateDetail, logs, workoutId, workout, restoredDraft, extraSets]);

  useEffect(() => {
    if (!workoutId || !workout || !inputsReady) return;
    if (!canResumeWorkout(workout.status)) {
      clearWorkoutLoggerSession(workoutId);
      sessionSnapshotRef.current = null;
      return;
    }
    const setInputsForDraft: WorkoutLoggerDraft["setInputs"] = {};
    for (const exercise of exercises) {
      for (let setNumber = 1; setNumber <= totalSetsForExercise(exercise); setNumber += 1) {
        const key = setKey(exercise.exercise_name, setNumber);
        const row = setInputs[key];
        if (!row) continue;
        const existing = logsByKey.get(key);
        const defaultReps = String(exercise.default_reps ?? "");
        const defaultWeight = formatNumber(prescribedWeightForExercise(exercise) ?? exercise.default_weight);
        const hasUnfinishedChange = existing
          ? isSetDirty(row, existing)
          : row.reps !== defaultReps || row.weight !== defaultWeight || row.perceivedEffort !== "";
        if (!hasUnfinishedChange) continue;
        setInputsForDraft[key] = {
          reps: row.reps,
          weight: row.weight,
          perceivedEffort: row.perceivedEffort,
        };
      }
    }
    const draft: WorkoutLoggerDraft = {
      version: 1,
      workoutId,
      currentExerciseIndex,
      setInputs: setInputsForDraft,
      extraSets,
      restOverrides,
      updatedAt: new Date().toISOString(),
    };
    sessionSnapshotRef.current = draft;
    saveWorkoutLoggerDraft(draft);
    setActiveWorkoutLogger(workoutId);
  }, [currentExerciseIndex, exercises, extraSets, inputsReady, logsByKey, restOverrides, setInputs, workout, workoutId, workoutLogs]);

  function setInputValue(key: string, patch: Partial<SetInput>) {
    const emptyRow: SetInput = { reps: "", weight: "", perceivedEffort: "", logId: null };
    setSetInputs((current) => ({ ...current, [key]: { ...(current[key] ?? emptyRow), ...patch } }));
  }

  function totalSetsForExercise(exercise: LiftingExerciseTemplate) {
    const existing = workoutLogs.filter((log) => log.exercise_name === exercise.exercise_name);
    const highestLogged = existing.reduce((highest, log) => Math.max(highest, log.set_number), 0);
    return Math.max(exercise.default_sets ?? 1, highestLogged, (exercise.default_sets ?? 1) + (extraSets[exercise.id] ?? 0));
  }

  function addSet(exercise: LiftingExerciseTemplate) {
    const nextSetNumber = totalSetsForExercise(exercise) + 1;
    const key = setKey(exercise.exercise_name, nextSetNumber);
    setExtraSets((current) => ({ ...current, [exercise.id]: (current[exercise.id] ?? 0) + 1 }));
    setSetInputs((current) => ({
      ...current,
      [key]: {
        reps: String(exercise.default_reps ?? ""),
        weight: formatNumber(prescribedWeightForExercise(exercise) ?? exercise.default_weight),
        perceivedEffort: "",
        logId: null,
      },
    }));
  }

  function restSecondsForSet(exercise: LiftingExerciseTemplate, key: string) {
    return restOverrides[key] ?? defaultRestForExercise(exercise);
  }

  function setRestOverride(key: string, seconds: number) {
    setRestOverrides((current) => ({ ...current, [key]: seconds }));
    setOpenRestPicker(null);
  }

  function startRestTimer(exercise: LiftingExerciseTemplate, key: string) {
    if (!(fitnessSettings?.rest_timer_enabled ?? true)) return;
    const duration = restSecondsForSet(exercise, key);
    if (!duration || duration <= 0) return;
    restFinishCueRef.current = null;
    setRestTimer({
      exerciseName: exercise.exercise_name,
      durationSeconds: duration,
      remainingSeconds: duration,
      paused: document.hidden,
      finishedAt: null,
    });
  }

  function addRestSeconds(seconds: number) {
    setRestTimer((current) =>
      current
        ? {
            ...current,
            remainingSeconds: current.remainingSeconds + seconds,
            durationSeconds: current.durationSeconds + seconds,
            finishedAt: null,
          }
        : current,
    );
  }

  function isSetDirty(row: SetInput | undefined, log: LiftingSetLog | undefined) {
    if (!row || !log) return false;
    return (
      toIntegerOrNull(row.reps) !== log.reps ||
      toNumberOrNull(row.weight) !== log.weight ||
      (row.perceivedEffort ? Number(row.perceivedEffort) : null) !== log.perceived_effort
    );
  }

  function payloadForSet(exercise: LiftingExerciseTemplate, setNumber: number, row: SetInput): NewLiftingSetLog {
    return {
      lifting_workout_id: workoutId,
      exercise_name: exercise.exercise_name,
      set_number: setNumber,
      reps: toIntegerOrNull(row.reps),
      weight: toNumberOrNull(row.weight),
      weight_unit: exercise.default_weight_unit || "lb",
      duration_seconds: null,
      distance: null,
      distance_unit: null,
      perceived_effort: row.perceivedEffort ? Number(row.perceivedEffort) : null,
      completed: true,
      notes: null,
    };
  }

  async function handleSetButton(exercise: LiftingExerciseTemplate, setNumber: number) {
    if (!workoutId) return;
    const key = setKey(exercise.exercise_name, setNumber);
    const row = setInputs[key] ?? {
      reps: String(exercise.default_reps ?? ""),
      weight: formatNumber(prescribedWeightForExercise(exercise) ?? exercise.default_weight),
      perceivedEffort: "",
      logId: null,
    };
    const existing = logsByKey.get(key);
    const dirty = isSetDirty(row, existing);
    setSavingSetKey(key);
    setError(null);
    try {
      if (existing && !dirty) {
        await deleteLiftingLog(existing.id);
        setLogs((current) => current.filter((log) => log.id !== existing.id));
        setInputValue(key, { logId: null });
        setNotice(`Set ${setNumber} unmarked.`);
        return;
      }
      if (existing && dirty) {
        const updated = await updateLiftingLog(existing.id, payloadForSet(exercise, setNumber, row));
        setLogs((current) => current.map((log) => (log.id === updated.id ? updated : log)));
        setNotice(`Set ${setNumber} updated.`);
        startRestTimer(exercise, key);
        return;
      }
      const created = await createLiftingLog(payloadForSet(exercise, setNumber, row));
      setLogs((current) => mergeLogs(current, [created]));
      setSetInputs((current) => ({ ...current, [key]: { ...row, logId: created.id } }));
      setNotice(`Set ${setNumber} logged.`);
      startRestTimer(exercise, key);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to save this set."));
    } finally {
      setSavingSetKey(null);
    }
  }

  function unloggedSetCount() {
    let count = 0;
    for (const exercise of exercises) {
      for (let setNumber = 1; setNumber <= totalSetsForExercise(exercise); setNumber += 1) {
        if (!logsByKey.has(setKey(exercise.exercise_name, setNumber))) count += 1;
      }
    }
    return count;
  }

  async function finishWorkout() {
    if (!workoutId) return;
    const missing = unloggedSetCount();
    if (missing > 0) {
      const confirmed = window.confirm(`You have ${missing} unlogged set${missing === 1 ? "" : "s"}. Finish anyway?`);
      if (!confirmed) return;
    }
    setIsFinishing(true);
    setError(null);
    try {
      const completed = await completeLiftingWorkout(workoutId);
      const summary = await getLiftingWorkoutSummary(workoutId);
      setWorkout(completed);
      clearWorkoutLoggerSession(workoutId);
      sessionSnapshotRef.current = null;
      setRestTimer(null);
      setFinishSummary(summary);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to finish this workout."));
    } finally {
      setIsFinishing(false);
    }
  }

  async function skipWorkout() {
    if (!workoutId) return;
    const confirmed = window.confirm("Skip this workout and head back to Planner?");
    if (!confirmed) return;
    setIsFinishing(true);
    setError(null);
    try {
      await skipLiftingWorkout(workoutId);
      clearWorkoutLoggerSession(workoutId);
      sessionSnapshotRef.current = null;
      onBackToPlanner();
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to skip this workout."));
    } finally {
      setIsFinishing(false);
    }
  }

  if (!workoutId) {
    return (
      <section className="mx-auto w-full max-w-2xl rounded-xl border border-stone-200 bg-white p-5 shadow-sm">
        <EmptyState
          title="Open a scheduled lift to start logging."
          description="Use Planner or the Fitness lifting list to open a workout session."
          actions={
            <button type="button" className={`${buttonClass} bg-cyan-800 text-white hover:bg-cyan-900`} onClick={onBackToFitness}>
              Open Fitness
            </button>
          }
        />
      </section>
    );
  }

  if (isLoading) return <LoadingState label="Loading workout logger" />;

  if (error && !workout) {
    return (
      <section className="mx-auto w-full max-w-2xl">
        <ErrorState
          title="Workout logger could not open."
          message={error}
          actions={<button type="button" className={`${buttonClass} bg-cyan-800 text-white hover:bg-cyan-900`} onClick={onBackToFitness}>Back to Fitness</button>}
        />
      </section>
    );
  }

  if (!workout) {
    return (
      <section className="mx-auto w-full max-w-2xl">
        <ErrorState title="Workout not found." message="This workout may have been removed or lives in another environment." />
      </section>
    );
  }

  if (finishSummary) {
    return (
      <PostWorkoutSummary
        summary={finishSummary}
        closeLabel="Back to Planner"
        onClose={onBackToPlanner}
        onViewProgress={onBackToFitness}
      />
    );
  }

  return (
    <section className="mx-auto grid w-full max-w-2xl gap-4">
      <header className="rounded-xl border border-stone-200 bg-white p-4 shadow-sm">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <button type="button" className="mb-3 inline-flex min-h-10 items-center gap-2 rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700" onClick={onBackToPlanner}>
              <ChevronLeft className="h-4 w-4" aria-hidden="true" />
              Planner
            </button>
            <h2 className="text-2xl font-semibold text-slate-950">{workout.title}</h2>
            <p className="mt-1 text-sm text-stone-600">{formatDate(workout.planned_date)} · {workout.planned_duration_minutes} min · {workout.focus}</p>
            <div className="mt-3 flex flex-wrap gap-2">
              <StatusBadge status={workout.status} />
              {templateDetail?.template ? <span className="rounded-full border border-stone-200 bg-stone-50 px-3 py-1 text-xs font-semibold text-stone-700">{templateDetail.template.name}</span> : null}
            </div>
          </div>
          <details className="relative">
            <summary className="flex min-h-11 w-11 cursor-pointer list-none items-center justify-center rounded-lg border border-stone-300 bg-white text-stone-700" aria-label="Workout options">
              <MoreVertical className="h-5 w-5" aria-hidden="true" />
            </summary>
            <div className="absolute right-0 z-10 mt-2 w-44 rounded-lg border border-stone-200 bg-white p-2 shadow-lg">
              <button type="button" className="flex min-h-11 w-full items-center rounded-md px-3 py-2 text-left text-sm font-semibold text-rose-700 hover:bg-rose-50" onClick={() => void skipWorkout()}>
                Skip this workout
              </button>
            </div>
          </details>
        </div>
        <button
          type="button"
          className={`${buttonClass} mt-4 w-full ${hasLoggedAnySet ? "bg-slate-900 text-white hover:bg-slate-800" : "border border-stone-300 bg-stone-100 text-stone-500"}`}
          disabled={!hasLoggedAnySet || isFinishing}
          onClick={() => void finishWorkout()}
        >
          {isFinishing ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <CheckCircle2 className="h-4 w-4" aria-hidden="true" />}
          Finish workout
        </button>
      </header>

      {notice ? (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm font-semibold text-emerald-900">{notice}</div>
      ) : null}
      {error ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm font-semibold text-rose-900">{error}</div>
      ) : null}
      {restTimer && (fitnessSettings?.rest_timer_enabled ?? true) ? (
        <RestTimerBanner
          timer={restTimer}
          onAddThirty={() => addRestSeconds(30)}
          onSkip={() => setRestTimer(null)}
        />
      ) : null}

      {exercises.length ? (
        <nav className="relative overflow-hidden rounded-xl border border-stone-200 bg-white shadow-sm" aria-label="Workout exercise progress">
          <div
            ref={exerciseTabsRef}
            className="overflow-x-auto whitespace-nowrap p-2 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
            onScroll={updateExerciseTabFades}
          >
            <div className="flex w-max gap-2">
              {exercises.map((exercise, index) => (
                <button
                  key={exercise.id}
                  ref={index === currentExerciseIndex ? activeExerciseTabRef : undefined}
                  type="button"
                  className={`min-h-11 shrink-0 rounded-lg px-3 py-2 text-sm font-semibold ${
                    index === currentExerciseIndex ? "bg-cyan-800 text-white" : "bg-stone-100 text-stone-700"
                  }`}
                  onClick={() => setCurrentExerciseIndex(index)}
                >
                  {exercise.exercise_name}
                </button>
              ))}
            </div>
          </div>
          {exerciseTabFades.left ? (
            <div className="pointer-events-none absolute inset-y-0 left-0 w-8 bg-gradient-to-r from-white to-transparent" aria-hidden="true" />
          ) : null}
          {exerciseTabFades.right ? (
            <div className="pointer-events-none absolute inset-y-0 right-0 w-8 bg-gradient-to-l from-white to-transparent" aria-hidden="true" />
          ) : null}
        </nav>
      ) : null}

      {!activeExercise ? (
        <EmptyState title="No exercise template is attached." description="This workout exists, but it does not have exercise prescriptions yet. Open Fitness templates to add exercises." />
      ) : (
        <article className="rounded-xl border border-stone-200 bg-white p-4 shadow-sm">
          <div>
            <p className="text-sm font-semibold uppercase tracking-wide text-cyan-700">Current exercise</p>
            <h3 className="mt-1 text-3xl font-semibold text-slate-950">{activeExercise.exercise_name}</h3>
            <p className="mt-2 text-base font-semibold text-slate-700">{prescription(activeExercise, prescribedWeightForExercise(activeExercise), workout.prescription_week, progressionForExercise(activeExercise)?.source)}</p>
            {progressionForExercise(activeExercise)?.source === "auto_progression" ? (
              <p className="mt-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm font-semibold text-emerald-950">
                {progressionForExercise(activeExercise)?.reason}
              </p>
            ) : null}
            {activeExercise.notes ? <p className="mt-2 text-sm leading-6 text-stone-600">{activeExercise.notes}</p> : null}
            {workout.prescription_warnings.length ? (
              <div className="mt-2 grid gap-2">
                {workout.prescription_warnings.map((warning) => (
                  <p key={warning} className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm font-semibold text-amber-950">{warning}</p>
                ))}
              </div>
            ) : null}
            <p className="mt-3 rounded-lg border border-stone-200 bg-stone-50 px-3 py-2 text-sm font-semibold text-stone-700">
              {previousExerciseSummary(activeExercise.exercise_name, workout.id, allWorkouts, logs, historyStatus)}
            </p>
          </div>

          <div className="mt-5 grid gap-3">
            {Array.from({ length: totalSetsForExercise(activeExercise) }, (_, index) => {
              const setNumber = index + 1;
              const key = setKey(activeExercise.exercise_name, setNumber);
              const activePrescribedWeight = prescribedWeightForExercise(activeExercise);
              const row = setInputs[key] ?? { reps: String(activeExercise.default_reps ?? ""), weight: formatNumber(activePrescribedWeight ?? activeExercise.default_weight), perceivedEffort: "", logId: null };
              const existing = logsByKey.get(key);
              const done = Boolean(existing);
              const dirty = isSetDirty(row, existing);
              const restSeconds = restSecondsForSet(activeExercise, key);
              return (
                <section key={key} className={`rounded-xl border p-3 ${done ? "border-emerald-200 bg-emerald-50/70" : "border-stone-200 bg-stone-50"}`}>
                  <div className="grid grid-cols-[4rem_1fr_1fr] gap-2">
                    <div className="flex min-h-12 flex-col justify-center gap-1 text-sm font-bold text-slate-800">
                      Set {setNumber}
                      <button
                        type="button"
                        className="w-fit rounded-full border border-stone-300 bg-white px-2 py-1 text-[11px] font-semibold text-cyan-800"
                        onClick={() => setOpenRestPicker((current) => (current === key ? null : key))}
                      >
                        Rest: {formatRestTime(restSeconds)}
                      </button>
                    </div>
                    <label className="grid gap-1 text-xs font-semibold uppercase tracking-wide text-stone-500">
                      Reps
                      <input
                        aria-label={`Set ${setNumber} reps for ${activeExercise.exercise_name}`}
                        className={inputClass}
                        inputMode="numeric"
                        type="number"
                        min="0"
                        step="1"
                        value={row.reps}
                        onChange={(event) => setInputValue(key, { reps: event.target.value })}
                      />
                    </label>
                    <label className="grid gap-1 text-xs font-semibold uppercase tracking-wide text-stone-500">
                      <span className="flex flex-wrap items-center gap-1">
                        Weight
                        {activePrescribedWeight !== undefined && workout.prescription_week ? (
                          <span className="rounded-full bg-cyan-100 px-1.5 py-0.5 text-[10px] font-bold normal-case tracking-normal text-cyan-900">W{workout.prescription_week} prescription</span>
                        ) : null}
                      </span>
                      <input
                        aria-label={`Set ${setNumber} weight for ${activeExercise.exercise_name}`}
                        className={inputClass}
                        inputMode="decimal"
                        type="number"
                        min="0"
                        step="0.5"
                        value={row.weight}
                        onChange={(event) => setInputValue(key, { weight: event.target.value })}
                      />
                    </label>
                  </div>
                  {openRestPicker === key ? (
                    <div className="mt-3 flex flex-wrap gap-2 rounded-lg border border-stone-200 bg-white p-2" aria-label={`Rest timer picker for set ${setNumber}`}>
                      {restOptions.map((seconds) => (
                        <button
                          key={seconds}
                          type="button"
                          className={`min-h-11 rounded-lg px-3 py-2 text-sm font-semibold ${restSeconds === seconds ? "bg-cyan-800 text-white" : "border border-stone-300 bg-white text-slate-700"}`}
                          onClick={() => setRestOverride(key, seconds)}
                        >
                          {formatRestTime(seconds)}
                        </button>
                      ))}
                      <button
                        type="button"
                        className="min-h-11 rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700"
                        onClick={() => {
                          const raw = window.prompt("Rest seconds for this set", String(restSeconds));
                          const parsed = raw === null ? null : Number(raw);
                          if (parsed !== null && Number.isFinite(parsed) && parsed >= 0) setRestOverride(key, Math.round(parsed));
                        }}
                      >
                        Custom
                      </button>
                    </div>
                  ) : null}
                  <div className="mt-3 flex flex-wrap gap-2">
                    <button
                      type="button"
                      className={`${buttonClass} flex-1 ${done && !dirty ? "border border-emerald-300 bg-white text-emerald-800" : "bg-emerald-700 text-white hover:bg-emerald-800"}`}
                      disabled={savingSetKey === key}
                      onClick={() => void handleSetButton(activeExercise, setNumber)}
                    >
                      {savingSetKey === key ? (
                        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      ) : done && !dirty ? (
                        <XCircle className="h-4 w-4" aria-hidden="true" />
                      ) : (
                        <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                      )}
                      {done && !dirty ? "Undo" : dirty ? "Save" : "Done"}
                    </button>
                    <button
                      type="button"
                      className={`${buttonClass} border border-stone-300 bg-white text-slate-700`}
                      onClick={() => setExpandedRpe((current) => ({ ...current, [key]: !current[key] }))}
                    >
                      RPE{row.perceivedEffort ? ` ${row.perceivedEffort}` : ""}
                    </button>
                  </div>
                  {expandedRpe[key] ? (
                    <div className="mt-3 grid grid-cols-5 gap-2" aria-label={`RPE picker for set ${setNumber}`}>
                      {Array.from({ length: 10 }, (_, rpeIndex) => {
                        const rpe = String(rpeIndex + 1);
                        const selected = row.perceivedEffort === rpe;
                        return (
                          <button
                            key={rpe}
                            type="button"
                            className={`min-h-11 rounded-lg text-sm font-semibold ${selected ? "bg-cyan-800 text-white" : "border border-stone-300 bg-white text-slate-700"}`}
                            onClick={() => setInputValue(key, { perceivedEffort: selected ? "" : rpe })}
                          >
                            {rpe}
                          </button>
                        );
                      })}
                    </div>
                  ) : null}
                </section>
              );
            })}
          </div>

          <button type="button" className={`${buttonClass} mt-4 w-full border border-stone-300 bg-white text-slate-700 hover:border-cyan-800 hover:text-cyan-900`} onClick={() => addSet(activeExercise)}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            Add set
          </button>
        </article>
      )}

      {exercises.length ? (
        <div className="sticky bottom-20 z-20 grid grid-cols-2 gap-2 rounded-xl border border-stone-200 bg-white/95 p-2 shadow-lg backdrop-blur md:static md:shadow-sm">
          <button
            type="button"
            className={`${buttonClass} border border-stone-300 bg-white text-slate-700`}
            disabled={currentExerciseIndex === 0}
            onClick={() => setCurrentExerciseIndex((current) => Math.max(0, current - 1))}
          >
            <ChevronLeft className="h-4 w-4" aria-hidden="true" />
            Previous
          </button>
          <button
            type="button"
            className={`${buttonClass} bg-cyan-800 text-white hover:bg-cyan-900`}
            disabled={currentExerciseIndex >= exercises.length - 1}
            onClick={() => setCurrentExerciseIndex((current) => Math.min(exercises.length - 1, current + 1))}
          >
            Next exercise
            <ChevronRight className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      ) : null}
    </section>
  );
}

function RestTimerBanner({ timer, onAddThirty, onSkip }: { timer: NonNullable<RestTimerState>; onAddThirty: () => void; onSkip: () => void }) {
  const isFinished = timer.remainingSeconds <= 0;
  return (
    <div
      className={`fixed inset-x-3 bottom-36 z-30 rounded-2xl border p-3 shadow-xl md:bottom-6 md:left-auto md:right-6 md:w-96 ${
        isFinished ? "border-emerald-200 bg-emerald-50 text-emerald-950" : "border-cyan-200 bg-white text-slate-950"
      }`}
      role="timer"
      aria-live={isFinished ? "assertive" : "polite"}
    >
      <div className="flex items-center justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-wide text-stone-500">{isFinished ? "Rest done" : timer.paused ? "Rest paused" : "Rest timer"}</p>
          <p className="mt-1 truncate text-lg font-bold">
            {isFinished ? "Next set is ready." : `${formatRestTime(timer.remainingSeconds)} · ${timer.exerciseName}`}
          </p>
        </div>
        <div className="flex shrink-0 gap-2">
          <button type="button" className="min-h-11 rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700" onClick={onAddThirty}>
            Add 30s
          </button>
          <button type="button" className="min-h-11 rounded-lg bg-cyan-800 px-3 py-2 text-sm font-semibold text-white" onClick={onSkip}>
            Skip
          </button>
        </div>
      </div>
    </div>
  );
}
