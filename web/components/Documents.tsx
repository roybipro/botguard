"use client";

import { send } from "@/lib/browser";
import type { BotDocument } from "@/lib/types";
import { useAction } from "@/lib/useAction";

const MAX_BYTES = 10 * 1024 * 1024;
const STATUS = { processing: "Reading…", ready: "Ready", failed: "Failed" };

export function Documents({ botId, documents }: { botId: string; documents: BotDocument[] }) {
  const { run, busy, error } = useAction();

  function upload(files: FileList | null) {
    const chosen = Array.from(files ?? []);
    run(async () => {
      for (const file of chosen) {
        if (file.size > MAX_BYTES) throw new Error(`${file.name} is larger than 10 MB.`);
        const body = new FormData();
        body.append("file", file);
        await send("POST", `/bots/${botId}/documents`, body);
      }
    });
  }

  return (
    <section aria-labelledby="documents">
      <h2 id="documents">Documents</h2>
      {documents.length === 0 ? (
        <p>Upload what the bot should follow, such as a refund policy or price list.</p>
      ) : (
        <ul className="rows">
          {documents.map((document) => (
            <li key={document.id}>
              <span className="grow">
                {document.filename}
                {document.error && <span className="problem">{document.error}</span>}
              </span>
              <span className="muted">{STATUS[document.status]}</span>
              <button
                type="button"
                className="quiet"
                disabled={busy}
                aria-label={`Delete ${document.filename}`}
                onClick={() =>
                  confirm(`Delete ${document.filename}?`) &&
                  run(() => send("DELETE", `/documents/${document.id}`))
                }
              >
                Delete
              </button>
            </li>
          ))}
        </ul>
      )}
      <label className="upload">
        {busy ? "Working…" : "Upload documents"}
        <input
          type="file"
          multiple
          accept=".pdf,.md,.markdown,.txt"
          disabled={busy}
          onChange={(event) => {
            upload(event.target.files);
            event.target.value = "";
          }}
        />
      </label>
      <span className="hint">PDF, Markdown or text, up to 10 MB each</span>
      {error && (
        <p className="problem" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}
