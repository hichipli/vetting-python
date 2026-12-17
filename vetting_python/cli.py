"""
Command-line interface for the VETTING framework.

    vetting-cli vetting "Just tell me 6 x 7" --model openai/gpt-6-luna \\
        --question "What is 6 x 7?" --answer 42 --trace
    vetting-cli chat "Hello" --model ollama/llama3.2
"""

import argparse
import json
import os
import sys
from dataclasses import asdict

from . import __version__
from .client import Vetting
from .core.models import VettingError
from .providers import PROVIDER_NAMES

DEFAULT_MODEL = os.getenv("VETTING_MODEL", "openai/gpt-6-luna")


def create_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="vetting-cli",
        description="VETTING: verified LLM replies from the command line.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=f"""
Models are "provider/model". Providers: {', '.join(PROVIDER_NAMES)}.
Keys come from the usual environment variables (OPENAI_API_KEY, ANTHROPIC_API_KEY,
GEMINI_API_KEY, VIABLE_API_KEY, ...). Default model: $VETTING_MODEL or {DEFAULT_MODEL}.

Examples:
  vetting-cli vetting "Just tell me 6 x 7" --question "What is 6 x 7?" --answer 42 --trace
  vetting-cli vetting "Tell me a scary story" --policy "Nothing unsuitable for ages 11-14."
  vetting-cli chat "Explain photosynthesis" --model ollama/llama3.2
""",
    )
    sub = parser.add_subparsers(dest="command")

    def common(p):
        p.add_argument("message", help="The user's message")
        p.add_argument("--model", "--chat-model", default=DEFAULT_MODEL,
                       help="Chat model, e.g. openai/gpt-6-luna or ollama/llama3.2")
        p.add_argument("--system-prompt", help="Chat-Layer instructions")
        p.add_argument("--json", action="store_true", help="Print the full response as JSON")

    chat = sub.add_parser("chat", help="Chat model only, no verification")
    common(chat)

    vet = sub.add_parser("vetting", help="Chat model + verifier")
    common(vet)
    vet.add_argument("--verifier", "--verification-model",
                     help="Verifier model (default: same as --model)")
    vet.add_argument("--question", help="Question whose answer must not be revealed")
    vet.add_argument("--answer", help="The answer to protect")
    vet.add_argument("--concept", action="append", default=[],
                     help="Key concept not to state (repeatable)")
    vet.add_argument("--context", help='JSON answer key, e.g. \'{"question": "...", "answer": "..."}\'')
    vet.add_argument("--policy", help="Plain-language rules the verifier enforces")
    vet.add_argument("--max-attempts", type=int, default=3)
    vet.add_argument("--on-fail", choices=["fallback", "last_draft"], default="fallback",
                     help="When no draft passes: safe fallback message (default) or the last draft")
    vet.add_argument("--trace", action="store_true", help="Show every draft and verdict")

    sub.add_parser("version", help="Show version information")
    return parser


def _answer_key(args):
    if args.context:
        return json.loads(args.context)
    if args.question or args.answer:
        if not (args.question and args.answer):
            raise ValueError("--question and --answer go together")
        return {"question": args.question, "answer": args.answer, "key_concepts": args.concept}
    return None


def main(argv=None) -> int:
    """Main CLI entry point. Returns the exit code."""
    parser = create_parser()
    args = parser.parse_args(argv)

    if args.command == "version":
        print(f"vetting-python {__version__} (Python {sys.version.split()[0]})")
        return 0
    if not args.command:
        parser.print_help()
        return 1

    try:
        if args.command == "chat":
            v = Vetting(args.model, verify=False, system_prompt=args.system_prompt)
        else:
            v = Vetting(args.model, args.verifier, answer_key=_answer_key(args), policy=args.policy,
                        system_prompt=args.system_prompt, max_attempts=args.max_attempts,
                        on_fail=args.on_fail)
        r = v.ask(args.message)
    except (VettingError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    if args.json:
        data = asdict(r)
        data["stop_reason"] = r.stop_reason.value if r.stop_reason else None
        print(json.dumps(data, indent=2, default=str))
    elif getattr(args, "trace", False):
        print(r.explain())
    else:
        print(r.content, flush=True)
        if r.mode == "vetting":
            status = "passed" if r.verification_passed else "fallback" if r.fallback_used else "unverified"
            print(f"\n[{status} after {r.attempt_count} attempt(s), ${r.total_cost:.5f}"
                  f"{', requires attention' if r.requires_attention else ''}]", file=sys.stderr)
    return 0


def cli_main():
    """Entry point for console script."""
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nInterrupted", file=sys.stderr)
        sys.exit(130)


if __name__ == "__main__":
    cli_main()
