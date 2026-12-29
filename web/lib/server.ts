import "server-only";
import { notFound } from "next/navigation";

export const API_URL = process.env.API_URL ?? "http://localhost:8000";

/** Fetch from the API while rendering a page on the server. */
export async function load<T>(path: string): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, { cache: "no-store" });
  // 422 here means the id in the page address is not a valid id.
  if (response.status === 404 || response.status === 422) notFound();
  if (!response.ok) throw new Error(`API returned ${response.status} for ${path}`);
  return response.json() as Promise<T>;
}
