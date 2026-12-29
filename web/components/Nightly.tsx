"use client";

import { send } from "@/lib/browser";
import type { Bot } from "@/lib/types";
import { useAction } from "@/lib/useAction";

export function Nightly({ bot, timezone }: { bot: Bot; timezone: string }) {
  const { run, busy, error } = useAction();
  return (
    <div className="nightly">
      <label className="check">
        <input
          type="checkbox"
          checked={bot.nightly}
          disabled={busy}
          onChange={(event) => {
            const nightly = event.target.checked;
            run(() => send("PATCH", `/bots/${bot.id}`, { nightly }));
          }}
        />
        <span>
          Test it every night after 2 am
          <span className="hint">
            {timezone.replaceAll("_", " ")} time. You get an email if it gets worse.
          </span>
        </span>
      </label>
      {error && (
        <p className="problem" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
