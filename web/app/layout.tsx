import "@fontsource-variable/schibsted-grotesk";
import type { Metadata } from "next";
import { cookies } from "next/headers";
import Link from "next/link";
import type { ReactNode } from "react";
import { SESSION_COOKIE } from "@/lib/server";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "BotGuard", template: "%s | BotGuard" },
  description: "Find your chatbot’s wrong answers before customers do.",
};

export default async function Layout({ children }: { children: ReactNode }) {
  const signedIn = (await cookies()).has(SESSION_COOKIE);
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
          <span className="links">
            <Link href="/privacy">Privacy</Link>
            {signedIn ? (
              <Link href="/settings">Settings</Link>
            ) : (
              <Link href="/sign-in">Sign in</Link>
            )}
          </span>
        </nav>
        <main id="main">{children}</main>
      </body>
    </html>
  );
}
