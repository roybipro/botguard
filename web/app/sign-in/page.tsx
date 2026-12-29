import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { AccountForm } from "@/components/AccountForm";
import { load } from "@/lib/server";
import type { Meta } from "@/lib/types";

export const metadata: Metadata = { title: "Sign in" };

export default async function SignIn() {
  const meta = await load<Meta>("/meta");
  if (!meta.has_accounts) redirect("/sign-up");
  return (
    <>
      <h1>Sign in</h1>
      <AccountForm isNew={false} />
      {meta.sign_up_open && (
        <p className="after-form">
          New here? <Link href="/sign-up">Create an account</Link>
        </p>
      )}
    </>
  );
}
