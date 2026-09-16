export type WorkoutLoggerDraftSetInput = {
  reps: string;
  weight: string;
  perceivedEffort: string;
};

export type WorkoutLoggerDraft = {
  version: 1;
  workoutId: number;
  currentExerciseIndex: number;
  setInputs: Record<string, WorkoutLoggerDraftSetInput>;
  extraSets: Record<number, number>;
  restOverrides: Record<string, number>;
  updatedAt: string;
};

const activeWorkoutKey = "lifeAssistant.workoutLogger.activeWorkoutId";
const resumeWorkoutKey = "lifeAssistant.workoutLogger.resumeWorkoutId";
const draftKeyPrefix = "lifeAssistant.workoutLogger.draft.";

function draftKey(workoutId: number) {
  return `${draftKeyPrefix}${workoutId}`;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function validNonNegativeInteger(value: unknown): number | null {
  return typeof value === "number" && Number.isInteger(value) && value >= 0 ? value : null;
}

function parseDraft(value: unknown, workoutId: number): WorkoutLoggerDraft | null {
  if (!isRecord(value) || value.version !== 1 || value.workoutId !== workoutId) return null;
  const currentExerciseIndex = validNonNegativeInteger(value.currentExerciseIndex);
  if (currentExerciseIndex === null || !isRecord(value.setInputs) || !isRecord(value.extraSets) || !isRecord(value.restOverrides)) return null;

  const setInputs: Record<string, WorkoutLoggerDraftSetInput> = {};
  for (const [key, row] of Object.entries(value.setInputs)) {
    if (!isRecord(row) || typeof row.reps !== "string" || typeof row.weight !== "string" || typeof row.perceivedEffort !== "string") continue;
    setInputs[key] = { reps: row.reps, weight: row.weight, perceivedEffort: row.perceivedEffort };
  }

  const extraSets: Record<number, number> = {};
  for (const [key, count] of Object.entries(value.extraSets)) {
    const exerciseId = Number(key);
    const safeCount = validNonNegativeInteger(count);
    if (Number.isInteger(exerciseId) && exerciseId > 0 && safeCount !== null) extraSets[exerciseId] = safeCount;
  }

  const restOverrides: Record<string, number> = {};
  for (const [key, seconds] of Object.entries(value.restOverrides)) {
    const safeSeconds = validNonNegativeInteger(seconds);
    if (safeSeconds !== null) restOverrides[key] = safeSeconds;
  }

  return {
    version: 1,
    workoutId,
    currentExerciseIndex,
    setInputs,
    extraSets,
    restOverrides,
    updatedAt: typeof value.updatedAt === "string" ? value.updatedAt : new Date().toISOString(),
  };
}

export function getWorkoutLoggerDraft(workoutId: number): WorkoutLoggerDraft | null {
  try {
    const raw = window.localStorage.getItem(draftKey(workoutId));
    return raw ? parseDraft(JSON.parse(raw), workoutId) : null;
  } catch {
    return null;
  }
}

export function saveWorkoutLoggerDraft(draft: WorkoutLoggerDraft) {
  try {
    window.localStorage.setItem(draftKey(draft.workoutId), JSON.stringify(draft));
  } catch {
    // A full or unavailable browser storage area should never interrupt set logging.
  }
}

export function setActiveWorkoutLogger(workoutId: number) {
  try {
    window.localStorage.setItem(activeWorkoutKey, String(workoutId));
  } catch {
    // The workout itself remains usable if local storage is unavailable.
  }
}

export function getActiveWorkoutLoggerId(): number | null {
  try {
    const workoutId = Number(window.localStorage.getItem(activeWorkoutKey));
    return Number.isInteger(workoutId) && workoutId > 0 ? workoutId : null;
  } catch {
    return null;
  }
}

export function markWorkoutLoggerForResume(workoutId: number) {
  try {
    window.localStorage.setItem(resumeWorkoutKey, String(workoutId));
  } catch {
    // The current route normally survives a phone lock even without this fallback.
  }
}

export function consumeWorkoutLoggerResume(): number | null {
  try {
    const raw = window.localStorage.getItem(resumeWorkoutKey);
    window.localStorage.removeItem(resumeWorkoutKey);
    const workoutId = raw ? Number(raw) : NaN;
    return Number.isInteger(workoutId) && workoutId > 0 ? workoutId : null;
  } catch {
    return null;
  }
}

export function clearWorkoutLoggerResume(workoutId: number) {
  try {
    if (window.localStorage.getItem(resumeWorkoutKey) === String(workoutId)) {
      window.localStorage.removeItem(resumeWorkoutKey);
    }
  } catch {
    // Nothing to clear if storage is unavailable.
  }
}

export function clearWorkoutLoggerSession(workoutId: number) {
  try {
    window.localStorage.removeItem(draftKey(workoutId));
    if (window.localStorage.getItem(activeWorkoutKey) === String(workoutId)) {
      window.localStorage.removeItem(activeWorkoutKey);
    }
    if (window.localStorage.getItem(resumeWorkoutKey) === String(workoutId)) {
      window.localStorage.removeItem(resumeWorkoutKey);
    }
  } catch {
    // Completing a workout must not fail because browser storage is unavailable.
  }
}
