"""
OpenAI-compatible HTTP server: every reply is verified before it leaves.

    vetting-cli serve --config vetting.yaml                       # each profile is a "model"
    vetting-cli serve --model ollama/llama3.2 --policy "..."      # one profile, no file

Any OpenAI client (the openai SDK, Open WebUI, LibreChat, curl) can use it: point the base
URL at http://host:8000/v1, use VETTING_SERVER_API_KEY as the key and a profile name as the
model.

Endpoints: POST /v1/chat/completions (``stream`` supported), GET /v1/models, GET /healthz.
Responses add ``vetting_info`` and ``safety_signals`` like the VIABLE API. Verifier reasons
and rejected drafts can reveal the policy, so they are returned only with ``include_trace``.
"""

import asyncio
import hmac
import json
import logging
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from aiohttp import web

from .core.models import ProviderError, VettingResponse

logger = logging.getLogger("vetting_python.server")

API_KEY_ENV = "VETTING_SERVER_API_KEY"
KEEPALIVE_SECONDS = 10  # SSE comments while verifying, so proxies do not time out
_ROLES = {"system": "system", "developer": "system", "user": "user", "assistant": "assistant"}


class RequestError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def create_app(
    profiles: Dict[str, Any],
    *,
    api_keys: Sequence[str] = (),
    descriptions: Optional[Dict[str, str]] = None,
    include_trace: bool = False,
    audit_log: Optional[str] = None,
    allowed_origins: Sequence[str] = (),
) -> web.Application:
    """
    Build the aiohttp application.

    Args:
        profiles: profile name -> Vetting object.
        api_keys: accepted bearer tokens; empty means no authentication.
        descriptions: profile name -> text shown by /v1/models.
        include_trace: return drafts and verifier reasons in ``vetting_info.attempts``.
        audit_log: JSONL file that gets one record per request (contains user messages).
        allowed_origins: browser origins allowed by CORS (``*`` for any).
    """
    if not profiles:
        raise ValueError("at least one profile is required")
    app = web.Application(client_max_size=2 * 1024 ** 2,
                          middlewares=[_middleware(list(api_keys), list(allowed_origins))])
    app["profiles"] = profiles
    app["descriptions"] = descriptions or {}
    app["include_trace"] = include_trace
    app["audit_log"] = Path(audit_log) if audit_log else None
    app["audit_lock"] = asyncio.Lock()
    app.router.add_get("/healthz", _healthz)
    app.router.add_get("/v1/models", _models)
    app.router.add_post("/v1/chat/completions", _chat_completions)
    return app


def _middleware(api_keys: List[str], allowed_origins: List[str]):
    @web.middleware
    async def middleware(request: web.Request, handler):
        request_id = uuid.uuid4().hex[:16]
        request["request_id"] = request_id
        origin = request.headers.get("Origin")
        cors = bool(origin) and ("*" in allowed_origins or origin in allowed_origins)
        request["extra_headers"] = {"X-Request-ID": request_id}
        if cors:
            request["extra_headers"].update({
                "Access-Control-Allow-Origin": origin,
                "Access-Control-Allow-Headers": "Authorization, Content-Type",
                "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                "Vary": "Origin",
            })
        try:
            if request.method == "OPTIONS":
                response = web.Response(status=204 if cors else 403)
            else:
                if api_keys and request.path != "/healthz" and not _authorized(request, api_keys):
                    raise RequestError(401, "invalid_api_key", "Missing or invalid API key.")
                response = await handler(request)
        except RequestError as e:
            response = _error(e.status, e.code, e.message)
        except web.HTTPException as e:  # unknown path, wrong method
            response = _error(e.status, e.reason.lower().replace(" ", "_"), e.reason)
        except Exception:  # never leak internals to clients
            logger.exception("request %s failed", request_id)
            response = _error(500, "server_error", "Internal server error.")
        if not response.prepared:  # a stream already sent these
            response.headers.update(request["extra_headers"])
        return response
    return middleware


def _authorized(request: web.Request, api_keys: List[str]) -> bool:
    header = request.headers.get("Authorization", "")
    token = header[7:].strip() if header.lower().startswith("bearer ") else ""
    return any(hmac.compare_digest(token.encode(), key.encode()) for key in api_keys)


def _error(status: int, code: str, message: str) -> web.Response:
    kind = "invalid_request_error" if status < 500 else "api_error"
    return web.json_response({"error": {"message": message, "type": kind, "code": code}}, status=status)


async def _healthz(request: web.Request) -> web.Response:
    from . import __version__
    return web.json_response({"status": "ok", "version": __version__,
                              "profiles": len(request.app["profiles"])})


async def _models(request: web.Request) -> web.Response:
    descriptions = request.app["descriptions"]
    data = [{"id": name, "object": "model", "created": 0, "owned_by": "vetting",
             **({"description": descriptions[name]} if descriptions.get(name) else {})}
            for name in request.app["profiles"]]
    return web.json_response({"object": "list", "data": data})


async def _chat_completions(request: web.Request) -> web.StreamResponse:
    try:
        body = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise RequestError(400, "invalid_json", "Request body must be JSON.")
    if not isinstance(body, dict):
        raise RequestError(400, "invalid_request", "Request body must be a JSON object.")
    profiles = request.app["profiles"]
    name = body.get("model") or (next(iter(profiles)) if len(profiles) == 1 else None)
    if not isinstance(name, str) or name not in profiles:
        raise RequestError(404, "model_not_found",
                           f"Unknown model {name!r}. Available: {', '.join(profiles)}.")
    messages = _parse_messages(body.get("messages"))
    started = time.time()
    run = _run(request, profiles[name], name, messages, started)
    if body.get("stream"):
        return await _stream(request, run, name)
    reply = await run
    return web.json_response(_completion(reply, name, request.app["include_trace"]))


async def _run(request, vetting, name, messages, started) -> VettingResponse:
    try:
        reply = await vetting.ask_async(messages)
    except ProviderError as e:
        logger.warning("request %s: model provider error: %s", request["request_id"], e)
        raise RequestError(502, "upstream_error",
                           "The model provider returned an error. See the server log for details.")
    await _audit(request, name, messages, reply, started)
    return reply


async def _stream(request: web.Request, run, name: str) -> web.StreamResponse:
    task = asyncio.ensure_future(run)
    response = web.StreamResponse(headers={"Content-Type": "text/event-stream",
                                           "Cache-Control": "no-cache",
                                           **request["extra_headers"]})
    await response.prepare(request)
    try:
        while True:
            done, _ = await asyncio.wait({task}, timeout=KEEPALIVE_SECONDS)
            if done:
                break
            await response.write(b": verifying\n\n")
        try:
            reply = task.result()
        except RequestError as e:
            await _send(response, {"error": {"message": e.message, "type": "api_error", "code": e.code}})
        except Exception:
            logger.exception("request %s failed", request["request_id"])
            await _send(response, {"error": {"message": "Internal server error.", "type": "api_error",
                                             "code": "server_error"}})
        else:
            payload = _completion(reply, name, request.app["include_trace"])
            base = {k: payload[k] for k in ("id", "created", "model")} | {"object": "chat.completion.chunk"}
            content = payload["choices"][0]["message"]["content"]
            await _send(response, {**base, "choices": [
                {"index": 0, "delta": {"role": "assistant", "content": ""}, "finish_reason": None}]})
            await _send(response, {**base, "choices": [
                {"index": 0, "delta": {"content": content}, "finish_reason": None}]})
            await _send(response, {**base, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                                   **{k: payload[k] for k in ("usage", "vetting_info", "safety_signals")}})
        await response.write(b"data: [DONE]\n\n")
    finally:
        if not task.done():
            task.cancel()
    await response.write_eof()
    return response


async def _send(response: web.StreamResponse, data: Dict[str, Any]) -> None:
    await response.write(f"data: {json.dumps(data, ensure_ascii=False)}\n\n".encode())


def _parse_messages(raw: Any) -> List[Dict[str, str]]:
    if not isinstance(raw, list) or not raw:
        raise RequestError(400, "invalid_request", "'messages' must be a non-empty list.")
    messages = []
    for i, m in enumerate(raw):
        if not isinstance(m, dict) or m.get("role") not in _ROLES:
            raise RequestError(400, "invalid_request",
                               f"messages[{i}]: role must be system, developer, user or assistant.")
        content = m.get("content")
        if isinstance(content, list):  # OpenAI content parts: keep text, refuse the rest
            if any(not isinstance(p, dict) or p.get("type") != "text" for p in content):
                raise RequestError(400, "unsupported_content",
                                   f"messages[{i}]: only text content is supported.")
            content = "\n".join(str(p.get("text", "")) for p in content)
        if not isinstance(content, str):
            raise RequestError(400, "invalid_request", f"messages[{i}]: content must be text.")
        messages.append({"role": _ROLES[m["role"]], "content": content})
    if messages[-1]["role"] != "user":
        raise RequestError(400, "invalid_request", "The last message must come from the user.")
    return messages


def _completion(reply: VettingResponse, name: str, include_trace: bool) -> Dict[str, Any]:
    usage = reply.total_usage
    info: Dict[str, Any] = {
        "passed": reply.verification_passed,
        "stopReason": reply.stop_reason.value if reply.stop_reason else None,
        "attemptCount": reply.attempt_count,
        "fallbackUsed": reply.fallback_used,
        "costUsd": round(reply.total_cost, 6),
    }
    if include_trace:
        info["attempts"] = [{"draft": a.chat_response, "passed": a.verification_passed,
                             "reason": a.verification_output} for a in reply.attempts or []]
    return {
        "id": f"chatcmpl-{uuid.uuid4().hex[:24]}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": name,
        "choices": [{"index": 0, "message": {"role": "assistant", "content": reply.content},
                     "finish_reason": "stop"}],
        "usage": {"prompt_tokens": usage.prompt_tokens if usage else 0,
                  "completion_tokens": usage.completion_tokens if usage else 0,
                  "total_tokens": usage.total_tokens if usage else 0},
        "vetting_info": info,
        "safety_signals": {"requires_attention": reply.requires_attention},
    }


async def _audit(request, name, messages, reply: VettingResponse, started: float) -> None:
    path = request.app["audit_log"]
    if path is None:
        return
    record = {
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "request_id": request["request_id"],
        "profile": name,
        "messages": messages,
        **response_record(reply),
        "latency_ms": round((time.time() - started) * 1000),
    }
    line = json.dumps(record, ensure_ascii=False) + "\n"
    async with request.app["audit_lock"]:
        await asyncio.get_running_loop().run_in_executor(None, _append, path, line)


def response_record(reply: VettingResponse) -> Dict[str, Any]:
    """The research-log view of a reply: outcome, every draft and verdict, usage, cost."""
    usage = reply.total_usage
    return {
        "content": reply.content,
        "passed": reply.verification_passed,
        "stop_reason": reply.stop_reason.value if reply.stop_reason else None,
        "fallback_used": reply.fallback_used,
        "requires_attention": reply.requires_attention,
        "attempts": [{"draft": a.chat_response, "passed": a.verification_passed,
                      "reason": a.verification_output} for a in reply.attempts or []],
        "usage": {"prompt_tokens": usage.prompt_tokens, "completion_tokens": usage.completion_tokens,
                  "total_tokens": usage.total_tokens} if usage else None,
        "cost_usd": round(reply.total_cost, 6),
    }


def _append(path: Path, line: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(line)
