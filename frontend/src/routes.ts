import {
  Bell,
  Bot,
  CalendarCheck,
  CalendarDays,
  Command,
  DollarSign,
  Dumbbell,
  FileText,
  Home,
  Inbox,
  Lightbulb,
  ListTodo,
  Search,
  Settings,
  ShieldCheck,
  ShoppingBasket,
  Utensils,
  type LucideIcon,
} from "lucide-react";

export type AppView =
  | "today"
  | "inbox"
  | "habits"
  | "review"
  | "planner"
  | "finances"
  | "meals"
  | "housework"
  | "fitness"
  | "reminders"
  | "insights"
  | "assistant"
  | "calendar"
  | "settings"
  | "system"
  | "workout_logger"
  | "not_found";

export type NavGroupKey = "home" | "life" | "intelligence" | "system";
export type MealsRouteView = "dashboard" | "recipes" | "plan" | "grocery" | "pantry" | "shopping" | "imports" | "prep";
export type SettingsRouteView = "dashboard" | "security" | "backups" | "calendar";

export type RouteMeta = {
  key: string;
  path: string;
  label: string;
  view: AppView;
  module: string;
  icon: LucideIcon;
  group: NavGroupKey;
  breadcrumbLabel?: string;
  moduleKey?: string;
  featureFlag?: string;
  showInDesktopNav?: boolean;
  showInMobileMore?: boolean;
  showInCommandPalette?: boolean;
  aliases?: string[];
  mealsView?: MealsRouteView;
  settingsView?: SettingsRouteView;
};

export const NAV_GROUPS: Array<{ key: NavGroupKey; label: string }> = [
  { key: "home", label: "Home" },
  { key: "life", label: "Life" },
  { key: "intelligence", label: "Intelligence" },
  { key: "system", label: "System" },
];

export const ROUTES: RouteMeta[] = [
  { key: "today", path: "/today", label: "Today", view: "today", module: "core", icon: ListTodo, group: "home", breadcrumbLabel: "Today", showInDesktopNav: true, showInCommandPalette: true, aliases: ["/"] },
  { key: "planner", path: "/planner", label: "Planner", view: "planner", module: "planner", icon: CalendarDays, group: "home", breadcrumbLabel: "Planner", showInDesktopNav: true, showInCommandPalette: true },
  { key: "weekly-review", path: "/weekly-review", label: "Weekly Review", view: "review", module: "review", icon: FileText, group: "home", breadcrumbLabel: "Weekly Review", showInDesktopNav: true, showInCommandPalette: true, aliases: ["/review"] },
  { key: "review-queue", path: "/review/queue", label: "Review Queue", view: "review", module: "review", icon: ShieldCheck, group: "home", breadcrumbLabel: "Review Queue", showInCommandPalette: true, aliases: ["/core/review"] },
  { key: "inbox", path: "/inbox", label: "Inbox", view: "inbox", module: "core", icon: Inbox, group: "home", breadcrumbLabel: "Inbox", showInDesktopNav: true, showInCommandPalette: true },
  { key: "habits", path: "/habits", label: "Habits", view: "habits", module: "core", icon: ShieldCheck, group: "home", breadcrumbLabel: "Habits", showInDesktopNav: true, showInCommandPalette: true },

  { key: "meals", path: "/meals", label: "Meals", view: "meals", module: "meals", moduleKey: "meals", icon: Utensils, group: "life", breadcrumbLabel: "Meals", showInDesktopNav: true, showInMobileMore: true, showInCommandPalette: true },
  { key: "grocery-list", path: "/meals/grocery", label: "Grocery List", view: "meals", module: "meals", moduleKey: "meals", icon: ShoppingBasket, group: "life", breadcrumbLabel: "Grocery List", showInMobileMore: true, showInCommandPalette: true, mealsView: "grocery" },
  { key: "housework", path: "/housework", label: "Housework", view: "housework", module: "housework", moduleKey: "housework", icon: Home, group: "life", breadcrumbLabel: "Housework", showInDesktopNav: true, showInMobileMore: true, showInCommandPalette: true },
  { key: "fitness", path: "/fitness", label: "Fitness", view: "fitness", module: "fitness", moduleKey: "fitness", icon: Dumbbell, group: "life", breadcrumbLabel: "Fitness", showInDesktopNav: true, showInMobileMore: true, showInCommandPalette: true },
  { key: "workout-logger", path: "/fitness/workouts/:workoutId/log", label: "Workout Logger", view: "workout_logger", module: "fitness", moduleKey: "fitness", icon: Dumbbell, group: "life", breadcrumbLabel: "Workout Logger" },
  { key: "garmin", path: "/garmin", label: "Garmin", view: "fitness", module: "fitness", moduleKey: "fitness", icon: Dumbbell, group: "life", breadcrumbLabel: "Garmin", showInMobileMore: true, showInCommandPalette: true },
  { key: "finance", path: "/finance", label: "Finance", view: "finances", module: "finance", moduleKey: "finance", icon: DollarSign, group: "life", breadcrumbLabel: "Finance", showInDesktopNav: true, showInMobileMore: true, showInCommandPalette: true, aliases: ["/finances"] },

  { key: "insights", path: "/insights", label: "Insights", view: "insights", module: "insights", moduleKey: "insights", icon: Lightbulb, group: "intelligence", breadcrumbLabel: "Insights", showInDesktopNav: true, showInMobileMore: true, showInCommandPalette: true },
  { key: "assistant", path: "/assistant", label: "Assistant", view: "assistant", module: "assistant", moduleKey: "assistant", icon: Bot, group: "intelligence", breadcrumbLabel: "Assistant", showInDesktopNav: true, showInCommandPalette: true },
  { key: "search", path: "/search", label: "Search", view: "today", module: "core", icon: Search, group: "intelligence", breadcrumbLabel: "Search", showInMobileMore: true },
  { key: "command-palette", path: "/command", label: "Command Palette", view: "today", module: "core", icon: Command, group: "intelligence", breadcrumbLabel: "Command Palette" },

  { key: "reminders", path: "/reminders", label: "Reminders", view: "reminders", module: "reminders", moduleKey: "reminders", icon: Bell, group: "system", breadcrumbLabel: "Reminders", showInDesktopNav: true, showInMobileMore: true, showInCommandPalette: true },
  { key: "calendar", path: "/calendar", label: "Calendar", view: "calendar", module: "calendar", moduleKey: "calendar", icon: CalendarCheck, group: "system", breadcrumbLabel: "Calendar", showInDesktopNav: true, showInMobileMore: true, showInCommandPalette: true, aliases: ["/settings/calendar"] },
  { key: "settings", path: "/settings", label: "Settings", view: "settings", module: "settings", icon: Settings, group: "system", breadcrumbLabel: "Settings", showInDesktopNav: true, showInMobileMore: true, showInCommandPalette: true },
  { key: "security-settings", path: "/security/settings", label: "Security Settings", view: "settings", module: "settings", icon: ShieldCheck, group: "system", breadcrumbLabel: "Security Settings", showInCommandPalette: true, settingsView: "security", aliases: ["/settings/security"] },
  { key: "backup-restore", path: "/system/backups", label: "Backup/Restore", view: "system", module: "system", moduleKey: "backups", icon: ShieldCheck, group: "system", breadcrumbLabel: "Backup/Restore", showInMobileMore: true, showInCommandPalette: true, aliases: ["/backups"] },
  { key: "system", path: "/system", label: "System", view: "system", module: "system", icon: ShieldCheck, group: "system", breadcrumbLabel: "System", showInDesktopNav: true, showInMobileMore: true, showInCommandPalette: true },
];

const routePriority = [...ROUTES].sort((a, b) => b.path.length - a.path.length);

export function isModuleRouteEnabled(route: RouteMeta, enabledModules: Set<string>) {
  return !route.moduleKey || enabledModules.has(route.moduleKey);
}

export function routeForView(view: AppView, mealsView?: MealsRouteView) {
  if (view === "meals" && mealsView === "grocery") return ROUTES.find((route) => route.key === "grocery-list");
  if (view === "review") return ROUTES.find((route) => route.key === "weekly-review");
  if (view === "finances") return ROUTES.find((route) => route.key === "finance");
  return ROUTES.find((route) => route.view === view && route.showInDesktopNav) ?? ROUTES.find((route) => route.view === view);
}

export function pathForView(view: AppView, mealsView?: MealsRouteView) {
  return routeForView(view, mealsView)?.path ?? "/not-found";
}

export function routeForPath(pathname: string) {
  const normalized = pathname.replace(/\/+$/, "") || "/today";
  const exact = ROUTES.find((route) => route.path === normalized || route.aliases?.includes(normalized));
  if (exact) return exact;
  const dynamic = ROUTES.find((route) => route.path.includes(":") && routePathPattern(route.path).test(normalized));
  if (dynamic) return dynamic;
  return routePriority.find((route) => normalized.startsWith(`${route.path}/`));
}

function routePathPattern(path: string) {
  const escaped = path.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/:([a-zA-Z0-9_]+)/g, "[^/]+");
  return new RegExp(`^${escaped}$`);
}

export function viewForPath(pathname: string): { view: AppView; mealsView?: MealsRouteView; route?: RouteMeta; notFound?: boolean } {
  const route = routeForPath(pathname);
  if (!route) return { view: "not_found", notFound: true };
  return { view: route.view, mealsView: route.mealsView, route };
}

export function viewForRoutePath(pathname: string) {
  return viewForPath(pathname).view;
}

export function routePathIsKnown(pathname: string) {
  return Boolean(routeForPath(pathname));
}

export function routesByGroup(filter?: (route: RouteMeta) => boolean) {
  return NAV_GROUPS.map((group) => ({
    ...group,
    routes: ROUTES.filter((route) => route.group === group.key && (!filter || filter(route))),
  })).filter((group) => group.routes.length > 0);
}

export function breadcrumbsForPath(pathname: string) {
  const route = routeForPath(pathname);
  if (!route) return [{ label: "Not Found", path: pathname }];
  const crumbs = [{ label: route.breadcrumbLabel ?? route.label, path: route.path }];
  const detailLabel = detailBreadcrumbLabel(pathname);
  if (detailLabel && pathname.replace(/\/+$/, "") !== route.path) {
    crumbs.push({ label: detailLabel, path: pathname });
  }
  return crumbs;
}

function detailBreadcrumbLabel(pathname: string) {
  if (/\/fitness\/workouts\/[^/]+\/log/.test(pathname)) return "Log workout";
  if (/\/finance\/imports\/[^/]+/.test(pathname)) return "Import detail";
  if (/\/finance\/transactions\/[^/]+/.test(pathname)) return "Transaction detail";
  if (/\/meals\/recipes\/[^/]+/.test(pathname)) return "Recipe detail";
  if (/\/meals\/site-imports\/[^/]+/.test(pathname)) return "Recipe import detail";
  if (/\/housework\/rooms\/[^/]+/.test(pathname)) return "Room detail";
  if (/\/housework\/jobs\/[^/]+/.test(pathname)) return "Job detail";
  if (/\/housework\/photos\/[^/]+/.test(pathname)) return "Photo detail";
  if (/\/fitness\/plans\/[^/]+/.test(pathname)) return "Fitness plan detail";
  if (/\/fitness\/running\/workouts\/[^/]+/.test(pathname)) return "Run workout detail";
  if (/\/fitness\/lifting\/workouts\/[^/]+/.test(pathname)) return "Lift workout detail";
  if (/\/system\/backups\/[^/]+/.test(pathname)) return "Backup detail";
  if (/\/system\/restores\/[^/]+/.test(pathname)) return "Restore detail";
  if (/\/assistant\/conversations\/[^/]+/.test(pathname)) return "Conversation";
  return null;
}
