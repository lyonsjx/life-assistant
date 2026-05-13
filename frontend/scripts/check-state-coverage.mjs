import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";

const __dirname = dirname(fileURLToPath(import.meta.url));
const src = resolve(__dirname, "../src");

const requiredComponents = {
  "components/ui/States.tsx": ["EmptyState", "LoadingState", "ErrorState", "RetryButton", "BackendUnavailableBanner", "ModuleDisabledState"],
};

const importantSurfaces = {
  "App.tsx": ["EmptyState", "LoadingState", "ActionNotice", "ModuleDisabledState"],
  "PlannerCalendarPage.tsx": ["EmptyState", "LoadingState", "ErrorState"],
  "ReviewQueuePanel.tsx": ["EmptyState", "LoadingState", "ErrorState", "RetryButton"],
  "CommandPalette.tsx": ["LoadingState", "ErrorState"],
  "MealsSection.tsx": ["LoadingState", "ErrorState", "RetryButton"],
  "FinanceSection.tsx": ["EmptyState", "LoadingState", "ErrorState", "RetryButton"],
  "FitnessSection.tsx": ["EmptyState", "LoadingState", "ErrorState", "RetryButton"],
  "HouseworkSection.tsx": ["EmptyState", "LoadingState", "ErrorState", "RetryButton"],
  "RemindersSection.tsx": ["EmptyState", "LoadingState", "ErrorState", "RetryButton"],
  "InsightsSection.tsx": ["EmptyState", "LoadingState", "ErrorState", "RetryButton"],
  "AssistantSection.tsx": ["EmptyState", "LoadingState", "ErrorState", "RetryButton"],
  "CalendarSettings.tsx": ["EmptyState", "LoadingState", "ErrorState", "RetryButton"],
  "SettingsSection.tsx": ["LoadingState", "ErrorState", "RetryButton"],
  "SystemSection.tsx": ["EmptyState", "LoadingState", "ErrorState", "RetryButton"],
};

const failures = [];

for (const [file, snippets] of Object.entries({ ...requiredComponents, ...importantSurfaces })) {
  const source = readFileSync(resolve(src, file), "utf8");
  for (const snippet of snippets) {
    if (!source.includes(snippet)) failures.push(`${file} is missing ${snippet}`);
  }
}

if (failures.length) {
  console.error("State coverage check failed:");
  for (const failure of failures) console.error(`- ${failure}`);
  process.exit(1);
}

console.log("State coverage check passed.");
