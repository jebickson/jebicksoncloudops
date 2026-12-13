export function upstream() {
  const value = process.env.API_URL || "http://127.0.0.1:8000";
  const url = new URL(value);
  if (!["http:", "https:"].includes(url.protocol) || url.username || url.password ||
      url.pathname !== "/" || url.search || url.hash) {
    throw new Error("API_URL must be an HTTP or HTTPS backend origin.");
  }
  if (process.env.VERCEL === "1" && url.protocol !== "https:") {
    throw new Error("API_URL must use HTTPS on Vercel.");
  }
  return url;
}
