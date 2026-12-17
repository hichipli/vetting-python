"""
Provider tests against a local HTTP server (no real API calls).
"""

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from vetting_python import ChatMessage, ModelConfig, Usage, ProviderError
from vetting_python.providers import (
    OpenAIProvider, ClaudeProvider, GeminiProvider, create_provider, parse_model_spec,
)


@pytest.fixture
async def server():
    """Fake API: replies with queued (status, json) pairs and records every request."""
    state = {"requests": [], "responses": []}

    async def handler(request):
        state["requests"].append({
            "path": request.path, "query": dict(request.query),
            "headers": dict(request.headers), "json": await request.json(),
        })
        status, body = state["responses"].pop(0)
        return web.json_response(body, status=status)

    app = web.Application()
    app.router.add_route("POST", "/{tail:.*}", handler)
    srv = TestServer(app)
    await srv.start_server()
    state["url"] = str(srv.make_url("")).rstrip("/")
    yield state
    await srv.close()


def oai_reply(content, finish="stop", **message):
    return {"choices": [{"message": {"content": content, **message}, "finish_reason": finish}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}}


MSGS = [ChatMessage("user", "hi")]
CFG = ModelConfig("m", temperature=0.7, max_tokens=100)


class TestOpenAICompatible:
    async def test_success_and_request_shape(self, server):
        server["responses"] = [(200, oai_reply("hello"))]
        p = OpenAIProvider(api_key="sk-test", base_url=server["url"] + "/v1", max_retries=0)
        content, usage, flagged = await p.generate_response(MSGS, CFG, system_prompt="sys")
        assert (content, usage.total_tokens, flagged) == ("hello", 15, False)
        req = server["requests"][0]
        assert req["path"] == "/v1/chat/completions"
        assert req["headers"]["Authorization"] == "Bearer sk-test"
        assert req["json"]["messages"][0] == {"role": "system", "content": "sys"}
        assert req["json"]["model"] == "m" and req["json"]["max_tokens"] == 100

    async def test_auth_error_is_not_retried_and_hides_key(self, server):
        server["responses"] = [(401, {"error": {"message": "Incorrect API key"}})]
        p = OpenAIProvider(api_key="sk-secret", base_url=server["url"], max_retries=3)
        with pytest.raises(ProviderError) as e:
            await p.generate_response(MSGS, CFG)
        assert e.value.status == 401 and "Incorrect API key" in str(e.value)
        assert "sk-secret" not in str(e.value) and "sk-secret" not in repr(p)
        assert len(server["requests"]) == 1

    async def test_rate_limit_is_retried(self, server):
        server["responses"] = [(429, {"error": "slow down"}), (200, oai_reply("ok"))]
        p = OpenAIProvider(api_key="k", base_url=server["url"], max_retries=1)
        assert (await p.generate_response(MSGS, CFG))[0] == "ok"
        assert len(server["requests"]) == 2

    async def test_rejected_params_are_fixed_and_remembered(self, server):
        server["responses"] = [
            (400, {"error": {"message": "Unsupported parameter: 'max_tokens'. Use 'max_completion_tokens' instead."}}),
            (400, {"error": {"message": "'temperature' does not support 0.7 with this model."}}),
            (200, oai_reply("ok")),
            (200, oai_reply("again")),
        ]
        p = OpenAIProvider(api_key="k", base_url=server["url"], max_retries=0)
        assert (await p.generate_response(MSGS, CFG))[0] == "ok"
        sent = server["requests"][2]["json"]
        assert "temperature" not in sent and "max_tokens" not in sent
        assert sent["max_completion_tokens"] == 100
        assert (await p.generate_response(MSGS, CFG))[0] == "again"
        assert len(server["requests"]) == 4  # second call needed no extra round trips

    async def test_think_tags_stripped_and_empty_reply_explained(self, server):
        server["responses"] = [(200, oai_reply("<think>secret plan</think>\nPASS")),
                               (200, oai_reply(None, finish="length"))]
        p = OpenAIProvider(api_key="k", base_url=server["url"], max_retries=0)
        assert (await p.generate_response(MSGS, CFG))[0] == "PASS"
        with pytest.raises(ProviderError, match="max_tokens"):
            await p.generate_response(MSGS, CFG)

    async def test_refusal_is_flagged(self, server):
        server["responses"] = [(200, oai_reply(None, refusal="I can't help with that."))]
        p = OpenAIProvider(api_key="k", base_url=server["url"], max_retries=0)
        assert await p.generate_response(MSGS, CFG) == ("", Usage(10, 5, 15), True)

    async def test_ollama_preset_needs_no_key(self, server):
        server["responses"] = [(200, oai_reply("local"))]
        p = create_provider("ollama", base_url=server["url"] + "/v1")
        assert (await p.generate_response(MSGS, CFG))[0] == "local"
        assert "Authorization" not in server["requests"][0]["headers"]

    async def test_unreachable_local_server(self):
        p = create_provider("ollama", base_url="http://127.0.0.1:9/v1", max_retries=0, timeout=5)
        with pytest.raises(ProviderError, match="Could not reach ollama.*running"):
            await p.generate_response(MSGS, CFG)

    def test_cost(self, caplog):
        p = OpenAIProvider(api_key="k")
        assert p.calculate_cost("gpt-6-luna", Usage(1_000_000, 1_000_000, 0)) == pytest.approx(0.6)
        assert p.calculate_cost("some-new-model", Usage(100, 100, 200)) == 0.0
        assert "No price" in caplog.text
        caplog.clear()
        local = create_provider("ollama")
        assert local.calculate_cost("llama3.2", Usage(10**6, 10**6, 0)) == 0.0
        assert "No price" not in caplog.text  # local models are free, not "unknown"

    @pytest.mark.parametrize("cls", [OpenAIProvider, ClaudeProvider, GeminiProvider])
    def test_price_tables_are_sane(self, cls):
        assert cls.MODEL_PRICING
        for model, (inp, out) in cls.MODEL_PRICING.items():
            assert 0 < inp <= out < 1000, model


class TestClaude:
    async def test_request_shape_and_refusal(self, server):
        server["responses"] = [
            (200, {"content": [{"type": "text", "text": "hey"}], "stop_reason": "end_turn",
                   "usage": {"input_tokens": 7, "output_tokens": 3}}),
            (200, {"content": [], "stop_reason": "refusal", "usage": {"input_tokens": 7, "output_tokens": 0}}),
        ]
        p = ClaudeProvider(api_key="sk-ant-x", base_url=server["url"], max_retries=0)
        msgs = [ChatMessage("system", "extra"), ChatMessage("user", "a"), ChatMessage("user", "b")]
        content, usage, flagged = await p.generate_response(msgs, CFG, system_prompt="sys")
        assert (content, usage.total_tokens, flagged) == ("hey", 10, False)
        req = server["requests"][0]
        assert req["path"] == "/v1/messages" and req["headers"]["x-api-key"] == "sk-ant-x"
        assert req["json"]["system"] == "sys\n\nextra"
        assert req["json"]["messages"] == [{"role": "user", "content": "a\n\nb"}]
        assert (await p.generate_response(msgs, CFG))[2] is True

    def test_aliases_and_cost(self):
        p = ClaudeProvider(api_key="k")
        assert p._resolve_model_alias("claude-haiku") == "claude-haiku-5-5"
        assert p.calculate_cost("claude-haiku", Usage(1_000_000, 1_000_000, 0)) == pytest.approx(0.6)


class TestGemini:
    async def test_key_in_header_and_system_instruction(self, server):
        server["responses"] = [(200, {
            "candidates": [{"content": {"parts": [{"text": "plan", "thought": True}, {"text": "hi"}]},
                            "finishReason": "STOP"}],
            "usageMetadata": {"promptTokenCount": 4, "candidatesTokenCount": 2, "thoughtsTokenCount": 6},
        })]
        p = GeminiProvider(api_key="AIza-secret", base_url=server["url"], max_retries=0)
        msgs = [ChatMessage("user", "q"), ChatMessage("assistant", "a"), ChatMessage("user", "q2")]
        content, usage, _ = await p.generate_response(msgs, CFG, system_prompt="sys")
        assert content == "hi" and usage.completion_tokens == 8
        req = server["requests"][0]
        assert req["path"] == "/v1beta/models/m:generateContent" and req["query"] == {}
        assert req["headers"]["x-goog-api-key"] == "AIza-secret"
        assert req["json"]["systemInstruction"] == {"parts": [{"text": "sys"}]}
        assert [c["role"] for c in req["json"]["contents"]] == ["user", "model", "user"]


class TestRegistry:
    def test_parse_model_spec(self):
        assert parse_model_spec("openrouter/meta-llama/llama-3.3-70b") == ("openrouter", "meta-llama/llama-3.3-70b")
        with pytest.raises(ValueError, match="provider/model"):
            parse_model_spec("gpt-6-luna")

    def test_unknown_provider_and_missing_key(self, monkeypatch):
        with pytest.raises(ValueError, match="ollama"):
            create_provider("nope")
        monkeypatch.delenv("VIABLE_API_KEY", raising=False)
        with pytest.raises(ValueError, match="VIABLE_API_KEY"):
            create_provider("viable")

    def test_aliases(self, monkeypatch):
        monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
        assert isinstance(create_provider("anthropic"), ClaudeProvider)
        assert create_provider("viable", api_key="k").base_url == "https://api.viablelab.org/v1"
