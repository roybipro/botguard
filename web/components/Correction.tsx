"use client";

import { useState } from "react";
import { send } from "@/lib/browser";
import type { Result, Verdict } from "@/lib/types";
import { useAction } from "@/lib/useAction";
import { VERDICT_ORDER, VERDICTS } from "@/lib/verdicts";

export function Correction({ result }: { result: Result }) {
  const [open, setOpen] = useState(false);
  const { run, busy, error } = useAction();
  const saved = result.feedback;
  const options = VERDICT_ORDER.filter((verdict) => verdict !== result.verdict);

  if (!open) {
    return (
      <p className="correction">
        {saved && <>You marked this as {VERDICTS[saved.correct_verdict].label.toLowerCase()}. </>}
        <button type="button" className="quiet" onClick={() => setOpen(true)}>
          {saved ? "Change" : "This verdict is wrong"}
        </button>
      </p>
    );
  }
  return (
    <form
      className="inline correction"
      onSubmit={(event) => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        run(async () => {
          await send("POST", `/results/${result.id}/feedback`, {
            correct_verdict: form.get("verdict") as Verdict,
            note: form.get("note"),
          });
          setOpen(false);
        });
      }}
    >
      <label>
        It should be
        <select name="verdict" defaultValue={saved?.correct_verdict ?? options[0]}>
          {options.map((verdict) => (
            <option key={verdict} value={verdict}>
              {VERDICTS[verdict].label}
            </option>
          ))}
        </select>
      </label>
      <label className="grow">
        Why (optional)
        <input name="note" maxLength={2000} defaultValue={saved?.note} />
      </label>
      <button type="submit" disabled={busy}>
        Save correction
      </button>
      <button type="button" className="quiet" onClick={() => setOpen(false)}>
        Cancel
      </button>
      {error && (
        <p className="problem" role="alert">
          {error}
        </p>
      )}
    </form>
  );
}
