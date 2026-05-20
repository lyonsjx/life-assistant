import { FormEvent, ReactNode, useEffect, useMemo, useState } from "react";
import { friendlyErrorMessage } from "./errorHandling";
import {
  CalendarDays,
  Camera,
  CheckCircle2,
  ClipboardCheck,
  Home,
  Loader2,
  Package,
  Plus,
  RefreshCw,
  Upload,
  XCircle,
} from "lucide-react";

import {
  analyzeHomePhoto,
  approveAssessmentJobs,
  approveCleaningJob,
  completeCleaningChunk,
  completeCleaningJob,
  createCleaningJob,
  createHomeRoom,
  createHomeZone,
  createHouseworkSupply,
  generateAssessmentJobs,
  generateRoomCleaningJobInventory,
  generateHouseworkDay,
  generateHouseworkWeek,
  getCleaningChunks,
  getCleaningJobs,
  getCleaningTemplates,
  getHomePhotoAssessments,
  getHomePhotos,
  getHomeRooms,
  getHomeZones,
  getHouseworkDashboard,
  getHouseworkSettings,
  getHouseworkSupplies,
  getHouseworkWeek,
  rejectAssessment,
  rescheduleSkippedHousework,
  scheduleCleaningChunk,
  seedCleaningTemplates,
  skipCleaningChunk,
  skipCleaningJob,
  splitCleaningJob,
  updateCleaningJob,
  updateHouseworkSettings,
  uploadHomePhoto,
} from "./api";
import { FormField, fieldDescribedBy } from "./components/forms";
import { EmptyState, ErrorState, LoadingState, RetryButton } from "./components/ui";
import ModuleInsightsPanel from "./ModuleInsightsPanel";
import type {
  CleaningJob,
  CleaningJobChunk,
  CleaningTemplate,
  HomePhoto,
  HomePhotoAssessment,
  HomeRoom,
  HomeZone,
  HouseworkDashboardSummary,
  HouseworkScheduleResult,
  HouseworkSettings,
  HouseworkSupply,
  NewCleaningJob,
  NewHomeRoom,
  NewHomeZone,
  NewHouseworkSupply,
} from "./types";

type HouseworkView = "dashboard" | "rooms" | "photos" | "jobs" | "schedule" | "supplies" | "review";

const inputClass =
  "rounded-md border border-stone-300 px-3 py-2 text-base outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100";
const buttonClass =
  "inline-flex min-h-10 items-center justify-center gap-2 rounded-md bg-cyan-800 px-4 py-2 text-sm font-semibold text-white transition hover:bg-cyan-900 disabled:cursor-not-allowed disabled:bg-stone-400";
const secondaryButtonClass =
  "inline-flex min-h-10 items-center justify-center gap-2 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800 disabled:cursor-not-allowed disabled:bg-stone-100 disabled:text-stone-400";

const roomTypes = ["kitchen", "bathroom", "bedroom", "living_room", "entryway", "workspace", "laundry", "general", "other"];
const jobTypes = ["tidy", "clean", "dishes", "laundry", "floors", "garbage", "organize", "declutter", "dust", "bathroom", "kitchen", "admin", "other"];
const supplyCategories = ["cleaner", "tool", "paper_goods", "laundry", "garbage", "other"];

function todayKey() {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
}

function weekStart() {
  const today = new Date();
  const monday = new Date(today);
  monday.setDate(today.getDate() - ((today.getDay() + 6) % 7));
  return new Date(monday.getTime() - monday.getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
}

function formatDate(value: string | null) {
  if (!value) return "No date";
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" }).format(new Date(`${value}T00:00:00`));
}

function formatDateTime(value: string | null) {
  if (!value) return "";
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }).format(
    new Date(value),
  );
}

function roomName(rooms: HomeRoom[], roomId: number | null) {
  return rooms.find((room) => room.id === roomId)?.name ?? "General";
}

function zoneName(zones: HomeZone[], zoneId: number | null) {
  return zones.find((zone) => zone.id === zoneId)?.name ?? "";
}

const initialRoom: NewHomeRoom = {
  name: "",
  description: "",
  room_type: "general",
  priority: "medium",
  active: true,
};

const initialZone: NewHomeZone = {
  room_id: 0,
  name: "",
  description: "",
  priority: "medium",
  active: true,
};

const initialJob: NewCleaningJob = {
  room_id: null,
  zone_id: null,
  title: "",
  description: "",
  job_type: "tidy",
  source: "manual",
  source_photo_id: null,
  source_assessment_id: null,
  priority: "medium",
  effort_level: "small",
  estimated_minutes: 15,
  minimum_chunk_minutes: 10,
  maximum_chunk_minutes: 20,
  recurrence_rule: null,
  status: "approved",
  due_date: null,
  notes: "",
};

const initialSupply: NewHouseworkSupply = {
  name: "",
  category: "cleaner",
  room_id: null,
  quantity: null,
  unit: "",
  low_stock_threshold: null,
  staple: false,
  active: true,
};

function HouseworkSection() {
  const [activeView, setActiveView] = useState<HouseworkView>("dashboard");
  const [dashboard, setDashboard] = useState<HouseworkDashboardSummary | null>(null);
  const [rooms, setRooms] = useState<HomeRoom[]>([]);
  const [zones, setZones] = useState<HomeZone[]>([]);
  const [photos, setPhotos] = useState<HomePhoto[]>([]);
  const [assessments, setAssessments] = useState<HomePhotoAssessment[]>([]);
  const [jobs, setJobs] = useState<CleaningJob[]>([]);
  const [chunks, setChunks] = useState<CleaningJobChunk[]>([]);
  const [templates, setTemplates] = useState<CleaningTemplate[]>([]);
  const [supplies, setSupplies] = useState<HouseworkSupply[]>([]);
  const [settings, setSettings] = useState<HouseworkSettings | null>(null);
  const [schedule, setSchedule] = useState<HouseworkScheduleResult | null>(null);
  const [roomForm, setRoomForm] = useState<NewHomeRoom>(initialRoom);
  const [zoneForm, setZoneForm] = useState<NewHomeZone>(initialZone);
  const [jobForm, setJobForm] = useState<NewCleaningJob>(initialJob);
  const [supplyForm, setSupplyForm] = useState<NewHouseworkSupply>(initialSupply);
  const [photoFile, setPhotoFile] = useState<File | null>(null);
  const [photoRoomId, setPhotoRoomId] = useState("");
  const [photoZoneId, setPhotoZoneId] = useState("");
  const [photoNotes, setPhotoNotes] = useState("");
  const [analysisSummary, setAnalysisSummary] = useState("");
  const [reviewRoomFilterId, setReviewRoomFilterId] = useState<number | null>(null);
  const [inventoryGeneratingRoomId, setInventoryGeneratingRoomId] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function loadData() {
    setBusy(true);
    setError(null);
    try {
      const [dashboardData, roomList, zoneList, photoList, assessmentList, jobList, chunkList, templateList, supplyList, settingsData, weekData] =
        await Promise.all([
          getHouseworkDashboard(),
          getHomeRooms(),
          getHomeZones(),
          getHomePhotos(),
          getHomePhotoAssessments(),
          getCleaningJobs(),
          getCleaningChunks(),
          getCleaningTemplates(),
          getHouseworkSupplies(),
          getHouseworkSettings(),
          getHouseworkWeek(weekStart()),
        ]);
      setDashboard(dashboardData);
      setRooms(roomList);
      setZones(zoneList);
      setPhotos(photoList);
      setAssessments(assessmentList);
      setJobs(jobList);
      setChunks(chunkList);
      setTemplates(templateList);
      setSupplies(supplyList);
      setSettings(settingsData);
      setSchedule(weekData);
      setZoneForm((current) => ({ ...current, room_id: current.room_id || roomList[0]?.id || 0 }));
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to load housework data"));
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    void loadData();
  }, []);

  const suggestedJobs = useMemo(() => jobs.filter((job) => job.status === "suggested"), [jobs]);
  const suggestedJobsForReview = useMemo(
    () => (reviewRoomFilterId ? suggestedJobs.filter((job) => job.room_id === reviewRoomFilterId) : suggestedJobs),
    [reviewRoomFilterId, suggestedJobs],
  );
  const inventoryAssessmentPhotoIds = useMemo(
    () => new Set(assessments.filter((assessment) => assessment.assessment_source === "vision_inventory").map((assessment) => assessment.photo_id)),
    [assessments],
  );
  const approvedUnscheduledChunks = useMemo(
    () => chunks.filter((chunk) => ["approved", "skipped"].includes(chunk.status) && !chunk.schedule_request_id && !chunk.planner_time_block_id),
    [chunks],
  );
  const scheduledChunks = useMemo(
    () => chunks.filter((chunk) => chunk.status === "scheduled").sort((a, b) => (a.scheduled_date ?? "").localeCompare(b.scheduled_date ?? "")),
    [chunks],
  );
  const lowStockSupplies = useMemo(
    () => supplies.filter((supply) => supply.staple && supply.low_stock_threshold !== null && (supply.quantity ?? 0) <= supply.low_stock_threshold),
    [supplies],
  );
  const selectedPhotoRoom = photoRoomId ? rooms.find((room) => room.id === Number(photoRoomId)) ?? null : null;
  const eligibleInventoryPhotos = useMemo(
    () =>
      photoRoomId
        ? photos.filter(
            (photo) =>
              photo.room_id === Number(photoRoomId) &&
              !["deleted", "archived"].includes(photo.status) &&
              !inventoryAssessmentPhotoIds.has(photo.id),
          )
        : [],
    [inventoryAssessmentPhotoIds, photoRoomId, photos],
  );
  const selectedRoomHasInventory = useMemo(
    () =>
      Boolean(
        photoRoomId &&
          assessments.some((assessment) => assessment.room_id === Number(photoRoomId) && assessment.assessment_source === "vision_inventory"),
      ),
    [assessments, photoRoomId],
  );

  async function runAction(action: () => Promise<unknown>, successMessage?: string): Promise<boolean> {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await action();
      if (successMessage) setMessage(successMessage);
      await loadData();
      return true;
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Housework could not finish that"));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function handleRoomSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!roomForm.name.trim()) return;
    await runAction(
      () =>
        createHomeRoom({
          ...roomForm,
          name: roomForm.name.trim(),
          description: roomForm.description?.trim() || null,
        }),
      "Room added.",
    );
    setRoomForm(initialRoom);
  }

  async function handleZoneSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!zoneForm.name.trim() || !zoneForm.room_id) return;
    await runAction(
      () =>
        createHomeZone(zoneForm.room_id, {
          ...zoneForm,
          name: zoneForm.name.trim(),
          description: zoneForm.description?.trim() || null,
        }),
      "Zone added.",
    );
    setZoneForm({ ...initialZone, room_id: rooms[0]?.id || 0 });
  }

  async function handleJobSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!jobForm.title.trim()) return;
    await runAction(
      () =>
        createCleaningJob({
          ...jobForm,
          title: jobForm.title.trim(),
          description: jobForm.description?.trim() || null,
          notes: jobForm.notes?.trim() || null,
          recurrence_rule: jobForm.recurrence_rule || null,
          due_date: jobForm.due_date || null,
        }),
      "Cleaning job created and chunked.",
    );
    setJobForm(initialJob);
  }

  async function handleSupplySubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!supplyForm.name.trim()) return;
    await runAction(
      () =>
        createHouseworkSupply({
          ...supplyForm,
          name: supplyForm.name.trim(),
          unit: supplyForm.unit?.trim() || null,
        }),
      "Supply added.",
    );
    setSupplyForm(initialSupply);
  }

  async function handlePhotoSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!photoFile) {
      setError("Choose a photo first.");
      return;
    }
    if (photoFile.size > 10 * 1024 * 1024) {
      setError("Choose a photo that is 10 MB or smaller.");
      return;
    }
    await runAction(
      async () => {
        const result = await uploadHomePhoto({
          file: photoFile,
          room_id: photoRoomId ? Number(photoRoomId) : null,
          zone_id: photoZoneId ? Number(photoZoneId) : null,
          notes: photoNotes.trim() || null,
          privacy_flag: "none",
        });
        if (result.warning) setMessage(result.warning);
      },
      "Photo saved locally.",
    );
    setPhotoFile(null);
    setPhotoNotes("");
  }

  async function handleGenerateInventoryForRoom(roomId: number, photoIds: number[]) {
    if (!photoIds.length) {
      setError("Add at least one new room photo before generating jobs.");
      return;
    }
    setInventoryGeneratingRoomId(roomId);
    const ok = await runAction(
      () => generateRoomCleaningJobInventory(roomId, photoIds.slice(0, 5)),
      `Generated cleaning job suggestions for ${roomName(rooms, roomId)}.`,
    );
    setInventoryGeneratingRoomId(null);
    if (ok) {
      setReviewRoomFilterId(roomId);
      setActiveView("review");
    }
  }

  async function approveSuggestedJob(job: CleaningJob, patch?: Partial<CleaningJob>) {
    await runAction(async () => {
      if (patch && Object.keys(patch).length) {
        await updateCleaningJob(job.id, patch);
      }
      await approveCleaningJob(job.id);
    }, "Cleaning job approved for rotation.");
  }

  async function dismissSuggestedJob(job: CleaningJob) {
    await runAction(() => updateCleaningJob(job.id, { status: "dismissed" }), "Suggested job dismissed.");
  }

  async function approveAllSuggestedJobsInRoom(roomId: number) {
    const roomJobs = suggestedJobs.filter((job) => job.room_id === roomId);
    if (!roomJobs.length) return;
    await runAction(async () => {
      for (const job of roomJobs) {
        await approveCleaningJob(job.id);
      }
    }, `Approved ${roomJobs.length} suggested job${roomJobs.length === 1 ? "" : "s"} for ${roomName(rooms, roomId)}.`);
  }

  async function handleAnalyzePhoto(photo: HomePhoto) {
    await runAction(
      () =>
        analyzeHomePhoto(photo.id, {
          summary: analysisSummary.trim() || null,
        }),
      "Photo moved to manual review.",
    );
    setAnalysisSummary("");
  }

  function navButton(view: HouseworkView, label: string, icon: ReactNode) {
    return (
      <button
        type="button"
        className={`inline-flex min-h-10 items-center gap-2 rounded-md px-4 py-2 text-sm font-semibold transition ${
          activeView === view
            ? "bg-cyan-800 text-white"
            : "border border-stone-300 bg-white text-slate-700 hover:border-cyan-700 hover:text-cyan-800"
        }`}
        onClick={() => setActiveView(view)}
      >
        {icon}
        {label}
      </button>
    );
  }

  return (
    <section className="flex flex-col gap-6">
      <div className="flex flex-wrap gap-2">
        {navButton("dashboard", "Dashboard", <Home className="h-4 w-4" aria-hidden="true" />)}
        {navButton("rooms", "Rooms & Zones", <Home className="h-4 w-4" aria-hidden="true" />)}
        {navButton("photos", "Photos", <Camera className="h-4 w-4" aria-hidden="true" />)}
        {navButton("jobs", "Cleaning Jobs", <ClipboardCheck className="h-4 w-4" aria-hidden="true" />)}
        {navButton("schedule", "Schedule", <CalendarDays className="h-4 w-4" aria-hidden="true" />)}
        {navButton("supplies", "Supplies", <Package className="h-4 w-4" aria-hidden="true" />)}
        {navButton("review", "Review", <CheckCircle2 className="h-4 w-4" aria-hidden="true" />)}
      </div>

      {error ? <ErrorState title="Housework could not refresh" message={error} actions={<RetryButton onRetry={() => void loadData()} isLoading={busy} />} /> : null}
      {message ? (
        <div className="inline-flex w-fit items-center gap-2 rounded-md border border-emerald-100 bg-emerald-50 px-3 py-2 text-sm text-emerald-900" role="status" aria-live="polite">
          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
          {message}
        </div>
      ) : null}
      {busy && !dashboard ? <LoadingState label="Loading housework data" /> : null}

      {activeView === "dashboard" ? (
        <div className="grid gap-4 lg:grid-cols-3">
          <SummaryCard title="Today" value={dashboard?.todays_jobs.length ?? 0} detail="scheduled chunks" />
          <SummaryCard title="This week" value={dashboard?.weekly_scheduled_minutes ?? 0} detail="planned minutes" />
          <SummaryCard title="Review" value={dashboard?.suggested_jobs_needing_review.length ?? 0} detail="photo suggestions" />
          <ModuleInsightsPanel sourceModule="housework" title="Housework Insights" />
          <Panel title="Today's Housework">
            <ChunkList chunks={dashboard?.todays_jobs ?? []} onComplete={(chunk) => runAction(() => completeCleaningChunk(chunk.id), "Housework chunk completed.")} onSkip={(chunk) => runAction(() => skipCleaningChunk(chunk.id), "Housework chunk skipped.")} />
          </Panel>
          <Panel title="Quick 5/10/15-Minute Jobs">
            <ChunkList chunks={dashboard?.quick_jobs ?? []} onComplete={(chunk) => runAction(() => completeCleaningChunk(chunk.id), "Quick job completed.")} onSkip={(chunk) => runAction(() => skipCleaningChunk(chunk.id), "Quick job skipped.")} />
          </Panel>
          <Panel title="Rooms Needing Attention">
            <SimpleList
              items={(dashboard?.rooms_needing_attention ?? []).map((room) => `${room.name} - ${room.priority}`)}
              empty="No rooms are building up."
            />
          </Panel>
          <Panel title="Low Stock Supplies">
            <SimpleList
              items={(dashboard?.low_stock_supplies ?? []).map((supply) => `${supply.name}${supply.quantity !== null ? ` - ${supply.quantity} ${supply.unit ?? ""}` : ""}`)}
              empty="No low-stock staples."
            />
          </Panel>
          <Panel title="Recent Photos">
            <SimpleList items={(dashboard?.recent_photos ?? []).map((photo) => `${photo.filename} - ${photo.status}`)} empty="No photos yet." />
          </Panel>
          <Panel title="Completed Recently">
            <SimpleList items={(dashboard?.recent_completed_jobs ?? []).map((job) => job.title)} empty="No completed jobs yet." />
          </Panel>
          <Panel title="Needs Review">
            <SimpleList items={(dashboard?.review_items ?? []).map((item) => item.title)} empty="No housework review items." />
          </Panel>
          <Panel title="Schedule Requests">
            <SimpleList items={(dashboard?.schedule_requests ?? []).map((request) => `${request.title} - ${request.status}`)} empty="No pending housework requests." />
          </Panel>
          <Panel title="Schedule notes">
            <SimpleList items={(dashboard?.schedule_conflicts ?? []).map((conflict) => `${conflict.title} - ${conflict.severity}`)} empty="No housework schedule notes." />
          </Panel>
        </div>
      ) : null}

      {activeView === "rooms" ? (
        <div className="grid gap-5 lg:grid-cols-[1fr_1.4fr]">
          <Panel title="Add Room">
            <form className="grid gap-3" onSubmit={handleRoomSubmit}>
              <FormField id="housework-room-name" label="Room name" required helperText="Use the name you naturally use at home.">
                <input id="housework-room-name" className={inputClass} placeholder="Example: Kitchen" value={roomForm.name} onChange={(event) => setRoomForm({ ...roomForm, name: event.target.value })} />
              </FormField>
              <FormField id="housework-room-type" label="Room type" helperText="Used for defaults, templates, and dashboard grouping.">
                <select id="housework-room-type" className={inputClass} value={roomForm.room_type} onChange={(event) => setRoomForm({ ...roomForm, room_type: event.target.value })}>
                  {roomTypes.map((type) => (
                    <option key={type} value={type}>
                      {type.replace("_", " ")}
                    </option>
                  ))}
                </select>
              </FormField>
              <FormField id="housework-room-priority" label="Room priority" helperText="Higher priority rooms surface sooner when housework is backed up.">
                <select id="housework-room-priority" className={inputClass} value={roomForm.priority} onChange={(event) => setRoomForm({ ...roomForm, priority: event.target.value })}>
                  <option value="high">High priority</option>
                  <option value="medium">Medium priority</option>
                  <option value="low">Low priority</option>
                </select>
              </FormField>
              <FormField id="housework-room-description" label="Description" optional helperText="Optional notes about what belongs in this room or what usually gets messy.">
                <textarea id="housework-room-description" className={inputClass} placeholder="Example: counters, sink, fridge, pantry shelf" value={roomForm.description ?? ""} onChange={(event) => setRoomForm({ ...roomForm, description: event.target.value })} />
              </FormField>
              <button className={buttonClass} disabled={busy} type="submit">
                <Plus className="h-4 w-4" /> Add room
              </button>
            </form>
          </Panel>
          <Panel title="Rooms & Zones">
            <div className="grid gap-3">
              {rooms.map((room) => (
                <div key={room.id} className="rounded-lg border border-stone-200 bg-white p-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <p className="font-semibold">{room.name}</p>
                      <p className="text-sm text-stone-500">{room.room_type.replace("_", " ")} - {room.priority}</p>
                    </div>
                    <span className="rounded-full bg-stone-100 px-3 py-1 text-xs text-stone-600">
                      {zones.filter((zone) => zone.room_id === room.id).length} zones
                    </span>
                  </div>
                  <div className="mt-3 flex flex-wrap gap-2">
                    {zones.filter((zone) => zone.room_id === room.id).map((zone) => (
                      <span key={zone.id} className="rounded-full bg-cyan-50 px-3 py-1 text-xs text-cyan-800">{zone.name}</span>
                    ))}
                  </div>
                  <button
                    className={`${secondaryButtonClass} mt-4`}
                    type="button"
                    onClick={() => {
                      setPhotoRoomId(String(room.id));
                      setPhotoZoneId("");
                      setActiveView("photos");
                    }}
                  >
                    <Camera className="h-4 w-4" aria-hidden="true" /> Upload photos and generate jobs
                  </button>
                </div>
              ))}
            </div>
            <form className="mt-4 grid gap-3 border-t border-stone-200 pt-4" onSubmit={handleZoneSubmit}>
              <FormField id="housework-zone-room" label="Room for this zone">
                <select id="housework-zone-room" className={inputClass} value={zoneForm.room_id} onChange={(event) => setZoneForm({ ...zoneForm, room_id: Number(event.target.value) })}>
                  {rooms.map((room) => (
                    <option key={room.id} value={room.id}>{room.name}</option>
                  ))}
                </select>
              </FormField>
              <FormField id="housework-zone-name" label="Zone name" helperText="Use zones for smaller areas like desk, counter, closet, or sink.">
                <input id="housework-zone-name" className={inputClass} placeholder="Example: Kitchen counter" value={zoneForm.name} onChange={(event) => setZoneForm({ ...zoneForm, name: event.target.value })} />
              </FormField>
              <button className={secondaryButtonClass} disabled={busy || !rooms.length} type="submit">Add zone</button>
            </form>
          </Panel>
        </div>
      ) : null}

      {activeView === "photos" ? (
        <div className="grid gap-5 lg:grid-cols-[0.9fr_1.4fr]">
          <Panel title="Upload Photo">
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
              Avoid uploading photos that contain visible IDs, mail, bank documents, passwords, screens, or private documents.
            </div>
            <form className="mt-4 grid gap-3" onSubmit={handlePhotoSubmit}>
              <FormField id="housework-photo-file" label="Apartment photo" required helperText="Avoid uploading photos with visible mail, IDs, bank documents, passwords, or screens. JPG, PNG, and WebP are supported.">
                <input id="housework-photo-file" aria-describedby={fieldDescribedBy("housework-photo-file", "Avoid uploading photos with visible mail, IDs, bank documents, passwords, or screens. JPG, PNG, and WebP are supported.")} className={inputClass} type="file" accept="image/jpeg,image/png,image/webp" onChange={(event) => setPhotoFile(event.target.files?.[0] ?? null)} />
              </FormField>
              <FormField id="housework-photo-room" label="Housework room" required helperText="Assign the photo to the room it shows.">
                <select id="housework-photo-room" aria-describedby={fieldDescribedBy("housework-photo-room", "Assign the photo to the room it shows.")} className={inputClass} value={photoRoomId} onChange={(event) => setPhotoRoomId(event.target.value)}>
                  <option value="">Assign room</option>
                  {rooms.map((room) => (
                    <option key={room.id} value={room.id}>{room.name}</option>
                  ))}
                </select>
              </FormField>
              <FormField id="housework-photo-zone" label="Zone" optional helperText="Use zones for smaller areas like counters, closet, or desk.">
                <select id="housework-photo-zone" aria-describedby={fieldDescribedBy("housework-photo-zone", "Use zones for smaller areas like counters, closet, or desk.")} className={inputClass} value={photoZoneId} onChange={(event) => setPhotoZoneId(event.target.value)}>
                  <option value="">Optional zone</option>
                  {zones.filter((zone) => !photoRoomId || zone.room_id === Number(photoRoomId)).map((zone) => (
                    <option key={zone.id} value={zone.id}>{zone.name}</option>
                  ))}
                </select>
              </FormField>
              <FormField id="housework-photo-notes" label="Photo notes" optional helperText="Add neutral context for later review.">
                <textarea id="housework-photo-notes" className={inputClass} placeholder="Example: counter after dinner" value={photoNotes} onChange={(event) => setPhotoNotes(event.target.value)} />
              </FormField>
              <button className={buttonClass} disabled={busy} type="submit">
                <Upload className="h-4 w-4" /> Save locally
              </button>
            </form>
            {selectedPhotoRoom ? (
              <div className="mt-4 rounded-lg border border-cyan-100 bg-cyan-50 p-4">
                <p className="font-semibold text-cyan-950">{selectedRoomHasInventory ? "Add jobs from new photos" : "Generate cleaning jobs for this room"}</p>
                <p className="mt-1 text-sm text-cyan-900">
                  {eligibleInventoryPhotos.length
                    ? `${eligibleInventoryPhotos.length} new photo${eligibleInventoryPhotos.length === 1 ? "" : "s"} ready. The AI will suggest recurring jobs; you approve them before they enter rotation.`
                    : "No new photos are waiting for inventory generation in this room."}
                </p>
                <button
                  className={`${buttonClass} mt-3`}
                  type="button"
                  disabled={busy || !eligibleInventoryPhotos.length || inventoryGeneratingRoomId === selectedPhotoRoom.id}
                  onClick={() => void handleGenerateInventoryForRoom(selectedPhotoRoom.id, eligibleInventoryPhotos.map((photo) => photo.id).slice(0, 5))}
                >
                  {inventoryGeneratingRoomId === selectedPhotoRoom.id ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <ClipboardCheck className="h-4 w-4" aria-hidden="true" />}
                  {selectedRoomHasInventory ? "Add jobs from new photos" : "Generate cleaning jobs"}
                </button>
                {eligibleInventoryPhotos.length > 5 ? (
                  <p className="mt-2 text-xs text-cyan-900">This run will use the first 5 new photos. Run it again for the next batch.</p>
                ) : null}
              </div>
            ) : null}
          </Panel>
          <Panel title="Photo Gallery">
            <div className="mb-3 grid gap-2">
              <FormField id="housework-photo-review-summary" label="Manual review summary" optional helperText="Use this to write what you notice in the photos. This stays local.">
                <textarea id="housework-photo-review-summary" className={inputClass} placeholder="Example: kitchen counter is the main attention area" value={analysisSummary} onChange={(event) => setAnalysisSummary(event.target.value)} />
              </FormField>
            </div>
            <div className="grid gap-3 md:grid-cols-2">
              {photos.map((photo) => (
                <div key={photo.id} className="rounded-lg border border-stone-200 bg-white p-4">
                  <p className="font-semibold">{photo.filename}</p>
                  <p className="text-sm text-stone-500">{roomName(rooms, photo.room_id)} {zoneName(zones, photo.zone_id) ? `- ${zoneName(zones, photo.zone_id)}` : ""}</p>
                  <p className="mt-2 text-sm text-stone-600">Status: {photo.status} - Privacy: {photo.privacy_flag}</p>
                  {photo.notes ? <p className="mt-2 text-sm text-stone-600">{photo.notes}</p> : null}
                  <button className={`${secondaryButtonClass} mt-3`} type="button" onClick={() => void handleAnalyzePhoto(photo)} disabled={busy || photo.privacy_flag === "sensitive"}>
                    Manual review
                  </button>
                </div>
              ))}
            </div>
          </Panel>
        </div>
      ) : null}

      {activeView === "jobs" ? (
        <div className="grid gap-5 lg:grid-cols-[0.9fr_1.4fr]">
          <Panel title="Manual Cleaning Job">
            <form className="grid gap-3" onSubmit={handleJobSubmit}>
              <FormField id="housework-job-title" label="Job title" required helperText="Keep the title specific and manageable.">
                <input id="housework-job-title" className={inputClass} placeholder="Example: Wipe kitchen counters" value={jobForm.title} onChange={(event) => setJobForm({ ...jobForm, title: event.target.value })} />
              </FormField>
              <FormField id="housework-job-room" label="Room" optional helperText="Assigning a room helps dashboards show attention areas.">
                <select id="housework-job-room" className={inputClass} value={jobForm.room_id ?? ""} onChange={(event) => setJobForm({ ...jobForm, room_id: event.target.value ? Number(event.target.value) : null, zone_id: null })}>
                  <option value="">General</option>
                  {rooms.map((room) => (
                    <option key={room.id} value={room.id}>{room.name}</option>
                  ))}
                </select>
              </FormField>
              <FormField id="housework-job-zone" label="Zone" optional>
                <select id="housework-job-zone" className={inputClass} value={jobForm.zone_id ?? ""} onChange={(event) => setJobForm({ ...jobForm, zone_id: event.target.value ? Number(event.target.value) : null })}>
                  <option value="">Optional zone</option>
                  {zones.filter((zone) => !jobForm.room_id || zone.room_id === jobForm.room_id).map((zone) => (
                    <option key={zone.id} value={zone.id}>{zone.name}</option>
                  ))}
                </select>
              </FormField>
              <FormField id="housework-job-type" label="Job type" helperText="Used for grouping and recurring templates.">
                <select id="housework-job-type" className={inputClass} value={jobForm.job_type} onChange={(event) => setJobForm({ ...jobForm, job_type: event.target.value })}>
                  {jobTypes.map((type) => (
                    <option key={type} value={type}>{type}</option>
                  ))}
                </select>
              </FormField>
              <div className="grid gap-3 sm:grid-cols-2">
                <FormField id="housework-job-minutes" label="Estimated minutes" helperText="Keep jobs small enough to fit into your week.">
                  <input id="housework-job-minutes" aria-describedby={fieldDescribedBy("housework-job-minutes", "Keep jobs small enough to fit into your week.")} className={inputClass} type="number" min={1} value={jobForm.estimated_minutes} onChange={(event) => setJobForm({ ...jobForm, estimated_minutes: Number(event.target.value) })} />
                </FormField>
                <FormField id="housework-job-priority" label="Priority">
                  <select id="housework-job-priority" className={inputClass} value={jobForm.priority} onChange={(event) => setJobForm({ ...jobForm, priority: event.target.value })}>
                    <option value="high">High</option>
                    <option value="medium">Medium</option>
                    <option value="low">Low</option>
                  </select>
                </FormField>
              </div>
              <FormField id="housework-job-due" label="Due date" optional helperText="Used to prioritize scheduling, not to shame you.">
                <input id="housework-job-due" className={inputClass} type="date" value={jobForm.due_date ?? ""} onChange={(event) => setJobForm({ ...jobForm, due_date: event.target.value || null })} />
              </FormField>
              <FormField id="housework-job-description" label="Description" optional>
                <textarea id="housework-job-description" className={inputClass} placeholder="Example: quick room reset before laundry" value={jobForm.description ?? ""} onChange={(event) => setJobForm({ ...jobForm, description: event.target.value })} />
              </FormField>
              <button className={buttonClass} disabled={busy} type="submit">
                <Plus className="h-4 w-4" /> Create job
              </button>
            </form>
          </Panel>
          <Panel title="Cleaning Jobs">
            <div className="grid gap-3">
              {jobs.filter((job) => job.status !== "dismissed").map((job) => (
                <JobCard
                  key={job.id}
                  job={job}
                  rooms={rooms}
                  onApprove={() => runAction(() => approveCleaningJob(job.id), "Cleaning job approved.")}
                  onComplete={() => runAction(() => completeCleaningJob(job.id), "Cleaning job completed.")}
                  onSkip={() => runAction(() => skipCleaningJob(job.id), "Cleaning job skipped.")}
                  onSplit={() => runAction(() => splitCleaningJob(job.id, settings?.default_chunk_minutes), "Cleaning job split into chunks.")}
                />
              ))}
            </div>
          </Panel>
        </div>
      ) : null}

      {activeView === "schedule" ? (
        <div className="grid gap-5 lg:grid-cols-[0.9fr_1.4fr]">
          <Panel title="Scheduling Controls">
            <div className="grid gap-3">
              <label className="grid gap-1 text-sm font-medium text-slate-700">
                Max minutes per day
                <input
                  className={inputClass}
                  type="number"
                  min={5}
                  value={settings?.max_housework_minutes_per_day ?? 30}
                  onChange={(event) =>
                    settings ? setSettings({ ...settings, max_housework_minutes_per_day: Number(event.target.value) }) : undefined
                  }
                />
              </label>
              <label className="grid gap-1 text-sm font-medium text-slate-700">
                Preferred time
                <select
                  className={inputClass}
                  value={settings?.preferred_housework_time_of_day ?? "evening"}
                  onChange={(event) => settings ? setSettings({ ...settings, preferred_housework_time_of_day: event.target.value }) : undefined}
                >
                  <option value="morning">Morning</option>
                  <option value="afternoon">Afternoon</option>
                  <option value="evening">Evening</option>
                </select>
              </label>
              <button className={secondaryButtonClass} type="button" disabled={busy || !settings} onClick={() => runAction(() => updateHouseworkSettings(settings!), "Settings saved.")}>
                Save settings
              </button>
              <button className={buttonClass} type="button" disabled={busy} onClick={() => runAction(() => generateHouseworkWeek(weekStart()), "Week generated.")}>
                <CalendarDays className="h-4 w-4" /> Generate week
              </button>
              <button className={secondaryButtonClass} type="button" disabled={busy} onClick={() => runAction(() => generateHouseworkDay(todayKey()), "Today generated.")}>
                Plan today
              </button>
              <button className={secondaryButtonClass} type="button" disabled={busy} onClick={() => runAction(() => rescheduleSkippedHousework(), "Skipped chunks rescheduled lightly.")}>
                <RefreshCw className="h-4 w-4" /> Reschedule skipped
              </button>
            </div>
            <SimpleList items={schedule?.warnings ?? []} empty="No scheduling warnings." />
          </Panel>
          <Panel title="Weekly Housework Schedule">
            <div className="grid gap-3">
              {scheduledChunks.map((chunk) => (
                <div key={chunk.id} className="rounded-lg border border-stone-200 bg-white p-4">
                  <div className="flex flex-wrap justify-between gap-3">
                    <div>
                      <p className="font-semibold">{chunk.title}</p>
                      <p className="text-sm text-stone-500">{formatDate(chunk.scheduled_date)} - {chunk.estimated_minutes} min - {chunk.status}</p>
                    </div>
                    <div className="flex gap-2">
                      <button className={secondaryButtonClass} type="button" onClick={() => runAction(() => completeCleaningChunk(chunk.id), "Housework chunk completed.")}>Done</button>
                      <button className={secondaryButtonClass} type="button" onClick={() => runAction(() => skipCleaningChunk(chunk.id), "Housework chunk skipped.")}>Skip</button>
                    </div>
                  </div>
                </div>
              ))}
              <h3 className="pt-3 text-sm font-semibold uppercase text-stone-500">Unscheduled approved chunks</h3>
              {approvedUnscheduledChunks.map((chunk) => (
                <div key={chunk.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-stone-200 bg-white p-3">
                  <span>{chunk.title} - {chunk.estimated_minutes} min</span>
                  <button className={secondaryButtonClass} type="button" onClick={() => runAction(() => scheduleCleaningChunk(chunk.id, todayKey()), "Request saved. Open Planner and choose Place Requests when you want the app to fit it in.")}>Request today</button>
                </div>
              ))}
            </div>
          </Panel>
        </div>
      ) : null}

      {activeView === "supplies" ? (
        <div className="grid gap-5 lg:grid-cols-[0.9fr_1.4fr]">
          <Panel title="Add Supply">
            <form className="grid gap-3" onSubmit={handleSupplySubmit}>
              <FormField id="housework-supply-name" label="Supply name" required>
                <input id="housework-supply-name" className={inputClass} placeholder="Example: trash bags" value={supplyForm.name} onChange={(event) => setSupplyForm({ ...supplyForm, name: event.target.value })} />
              </FormField>
              <FormField id="housework-supply-category" label="Supply category">
                <select id="housework-supply-category" className={inputClass} value={supplyForm.category} onChange={(event) => setSupplyForm({ ...supplyForm, category: event.target.value })}>
                  {supplyCategories.map((category) => (
                    <option key={category} value={category}>{category.replace("_", " ")}</option>
                  ))}
                </select>
              </FormField>
              <FormField id="housework-supply-room" label="Room" optional helperText="Leave as any room for shared supplies.">
                <select id="housework-supply-room" className={inputClass} value={supplyForm.room_id ?? ""} onChange={(event) => setSupplyForm({ ...supplyForm, room_id: event.target.value ? Number(event.target.value) : null })}>
                  <option value="">Any room</option>
                  {rooms.map((room) => (
                    <option key={room.id} value={room.id}>{room.name}</option>
                  ))}
                </select>
              </FormField>
              <div className="grid gap-3 sm:grid-cols-3">
                <FormField id="housework-supply-quantity" label="Quantity" optional>
                  <input id="housework-supply-quantity" className={inputClass} type="number" placeholder="Example: 2" value={supplyForm.quantity ?? ""} onChange={(event) => setSupplyForm({ ...supplyForm, quantity: event.target.value ? Number(event.target.value) : null })} />
                </FormField>
                <FormField id="housework-supply-unit" label="Unit" optional>
                  <input id="housework-supply-unit" className={inputClass} placeholder="Example: rolls" value={supplyForm.unit ?? ""} onChange={(event) => setSupplyForm({ ...supplyForm, unit: event.target.value })} />
                </FormField>
                <FormField id="housework-supply-low" label="Low-stock threshold" optional helperText="Items at or below this amount appear in low stock.">
                  <input id="housework-supply-low" aria-describedby={fieldDescribedBy("housework-supply-low", "Items at or below this amount appear in low stock.")} className={inputClass} type="number" placeholder="Example: 1" value={supplyForm.low_stock_threshold ?? ""} onChange={(event) => setSupplyForm({ ...supplyForm, low_stock_threshold: event.target.value ? Number(event.target.value) : null })} />
                </FormField>
              </div>
              <label className="flex items-center gap-2 text-sm text-slate-700">
                <input type="checkbox" checked={supplyForm.staple} onChange={(event) => setSupplyForm({ ...supplyForm, staple: event.target.checked })} />
                Staple supply
              </label>
              <button className={buttonClass} disabled={busy} type="submit">Add supply</button>
            </form>
          </Panel>
          <Panel title="Supplies">
            <SimpleList
              items={supplies.map((supply) => `${supply.name} - ${supply.category}${supply.staple ? " - staple" : ""}${lowStockSupplies.some((item) => item.id === supply.id) ? " - low" : ""}`)}
              empty="No supplies yet."
            />
          </Panel>
        </div>
      ) : null}

      {activeView === "review" ? (
        <div className="grid gap-5 lg:grid-cols-2">
          <Panel title="Photo Suggestions Needing Review">
            <div className="grid gap-3">
              {assessments.filter((assessment) => ["needs_review", "pending"].includes(assessment.status)).map((assessment) => (
                <div key={assessment.id} className="rounded-lg border border-stone-200 bg-white p-4">
                  <p className="font-semibold">Photo #{assessment.photo_id}</p>
                  <p className="text-sm text-stone-600">{assessment.summary ?? "Manual review"}</p>
                  <div className="mt-3 flex flex-wrap gap-2">
                    <button className={secondaryButtonClass} type="button" onClick={() => runAction(() => generateAssessmentJobs(assessment.id), "Jobs generated from the assessment.")}>Generate jobs</button>
                    <button className={buttonClass} type="button" onClick={() => runAction(() => approveAssessmentJobs(assessment.id), "Assessment jobs approved.")}>Approve jobs</button>
                    <button className={secondaryButtonClass} type="button" onClick={() => runAction(() => rejectAssessment(assessment.id), "Assessment rejected.")}>Reject</button>
                  </div>
                </div>
              ))}
            </div>
          </Panel>
          <Panel title="Review suggested jobs">
            <SuggestedJobReview
              jobs={suggestedJobsForReview}
              allSuggestedJobs={suggestedJobs}
              rooms={rooms}
              roomFilterId={reviewRoomFilterId}
              onRoomFilterChange={setReviewRoomFilterId}
              onApprove={(job, patch) => void approveSuggestedJob(job, patch)}
              onApproveAll={(roomId) => void approveAllSuggestedJobsInRoom(roomId)}
              onDismiss={(job) => void dismissSuggestedJob(job)}
              busy={busy}
            />
          </Panel>
          <Panel title="Templates">
            <button className={secondaryButtonClass} type="button" onClick={() => runAction(() => seedCleaningTemplates(), "Default templates seeded.")} disabled={busy}>
              Seed defaults
            </button>
            <SimpleList items={templates.slice(0, 12).map((template) => `${template.title} - ${template.default_estimated_minutes} min - ${template.default_recurrence_rule ?? "as needed"}`)} empty="No templates yet." />
          </Panel>
          <Panel title="Skipped Jobs">
            <SimpleList items={jobs.filter((job) => job.status === "skipped").map((job) => job.title)} empty="No skipped jobs." />
          </Panel>
        </div>
      ) : null}

      {busy ? (
        <div className="fixed bottom-4 right-4 inline-flex items-center gap-2 rounded-full bg-slate-950 px-4 py-2 text-sm text-white shadow-lg">
          <Loader2 className="h-4 w-4 animate-spin" /> Working
        </div>
      ) : null}
    </section>
  );
}

function SummaryCard({ title, value, detail }: { title: string; value: number; detail: string }) {
  return (
    <div className="rounded-lg border border-stone-200 bg-white p-4">
      <p className="text-sm text-stone-500">{title}</p>
      <p className="mt-1 text-3xl font-semibold text-slate-950">{value}</p>
      <p className="mt-1 text-sm text-stone-500">{detail}</p>
    </div>
  );
}

function Panel({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rounded-lg border border-stone-200 bg-white p-5">
      <h2 className="mb-4 text-lg font-semibold text-slate-950">{title}</h2>
      {children}
    </section>
  );
}

function SimpleList({ items, empty }: { items: string[]; empty: string }) {
  if (!items.length) return <EmptyState title={empty} className="py-5" />;
  return (
    <ul className="mt-3 grid gap-2 text-sm">
      {items.map((item, index) => (
        <li key={`${item}-${index}`} className="rounded-md bg-stone-50 px-3 py-2 text-slate-700">{item}</li>
      ))}
    </ul>
  );
}

function ChunkList({
  chunks,
  onComplete,
  onSkip,
}: {
  chunks: CleaningJobChunk[];
  onComplete: (chunk: CleaningJobChunk) => void;
  onSkip: (chunk: CleaningJobChunk) => void;
}) {
  if (!chunks.length) return <EmptyState title="Nothing queued here." description="Generate a housework day/week or add cleaning jobs when you want this section populated." className="py-5" />;
  return (
    <div className="grid gap-2">
      {chunks.map((chunk) => (
        <div key={chunk.id} className="rounded-lg border border-stone-200 p-3">
          <p className="font-medium">{chunk.title}</p>
          <p className="text-sm text-stone-500">{chunk.estimated_minutes} min - {chunk.status}</p>
          <div className="mt-3 flex gap-2">
            <button className={secondaryButtonClass} type="button" onClick={() => onComplete(chunk)}>
              <CheckCircle2 className="h-4 w-4" /> Done
            </button>
            <button className={secondaryButtonClass} type="button" onClick={() => onSkip(chunk)}>
              <XCircle className="h-4 w-4" /> Skip
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}

const cadenceOptions = [
  { value: "FREQ=DAILY", label: "Every day" },
  { value: "FREQ=WEEKLY", label: "Every week" },
  { value: "FREQ=WEEKLY;INTERVAL=2", label: "Every 2 weeks" },
  { value: "FREQ=MONTHLY", label: "Every month" },
  { value: "FREQ=MONTHLY;INTERVAL=3", label: "Every 3 months" },
];

function recurrenceSummary(value: string | null) {
  return cadenceOptions.find((option) => option.value === value)?.label.toLowerCase() ?? "as needed";
}

function SuggestedJobReview({
  jobs,
  allSuggestedJobs,
  rooms,
  roomFilterId,
  onRoomFilterChange,
  onApprove,
  onApproveAll,
  onDismiss,
  busy,
}: {
  jobs: CleaningJob[];
  allSuggestedJobs: CleaningJob[];
  rooms: HomeRoom[];
  roomFilterId: number | null;
  onRoomFilterChange: (roomId: number | null) => void;
  onApprove: (job: CleaningJob, patch?: Partial<CleaningJob>) => void;
  onApproveAll: (roomId: number) => void;
  onDismiss: (job: CleaningJob) => void;
  busy: boolean;
}) {
  const groups = useMemo(() => {
    const grouped = new Map<number | null, CleaningJob[]>();
    for (const job of jobs) {
      const key = job.room_id ?? null;
      grouped.set(key, [...(grouped.get(key) ?? []), job]);
    }
    return Array.from(grouped.entries());
  }, [jobs]);

  return (
    <div className="grid gap-4">
      <div className="rounded-lg border border-stone-200 bg-stone-50 p-3 text-sm text-slate-700">
        These jobs stay out of rotation until you approve them. Edit anything that feels too big or too frequent, then approve the room once.
      </div>
      <FormField id="housework-suggested-room-filter" label="Room filter" optional helperText="Use this after generating jobs for one room.">
        <select
          id="housework-suggested-room-filter"
          className={inputClass}
          value={roomFilterId ?? ""}
          onChange={(event) => onRoomFilterChange(event.target.value ? Number(event.target.value) : null)}
        >
          <option value="">All rooms</option>
          {rooms.map((room) => (
            <option key={room.id} value={room.id}>
              {room.name} ({allSuggestedJobs.filter((job) => job.room_id === room.id).length})
            </option>
          ))}
        </select>
      </FormField>
      {!groups.length ? (
        <EmptyState title="No suggested jobs waiting." description="Upload room photos, generate jobs, and they will appear here for approval." className="py-5" />
      ) : null}
      {groups.map(([roomId, roomJobs]) => (
        <div key={roomId ?? "general"} className="rounded-lg border border-stone-200 bg-white p-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="font-semibold text-slate-950">{roomName(rooms, roomId)}</h3>
              <p className="text-sm text-stone-500">{roomJobs.length} suggested recurring job{roomJobs.length === 1 ? "" : "s"}</p>
            </div>
            {roomId ? (
              <button className={buttonClass} type="button" disabled={busy} onClick={() => onApproveAll(roomId)}>
                Approve all in this room
              </button>
            ) : null}
          </div>
          <div className="mt-4 grid gap-3">
            {roomJobs.map((job) => (
              <SuggestedJobReviewRow
                key={job.id}
                job={job}
                onApprove={(patch) => onApprove(job, patch)}
                onDismiss={() => onDismiss(job)}
                busy={busy}
              />
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

function SuggestedJobReviewRow({
  job,
  onApprove,
  onDismiss,
  busy,
}: {
  job: CleaningJob;
  onApprove: (patch?: Partial<CleaningJob>) => void;
  onDismiss: () => void;
  busy: boolean;
}) {
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(job.title);
  const [description, setDescription] = useState(job.description ?? "");
  const [estimatedMinutes, setEstimatedMinutes] = useState(String(job.estimated_minutes));
  const [minimumChunkMinutes, setMinimumChunkMinutes] = useState(String(job.minimum_chunk_minutes));
  const [maximumChunkMinutes, setMaximumChunkMinutes] = useState(String(job.maximum_chunk_minutes));
  const [recurrenceRule, setRecurrenceRule] = useState(job.recurrence_rule ?? "FREQ=WEEKLY");

  const patch: Partial<CleaningJob> = {
    title: title.trim(),
    description: description.trim() || null,
    estimated_minutes: Number(estimatedMinutes),
    minimum_chunk_minutes: Number(minimumChunkMinutes),
    maximum_chunk_minutes: Number(maximumChunkMinutes),
    recurrence_rule: recurrenceRule,
  };

  return (
    <div className="rounded-lg border border-stone-200 bg-white p-4">
      {!editing ? (
        <>
          <div className="flex flex-wrap justify-between gap-3">
            <div>
              <p className="font-semibold text-slate-950">{job.title}</p>
              <p className="text-sm text-stone-500">
                {recurrenceSummary(job.recurrence_rule)} - {job.estimated_minutes} min - chunks {job.minimum_chunk_minutes}-{job.maximum_chunk_minutes} min
              </p>
              {job.description ? <p className="mt-2 text-sm text-stone-600">{job.description}</p> : null}
            </div>
            <span className="h-fit rounded-full bg-cyan-50 px-3 py-1 text-xs font-semibold text-cyan-800">{job.source.replace("_", " ")}</span>
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            <button className={buttonClass} type="button" disabled={busy} onClick={() => onApprove()}>
              Approve
            </button>
            <button className={secondaryButtonClass} type="button" disabled={busy} onClick={() => setEditing(true)}>
              Edit
            </button>
            <button className={secondaryButtonClass} type="button" disabled={busy} onClick={onDismiss}>
              Dismiss
            </button>
          </div>
        </>
      ) : (
        <div className="grid gap-3">
          <FormField id={`suggested-job-title-${job.id}`} label="Job title" required helperText="Keep this action-shaped and specific.">
            <input id={`suggested-job-title-${job.id}`} className={inputClass} value={title} onChange={(event) => setTitle(event.target.value)} />
          </FormField>
          <FormField id={`suggested-job-description-${job.id}`} label="Description" optional helperText="A short reminder of what this job includes.">
            <textarea id={`suggested-job-description-${job.id}`} className={inputClass} value={description} onChange={(event) => setDescription(event.target.value)} />
          </FormField>
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField id={`suggested-job-recurrence-${job.id}`} label="Cadence" helperText="This controls how often the scheduler rotates the job back in.">
              <select id={`suggested-job-recurrence-${job.id}`} className={inputClass} value={recurrenceRule} onChange={(event) => setRecurrenceRule(event.target.value)}>
                {cadenceOptions.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </FormField>
            <FormField id={`suggested-job-estimated-${job.id}`} label="Estimated minutes" helperText="The total job size before it is split into chunks.">
              <input id={`suggested-job-estimated-${job.id}`} className={inputClass} type="number" min={5} max={120} value={estimatedMinutes} onChange={(event) => setEstimatedMinutes(event.target.value)} />
            </FormField>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField id={`suggested-job-min-${job.id}`} label="Minimum chunk minutes" helperText="Smallest useful scheduled slice.">
              <input id={`suggested-job-min-${job.id}`} className={inputClass} type="number" min={5} max={30} value={minimumChunkMinutes} onChange={(event) => setMinimumChunkMinutes(event.target.value)} />
            </FormField>
            <FormField id={`suggested-job-max-${job.id}`} label="Maximum chunk minutes" helperText="Largest chunk the scheduler should place at once.">
              <input id={`suggested-job-max-${job.id}`} className={inputClass} type="number" min={10} max={60} value={maximumChunkMinutes} onChange={(event) => setMaximumChunkMinutes(event.target.value)} />
            </FormField>
          </div>
          <div className="flex flex-wrap gap-2">
            <button className={buttonClass} type="button" disabled={busy || !title.trim()} onClick={() => onApprove(patch)}>
              Save and approve
            </button>
            <button className={secondaryButtonClass} type="button" disabled={busy} onClick={() => setEditing(false)}>
              Cancel
            </button>
            <button className={secondaryButtonClass} type="button" disabled={busy} onClick={onDismiss}>
              Dismiss
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function JobCard({
  job,
  rooms,
  onApprove,
  onComplete,
  onSkip,
  onSplit,
}: {
  job: CleaningJob;
  rooms: HomeRoom[];
  onApprove: () => void;
  onComplete: () => void;
  onSkip: () => void;
  onSplit: () => void;
}) {
  return (
    <div className="rounded-lg border border-stone-200 bg-white p-4">
      <div className="flex flex-wrap justify-between gap-3">
        <div>
          <p className="font-semibold">{job.title}</p>
          <p className="text-sm text-stone-500">
            {roomName(rooms, job.room_id)} - {job.job_type} - {job.estimated_minutes} min - {job.status}
          </p>
          {job.description ? <p className="mt-2 text-sm text-stone-600">{job.description}</p> : null}
          {job.due_date ? <p className="mt-2 text-xs text-stone-500">Due {formatDate(job.due_date)}</p> : null}
          {job.last_completed_at ? <p className="mt-2 text-xs text-stone-500">Completed {formatDateTime(job.last_completed_at)}</p> : null}
        </div>
        <span className="h-fit rounded-full bg-stone-100 px-3 py-1 text-xs text-stone-600">{job.priority}</span>
      </div>
      <div className="mt-3 flex flex-wrap gap-2">
        {job.status === "suggested" ? <button className={buttonClass} type="button" onClick={onApprove}>Approve</button> : null}
        <button className={secondaryButtonClass} type="button" onClick={onSplit}>Split</button>
        <button className={secondaryButtonClass} type="button" onClick={onComplete}>Complete</button>
        <button className={secondaryButtonClass} type="button" onClick={onSkip}>Skip</button>
      </div>
    </div>
  );
}

export default HouseworkSection;
