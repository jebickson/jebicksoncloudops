import { createClient, type SupabaseClient } from "@supabase/supabase-js";

const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL;
const supabaseKey = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
export const apiUrl = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
export const configured = Boolean(supabaseUrl && supabaseKey);
let client: SupabaseClient | undefined;

export function supabase() {
  if (!supabaseUrl || !supabaseKey) throw new Error("Supabase authentication is unavailable in this demo.");
  client ??= createClient(supabaseUrl, supabaseKey, { auth: { flowType: "pkce", detectSessionInUrl: true } });
  return client;
}

export function redirectUrl(next = "overview") {
  const origin = process.env.NEXT_PUBLIC_APP_URL || window.location.origin;
  return new URL("/auth/callback?next=" + encodeURIComponent(next), origin).toString();
}

export function demoToken() {
  const existing = localStorage.getItem("jebi-demo");
  if (existing) return existing;
  const value = "demo:" + crypto.randomUUID();
  localStorage.setItem("jebi-demo", value);
  return value;
}

export async function api<T>(path: string, method = "GET", body?: unknown, signal?: AbortSignal): Promise<T> {
  const token = configured ? (await supabase().auth.getSession()).data.session?.access_token : demoToken();
  if (!token) throw new ApiError(401, "Sign in to continue.");
  const response = await fetch(apiUrl + "/api" + path, {
    method, signal, cache: "no-store",
    headers: { Authorization: "Bearer " + token, ...(body === undefined ? {} : { "Content-Type": "application/json" }) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    throw new ApiError(response.status, typeof error?.detail === "string" ? error.detail : "The request could not be completed.");
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export class ApiError extends Error {
  constructor(public readonly status: number, message: string) { super(message); }
}

export const message = (error: unknown) => error instanceof Error ? error.message : "Something went wrong.";
