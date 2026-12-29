import type { Metadata } from "next";
import { Settings } from "@/components/Settings";
import { load } from "@/lib/server";
import type { Account, Meta } from "@/lib/types";

export const metadata: Metadata = { title: "Settings" };

export default async function SettingsPage() {
  const [account, meta] = await Promise.all([load<Account>("/account"), load<Meta>("/meta")]);
  return (
    <>
      <h1>Settings</h1>
      <p className="muted">Signed in as {account.email}</p>
      <Settings
        account={account}
        email={meta.email}
        timezones={[...new Set([account.timezone, "UTC", ...Intl.supportedValuesOf("timeZone")])]}
      />
    </>
  );
}
