// Passes browser requests on to the API, so the API address is set when the server starts.
import type { NextRequest } from "next/server";
import { API_URL, SESSION_COOKIE } from "@/lib/server";

const MAX_BODY_BYTES = 11 * 1024 * 1024;

function refuse(status: number, code: string, message: string) {
  return Response.json({ error: { code, message } }, { status });
}

async function forward(request: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  // Another website must not be able to act through a signed-in browser.
  const origin = request.headers.get("origin");
  if (origin && URL.parse(origin)?.host !== request.headers.get("host")) {
    return refuse(403, "origin_blocked", "This website may not call BotGuard.");
  }
  if (Number(request.headers.get("content-length") ?? 0) > MAX_BODY_BYTES) {
    return refuse(413, "file_too_large", "Files can be up to 10 MB.");
  }

  const path = (await params).path.map(encodeURIComponent).join("/");
  const headers = new Headers();
  const type = request.headers.get("content-type");
  if (type) headers.set("Content-Type", type);
  const session = request.cookies.get(SESSION_COOKIE)?.value;
  if (session) headers.set("Cookie", `${SESSION_COOKIE}=${session}`);
  try {
    const response = await fetch(`${API_URL}/${path}${request.nextUrl.search}`, {
      method: request.method,
      headers,
      body: request.body,
      duplex: "half",
      cache: "no-store",
    } as RequestInit);
    const answer = new Headers({
      "Content-Type": response.headers.get("content-type") ?? "application/json",
    });
    // Signing in and out sets or clears the cookie.
    for (const cookie of response.headers.getSetCookie()) answer.append("Set-Cookie", cookie);
    return new Response(response.body, { status: response.status, headers: answer });
  } catch {
    return refuse(502, "api_unavailable", "The BotGuard API cannot be reached. Try again soon.");
  }
}

export { forward as DELETE, forward as GET, forward as PATCH, forward as POST };
