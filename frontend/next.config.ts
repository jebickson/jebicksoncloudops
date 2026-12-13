import type { NextConfig } from "next";

if (process.env.VERCEL_ENV === "production" &&
    !(process.env.API_URL?.startsWith("https://") && process.env.NEXT_PUBLIC_APP_URL?.startsWith("https://"))) {
  throw new Error("Set HTTPS origins for API_URL and NEXT_PUBLIC_APP_URL on Vercel.");
}

const config: NextConfig = {
  output: process.env.STANDALONE_BUILD === "1" ? "standalone" : undefined,
  poweredByHeader: false,
  async headers() {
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
          "connect-src 'self'" + (process.env.NODE_ENV === "development" ? " ws: wss:" : ""),
        ].join("; ") },
      ],
    }];
  },
};
export default config;
