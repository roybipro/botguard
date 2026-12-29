"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

/** Runs a change, refreshes the page's data, and keeps any error for display. */
export function useAction() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [busy, startTransition] = useTransition();

  function run(action: () => Promise<unknown>) {
    setError(null);
    startTransition(async () => {
      try {
        await action();
      } catch (reason) {
        setError(reason instanceof Error ? reason.message : "Something went wrong.");
      }
      router.refresh();
    });
  }
  return { run, busy, error };
}
