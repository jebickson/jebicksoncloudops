import { type NextRequest } from "next/server";
import { apiDeadline } from "@/lib/api-deadline";
import { upstream } from "@/lib/upstream";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const maxDuration = 45;
const maxBody = 1024 * 1024;
const cookiePattern = /^(?:__Host-jebi-|jebi_)(?:access|refresh|oauth|demo)$/;

async function readBody(request: NextRequest) {
  const reader = request.body?.getReader();
  if (!reader) return undefined;
  const decoder = new TextDecoder();
  let length = 0;
  let body = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) return body + decoder.decode();
    length += value.byteLength;
    if (length > maxBody) {
      await reader.cancel();
      return null;
    }
    body += decoder.decode(value, { stream: true });
  }
}

async function relay(request: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  const { path } = await params;
  if (!path.length || path[0] === "webhooks" || path.some(part => !/^[a-zA-Z0-9_-]+$/.test(part))) {
    return Response.json({ detail: "API route not found." }, { status: 404 });
  }
  const apiPath = "/" + path.join("/");
  const deadline = AbortSignal.timeout(apiDeadline(apiPath, request.method));
  try {
    const target = upstream();
    if (request.method === "GET" && path.join("/") === "reference") {
      if (target.hostname === "backend" && ["localhost", "127.0.0.1"].includes(request.nextUrl.hostname)) {
        target.hostname = request.nextUrl.hostname;
      }
      return Response.redirect(new URL("/docs", target), 302);
    }
    target.pathname = "/api" + apiPath;
    target.search = request.nextUrl.search;
    const headers = new Headers();
    for (const name of ["origin", "content-type", "accept"]) {
      const value = request.headers.get(name);
      if (value) headers.set(name, value);
    }
    const cookie = (request.headers.get("cookie") || "").split(";").map(value => value.trim())
      .filter(value => cookiePattern.test(value.split("=", 1)[0])).join("; ");
    if (cookie) headers.set("cookie", cookie);
    if (Number(request.headers.get("content-length")) > maxBody) {
      return Response.json({ detail: "Request is too large." }, { status: 413 });
    }
    const body = request.method === "GET" ? undefined : await readBody(request);
    if (body === null) return Response.json({ detail: "Request is too large." }, { status: 413 });
    const result = await fetch(target, {
      method: request.method, headers, body, redirect: "manual", cache: "no-store",
      signal: AbortSignal.any([request.signal, deadline]),
    });
    const oauthRedirect = request.method === "GET" && /^\/auth\/github(?:\/callback)?$/.test(apiPath) &&
      result.status >= 300 && result.status < 400 && result.headers.has("location");
    if (result.status !== 204 && !oauthRedirect && !result.headers.get("content-type")?.includes("application/json")) {
      await result.body?.cancel();
      return Response.json({ detail: "The backend is temporarily unavailable. Try again shortly." }, {
        status: 503, headers: { "Cache-Control": "no-store" },
      });
    }
    const outgoing = new Headers({ "Cache-Control": "no-store" });
    for (const name of ["content-type", "location", "retry-after"]) {
      const value = result.headers.get(name);
      if (value) outgoing.set(name, value);
    }
    for (const value of result.headers.getSetCookie()) outgoing.append("Set-Cookie", value);
    const responseBody = result.status === 204 || oauthRedirect ? null : await result.arrayBuffer();
    return new Response(responseBody, { status: result.status, headers: outgoing });
  } catch {
    return Response.json({
      detail: deadline.aborted ? "The backend took too long to respond. Try again shortly." : "The backend is temporarily unavailable. Try again shortly.",
    }, {
      status: deadline.aborted ? 504 : 503, headers: { "Cache-Control": "no-store" },
    });
  }
}

export { relay as GET, relay as POST, relay as PUT, relay as DELETE };
