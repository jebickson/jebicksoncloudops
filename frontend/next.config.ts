import type { NextConfig } from "next";

if (Boolean(process.env.NEXT_PUBLIC_SUPABASE_URL) !== Boolean(process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY)) {
  throw new Error("Configure both NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY.");
}

const config: NextConfig = {
  output: process.env.STANDALONE_BUILD === "1" ? "standalone" : undefined,
  poweredByHeader: false,
  async headers() {
    const endpoints = [process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000", process.env.NEXT_PUBLIC_SUPABASE_URL]
      .filter((endpoint): endpoint is string => Boolean(endpoint))
      .map(endpoint => new URL(endpoint).origin)
      .join(" ");
    return [{
      source: "/:path*",
      headers: [
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
        { key: "X-Frame-Options", value: "DENY" },
        { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
        { key: "Content-Security-Policy", value: [
          "default-src 'self'", "frame-ancestors 'none'", "object-src 'none'", "base-uri 'self'",
          "script-src 'self' 'unsafe-inline'" + (process.env.NODE_ENV === "development" ? " 'unsafe-eval'" : ""),
          "style-src 'self' 'unsafe-inline'", "img-src 'self' data: blob:", "font-src 'self'",
          "connect-src 'self' " + endpoints + (process.env.NODE_ENV === "development" ? " ws: wss:" : ""),
        ].join("; ") },
      ],
    }];
  },
};
export default config;
