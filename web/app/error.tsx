"use client";

export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <>
      <h1>BotGuard’s API is not answering</h1>
      <p>Check that the api service is running, then try again.</p>
      <button type="button" className="primary" onClick={reset}>
        Try again
      </button>
    </>
  );
}
