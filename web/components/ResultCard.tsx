import type { Result } from "@/lib/types";
import { VERDICTS } from "@/lib/verdicts";
import { Correction } from "./Correction";

export function ResultCard({ result }: { result: Result }) {
  const verdict = VERDICTS[result.verdict];
  return (
    <li className={`result ${verdict.outcome}`}>
      <header>
        <h3>{result.question_text}</h3>
        <strong className="verdict" title={verdict.meaning}>
          {verdict.label}
        </strong>
      </header>
      <p className="reason">{result.reason}</p>
      <div className="spread">
        <div>
          <h4>The bot said</h4>
          <p className="answer">{result.bot_answer ?? "No readable answer."}</p>
        </div>
        {result.source_text && (
          <div>
            <h4>
              {result.source_quote
                ? `${result.source_document} says`
                : `Closest text found, in ${result.source_document}`}
            </h4>
            <SourceText text={result.source_text} quote={result.source_quote} />
          </div>
        )}
      </div>
      {result.verdict !== "error" && <Correction result={result} />}
    </li>
  );
}

function SourceText({ text, quote }: { text: string; quote: string | null }) {
  const start = quote ? text.indexOf(quote) : -1;
  if (!quote || start < 0) return <p className="answer">{text}</p>;
  return (
    <p className="answer">
      {text.slice(0, start)}
      <mark>{quote}</mark>
      {text.slice(start + quote.length)}
    </p>
  );
}
