"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";
import { send } from "@/lib/browser";
import type { Bot } from "@/lib/types";

export function BotForm() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [added, setAdded] = useState<{ bot: Bot; test_reply: string } | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (name: string) => String(form.get(name) ?? "");
    setError(null);

    let template: unknown;
    try {
      template = JSON.parse(text("request_template"));
    } catch {
      setError("The request body is not valid JSON.");
      return;
    }
    setBusy(true);
    try {
      setAdded(
        await send("POST", "/bots", {
          name: text("name"),
          url: text("url"),
          key: text("key") || null,
          auth_header: text("auth_header"),
          auth_prefix: text("auth_prefix"),
          request_template: template,
          reply_path: text("reply_path"),
          requests_per_minute: Number(text("requests_per_minute")),
          permission_confirmed: form.get("permission") === "on",
          nightly: form.get("nightly") === "on",
        }),
      );
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (added) {
    return (
      <section aria-live="polite">
        <h2>{added.bot.name} answered</h2>
        <blockquote>{added.test_reply}</blockquote>
        <p>If that looks like your bot, upload the documents it should follow.</p>
        <button
          type="button"
          className="primary"
          onClick={() => router.push(`/bots/${added.bot.id}`)}
        >
          Upload documents
        </button>
      </section>
    );
  }

  return (
    <form className="stack" onSubmit={submit}>
      <label>
        Name
        <input name="name" required maxLength={200} autoComplete="off" />
      </label>
      <label>
        Web API address
        <input name="url" type="url" required placeholder="https://shop.example/api/chat" />
      </label>
      <label>
        Key
        <span className="hint">
          Leave empty if the bot needs none. It is encrypted, and never shown again.
        </span>
        <input name="key" type="password" autoComplete="off" />
      </label>

      <details>
        <summary>Request and reply format</summary>
        <div className="stack">
          <label>
            Request body
            <span className="hint">
              JSON, with <code>{"{{question}}"}</code> where the question goes.
            </span>
            <textarea
              name="request_template"
              rows={3}
              spellCheck={false}
              defaultValue='{"message": "{{question}}"}'
            />
          </label>
          <label>
            Where the answer is in the reply
            <span className="hint">
              For example <code>reply</code> or <code>choices.0.message.content</code>.
            </span>
            <input name="reply_path" defaultValue="reply" required />
          </label>
          <label>
            Key header
            <input name="auth_header" defaultValue="Authorization" required />
          </label>
          <label>
            Text before the key
            <input name="auth_prefix" defaultValue="Bearer " />
          </label>
          <label>
            Most questions per minute
            <input
              name="requests_per_minute"
              type="number"
              min={1}
              max={600}
              defaultValue={60}
              required
            />
          </label>
        </div>
      </details>

      <label className="check">
        <input name="permission" type="checkbox" required />I own this bot or have permission to
        test it.
      </label>
      <label className="check">
        <input name="nightly" type="checkbox" defaultChecked />
        Test it every night, once you have approved questions.
      </label>
      {error && (
        <p className="problem" role="alert">
          {error}
        </p>
      )}
      <button type="submit" className="primary" disabled={busy}>
        {busy ? "Sending a test message…" : "Add bot"}
      </button>
    </form>
  );
}
