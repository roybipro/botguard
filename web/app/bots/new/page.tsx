import type { Metadata } from "next";
import { BotForm } from "@/components/BotForm";

export const metadata: Metadata = { title: "Add a bot" };

export default function NewBot() {
  return (
    <>
      <h1>Add a bot</h1>
      <p>BotGuard sends one test message, and saves the bot only if it can read the reply.</p>
      <BotForm />
    </>
  );
}
