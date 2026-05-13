import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");

const checks = [
  {
    file: "src/components/data/DataToolbar.tsx",
    snippets: ["searchLabel", "filters", "sortOptions", "Showing"],
  },
  {
    file: "src/components/data/DataTable.tsx",
    snippets: ["md:hidden", "emptyTitle", "rowActions", "columns"],
  },
  {
    file: "src/components/data/DataCardList.tsx",
    snippets: ["emptyTitle", "badges", "actions"],
  },
  {
    file: "src/components/data/PaginationControls.tsx",
    snippets: ["Previous", "Next", "paginate"],
  },
  {
    file: "src/FinanceSection.tsx",
    snippets: ["Search transactions", "Search imports", "PaginationControls", "DataTable"],
  },
  {
    file: "src/RemindersSection.tsx",
    snippets: ["All Reminders", "Search reminders", "PaginationControls"],
  },
  {
    file: "src/InsightsSection.tsx",
    snippets: ["Search insights", "DataTable", "Highest severity"],
  },
  {
    file: "src/SystemSection.tsx",
    snippets: ["Search audit log", "filteredBackups", "DataTable"],
  },
  {
    file: "src/FitnessSection.tsx",
    snippets: ["Search activities", "Recent Sync Runs", "Imported Activities"],
  },
];

const missing = [];

for (const check of checks) {
  const source = readFileSync(resolve(root, check.file), "utf8");
  for (const snippet of check.snippets) {
    if (!source.includes(snippet)) {
      missing.push(`${check.file}: missing "${snippet}"`);
    }
  }
}

if (missing.length) {
  console.error("Data component checks failed:");
  for (const item of missing) console.error(`- ${item}`);
  process.exit(1);
}

console.log(`Data component checks passed (${checks.length} files).`);
