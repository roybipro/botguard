"use client";

import { useRouter } from "next/navigation";
import { send } from "@/lib/browser";
import type { Bot } from "@/lib/types";
import { useAction } from "@/lib/useAction";

export function DeleteBot({ bot }: { bot: Bot }) {
  const router = useRouter();
  const { run, busy, error } = useAction();
  return (
    <p>
      <button
        type="button"
        className="quiet"
        disabled={busy}
        onClick={() =>
          confirm(`Delete ${bot.name} with its documents, questions and results?`) &&
          run(async () => {
            await send("DELETE", `/bots/${bot.id}`);
            router.push("/");
          })
        }
      >
        Delete this bot
      </button>
      {error && <span className="problem">{error}</span>}
    </p>
  );
}
