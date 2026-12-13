export const apiReference = "/api/reference";
export const expiredSessionEvent = "jebi:session-expired";
export type AuthConfig = { demo: boolean; email: boolean; github: boolean };

let refreshing: Promise<boolean> | undefined;
let demoReady: Promise<void> | undefined;

function request(path: string, method = "GET", body?: unknown, signal?: AbortSignal) {
  return fetch("/api" + path, {
    method, signal, cache: "no-store", credentials: "same-origin",
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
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
      return navigator.locks ? await navigator.locks.request("jebi-session-refresh", run) : await run();
    };
    refreshing = coordinated().finally(() => { refreshing = undefined; });
  }
  return refreshing;
}

export async function api<T>(path: string, method = "GET", body?: unknown, signal?: AbortSignal): Promise<T> {
  let response = await request(path, method, body, signal);
  if (response.status === 401 && (!path.startsWith("/auth/") || path === "/auth/password")) {
    if (await refresh()) response = await request(path, method, body, signal);
    if (response.status === 401) window.dispatchEvent(new Event(expiredSessionEvent));
  }
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    throw new ApiError(response.status, typeof error?.detail === "string" ? error.detail : "The request could not be completed.");
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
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
