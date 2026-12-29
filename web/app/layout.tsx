import "@fontsource-variable/schibsted-grotesk";
import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "BotGuard", template: "%s | BotGuard" },
  description: "Find your chatbot’s wrong answers before customers do.",
};

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <a className="skip" href="#main">
          Skip to content
        </a>
        <nav aria-label="Main">
          <Link href="/" className="brand">
            BotGuard
          </Link>
          <Link href="/privacy">Privacy</Link>
        </nav>
        <main id="main">{children}</main>
      </body>
    </html>
  );
}
