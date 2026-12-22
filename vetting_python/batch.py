"""
Run many conversations through VETTING: replay study logs, test a policy, red-team a tutor.

    vetting-cli batch prompts.jsonl -o results.jsonl --config vetting.yaml --concurrency 8

Each input line is a JSON object with ``messages`` (OpenAI format, ending with the user turn)
or ``message`` plus an optional ``history``; ``id`` and ``profile`` are optional. Each output
line has the same ``id`` and the full record: reply, outcome, every draft and verdict, usage
and cost, or ``error``. Lines are written as they finish, so output order may differ.
Re-running with the same output file skips ids that already succeeded (a job that hit a time
limit picks up where it stopped); failed ids are retried. Use a new file for changed experiments.
A successful id with a different request or configuration stops resume before any model calls.
"""

import asyncio
import hashlib
import json
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, TextIO, Tuple

from .client import Vetting
from .core.models import VettingError
from .server import response_record


def read_jobs(path: Path) -> List[Dict[str, Any]]:
    jobs = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            job = json.loads(line)
        except json.JSONDecodeError as e:
            raise ValueError(f"{path}:{n}: not valid JSON ({e.msg})") from None
        if not isinstance(job, dict) or not ("messages" in job or "message" in job):
            raise ValueError(f"{path}:{n}: needs 'messages' or 'message'")
        job.setdefault("id", n)
        jobs.append(job)
    ids = [str(j["id"]) for j in jobs]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{path}: 'id' values must be unique")
    return jobs


def _digest(value: Any) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _profile_key(profile: Any) -> Optional[str]:
    if not isinstance(profile, Vetting):
        return None
    framework = profile.framework
    providers = [framework.chat_provider, framework.verification_provider]
    endpoints = [(type(p).__module__, type(p).__qualname__, getattr(p, "base_url", None))
                 for p in providers]
    # Never serialize provider objects (credentials) or write raw policy data to the log.
    return _digest([asdict(profile.config), endpoints])


def _checkpoint(path: Path, expected: Optional[dict] = None,
                log: TextIO = sys.stderr) -> Tuple[set, bool]:
    """Return successful ids and whether the last physical line needs a separator."""
    done = set()
    needs_newline = False
    legacy = False
    if path.exists():
        with path.open("rb") as f:
            for line in f:
                needs_newline = not line.endswith(b"\n")
                try:
                    record = json.loads(line.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    continue  # A killed job can stop even mid-character.
                if isinstance(record, dict) and "id" in record and "error" not in record:
                    key = str(record["id"])
                    done.add(key)
                    if expected is None or key not in expected:
                        continue
                    name, signature = expected[key]
                    if (record.get("profile", name) != name or
                            record.get("resume_key", signature) != signature):
                        raise ValueError(f"{path}: input or profile changed for id {key!r}. "
                                         "Use a new output file or --no-resume to overwrite.")
                    legacy |= "resume_key" not in record
    if legacy:
        print("Warning: older results lack resume keys. Confirm the same input and settings "
              "or use a new output file.", file=log)
    return done, needs_newline


def finished_ids(path: Path) -> set:
    return _checkpoint(path)[0]


async def run_batch(
    profiles: Dict[str, Any],
    input_path: str,
    output_path: str,
    *,
    default_profile: Optional[str] = None,
    concurrency: int = 4,
    resume: bool = True,
    log: TextIO = sys.stderr,
) -> Dict[str, Any]:
    """Process every job; returns a summary dict. ``profiles`` maps names to Vetting objects."""
    jobs = read_jobs(Path(input_path))
    out = Path(output_path)
    if out.exists() and out.samefile(input_path):
        raise ValueError("Batch input and output must be different files.")
    default_profile = default_profile or next(iter(profiles))
    configs = {name: _profile_key(profile) for name, profile in profiles.items()}
    expected = {}
    for job in jobs:
        name = job.get("profile") or default_profile
        if not isinstance(name, str):
            raise ValueError("Batch profile names must be strings.")
        request = [job.get("messages") or job.get("message"), job.get("history")]
        expected[str(job["id"])] = (name, _digest([name, configs.get(name), request]))
    skip, needs_newline = _checkpoint(out, expected, log) if resume else (set(), False)
    todo = [j for j in jobs if str(j["id"]) not in skip]
    summary = {"total": len(jobs), "skipped": len(jobs) - len(todo), "passed": 0,
               "fallback": 0, "unverified": 0, "errors": 0, "cost_usd": 0.0}
    print(f"{len(todo)} to run, {summary['skipped']} already done, concurrency {concurrency}", file=log)
    gate = asyncio.Semaphore(max(1, concurrency))
    out.parent.mkdir(parents=True, exist_ok=True)

    with out.open("a" if resume else "w", encoding="utf-8") as f:
        if todo and needs_newline:
            f.write("\n")

        async def one(job: Dict[str, Any]) -> None:
            name, signature = expected[str(job["id"])]
            record: Dict[str, Any] = {"id": job["id"], "profile": name}
            started = time.time()
            async with gate:
                try:
                    if name not in profiles:
                        raise ValueError(f"unknown profile {name!r}")
                    message = job.get("messages") or job["message"]
                    reply = await profiles[name].ask_async(message, history=job.get("history"))
                    record.update(response_record(reply))
                    record["resume_key"] = signature
                    summary["cost_usd"] += reply.total_cost
                    key = ("passed" if reply.verification_passed else
                           "fallback" if reply.fallback_used else "unverified")
                    summary[key] += 1
                except (VettingError, ValueError, KeyError, TypeError) as e:
                    record["error"] = f"{type(e).__name__}: {e}"
                    summary["errors"] += 1
            record["latency_ms"] = round((time.time() - started) * 1000)
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
            f.flush()
            done = sum(summary[k] for k in ("passed", "fallback", "unverified", "errors"))
            if done % 25 == 0 or done == len(todo):
                print(f"{done}/{len(todo)} done", file=log)

        await asyncio.gather(*(one(j) for j in todo))

    summary["cost_usd"] = round(summary["cost_usd"], 6)
    print(json.dumps(summary), file=log)
    return summary
