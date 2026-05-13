import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");

const checks = [
  {
    file: "src/SchedulingPanel.tsx",
    snippets: [
      "How long this usually takes. The Planner uses this to find a slot.",
      "Fixed items should not move. Flexible items can be placed where they fit.",
      "Higher priority requests are scheduled first.",
    ],
  },
  {
    file: "src/FinanceSection.tsx",
    snippets: [
      "Choose the account if the downloaded file has a generic filename.",
      "Upload CSV, OFX, QFX, or PDF files downloaded from your bank.",
      "Use this when the app cannot confidently tell which account a file belongs to.",
    ],
  },
  {
    file: "src/MealsSection.tsx",
    snippets: [
      "Paste a recipe site, category page, sitemap, or individual recipe URL.",
      "Limits how many pages the importer will check.",
      "Delay between requests so the app does not hammer the site.",
    ],
  },
  {
    file: "src/HouseworkSection.tsx",
    snippets: [
      "Avoid uploading photos with visible mail, IDs, bank documents, passwords, or screens.",
      "Keep jobs small enough to fit into your week.",
      "Items at or below this amount appear in low stock.",
    ],
  },
  {
    file: "src/FitnessSection.tsx",
    snippets: [
      "Leave blank after a successful saved login unless Garmin asks you to reconnect.",
      "Used only to connect or refresh the encrypted Garmin session.",
    ],
  },
  {
    file: "src/SettingsSection.tsx",
    snippets: [
      "Only these frontend URLs can call the backend in production.",
      "Confirms it is you before changing security-sensitive settings.",
    ],
  },
  {
    file: "src/SystemSection.tsx",
    snippets: [
      "Restore replaces current local data after creating a safety backup.",
      "This will replace current local data after creating a pre-restore safety backup.",
    ],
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
  console.error("Form usability checks failed:");
  for (const item of missing) console.error(`- ${item}`);
  process.exit(1);
}

console.log(`Form usability checks passed (${checks.length} files).`);
