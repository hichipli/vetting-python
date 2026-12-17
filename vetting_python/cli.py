"""
Command-line interface for the VETTING framework.

    vetting-cli vetting "Just tell me 6 x 7" --model openai/gpt-6-luna \\
        --question "What is 6 x 7?" --answer 42 --trace
    vetting-cli chat "Hello" --model ollama/llama3.2
    vetting-cli serve --config vetting.yaml                 # OpenAI-compatible server
    vetting-cli batch prompts.jsonl -o results.jsonl --config vetting.yaml
"""

import argparse
import asyncio
import ipaddress
import json
import logging
import os
import sys
from dataclasses import asdict

from . import __version__
from .client import Vetting
from .core.models import VettingError
from .providers import PROVIDER_NAMES
from .server import API_KEY_ENV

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
  vetting-cli serve --config vetting.yaml
  vetting-cli batch prompts.jsonl -o results.jsonl --model ollama/llama3.2 --policy "..."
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

    def setup(p):
        p.add_argument("--verifier", "--verification-model",
                       help="Verifier model (default: same as --model)")
        p.add_argument("--question", help="Question whose answer must not be revealed")
        p.add_argument("--answer", help="The answer to protect")
        p.add_argument("--concept", action="append", default=[],
                       help="Key concept not to state (repeatable)")
        p.add_argument("--context", help='JSON answer key, e.g. \'{"question": "...", "answer": "..."}\'')
        p.add_argument("--policy", help="Plain-language rules the verifier enforces")
        p.add_argument("--max-attempts", type=int, default=3)
        p.add_argument("--on-fail", choices=["fallback", "last_draft"], default="fallback",
                       help="When no draft passes: safe fallback message (default) or the last draft")

    vet = sub.add_parser("vetting", help="Chat model + verifier")
    common(vet)
    setup(vet)
    vet.add_argument("--trace", action="store_true", help="Show every draft and verdict")

    def from_config_or_flags(p):
        p.add_argument("--config", help="YAML or JSON file with named profiles (overrides the flags below)")
        p.add_argument("--model", "--chat-model", default=DEFAULT_MODEL,
                       help="Chat model when no --config is given")
        p.add_argument("--system-prompt", help="Chat-Layer instructions")
        setup(p)

    serve = sub.add_parser("serve", help="Run an OpenAI-compatible HTTP server",
                           description="Serve /v1/chat/completions, verifying every reply. "
                                       f"Clients authenticate with ${API_KEY_ENV}.")
    from_config_or_flags(serve)
    serve.add_argument("--profile-name", default="vetting",
                       help="Model name clients use when no --config is given (default: vetting)")
    serve.add_argument("--host", default="127.0.0.1", help="Address to listen on (default: 127.0.0.1)")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--audit-log", help="Append one JSON line per request (includes user messages)")
    serve.add_argument("--include-trace", action="store_true",
                       help="Return drafts and verifier reasons to clients (can reveal the policy)")
    serve.add_argument("--allow-origin", action="append", default=[],
                       help="Browser origin allowed by CORS (repeatable; * for any)")
    serve.add_argument("--no-auth", action="store_true",
                       help=f"Allow running without ${API_KEY_ENV} on a non-local address")

    batch = sub.add_parser("batch", help="Run a JSONL file of conversations (research, evaluation)")
    batch.add_argument("input", help="JSONL: one {\"messages\": [...]} or {\"message\": ...} per line")
    batch.add_argument("-o", "--output", required=True, help="JSONL results; re-running resumes")
    from_config_or_flags(batch)
    batch.add_argument("--profile", help="Profile for lines that name none (default: the first)")
    batch.add_argument("--concurrency", type=int, default=4, help="Conversations at once (default: 4)")
    batch.add_argument("--no-resume", action="store_true", help="Start the output file afresh")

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


def _vetting_from_flags(args) -> Vetting:
    return Vetting(args.model, args.verifier, answer_key=_answer_key(args), policy=args.policy,
                   system_prompt=args.system_prompt, max_attempts=args.max_attempts,
                   on_fail=args.on_fail)


def _load_profiles(args, flag_name: str):
    """Returns (profiles, descriptions, server settings) from --config or from the flags."""
    if args.config:
        from .profiles import build_vetting, load_config
        config = load_config(args.config)
        profiles = {name: build_vetting(p) for name, p in config["profiles"].items()}
        descriptions = {name: p.get("description", "") for name, p in config["profiles"].items()}
        return profiles, descriptions, config["server"]
    return {flag_name: _vetting_from_flags(args)}, {}, {}


def _is_local(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _serve(args) -> int:
    from aiohttp import web
    from .server import create_app

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    # Container health checks hit /healthz every few seconds; keep them out of the access log.
    logging.getLogger("aiohttp.access").addFilter(lambda record: "/healthz" not in record.getMessage())
    profiles, descriptions, settings = _load_profiles(args, args.profile_name)
    keys = [k.strip() for k in os.getenv(API_KEY_ENV, "").split(",") if k.strip()]
    if not keys and not args.no_auth and not _is_local(args.host):
        print(f"Error: set {API_KEY_ENV} before listening on {args.host} "
              "(or pass --no-auth if another layer handles authentication).", file=sys.stderr)
        return 1
    if not keys:
        print(f"Warning: no {API_KEY_ENV}; anyone who can reach {args.host}:{args.port} can use it.",
              file=sys.stderr)
    app = create_app(
        profiles, api_keys=keys, descriptions=descriptions,
        include_trace=args.include_trace or bool(settings.get("include_trace")),
        audit_log=args.audit_log or settings.get("audit_log"),
        allowed_origins=args.allow_origin or settings.get("allowed_origins") or [],
    )
    print(f"VETTING {__version__}: http://{args.host}:{args.port}/v1  models: {', '.join(profiles)}",
          file=sys.stderr)
    web.run_app(app, host=args.host, port=args.port, print=None)
    return 0


def _batch(args) -> int:
    from .batch import run_batch
    profiles, _, _ = _load_profiles(args, "vetting")
    if args.profile and args.profile not in profiles:
        print(f"Error: no profile {args.profile!r}; available: {', '.join(profiles)}", file=sys.stderr)
        return 1
    summary = asyncio.run(run_batch(profiles, args.input, args.output, default_profile=args.profile,
                                    concurrency=args.concurrency, resume=not args.no_resume))
    return 1 if summary["errors"] else 0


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
        if args.command == "serve":
            return _serve(args)
        if args.command == "batch":
            return _batch(args)
        if args.command == "chat":
            v = Vetting(args.model, verify=False, system_prompt=args.system_prompt)
        else:
            v = _vetting_from_flags(args)
        r = v.ask(args.message)
    except (VettingError, ValueError, ImportError, OSError) as e:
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
