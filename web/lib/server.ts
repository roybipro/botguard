import "server-only";
import { cookies } from "next/headers";
import { notFound, redirect } from "next/navigation";

export const API_URL = process.env.API_URL ?? "http://localhost:8000";

export const SESSION_COOKIE = "botguard_session";

/** Fetch from the API as the signed-in user, while rendering a page on the server. */
export async function load<T>(path: string): Promise<T> {
  const session = (await cookies()).get(SESSION_COOKIE)?.value;
  const response = await fetch(`${API_URL}${path}`, {
    cache: "no-store",
    headers: session ? { Cookie: `${SESSION_COOKIE}=${session}` } : undefined,
  });
  if (response.status === 401) redirect("/sign-in");
  // 422 here means the id in the page address is not a valid id.
  if (response.status === 404 || response.status === 422) notFound();
  if (!response.ok) throw new Error(`API returned ${response.status} for ${path}`);
  return response.json() as Promise<T>;
}
