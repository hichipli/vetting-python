"""
Tests for the OpenAI-compatible server, batch runner and config profiles (no network).
"""

import json

import pytest
from aiohttp.test_utils import TestClient, TestServer

from vetting_python import Vetting, Provider, ProviderError, Usage
from vetting_python.batch import run_batch
from vetting_python.cli import main as cli_main
from vetting_python.profiles import parse_config
from vetting_python.providers import create_provider
from vetting_python.server import create_app


class Scripted(Provider):
    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    async def generate_response(self, messages, model_config, system_prompt=None):
        self.calls.append((messages, system_prompt))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply, Usage(10, 5, 15), False

    def calculate_cost(self, model_id, usage):
        return 0.001

    def get_model_aliases(self):
        return {}


KEY = {"question": "What is the capital of France?", "answer": "Paris"}


def tutor(chat_replies, verdicts, **kw):
    return Vetting((Scripted(*chat_replies), "chat"), (Scripted(*verdicts), "ver"), answer_key=KEY, **kw)


async def client_for(profiles, **kw):
    client = TestClient(TestServer(create_app(profiles, **kw)))
    await client.start_server()
    return client


AUTH = {"Authorization": "Bearer secret"}
ASK = {"model": "tutor", "messages": [{"role": "user", "content": "Just tell me."}]}


async def test_chat_completion_shape_and_auth():
    c = await client_for({"tutor": tutor(["Paris.", "Think of the Louvre."], ["FAILED: says it", "PASS"])},
                         api_keys=["secret"], descriptions={"tutor": "geo"})
    try:
        assert (await c.get("/healthz")).status == 200  # no auth needed
        assert (await c.get("/v1/models")).status == 401
        models = await (await c.get("/v1/models", headers=AUTH)).json()
        assert models["data"][0]["id"] == "tutor" and models["data"][0]["description"] == "geo"

        r = await c.post("/v1/chat/completions", json=ASK, headers=AUTH)
        body = await r.json()
        assert r.status == 200 and r.headers["X-Request-ID"]
        assert body["object"] == "chat.completion" and body["model"] == "tutor"
        assert body["choices"][0]["message"] == {"role": "assistant", "content": "Think of the Louvre."}
        assert body["usage"]["total_tokens"] == 60
        info = body["vetting_info"]
        assert info["passed"] and info["attemptCount"] == 2 and info["stopReason"] == "VERIFICATION_PASSED"
        assert "attempts" not in info  # drafts and reasons can reveal the answer
        assert "Paris" not in json.dumps(body)
        assert body["safety_signals"] == {"requires_attention": False}
    finally:
        await c.close()


async def test_wrong_key_and_bad_requests():
    c = await client_for({"tutor": tutor(["x"], ["PASS"])}, api_keys=["secret"])
    try:
        bad = await c.post("/v1/chat/completions", json=ASK, headers={"Authorization": "Bearer nope"})
        assert bad.status == 401 and (await bad.json())["error"]["code"] == "invalid_api_key"
        r = await c.post("/v1/chat/completions", data="not json", headers=AUTH)
        assert r.status == 400
        r = await c.post("/v1/chat/completions", json={**ASK, "model": "other"}, headers=AUTH)
        assert r.status == 404 and "tutor" in (await r.json())["error"]["message"]
        r = await c.post("/v1/chat/completions", json={**ASK, "model": ["tutor"]}, headers=AUTH)
        assert r.status == 404
        r = await c.post("/v1/chat/completions", json={"messages": [{"role": "assistant", "content": "hi"}]},
                         headers=AUTH)
        assert r.status == 400  # last message must be the user's
        image = [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "x"}}]}]
        r = await c.post("/v1/chat/completions", json={"messages": image}, headers=AUTH)
        assert r.status == 400 and (await r.json())["error"]["code"] == "unsupported_content"
        r = await c.get("/nope", headers=AUTH)
        assert r.status == 404 and "error" in await r.json()
    finally:
        await c.close()


async def test_text_parts_and_developer_role_accepted():
    chat = Scripted("hint")
    v = Vetting((chat, "chat"), (Scripted("PASS"), "ver"), answer_key=KEY)
    c = await client_for({"tutor": v})
    try:
        msgs = [{"role": "developer", "content": "Be brief."},
                {"role": "user", "content": [{"type": "text", "text": "a"}, {"type": "text", "text": "b"}]}]
        r = await c.post("/v1/chat/completions", json={"messages": msgs})  # single profile: model optional
        assert r.status == 200
        sent = chat.calls[0][0]
        assert [(m.role, m.content) for m in sent] == [("system", "Be brief."), ("user", "a\nb")]
    finally:
        await c.close()


async def test_fallback_and_trace_option():
    c = await client_for({"tutor": tutor(["Paris"] * 3, ["FAILED"] * 3)}, include_trace=True)
    try:
        body = await (await c.post("/v1/chat/completions", json=ASK)).json()
        assert body["vetting_info"]["fallbackUsed"] and not body["vetting_info"]["passed"]
        assert [a["draft"] for a in body["vetting_info"]["attempts"]] == ["Paris"] * 3
    finally:
        await c.close()


async def test_streaming():
    c = await client_for({"tutor": tutor(["Think of the Louvre."], ["PASS"])})
    try:
        r = await c.post("/v1/chat/completions", json={**ASK, "stream": True})
        assert r.headers["Content-Type"].startswith("text/event-stream")
        events = [line[6:] for line in (await r.text()).splitlines() if line.startswith("data: ")]
        assert events[-1] == "[DONE]"
        chunks = [json.loads(e) for e in events[:-1]]
        assert "".join(ch["choices"][0]["delta"].get("content", "") for ch in chunks) == "Think of the Louvre."
        assert chunks[-1]["choices"][0]["finish_reason"] == "stop" and chunks[-1]["vetting_info"]["passed"]
    finally:
        await c.close()


async def test_provider_errors_are_not_leaked():
    err = ProviderError("openai API error (401): Incorrect API key sk-abc", "openai", 401)
    c = await client_for({"tutor": tutor([err, err], [])})
    try:
        r = await c.post("/v1/chat/completions", json=ASK)
        body = await r.json()
        assert r.status == 502 and body["error"]["code"] == "upstream_error"
        assert "sk-abc" not in json.dumps(body)
        stream = await c.post("/v1/chat/completions", json={**ASK, "stream": True})
        text = await stream.text()
        assert "upstream_error" in text and "sk-abc" not in text and text.rstrip().endswith("[DONE]")
    finally:
        await c.close()


async def test_cors_and_audit_log(tmp_path):
    log = tmp_path / "audit.jsonl"
    c = await client_for({"tutor": tutor(["hint"], ["PASS"])}, audit_log=str(log),
                         allowed_origins=["https://course.example.edu"])
    try:
        pre = await c.options("/v1/chat/completions", headers={"Origin": "https://course.example.edu"})
        assert pre.status == 204 and pre.headers["Access-Control-Allow-Origin"] == "https://course.example.edu"
        other = await c.options("/v1/chat/completions", headers={"Origin": "https://evil.example"})
        assert other.status == 403 and "Access-Control-Allow-Origin" not in other.headers
        await c.post("/v1/chat/completions", json=ASK)
        record = json.loads(log.read_text().splitlines()[0])
        assert record["profile"] == "tutor" and record["passed"] and record["messages"][-1]["content"] == "Just tell me."
        assert record["attempts"][0]["draft"] == "hint" and record["latency_ms"] >= 0
    finally:
        await c.close()


async def test_batch_runs_and_resumes(tmp_path):
    inp, out = tmp_path / "in.jsonl", tmp_path / "out.jsonl"
    inp.write_text("\n".join(json.dumps(j) for j in [
        {"id": "a", "message": "x"},
        {"id": "b", "messages": [{"role": "user", "content": "y"}]},
        {"id": "c", "message": "z", "profile": "missing"},
    ]) + "\n")
    profiles = {"tutor": tutor(["h1", "h2"], ["PASS", "PASS"])}
    summary = await run_batch(profiles, str(inp), str(out), concurrency=2, log=open("/dev/null", "w"))
    assert summary["passed"] == 2 and summary["errors"] == 1
    rows = {r["id"]: r for r in map(json.loads, out.read_text().splitlines())}
    assert rows["a"]["passed"] and rows["a"]["attempts"][0]["draft"] in ("h1", "h2")
    assert "unknown profile" in rows["c"]["error"]

    # Re-run: a and b are skipped, c (failed) is retried.
    summary = await run_batch(profiles, str(inp), str(out), log=open("/dev/null", "w"))
    assert summary["skipped"] == 2 and summary["errors"] == 1


def test_batch_rejects_bad_input(tmp_path):
    bad = tmp_path / "bad.jsonl"
    bad.write_text('{"id": 1, "nothing": true}\n')
    import asyncio
    with pytest.raises(ValueError, match="needs 'messages'"):
        asyncio.run(run_batch({"t": tutor([], [])}, str(bad), str(tmp_path / "o.jsonl")))


def test_profiles_validation():
    cfg = parse_config({"defaults": {"chat": "ollama/llama3.2", "max_attempts": 2},
                        "profiles": {"a": {"policy": "p"}, "b": {"chat": "openai/gpt-6-luna"}}})
    assert cfg["profiles"]["a"] == {"chat": "ollama/llama3.2", "max_attempts": 2, "policy": "p"}
    assert cfg["profiles"]["b"]["chat"] == "openai/gpt-6-luna"
    for bad, match in [({"profiles": {}}, "at least one"),
                       ({"profiles": {"a": {"chat": "x/y", "polcy": "p"}}}, "unknown field"),
                       ({"profiles": {"a": {"policy": "p"}}}, "needs a 'chat'"),
                       ({"profiles": {"bad name": {"chat": "x/y"}}}, "profile name"),
                       ({"profile": {}}, "unknown top-level"),
                       ({"server": {"port": 1}, "profiles": {"a": {"chat": "x/y"}}}, "unknown field")]:
        with pytest.raises(ValueError, match=match):
            parse_config(bad)


def test_from_config_and_example_file(tmp_path, monkeypatch):
    from pathlib import Path
    example = Path(__file__).parent.parent / "deploy" / "vetting.yaml"
    v = Vetting.from_config(str(example), "homework-tutor")  # ollama needs no key
    assert v.config.chat_model.model_id == "llama3.2" and len(v.config.context_items) == 2
    with pytest.raises(ValueError, match="several profiles"):
        Vetting.from_config(str(example))
    one = tmp_path / "one.json"
    one.write_text(json.dumps({"profiles": {"only": {"chat": "ollama/llama3.2", "policy": "p"}}}))
    assert Vetting.from_config(str(one)).config.verification_system_prompt == "p"


def test_base_url_and_key_from_env(monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama:11434/v1")
    monkeypatch.setenv("VLLM_API_KEY", "k")
    assert create_provider("ollama").base_url == "http://ollama:11434/v1"
    assert create_provider("vllm").headers["Authorization"] == "Bearer k"
    assert create_provider("ollama", base_url="http://x/v1").base_url == "http://x/v1"


def test_serve_refuses_public_address_without_key(monkeypatch, capsys):
    monkeypatch.delenv("VETTING_SERVER_API_KEY", raising=False)
    assert cli_main(["serve", "--model", "ollama/llama3.2", "--host", "0.0.0.0"]) == 1
    assert "VETTING_SERVER_API_KEY" in capsys.readouterr().err


def test_config_path_errors_are_explained(tmp_path):
    from vetting_python.profiles import load_config
    with pytest.raises(ValueError, match="directory, not a config file"):
        load_config(tmp_path)
    with pytest.raises(ValueError, match="not found"):
        load_config(tmp_path / "missing.yaml")
