import { apiDeadline } from "./api-deadline";

export const apiReference = "/api/reference";
export const expiredSessionEvent = "jebi:session-expired";
export type AuthConfig = { demo: boolean; email: boolean; github: boolean };

let refreshing: Promise<boolean> | undefined;
let demoReady: Promise<void> | undefined;

async function request(path: string, method = "GET", body?: unknown, signal?: AbortSignal) {
  const deadline = AbortSignal.timeout(apiDeadline(path, method) + 2000);
  const combined = signal ? AbortSignal.any([signal, deadline]) : deadline;
  try {
    const response = await fetch("/api" + path, {
      method, signal: combined, cache: "no-store", credentials: "same-origin",
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    // Keep the deadline active until the response body has arrived.
    const data = response.status === 204 ? undefined : await response.json();
    return { ok: response.ok, status: response.status, data };
  } catch (error) {
    if (signal?.aborted) throw error;
    if (deadline.aborted) throw new ApiError(504, "The request timed out. Try again shortly.");
    throw new ApiError(502, "The API is temporarily unavailable. Try again shortly.");
  }
}

async function readOrWrite(path: string, method: string, body?: unknown, signal?: AbortSignal) {
  const first = await request(path, method, body, signal).catch((error: unknown) => {
    if (method === "GET" && !signal?.aborted && error instanceof ApiError && error.status === 502) return null;
    throw error;
  });
  if (!first || (method === "GET" && [502, 503, 504].includes(first.status))) {
    // Retry safe reads once. A write may have completed even if its response was lost.
    await new Promise(resolve => setTimeout(resolve, 350));
    signal?.throwIfAborted();
    return request(path, method, body, signal);
  }
  return first;
}

async function refresh() {
  if (!refreshing) {
    const run = async () => {
      // Another tab may have already rotated the cookie while this tab waited.
      const current = await request("/auth/me");
      if (current.ok) return true;
      if (current.status !== 401) throw new ApiError(current.status, "Unable to check your session. Try again shortly.");
      const response = await request("/auth/refresh", "POST");
      if (!response.ok && response.status !== 401) {
        throw new ApiError(response.status, "Unable to refresh your session. Try again shortly.");
      }
      return response.ok;
    };
    const coordinated = async (): Promise<boolean> => {
      try {
        return navigator.locks
          ? await navigator.locks.request("jebi-session-refresh", { signal: AbortSignal.timeout(8000) }, run)
          : await run();
      } catch (error) {
        if (error instanceof DOMException && ["TimeoutError", "AbortError"].includes(error.name)) {
          throw new ApiError(504, "Your session refresh is taking longer than expected. Try again shortly.");
        }
        throw error;
      }
    };
    refreshing = coordinated().finally(() => { refreshing = undefined; });
  }
  return refreshing;
}

export async function api<T>(path: string, method = "GET", body?: unknown, signal?: AbortSignal): Promise<T> {
  let response = await readOrWrite(path, method, body, signal);
  if (response.status === 401 && (!path.startsWith("/auth/") || path === "/auth/password")) {
    if (await refresh()) response = await request(path, method, body, signal);
    if (response.status === 401) window.dispatchEvent(new Event(expiredSessionEvent));
  }
  if (!response.ok) {
    throw new ApiError(response.status, typeof response.data?.detail === "string" ? response.data.detail : "The request could not be completed.");
  }
  return response.data as T;
}

export function getAuthConfig() {
  return api<AuthConfig>("/auth/config");
}

export async function openWorkspace() {
  const config = await getAuthConfig();
  if (!config.demo) {
    localStorage.removeItem("jebi-demo");
    return;
  }
  if (!demoReady) {
    const legacyId = localStorage.getItem("jebi-demo") || "";
    demoReady = api("/auth/demo", "POST", { legacy_id: legacyId }).then(() => {
      localStorage.removeItem("jebi-demo");
    }).catch(error => {
      demoReady = undefined;
      throw error;
    });
  }
  await demoReady;
}

export class ApiError extends Error {
  constructor(public readonly status: number, message: string) { super(message); }
}

export const message = (error: unknown) => error instanceof Error ? error.message : "Something went wrong.";
