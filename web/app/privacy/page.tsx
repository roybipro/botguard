import type { Metadata } from "next";
import { load } from "@/lib/server";
import type { Meta } from "@/lib/types";

export const metadata: Metadata = { title: "Privacy" };
export const dynamic = "force-dynamic";

export default async function Privacy() {
  const meta = await load<Meta>("/meta");
  return (
    <>
      <h1>What happens to your data</h1>
      <h2>Text sent to an AI provider</h2>
      {meta.llm_provider === "offline" ? (
        <p>
          None. This copy of BotGuard uses its built-in rules, so documents, questions and answers
          stay on the computer it runs on.
        </p>
      ) : (
        <p>
          This copy of BotGuard uses Anthropic’s Claude API ({meta.llm_model}). To draft questions,
          it sends passages from your documents. To check an answer, it sends the question, the
          expected answer, the bot’s answer and the passages it is compared with. Bot keys and
          addresses are never sent to it.
        </p>
      )}
      <h2>Your account</h2>
      <p>
        BotGuard keeps your email address to sign you in and send alerts. Your password is saved
        only in a form that cannot be turned back into the password. One cookie keeps you signed in,
        and there are no tracking cookies. You can delete your account in Settings.
      </p>
      <h2>Bot keys</h2>
      <p>
        Keys are encrypted before they are saved. They are sent only to the bot they belong to, and
        are never shown again or written to logs.
      </p>
      <h2>Documents and results</h2>
      <p>
        BotGuard keeps the text of your documents, not the uploaded files. Deleting a bot removes
        its documents, questions, runs and results from the database at once.
      </p>
      <h2>Your bot</h2>
      <p>
        Test questions are sent to the address you enter, at no more than the rate you choose.
        BotGuard does not call private or internal network addresses.
      </p>
    </>
  );
}
