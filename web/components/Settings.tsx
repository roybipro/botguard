"use client";

import { type FormEvent, useState } from "react";
import { send } from "@/lib/browser";
import type { Account, Meta } from "@/lib/types";
import { useAction } from "@/lib/useAction";

const EMAIL_NOTES: Record<Meta["email"], string> = {
  on: "Sent when a score falls 5 points, a question that passed now fails, or a nightly test cannot finish.",
  test: "This copy of BotGuard sends its emails to a test inbox at localhost:8025, not to you.",
  off: "Email is not set up on this copy of BotGuard, so alerts only show on the results page.",
};

export function Settings({
  account,
  email,
  timezones,
}: {
  account: Account;
  email: Meta["email"];
  timezones: string[];
}) {
  return (
    <>
      <Preferences account={account} email={email} timezones={timezones} />
      <Password />
      <Leave agency={account.agency_name} />
    </>
  );
}

function Preferences({
  account,
  email,
  timezones,
}: {
  account: Account;
  email: Meta["email"];
  timezones: string[];
}) {
  const { run, busy, error } = useAction();
  const [saved, setSaved] = useState(false);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setSaved(false);
    run(async () => {
      await send("PATCH", "/account", {
        agency_name: form.get("agency_name"),
        timezone: form.get("timezone"),
        wants_alerts: form.get("wants_alerts") === "on",
      });
      setSaved(true);
    });
  }

  return (
    <form className="stack" onSubmit={submit}>
      <label>
        Agency name
        <input name="agency_name" required maxLength={200} defaultValue={account.agency_name} />
      </label>
      <label>
        Time zone
        <span className="hint">Nightly tests start after 2 am here.</span>
        <select name="timezone" defaultValue={account.timezone}>
          {timezones.map((zone) => (
            <option key={zone} value={zone}>
              {zone.replaceAll("_", " ")}
            </option>
          ))}
        </select>
      </label>
      <label className="check">
        <input name="wants_alerts" type="checkbox" defaultChecked={account.wants_alerts} />
        <span>
          Email me when a bot gets worse
          <span className="hint">{EMAIL_NOTES[email]}</span>
        </span>
      </label>
      <Problem text={error} />
      <div className="actions">
        <button type="submit" className="primary" disabled={busy}>
          Save settings
        </button>
        <span role="status">{saved && !busy && "Settings saved"}</span>
      </div>
    </form>
  );
}

function Password() {
  const { run, busy, error } = useAction();
  const [saved, setSaved] = useState(false);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const element = event.currentTarget;
    const form = new FormData(element);
    setSaved(false);
    run(async () => {
      await send("PATCH", "/account", {
        current_password: form.get("current_password"),
        new_password: form.get("new_password"),
      });
      element.reset();
      setSaved(true);
    });
  }

  return (
    <section aria-labelledby="password">
      <h2 id="password">Change your password</h2>
      <p>This signs you out everywhere else.</p>
      <form className="stack" onSubmit={submit}>
        <label>
          Current password
          <input
            name="current_password"
            type="password"
            required
            maxLength={200}
            autoComplete="current-password"
          />
        </label>
        <label>
          New password
          <span className="hint">At least 10 characters.</span>
          <input
            name="new_password"
            type="password"
            required
            minLength={10}
            maxLength={200}
            autoComplete="new-password"
          />
        </label>
        <Problem text={error} />
        <div className="actions">
          <button type="submit" disabled={busy}>
            Change password
          </button>
          <span role="status">{saved && !busy && "Password changed"}</span>
        </div>
      </form>
    </section>
  );
}

function Leave({ agency }: { agency: string }) {
  const { run, busy, error } = useAction();

  function remove(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const password = new FormData(event.currentTarget).get("password");
    if (!confirm(`Delete ${agency} with all its bots, documents and results? This is final.`)) {
      return;
    }
    run(async () => {
      await send("POST", "/account/delete", { password });
      window.location.assign("/sign-in");
    });
  }

  return (
    <section aria-labelledby="leave">
      <h2 id="leave">Sign out or leave</h2>
      <button
        type="button"
        disabled={busy}
        onClick={() =>
          run(async () => {
            await send("DELETE", "/session");
            window.location.assign("/sign-in");
          })
        }
      >
        Sign out
      </button>
      <details>
        <summary>Delete this account</summary>
        <form className="stack" onSubmit={remove}>
          <label>
            Password
            <span className="hint">
              Deletes your bots, their documents, questions and results at once.
            </span>
            <input
              name="password"
              type="password"
              required
              maxLength={200}
              autoComplete="current-password"
            />
          </label>
          <button type="submit" disabled={busy}>
            Delete account
          </button>
        </form>
      </details>
      <Problem text={error} />
    </section>
  );
}

function Problem({ text }: { text: string | null }) {
  if (!text) return null;
  return (
    <p className="problem" role="alert">
      {text}
    </p>
  );
}
