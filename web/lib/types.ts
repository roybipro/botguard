// Mirrors backend/botguard/schemas.py. Change both together.

export type Verdict =
  "supported" | "contradicted" | "not_found" | "correct_refusal" | "wrong_refusal" | "error";

export type Account = {
  email: string;
  agency_name: string;
  timezone: string;
  wants_alerts: boolean;
};

export type Bot = {
  id: string;
  name: string;
  url: string;
  has_key: boolean;
  requests_per_minute: number;
  is_sample: boolean;
  nightly: boolean;
  drafting_status: "idle" | "working" | "failed";
  drafting_error: string | null;
};

export type BotDocument = {
  id: string;
  filename: string;
  size_bytes: number;
  status: "processing" | "ready" | "failed";
  error: string | null;
};

export type Question = {
  id: string;
  text: string;
  expected_answer: string;
  answerable: boolean;
  source_document: string | null;
  source_text: string | null;
  status: "draft" | "approved" | "rejected";
};

export type Run = {
  id: string;
  bot_id: string;
  status: "queued" | "running" | "completed" | "failed";
  score: number | null;
  total_questions: number;
  checker_version: string;
  error: string | null;
  night: string | null;
  created_at: string;
};

export type Result = {
  id: string;
  question_text: string;
  expected_answer: string;
  bot_answer: string | null;
  verdict: Verdict;
  reason: string;
  source_document: string | null;
  source_text: string | null;
  source_quote: string | null;
  confidence: number | null;
  response_ms: number | null;
  feedback: { correct_verdict: Verdict; note: string } | null;
};

export type RunDetail = Run & {
  bot_name: string;
  alert: { subject: string; sent_at: string | null; error: string | null } | null;
  completed_questions: number;
  counts: Partial<Record<Verdict, number>>;
  results: Result[];
};

export type Meta = {
  llm_provider: "offline" | "anthropic";
  llm_model: string | null;
  email: "off" | "test" | "on";
  has_accounts: boolean;
  sign_up_open: boolean;
};
