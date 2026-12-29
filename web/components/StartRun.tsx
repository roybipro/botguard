"use client";

import { useRouter } from "next/navigation";
import { send } from "@/lib/browser";
import type { Run } from "@/lib/types";
import { useAction } from "@/lib/useAction";

export function StartRun({ botId, disabled }: { botId: string; disabled?: boolean }) {
  const router = useRouter();
  const { run, busy, error } = useAction();
  return (
    <div>
      <button
        type="button"
        className="primary"
        disabled={busy || disabled}
        onClick={() =>
          run(async () => {
            const started = await send<Run>("POST", `/bots/${botId}/runs`);
            router.push(`/runs/${started.id}`);
          })
        }
      >
        {busy ? "Starting…" : "Run the test"}
      </button>
      {error && (
        <p className="problem" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
