import { NextResponse, type NextRequest } from "next/server";
import { upstream } from "@/lib/upstream";

export async function proxy(request: NextRequest) {
  if (request.nextUrl.pathname === "/workspace/documentation" ||
      ["access", "refresh", "demo"].some(kind => request.cookies.has("__Host-jebi-" + kind) || request.cookies.has("jebi_" + kind))) {
    return NextResponse.next();
  }
  try {
    const response = await fetch(new URL("/api/auth/config", upstream()), {
      cache: "no-store", signal: AbortSignal.timeout(2500),
    });
    if (response.ok && (await response.json()).demo === false) {
      return NextResponse.redirect(new URL("/auth/login", process.env.NEXT_PUBLIC_APP_URL || request.url));
    }
  } catch {
    // The workspace shows the backend error if availability prevented checking the mode.
  }
  return NextResponse.next();
}

export const config = { matcher: ["/workspace/:path*"] };
