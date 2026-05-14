function safeText(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const trimmed = value.trim();
  if (!trimmed) return null;
  if (trimmed.length > 1200 || trimmed.includes("Traceback") || trimmed.toLowerCase().includes("stack trace")) return null;
  return trimmed;
}

function detailFromJsonText(value: string): string | null {
  try {
    const parsed = JSON.parse(value) as unknown;
    if (!parsed || typeof parsed !== "object") return null;
    const record = parsed as Record<string, unknown>;
    return safeText(record.detail) ?? safeText(record.message) ?? safeText(record.error);
  } catch {
    return null;
  }
}

function normalizeOverlapTarget(message: string) {
  const match = message.match(/overlaps with\s+(.+?)(?:\.|$)/i);
  if (!match?.[1]) return "another scheduled block";
  return match[1].replace(/^["']|["']$/g, "").trim() || "another scheduled block";
}

export function friendlyErrorMessage(caught: unknown, fallback = "That did not land.") {
  const raw = safeText(caught instanceof Error ? caught.message : caught) ?? fallback;
  const message = detailFromJsonText(raw) ?? raw;
  const lower = message.toLowerCase();

  if (lower.includes("time block overlaps") || lower.includes("overlaps with")) {
    const target = normalizeOverlapTarget(message);
    return `That time already has ${target}. I left everything unchanged. Open Planner and choose another pocket, or let the Planner place a flexible request for you.`;
  }

  if (lower.includes("authentication required") || lower.includes("session expired") || lower.includes("needs login")) {
    return "Your session needs a quick refresh. Sign in again, then retry.";
  }

  if (lower.includes("reauth") || lower.includes("recent password confirmation")) {
    return "This is a protected action, so it needs a fresh password check before continuing.";
  }

  if (lower.includes("timed out")) {
    return "That took longer than expected, so I stopped waiting instead of pretending it worked. Refresh once and try again when you are ready.";
  }

  if (lower.includes("backend health check is reachable")) {
    return "The server is awake, but this request did not finish cleanly. Refresh the page, then try once more.";
  }

  if (
    lower.includes("could not reach the backend") ||
    lower.includes("failed to fetch") ||
    lower.includes("networkerror") ||
    lower.includes("cors_allowed_origins") ||
    lower.includes("vite_api_base_url")
  ) {
    return "The app cannot reach its server right now. Your page is safe; retry once, then open System if it keeps happening.";
  }

  if (lower.includes("not found") && lower.includes("google")) {
    return "Google could not find that calendar item anymore. Reconnect Calendar only if it keeps happening, then sync again.";
  }

  return message || fallback;
}

export function isBackendReachabilityMessage(message: string) {
  const lower = message.toLowerCase();
  return (
    lower.includes("could not reach the backend") ||
    lower.includes("cannot reach the backend") ||
    lower.includes("cors_allowed_origins") ||
    lower.includes("vite_api_base_url")
  );
}
