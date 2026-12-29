import type { Metadata } from "next";
import Link from "next/link";
import { DeleteBot } from "@/components/DeleteBot";
import { Documents } from "@/components/Documents";
import { Nightly } from "@/components/Nightly";
import { Questions } from "@/components/Questions";
import { Refresh } from "@/components/Refresh";
import { StartRun } from "@/components/StartRun";
import { load } from "@/lib/server";
import type { Account, Bot, BotDocument, Question, Run } from "@/lib/types";

export const metadata: Metadata = { title: "Bot" };

export default async function BotPage({ params }: { params: Promise<{ id: string }> }) {
  const path = `/bots/${encodeURIComponent((await params).id)}`;
  const [bot, documents, questions, runs, account] = await Promise.all([
    load<Bot>(path),
    load<BotDocument[]>(`${path}/documents`),
    load<Question[]>(`${path}/questions`),
    load<Run[]>(`${path}/runs`),
    load<Account>("/account"),
  ]);
  const approved = questions.filter((question) => question.status === "approved").length;
  const working =
    bot.drafting_status === "working" ||
    documents.some((document) => document.status === "processing");

  return (
    <>
      {working && <Refresh />}
      <h1>{bot.name}</h1>
      <p className="muted">
        {bot.url}
        {bot.has_key && ", with a saved key"}
      </p>
      <Documents botId={bot.id} documents={documents} />
      <Questions
        bot={bot}
        questions={questions}
        canDraft={documents.some((document) => document.status === "ready")}
      />
      <section aria-labelledby="runs">
        <h2 id="runs">Test runs</h2>
        {approved === 0 && <p>Approve at least one question to start a run.</p>}
        <StartRun botId={bot.id} disabled={approved === 0} />
        <Nightly bot={bot} timezone={account.timezone} />
        {runs.length > 0 && (
          <ul className="rows">
            {runs.map((run) => (
              <li key={run.id}>
                <Link href={`/runs/${run.id}`} className="grow">
                  <time dateTime={run.created_at}>
                    {formatTime(run.created_at, account.timezone)}
                  </time>
                </Link>
                {run.night && <span className="muted">Nightly</span>}
                <span className="muted">{run.total_questions} questions</span>
                <span className="score">{run.score === null ? run.status : `${run.score}%`}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
      <DeleteBot bot={bot} />
    </>
  );
}

function formatTime(value: string, timeZone: string) {
  return new Date(value).toLocaleString("en-GB", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone,
  });
}
