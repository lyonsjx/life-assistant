import { CalendarDays, Command, Dumbbell, ListTodo, Settings, ShieldCheck, type LucideIcon } from "lucide-react";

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

export type NavGroupKey = "main" | "system";
export type MealsRouteView = "dashboard" | "recipes" | "plan" | "grocery" | "pantry" | "shopping" | "imports" | "prep";
export type SettingsRouteView = "profile" | "security" | "backups" | "calendar";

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
  { key: "main", label: "Workspace" },
  { key: "system", label: "Settings" },
];

export const ROUTES: RouteMeta[] = [
  { key: "today", path: "/today", label: "Today", view: "today", module: "core", icon: ListTodo, group: "main", breadcrumbLabel: "Today", showInDesktopNav: true, showInCommandPalette: true, aliases: ["/"] },
  { key: "planner", path: "/planner", label: "Planner", view: "planner", module: "planner", icon: CalendarDays, group: "main", breadcrumbLabel: "Planner", showInDesktopNav: true, showInCommandPalette: true },
  { key: "fitness", path: "/fitness", label: "Fitness", view: "fitness", module: "fitness", moduleKey: "fitness", icon: Dumbbell, group: "main", breadcrumbLabel: "Fitness", showInDesktopNav: true, showInCommandPalette: true },
  { key: "workout-logger", path: "/fitness/workouts/:workoutId/log", label: "Workout Logger", view: "workout_logger", module: "fitness", moduleKey: "fitness", icon: Dumbbell, group: "main", breadcrumbLabel: "Workout Logger" },

  { key: "command-palette", path: "/command", label: "Command Palette", view: "today", module: "core", icon: Command, group: "main", breadcrumbLabel: "Command Palette" },

  { key: "settings", path: "/settings", label: "Settings", view: "settings", module: "settings", icon: Settings, group: "system", breadcrumbLabel: "Settings", showInDesktopNav: true, showInCommandPalette: true },
  { key: "calendar-settings", path: "/settings/calendar", label: "Google Calendar", view: "calendar", module: "calendar", icon: CalendarDays, group: "system", breadcrumbLabel: "Google Calendar", aliases: ["/calendar"] },
  { key: "security-settings", path: "/security/settings", label: "Security Settings", view: "settings", module: "settings", icon: ShieldCheck, group: "system", breadcrumbLabel: "Security Settings", showInCommandPalette: true, settingsView: "security", aliases: ["/settings/security"] },
];

const routePriority = [...ROUTES].sort((a, b) => b.path.length - a.path.length);

export function isModuleRouteEnabled(route: RouteMeta, enabledModules: Set<string>) {
  return !route.moduleKey || enabledModules.has(route.moduleKey);
}

export function routeForView(view: AppView, mealsView?: MealsRouteView) {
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
  if (/\/fitness\/plans\/[^/]+/.test(pathname)) return "Fitness plan detail";
  if (/\/fitness\/running\/workouts\/[^/]+/.test(pathname)) return "Run workout detail";
  if (/\/fitness\/lifting\/workouts\/[^/]+/.test(pathname)) return "Lift workout detail";
  return null;
}
