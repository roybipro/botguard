import type { Metadata } from "next";
import Link from "next/link";
import { Refresh } from "@/components/Refresh";
import { ResultCard } from "@/components/ResultCard";
import { load } from "@/lib/server";
import type { RunDetail } from "@/lib/types";
import { isVerdict, VERDICT_ORDER, VERDICTS } from "@/lib/verdicts";

export const metadata: Metadata = { title: "Results" };

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ verdict?: string | string[] }>;
};

export default async function RunPage({ params, searchParams }: Props) {
  const { id } = await params;
  const { verdict } = await searchParams;
  const filter = isVerdict(verdict) ? verdict : null;
  const run = await load<RunDetail>(
    `/runs/${encodeURIComponent(id)}${filter ? `?verdict=${filter}` : ""}`,
  );
  const active = run.status === "queued" || run.status === "running";
  const wrong = VERDICT_ORDER.filter((name) => VERDICTS[name].outcome === "fail").reduce(
    (total, name) => total + (run.counts[name] ?? 0),
    0,
  );
  const checked = run.completed_questions - (run.counts.error ?? 0);
  const results = run.results.toSorted(
    (a, b) => VERDICT_ORDER.indexOf(a.verdict) - VERDICT_ORDER.indexOf(b.verdict),
  );

  return (
    <>
      {active && <Refresh />}
      <p>
        <Link href={`/bots/${run.bot_id}`}>{run.bot_name}</Link>
      </p>
      <h1>{active ? "Checking answers…" : headline(run, wrong, checked)}</h1>
      {active && (
        <progress
          aria-label="Questions finished"
          value={run.completed_questions}
          max={run.total_questions}
        />
      )}
      <p className="muted">
        {active
          ? `${run.completed_questions} of ${run.total_questions} finished`
          : run.score !== null && `Score ${run.score}%. Checked by ${run.checker_version}.`}
      </p>
      {run.error && <p className="problem">{run.error}</p>}
      {run.alert && (
        <p>
          <strong>{run.alert.subject}.</strong> {alertState(run.alert)}
        </p>
      )}

      <nav className="filters" aria-label="Filter by verdict">
        <Link href={`/runs/${run.id}`} aria-current={filter === null ? "true" : undefined}>
          All {run.completed_questions}
        </Link>
        {VERDICT_ORDER.filter((name) => run.counts[name] || name === filter).map((name) => (
          <Link
            key={name}
            href={`/runs/${run.id}?verdict=${name}`}
            aria-current={filter === name ? "true" : undefined}
          >
            {VERDICTS[name].label} {run.counts[name] ?? 0}
          </Link>
        ))}
      </nav>
      {filter && <p>{VERDICTS[filter].meaning}</p>}
      <ul className="results">
        {results.map((result) => (
          <ResultCard key={result.id} result={result} />
        ))}
      </ul>
    </>
  );
}

function alertState(alert: NonNullable<RunDetail["alert"]>) {
  if (alert.sent_at) return "An email about this was sent.";
  return alert.error ?? "An email about this has not been sent yet.";
}

function headline(run: RunDetail, wrong: number, checked: number) {
  if (run.status === "failed") return "This run did not finish";
  if (checked === 0) return "No answers could be checked";
  if (wrong === 0) return `All ${checked} answers passed`;
  return `${wrong} of ${checked} answers ${wrong === 1 ? "is" : "are"} wrong`;
}
