import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (!id.includes("node_modules")) {
            if (id.includes("/src/components/planner/") || id.includes("/src/PlannerCalendarPage.tsx")) return "planner";
            if (id.includes("/src/MealsSection.tsx")) return "meals";
            if (id.includes("/src/FinanceSection.tsx")) return "finance";
            if (id.includes("/src/FitnessSection.tsx")) return "fitness";
            if (id.includes("/src/HouseworkSection.tsx")) return "housework";
            if (id.includes("/src/SystemSection.tsx")) return "system";
            if (id.includes("/src/SettingsSection.tsx")) return "settings";
            if (id.includes("/src/AssistantSection.tsx") || id.includes("/src/CommandPalette.tsx")) return "assistant";
            return undefined;
          }
          if (id.includes("@fullcalendar")) return "vendor-calendar";
          if (id.includes("react") || id.includes("react-dom")) return "vendor-react";
          if (id.includes("lucide-react")) return "vendor-icons";
          return "vendor";
        },
      },
    },
  },
  server: {
    port: 5173,
  },
});
