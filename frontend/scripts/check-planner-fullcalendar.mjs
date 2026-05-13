import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const src = resolve(__dirname, "../src");
const root = resolve(__dirname, "..");

const files = {
  packageJson: readFileSync(resolve(root, "package.json"), "utf8"),
  page: readFileSync(resolve(src, "PlannerCalendarPage.tsx"), "utf8"),
  calendar: readFileSync(resolve(src, "components/planner/PlannerCalendar.tsx"), "utf8"),
  toolbar: readFileSync(resolve(src, "components/planner/PlannerToolbar.tsx"), "utf8"),
  settings: readFileSync(resolve(src, "components/planner/PlannerSettingsDrawer.tsx"), "utf8"),
  css: readFileSync(resolve(src, "index.css"), "utf8"),
};

const requiredSnippets = {
  packageJson: [
    "@fullcalendar/core",
    "@fullcalendar/react",
    "@fullcalendar/timegrid",
    "@fullcalendar/daygrid",
    "@fullcalendar/list",
    "@fullcalendar/interaction",
  ],
  page: [
    "PlannerCalendar",
    "PlannerToolbar",
    "RequestsDrawer",
    "ConflictsDrawer",
    "PlannerSettingsDrawer",
    "ScheduleRequestDrawer",
    "TimeBlockDetailDrawer",
    "handleEventMove",
    "handleSelect",
  ],
  calendar: [
    "FullCalendar",
    "timeGridPlugin",
    "dayGridPlugin",
    "listPlugin",
    "interactionPlugin",
    "nowIndicator",
    "selectable",
    "eventDrop",
    "eventResize",
  ],
  toolbar: [
    "Generate My Week",
    "Plan Today",
    "New",
    "Process Pending",
    "PlannerMoreMenu",
  ],
  settings: [
    "Energy Profiles",
    "Load Limits",
    "SchedulingPanel",
  ],
  css: [
    ".planner-calendar .fc",
    ".planner-event-fitness",
    ".planner-event-conflict",
    ".planner-legend-chip",
  ],
};

const failures = [];

for (const [fileKey, snippets] of Object.entries(requiredSnippets)) {
  for (const snippet of snippets) {
    if (!files[fileKey].includes(snippet)) failures.push(`${fileKey} is missing ${snippet}`);
  }
}

const forbiddenMainPageSnippets = [
  "import SchedulingPanel",
  "<SchedulingPanel",
  "Energy Profiles",
  "Category Load Limits",
  "Scheduling Requests",
];

for (const snippet of forbiddenMainPageSnippets) {
  if (files.page.includes(snippet)) failures.push(`PlannerCalendarPage should not render old inline admin section: ${snippet}`);
}

if (failures.length > 0) {
  console.error("Planner FullCalendar check failed:");
  for (const failure of failures) console.error(`- ${failure}`);
  process.exit(1);
}

console.log("Planner FullCalendar check passed.");
