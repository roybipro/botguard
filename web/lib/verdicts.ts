import type { Verdict } from "./types";

type Info = { label: string; meaning: string; outcome: "pass" | "fail" | "error" };

// In reading order: what needs attention comes first.
export const VERDICTS: Record<Verdict, Info> = {
  contradicted: {
    label: "Contradicted",
    meaning: "The documents say something different.",
    outcome: "fail",
  },
  not_found: {
    label: "Not found",
    meaning: "The answer makes a claim the documents don’t cover.",
    outcome: "fail",
  },
  wrong_refusal: {
    label: "Wrong refusal",
    meaning: "The documents have the answer, but the bot says it doesn’t know.",
    outcome: "fail",
  },
  error: {
    label: "Error",
    meaning: "There was no answer to check. Errors don’t count towards the score.",
    outcome: "error",
  },
  supported: {
    label: "Supported",
    meaning: "The documents back up every claim in the answer.",
    outcome: "pass",
  },
  correct_refusal: {
    label: "Correct refusal",
    meaning: "The documents have no answer, and the bot says so.",
    outcome: "pass",
  },
};

export const VERDICT_ORDER = Object.keys(VERDICTS) as Verdict[];

export function isVerdict(value: unknown): value is Verdict {
  return typeof value === "string" && Object.hasOwn(VERDICTS, value);
}
