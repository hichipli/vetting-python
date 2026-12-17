"""Shared HTTP and pricing helpers for the built-in providers."""

import asyncio
import json
import logging
from typing import Any, Dict, Set
from urllib.parse import urlsplit

import aiohttp

from ..core.models import ProviderError

logger = logging.getLogger(__name__)

# Sampling params some models refuse (reasoning models, newer Claude models). If the API
# says so, we drop them and retry once instead of failing.
DROPPABLE_PARAMS = ("temperature", "top_p", "frequency_penalty", "presence_penalty")


def _error_text(body: str) -> str:
    try:
        err = json.loads(body).get("error", body)
    except (ValueError, AttributeError):
        return body[:300]
    if isinstance(err, dict):
        return str(err.get("message") or err)[:300]
    return str(err)[:300]


async def post_json(
    provider: str,
    url: str,
    headers: Dict[str, str],
    body: Dict[str, Any],
    timeout: float,
    max_retries: int,
) -> Dict[str, Any]:
    """POST JSON; retry only 429/5xx/network errors. Never puts the URL or headers in errors."""
    last: ProviderError = ProviderError(f"{provider}: request not sent", provider)
    for attempt in range(max_retries + 1):
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as session:
                async with session.post(url, headers=headers, json=body) as resp:
                    if resp.ok:
                        return await resp.json(content_type=None)
                    err = ProviderError(
                        f"{provider} API error ({resp.status}): {_error_text(await resp.text())}",
                        provider, resp.status,
                    )
                    if resp.status != 429 and resp.status < 500:
                        raise err  # bad key, unknown model, bad request: retrying won't help
                    last = err
        except ProviderError:
            raise
        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            host = urlsplit(url).netloc
            hint = " Is the local server running?" if host.startswith(("localhost", "127.0.0.1")) else ""
            last = ProviderError(f"Could not reach {provider} at {host}: {type(e).__name__}.{hint}", provider)
        if attempt < max_retries:
            wait = min(2 ** attempt, 8)
            logger.warning("%s; retrying in %ss", last, wait)
            await asyncio.sleep(wait)
    raise last


def rejected_params(body: Dict[str, Any], err: ProviderError) -> Set[str]:
    """Params named in a 400 that we know how to drop or rename."""
    if err.status != 400:
        return set()
    msg = str(err).lower()
    found = {p for p in DROPPABLE_PARAMS if p in body and p in msg}
    if "max_tokens" in body and "max_completion_tokens" in msg:
        found.add("max_tokens")
    return found


def apply_param_fixes(body: Dict[str, Any], fixes: Set[str]) -> Dict[str, Any]:
    body = {k: v for k, v in body.items() if k not in fixes or k == "max_tokens"}
    if "max_tokens" in fixes and "max_tokens" in body:
        body["max_completion_tokens"] = body.pop("max_tokens")
    return body


async def post_with_param_fixes(
    provider: str, model_id: str, fixes: Set[str], url: str, headers: Dict[str, str],
    body: Dict[str, Any], timeout: float, max_retries: int,
) -> Dict[str, Any]:
    """post_json, but drop/rename params the model rejects. `fixes` is remembered per model."""
    for _ in range(3):
        try:
            return await post_json(provider, url, headers, apply_param_fixes(body, fixes),
                                   timeout, max_retries)
        except ProviderError as e:
            new = rejected_params(apply_param_fixes(body, fixes), e)
            if not new:
                raise
            logger.warning("%s model %s rejected %s; retrying without it", provider, model_id,
                           ", ".join(sorted(new)))
            fixes |= new
    return await post_json(provider, url, headers, apply_param_fixes(body, fixes), timeout, max_retries)


_warned_models: Set[str] = set()


def estimate_cost(provider: str, pricing: Dict[str, Any], model_id: str, usage: Any) -> float:
    """Cost from a per-1M-token (input, output) table. Unknown models cost 0.0 (warned once)."""
    if model_id not in pricing:
        if model_id not in _warned_models:
            _warned_models.add(model_id)
            logger.warning("No price for %s model %r; reporting cost 0.0. Add it to "
                           "the provider's MODEL_PRICING to track cost.", provider, model_id)
        return 0.0
    input_price, output_price = pricing[model_id]
    return (usage.prompt_tokens * input_price + usage.completion_tokens * output_price) / 1_000_000
