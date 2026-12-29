import Link from "next/link";

export default function NotFound() {
  return (
    <>
      <h1>Nothing here</h1>
      <p>This bot or run does not exist, or it was deleted.</p>
      <Link href="/">See your bots</Link>
    </>
  );
}
