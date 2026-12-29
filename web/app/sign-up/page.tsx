import type { Metadata } from "next";
import Link from "next/link";
import { AccountForm } from "@/components/AccountForm";
import { load } from "@/lib/server";
import type { Meta } from "@/lib/types";

export const metadata: Metadata = { title: "Create an account" };

export default async function SignUp() {
  const meta = await load<Meta>("/meta");
  if (!meta.sign_up_open) {
    return (
      <>
        <h1>New accounts are closed</h1>
        <p>
          The owner of this BotGuard is not taking new accounts. If you have one,{" "}
          <Link href="/sign-in">sign in</Link>.
        </p>
      </>
    );
  }
  return (
    <>
      <h1>Find your chatbot’s wrong answers before customers do</h1>
      <p>
        Create an account to see a sample shop bot get things wrong, then test your own.
        {!meta.has_accounts &&
          " This is the first account here, so it also gets any bots added before accounts existed."}
      </p>
      <AccountForm isNew />
      {meta.has_accounts && (
        <p className="after-form">
          Already have an account? <Link href="/sign-in">Sign in</Link>
        </p>
      )}
    </>
  );
}
