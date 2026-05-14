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

export function friendlyErrorMessage(caught: unknown, fallback = "That action did not complete.") {
  const raw = safeText(caught instanceof Error ? caught.message : caught) ?? fallback;
  const message = detailFromJsonText(raw) ?? raw;
  const lower = message.toLowerCase();

  if (lower.includes("time block overlaps") || lower.includes("overlaps with")) {
    const target = normalizeOverlapTarget(message);
    return `That time is already taken by ${target}. Choose another slot, shorten this block, or move the existing block first.`;
  }

  if (lower.includes("authentication required") || lower.includes("session expired") || lower.includes("needs login")) {
    return "Your session needs attention. Sign in again, then retry the action.";
  }

  if (lower.includes("reauth") || lower.includes("recent password confirmation")) {
    return "That action needs a fresh password check before it can continue.";
  }

  if (lower.includes("timed out")) {
    return "That action took too long and the screen stopped waiting. Refresh the data before trying it again.";
  }

  if (lower.includes("backend health check is reachable")) {
    return "The backend is online, but that request did not finish. Refresh this page or retry the action.";
  }

  if (
    lower.includes("could not reach the backend") ||
    lower.includes("failed to fetch") ||
    lower.includes("networkerror") ||
    lower.includes("cors_allowed_origins") ||
    lower.includes("vite_api_base_url")
  ) {
    return "Life Assistant cannot reach the backend right now. Check the System page or backend status, then retry.";
  }

  if (lower.includes("not found") && lower.includes("google")) {
    return "Google did not find that calendar item. Reconnect Calendar if this keeps happening, then sync again.";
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
