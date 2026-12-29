// Passes browser requests on to the API, so the API address is set when the server starts.
import type { NextRequest } from "next/server";
import { API_URL } from "@/lib/server";

const MAX_BODY_BYTES = 11 * 1024 * 1024;

function refuse(status: number, code: string, message: string) {
  return Response.json({ error: { code, message } }, { status });
}

async function forward(request: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  // There is no login yet, so other websites must not be able to use the visitor's browser.
  const origin = request.headers.get("origin");
  if (origin && URL.parse(origin)?.host !== request.headers.get("host")) {
    return refuse(403, "origin_blocked", "This website may not call BotGuard.");
  }
  if (Number(request.headers.get("content-length") ?? 0) > MAX_BODY_BYTES) {
    return refuse(413, "file_too_large", "Files can be up to 10 MB.");
  }

  const path = (await params).path.map(encodeURIComponent).join("/");
  const type = request.headers.get("content-type");
  try {
    const response = await fetch(`${API_URL}/${path}${request.nextUrl.search}`, {
      method: request.method,
      headers: type ? { "Content-Type": type } : undefined,
      body: request.body,
      duplex: "half",
      cache: "no-store",
    } as RequestInit);
    return new Response(response.body, {
      status: response.status,
      headers: { "Content-Type": response.headers.get("content-type") ?? "application/json" },
    });
  } catch {
    return refuse(502, "api_unavailable", "The BotGuard API cannot be reached. Try again soon.");
  }
}

export { forward as DELETE, forward as GET, forward as PATCH, forward as POST };
