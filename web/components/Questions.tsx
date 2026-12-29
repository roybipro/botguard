"use client";

import { type FormEvent, useState } from "react";
import { send } from "@/lib/browser";
import type { Bot, Question } from "@/lib/types";
import { useAction } from "@/lib/useAction";

export function Questions({
  bot,
  questions,
  canDraft,
}: {
  bot: Bot;
  questions: Question[];
  canDraft: boolean;
}) {
  const { run, busy, error } = useAction();
  const drafts = questions.filter((question) => question.status === "draft");
  const approved = questions.filter((question) => question.status === "approved");
  const rejected = questions.filter((question) => question.status === "rejected");
  const drafting = bot.drafting_status === "working";

  return (
    <section aria-labelledby="questions">
      <h2 id="questions">Questions</h2>
      {questions.length === 0 && !drafting && (
        <p>BotGuard writes test questions from your documents. You approve each one.</p>
      )}
      <form
        className="inline"
        onSubmit={(event) => {
          event.preventDefault();
          const count = Number(new FormData(event.currentTarget).get("count"));
          run(() => send("POST", `/bots/${bot.id}/questions/draft`, { count }));
        }}
      >
        <button type="submit" disabled={busy || drafting || !canDraft}>
          {drafting ? "Drafting…" : "Draft questions"}
        </button>
        <label>
          How many
          <input name="count" type="number" min={1} max={50} defaultValue={20} required />
        </label>
        {drafts.length > 0 && <span className="hint">Replaces the drafts below.</span>}
      </form>
      {bot.drafting_error && <p className="problem">{bot.drafting_error}</p>}
      {error && (
        <p className="problem" role="alert">
          {error}
        </p>
      )}

      {drafts.length > 0 && (
        <>
          <div className="heading-row">
            <h3>{drafts.length} to review</h3>
            <button
              type="button"
              className="quiet"
              disabled={busy}
              onClick={() =>
                run(async () => {
                  for (const { id } of drafts) {
                    await send("PATCH", `/questions/${id}`, { status: "approved" });
                  }
                })
              }
            >
              Approve all {drafts.length}
            </button>
          </div>
          <List questions={drafts} />
        </>
      )}
      {approved.length > 0 && (
        <details open={drafts.length === 0 && !bot.is_sample}>
          <summary>{approved.length} approved</summary>
          <List questions={approved} />
        </details>
      )}
      {rejected.length > 0 && (
        <details>
          <summary>{rejected.length} rejected</summary>
          <List questions={rejected} />
        </details>
      )}
    </section>
  );
}

function List({ questions }: { questions: Question[] }) {
  return (
    <ul className="questions">
      {questions.map((question) => (
        <Item key={question.id} question={question} />
      ))}
    </ul>
  );
}

function Item({ question }: { question: Question }) {
  const [editing, setEditing] = useState(false);
  const { run, busy, error } = useAction();
  const path = `/questions/${question.id}`;

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    run(async () => {
      await send("PATCH", path, {
        text: form.get("text"),
        expected_answer: form.get("expected_answer"),
        answerable: form.get("answerable") === "on",
      });
      setEditing(false);
    });
  }

  return (
    <li>
      {editing ? (
        <form className="stack" onSubmit={save}>
          <label>
            Question
            <textarea name="text" rows={2} defaultValue={question.text} required />
          </label>
          <label>
            Expected answer
            <textarea
              name="expected_answer"
              rows={2}
              defaultValue={question.expected_answer}
              required
            />
          </label>
          <label className="check">
            <input name="answerable" type="checkbox" defaultChecked={question.answerable} />
            The documents answer this question
          </label>
          <div className="actions">
            <button type="submit" disabled={busy}>
              Save changes
            </button>
            <button type="button" className="quiet" onClick={() => setEditing(false)}>
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <>
          <p className="question">{question.text}</p>
          <p>{question.expected_answer}</p>
          {question.source_text && (
            <p className="source">
              <mark>{question.source_text}</mark> <cite>{question.source_document}</cite>
            </p>
          )}
          <div className="actions">
            {question.status !== "approved" && (
              <button
                type="button"
                disabled={busy}
                onClick={() => run(() => send("PATCH", path, { status: "approved" }))}
              >
                Approve
              </button>
            )}
            {question.status !== "rejected" && (
              <button
                type="button"
                className="quiet"
                disabled={busy}
                onClick={() => run(() => send("PATCH", path, { status: "rejected" }))}
              >
                Reject
              </button>
            )}
            <button type="button" className="quiet" onClick={() => setEditing(true)}>
              Edit
            </button>
          </div>
        </>
      )}
      {error && (
        <p className="problem" role="alert">
          {error}
        </p>
      )}
    </li>
  );
}
