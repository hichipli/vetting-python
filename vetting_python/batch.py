"""
Run many conversations through VETTING: replay study logs, test a policy, red-team a tutor.

    vetting-cli batch prompts.jsonl -o results.jsonl --config vetting.yaml --concurrency 8

Each input line is a JSON object with ``messages`` (OpenAI format, ending with the user turn)
or ``message`` plus an optional ``history``; ``id`` and ``profile`` are optional. Each output
line has the same ``id`` and the full record: reply, outcome, every draft and verdict, usage
and cost, or ``error``. Lines are written as they finish, so output order may differ.
Re-running with the same output file skips ids that already succeeded (a job that hit a time
limit picks up where it stopped); failed ids are retried.
"""

import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, TextIO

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


def finished_ids(path: Path) -> set:
    if not path.exists():
        return set()
    done = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue  # a line cut off by a killed job
        if "error" not in record:
            done.add(str(record.get("id")))
    return done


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
    skip = finished_ids(out) if resume else set()
    if not resume:
        out.write_text("", encoding="utf-8")
    todo = [j for j in jobs if str(j["id"]) not in skip]
    default_profile = default_profile or next(iter(profiles))
    summary = {"total": len(jobs), "skipped": len(jobs) - len(todo), "passed": 0,
               "fallback": 0, "unverified": 0, "errors": 0, "cost_usd": 0.0}
    print(f"{len(todo)} to run, {summary['skipped']} already done, concurrency {concurrency}", file=log)
    gate = asyncio.Semaphore(max(1, concurrency))
    out.parent.mkdir(parents=True, exist_ok=True)

    with out.open("a", encoding="utf-8") as f:
        async def one(job: Dict[str, Any]) -> None:
            name = job.get("profile") or default_profile
            record: Dict[str, Any] = {"id": job["id"], "profile": name}
            started = time.time()
            async with gate:
                try:
                    if name not in profiles:
                        raise ValueError(f"unknown profile {name!r}")
                    message = job.get("messages") or job["message"]
                    reply = await profiles[name].ask_async(message, history=job.get("history"))
                    record.update(response_record(reply))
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
