"use client";

import { type FormEvent, useState } from "react";
import { send } from "@/lib/browser";

/** The sign-up and sign-in form. Signing up also asks for the agency's name. */
export function AccountForm({ isNew }: { isNew: boolean }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const details = { email: form.get("email"), password: form.get("password") };
    setBusy(true);
    setError(null);
    try {
      if (isNew) {
        await send("POST", "/account", {
          ...details,
          agency_name: form.get("agency_name"),
          timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
        });
      } else {
        await send("POST", "/session", details);
      }
      // A full page load, so nothing shown before signing in is kept.
      window.location.assign(isNew ? "/?new" : "/");
    } catch (reason) {
      setError((reason as Error).message);
      setBusy(false);
    }
  }

  return (
    <form className="stack" onSubmit={submit}>
      {isNew && (
        <label>
          Agency name
          <input name="agency_name" required maxLength={200} autoComplete="organization" />
        </label>
      )}
      <label>
        Email
        <input name="email" type="email" required maxLength={254} autoComplete="email" />
      </label>
      <label>
        Password
        {isNew && <span className="hint">At least 10 characters.</span>}
        <input
          name="password"
          type="password"
          required
          minLength={isNew ? 10 : undefined}
          maxLength={200}
          autoComplete={isNew ? "new-password" : "current-password"}
        />
      </label>
      {error && (
        <p className="problem" role="alert">
          {error}
        </p>
      )}
      <button type="submit" className="primary" disabled={busy}>
        {isNew ? "Create account" : "Sign in"}
      </button>
    </form>
  );
}
