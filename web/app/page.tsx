import Link from "next/link";
import { Refresh } from "@/components/Refresh";
import { StartRun } from "@/components/StartRun";
import { load } from "@/lib/server";
import type { Bot } from "@/lib/types";

export const dynamic = "force-dynamic";

type Props = { searchParams: Promise<{ new?: string }> };

export default async function Home({ searchParams }: Props) {
  const isNew = (await searchParams).new !== undefined;
  const bots = await load<Bot[]>("/bots");
  const sample = bots.find((bot) => bot.is_sample);
  const own = bots.filter((bot) => !bot.is_sample);

  return (
    <>
      <h1>Find your chatbot’s wrong answers before customers do</h1>
      {!sample && isNew && (
        <section className="demo">
          <p role="status">Adding a sample shop for you to try. This takes a few seconds…</p>
          <Refresh />
        </section>
      )}
      {sample && (
        <section className="demo">
          <div>
            <h2>Try it on a shop bot that gets things wrong</h2>
            <p>
              Fern &amp; Clay’s refund policy says 7 days. Its chatbot has its own ideas. BotGuard
              asks it 12 questions and checks every answer against the shop’s documents.
            </p>
            <p>
              <Link href={`/bots/${sample.id}`}>See its documents and questions</Link>
            </p>
          </div>
          <StartRun botId={sample.id} />
        </section>
      )}
      <section aria-labelledby="bots">
        <h2 id="bots">Your bots</h2>
        {own.length === 0 ? (
          <p>None yet. You need the bot’s web API address and the documents it should follow.</p>
        ) : (
          <ul className="rows">
            {own.map((bot) => (
              <li key={bot.id}>
                <Link href={`/bots/${bot.id}`} className="grow">
                  {bot.name}
                </Link>
                <span className="muted">{new URL(bot.url).host}</span>
              </li>
            ))}
          </ul>
        )}
        <Link href="/bots/new" className="button">
          Add a bot
        </Link>
      </section>
    </>
  );
}
