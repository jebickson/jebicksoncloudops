export function apiDeadline(path: string, method: string) {
  if (path === "/auth/github/callback") return 28_000;
  if (!path.startsWith("/auth/")) return 35_000;
  return method === "GET" ? 7_000 : 15_000;
}
