"""Command-line entry point.

    python -m supportagent "What time does Kestrel close?"
    python -m supportagent --provider llm --json "gift card balance 4417"
    python -m supportagent            # interactive chat
"""

from __future__ import annotations

import argparse
import json

from .agent import SupportAgent


def main() -> None:
    p = argparse.ArgumentParser(description="Northgate Outlets support agent")
    p.add_argument("message", nargs="*", help="message to handle; omit for interactive mode")
    p.add_argument("--provider", choices=["rules", "llm"], default="rules")
    p.add_argument("--json", action="store_true", help="print the full structured response")
    args = p.parse_args()

    agent = SupportAgent.build(args.provider)

    def run(msg: str) -> None:
        r = agent.handle(msg)
        if args.json:
            print(json.dumps(r.to_dict(), indent=2))
        else:
            t = r.triage
            print(f"[{t.category} | {t.sentiment} | {t.route}{' | ' + t.brand if t.brand else ''}]")
            print(r.reply)
            if r.sources:
                print(f"sources: {', '.join(r.sources)}")

    if args.message:
        run(" ".join(args.message))
        return
    print("Northgate Outlets support agent. Ctrl-C to quit.")
    try:
        while True:
            msg = input("\nyou> ").strip()
            if msg:
                run(msg)
    except (KeyboardInterrupt, EOFError):
        print()


if __name__ == "__main__":
    main()
