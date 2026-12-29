"""Turns on Claude checking with your own API key, or turns it off again.

Usage: python3 scripts/use_claude.py          asks for the key, tests it, restarts BotGuard
       python3 scripts/use_claude.py --off    removes the key and goes back to the built-in rules

The key is typed at a hidden prompt, so it is not shown or kept in your shell history. It is saved
only in .env, which git ignores, and only after it has passed its test.
"""

import getpass
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV = ROOT / ".env"


def save(provider: str, key: str) -> None:
    """Set the provider and key in .env and leave every other line as it is."""
    left = {"BOTGUARD_LLM_PROVIDER": provider, "ANTHROPIC_API_KEY": key}
    lines = []
    for line in (ENV if ENV.exists() else ROOT / ".env.example").read_text().splitlines():
        name = line.split("=", 1)[0].strip()
        lines.append(f"{name}={left.pop(name)}" if name in left else line)
    lines += [f"{name}={value}" for name, value in left.items()]
    # Only this user may read the file, from the moment it exists.
    new = ROOT / ".env.new"
    new.unlink(missing_ok=True)
    with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
        file.write("\n".join(lines) + "\n")
    new.replace(ENV)


def compose(*arguments: str, **variables: str) -> bool:
    # Settings exported in the shell would win over .env, so replace them.
    names = ("ANTHROPIC_API_KEY", "BOTGUARD_LLM_PROVIDER")
    kept = {name: value for name, value in os.environ.items() if name not in names}
    command = ["docker", "compose", *arguments]
    return subprocess.run(command, check=False, cwd=ROOT, env=kept | variables).returncode == 0


def main() -> None:
    if sys.argv[1:] == ["--off"]:
        save("offline", "")
        if not compose("up", "-d", "--build", "--wait"):
            sys.exit("The key was removed, but BotGuard did not restart. Is Docker running?")
        print("Claude is off, and the key is no longer in .env.")
        return
    if sys.argv[1:]:
        sys.exit(__doc__)

    print("Create a key at https://platform.claude.com/settings/keys and set a spending limit.")
    print("It is tested with one small paid request, which should cost about a cent or less.")
    key = getpass.getpass("Paste the key (it stays hidden), then press Return: ").strip()
    if not key.startswith("sk-ant-") or key.startswith("sk-ant-admin") or len(key.split()) != 1:
        sys.exit("That is not a normal Claude API key, which starts with sk-ant-. Nothing changed.")

    test = ("run", "--rm", "--no-deps", "--build", "api", "botguard", "check-llm")
    if not compose(*test, ANTHROPIC_API_KEY=key, BOTGUARD_LLM_PROVIDER="anthropic"):
        sys.exit("Nothing was saved or changed.")
    save("anthropic", key)
    if not compose("up", "-d", "--build", "--wait"):
        sys.exit("The key works, but BotGuard did not restart. Run: docker compose up -d --build")
    print("Claude is on. Every check now costs money. To turn it off, run this again with --off.")


if __name__ == "__main__":
    main()
