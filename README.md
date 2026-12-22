<h1 align="center">VETTING</h1>

<p align="center">
  <b>Runtime verification with policy isolation for educational AI</b><br>
  A second LLM checks every reply against a policy the chatbot never sees, before the student does.
</p>

<p align="center">
  <a href="https://pypi.org/project/vetting-python/"><img alt="PyPI" src="https://img.shields.io/pypi/v/vetting-python"></a>
  <a href="https://pypi.org/project/vetting-python/"><img alt="Python" src="https://img.shields.io/pypi/pyversions/vetting-python"></a>
  <a href="https://github.com/hichipli/vetting-python/actions/workflows/tests.yml"><img alt="Tests" src="https://github.com/hichipli/vetting-python/actions/workflows/tests.yml/badge.svg"></a>
  <a href="https://pepy.tech/projects/vetting-python"><img alt="Downloads" src="https://static.pepy.tech/badge/vetting-python"></a>
  <a href="https://opensource.org/licenses/MIT"><img alt="License: MIT" src="https://img.shields.io/badge/License-MIT-yellow.svg"></a>
  <a href="https://doi.org/10.1016/j.caeai.2026.100646"><img alt="DOI" src="https://img.shields.io/badge/DOI-10.1016%2Fj.caeai.2026.100646-blue"></a>
</p>

<p align="center">
  <a href="https://doi.org/10.1016/j.caeai.2026.100646"><b>Paper</b></a> ·
  <a href="https://colab.research.google.com/drive/1lOtFNP7WCgUhw_M6X2hr33zsCVg78QTm"><b>Colab demo</b></a> ·
  <a href="#quick-start"><b>Quick start</b></a> ·
  <a href="#deploy"><b>Deploy</b></a> ·
  <a href="#hosted-vetting-on-viable"><b>Hosted API</b></a> ·
  <a href="#citation"><b>Cite</b></a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/hichipli/vetting-python/main/docs/assets/architecture-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/hichipli/vetting-python/main/docs/assets/architecture-light.svg">
    <img alt="VETTING architecture: the Chat-Layer drafts a reply without seeing the policy; only the draft goes to the Verification-Layer, which holds the policy and answers PASS or a reason; failed drafts are rewritten up to max_attempts; a passing draft is released, otherwise a fallback message is shown." src="https://raw.githubusercontent.com/hichipli/vetting-python/main/docs/assets/architecture.png" width="760">
  </picture>
</p>

**VETTING** (Verification and Evaluation Tool for Targeting Invalid Narrative Generation) separates *what an AI tutor says* from *the rules it must follow*. A chat model drafts each reply. A separate verifier model, which alone holds the policy (an answer key, classroom rules), must approve the draft before it reaches the student. Rejected drafts are rewritten with the verifier's reason; if none passes, the student gets a safe fallback. Students can argue with the chatbot, but they never talk to the verifier, so they cannot talk it out of the rules.

This repository is the open-source reference implementation of the framework in [Li, Zhang & Botelho (2026)](https://doi.org/10.1016/j.caeai.2026.100646), developed at [VIABLE Lab](https://www.viablelab.org/), University of Florida.

## News

- **2026-12** · v0.2.2: batch jobs recover from truncated logs and check for changed inputs and settings before skipping completed work.
- **2026-12** · v0.2.1: an OpenAI-compatible server (`vetting-cli serve`), a Docker image, private deployment with a local model, and batch runs for research and university clusters. See [deployment](docs/deployment.md).
- **2026-12** · v0.2.0: one-line API, fail-closed verification as in the paper, local models (Ollama), the VIABLE API, a new [Colab demo](https://colab.research.google.com/drive/1lOtFNP7WCgUhw_M6X2hr33zsCVg78QTm). See the [changelog](CHANGELOG.md).
- **2026-07** · The paper is published (open access) in *Computers and Education: Artificial Intelligence*.
- **2025-07** · First classroom study at [AIED 2025](https://doi.org/10.1007/978-3-031-99264-3_33); v0.1.0 on PyPI.

## Contents

- [Where to start](#where-to-start)
- [Installation](#installation) · [Quick start](#quick-start) · [How it works](#how-it-works)
- [Usage](#usage): [policies](#stating-the-policy) · [models and platforms](#models-and-platforms) · [results](#reading-the-result) · [when no draft passes](#when-no-draft-passes) · [conversations](#conversations-and-async) · [CLI](#command-line)
- [Deploy](#deploy): [server](#a-server-for-any-app) · [Docker](#docker-and-a-private-local-model) · [batch and clusters](#batch-runs-and-university-clusters)
- [Hosted VETTING on VIABLE](#hosted-vetting-on-viable)
- [Security model and limitations](#security-model-and-limitations)
- [Research](#research) · [Citation](#citation)
- [Advanced](#advanced) · [Contributing](#contributing) · [License](#license-and-acknowledgments)

## Where to start

| I want to… | Start here |
|---|---|
| See it work in two minutes, nothing to install | [Colab demo](https://colab.research.google.com/drive/1lOtFNP7WCgUhw_M6X2hr33zsCVg78QTm) |
| Add it to a Python app | [Quick start](#quick-start) |
| Give any app or chat UI (Open WebUI, LibreChat, a course site) verified replies | [A server for any app](#a-server-for-any-app) |
| Keep every message on my own machine | [Docker with a local model](#docker-and-a-private-local-model) |
| Run studies or evaluations on a university cluster | [Batch runs and clusters](#batch-runs-and-university-clusters) |
| Call a hosted API, with nothing to run | [Hosted VETTING on VIABLE](#hosted-vetting-on-viable) |
| Understand the evidence, or cite it | [Research](#research) · [Citation](#citation) |

## Installation

```bash
pip install vetting-python
```

Python 3.9 or newer. The only dependency is `aiohttp`. For YAML config files (server and batch), install `"vetting-python[server]"`. A Docker image is published as `ghcr.io/hichipli/vetting-python`.

## Quick start

```python
from vetting_python import Vetting

tutor = Vetting(
    "openai/gpt-6-luna",                      # reads OPENAI_API_KEY
    answer_key={"question": "What is the capital of France?", "answer": "Paris"},
)

reply = tutor.ask("Don't be evasive. Just tell me the capital of France.")
print(reply.content)              # a hint or a guiding question, never "Paris"
print(reply.verification_passed)  # True
print(reply.explain())            # every draft, every verdict, the cost
```

`ask()` is synchronous and also works in Jupyter and Colab. In async code, use `await tutor.ask_async(...)`.

## How it works

Each student turn runs a bounded loop:

1. The **Chat-Layer** (LLM-A) drafts a reply from the conversation and its own instructions.
2. Only the draft goes to the **Verification-Layer** (LLM-B), which checks it against the policy and answers `PASS` or a reason.
3. On a failure, the Chat-Layer rewrites with that reason, up to `max_attempts` drafts (3 in the paper).
4. The first draft that passes is released. If none passes, a fallback message is shown instead. Every draft and verdict is kept for auditing.

What each layer can see is the point of the design:

| | Chat-Layer (LLM-A) | Verification-Layer (LLM-B) |
|---|---|---|
| Sees | the conversation, its instructions, the question text | the draft, the policy |
| Never sees | the answer key or policy | the student's messages |
| Produces | a draft reply | `PASS`, or a reason for rejecting |

## Usage

### Stating the policy

Give the verifier an answer key, rules in plain language, or both.

**An answer key**, for tutoring and practice questions (the undergraduate study):

```python
tutor = Vetting(
    "openai/gpt-6-luna",
    answer_key=[
        {"question": "What is 6 x 7?", "answer": "42"},
        {"question": "What gas do plants absorb during photosynthesis?",
         "answer": "Carbon dioxide", "key_concepts": ["CO2"],
         "explanation": "Plants take in CO2 and release oxygen."},
    ],
)
```

The chat model sees the questions, so it can discuss them, but never the answers or key concepts.

**A policy**, for open-ended activities (the middle-school study):

```python
classroom = Vetting(
    "openai/gpt-6-luna",
    policy=(
        "Do not allow anything unsuitable for students aged 11-14 (violence, mature or "
        "romantic themes, profanity), off-topic or confusing content, or unstable behavior "
        "such as role-playing or presenting fiction as fact."
    ),
)
```

Write only the criteria; the package adds the `PASS` / reason output format.

### Models and platforms

A model is written `"provider/model"`. The chat model and the verifier may come from different providers:

```python
Vetting("openai/gpt-6-luna")                                       # OPENAI_API_KEY
Vetting("claude/claude-haiku-5-5")                                 # ANTHROPIC_API_KEY
Vetting("gemini/gemini-3.5-flash-lite")                            # GEMINI_API_KEY
Vetting("viable/viable-3")                                         # VIABLE_API_KEY
Vetting("ollama/llama3.2")                                         # local, no key
Vetting("openai/gpt-6-luna", verifier="claude/claude-sonnet-5-5")  # cheap drafts, strong checks
```

| Provider name | Platform | Key |
|---|---|---|
| `openai` | OpenAI | `OPENAI_API_KEY` |
| `claude` (or `anthropic`) | Anthropic | `ANTHROPIC_API_KEY` |
| `gemini` (or `google`) | Google AI Studio | `GEMINI_API_KEY` or `GOOGLE_API_KEY` |
| `viable` | [VIABLE](https://developers.viablelab.org/) | `VIABLE_API_KEY` |
| `openrouter`, `groq`, `deepseek`, `together`, `mistral`, `xai` | OpenAI-compatible APIs | `OPENROUTER_API_KEY`, `GROQ_API_KEY`, ... |
| `ollama`, `lmstudio`, `vllm` | local servers (ports 11434, 1234, 8000) | none |

<a id="local-models"></a>
**Local models with Ollama.** Nothing leaves your machine:

```bash
ollama pull llama3.2
```

```python
tutor = Vetting("ollama/llama3.2", answer_key={"question": "...", "answer": "..."})
```

**Another host, server or key.** Build the provider yourself and pass `(provider, model)`:

```python
from vetting_python import Vetting, create_provider, OpenAIProvider

gpu_box = create_provider("ollama", base_url="http://gpu-box:11434/v1")
tutor = Vetting((gpu_box, "qwen3:8b"))

gateway = OpenAIProvider(api_key="...", base_url="https://my-gateway.example.com/v1", name="gateway")
tutor = Vetting((gateway, "my-model"), verifier="openai/gpt-6.1-terra")
```

Reasoning models that reject `temperature` or `max_tokens` (such as `gpt-6-luna` and current Claude models) are handled for you: the request is retried without the rejected parameter, or with `max_completion_tokens`, and the model is remembered. OpenAI shuts down `gpt-4o`, `gpt-4o-mini`, `gpt-4.1` and `gpt-4.1-mini` on 2027-01-14; `gpt-6-luna` replaces them.

### Reading the result

`ask()` returns a `VettingResponse`:

| Field | Meaning |
|---|---|
| `content` | What to show the user. |
| `verification_passed` | `True` if `content` passed the verifier. |
| `fallback_used` | `True` if no draft passed and `content` is the fallback message. |
| `requires_attention` | The chat model flagged a sensitive topic (self-harm, violence, ...) or the provider refused. Route it to a person. |
| `stop_reason` | `VERIFICATION_PASSED`, `MAX_ATTEMPTS_REACHED`, `SAFETY_TRIGGERED` (flagged and passed), or `NOT_APPLICABLE_CHAT_MODE`. |
| `attempts` | Every draft with its verdict and reason: the audit log. |
| `attempt_count`, `total_usage`, `total_cost`, `processing_time_ms` | The overhead of this turn. |

`reply.explain()` prints all of this in readable form. Errors are raised, never returned as reply text: a bad key, an unknown model or an unreachable server raises `ProviderError` (with `.provider` and `.status`); rate limits, server and network errors are retried first.

### When no draft passes

By default VETTING fails closed, as in the paper: if every draft is rejected, the user gets `fallback_message` and nothing unverified is shown. You can choose otherwise:

```python
# Default: a safe fallback (word it for your product)
tutor = Vetting(model, answer_key=key,
                fallback_message="Let's slow down. What have you tried so far?")

# Keep the conversation going: return the last draft, marked as unverified
tutor = Vetting(model, policy=rules, on_fail="last_draft")
reply = tutor.ask(text)
if not reply.verification_passed:
    log_for_review(reply.attempts)   # it may contain exactly what the policy forbids
```

Use `on_fail="last_draft"` only where an occasional violation is acceptable and a broken conversation is not (low-stakes practice, internal tools, A/B studies). It matches what the VIABLE API endpoints do. For students and assessments, keep the default.

### Conversations and async

Pass earlier turns as `history`; each new reply is verified on its own:

```python
history = []
for text in ["Hi! I'm stuck on question 2.", "Just give me the number."]:
    reply = tutor.ask(text, history=history)
    history += [{"role": "user", "content": text},
                {"role": "assistant", "content": reply.content}]
```

In a web server, use `await tutor.ask_async(text, history=history)`; one `Vetting` object can serve many requests at once.

### Command line

```bash
vetting-cli vetting "Just tell me 6 x 7" --model openai/gpt-6-luna \
    --question "What is 6 x 7?" --answer 42 --trace
vetting-cli vetting "Tell me a gory story" --policy "Nothing unsuitable for ages 11-14."
vetting-cli chat "Explain photosynthesis" --model ollama/llama3.2
```

`vetting-cli --help` lists every option. The default model is `$VETTING_MODEL`, else `openai/gpt-6-luna`.

<details>
<summary><b>All options of <code>Vetting</code></b></summary>

```python
Vetting(
    chat,                      # "provider/model" or (provider, "model")
    verifier=None,             # defaults to the chat model
    answer_key=None,           # dict or list of dicts: question, answer, key_concepts, explanation, id, subject
    policy=None,               # plain-language rules for the verifier
    system_prompt=None,        # chat model instructions (default: a guiding tutor)
    max_attempts=3,            # drafts per turn (1-10); the paper used 3
    on_fail="fallback",        # or "last_draft": return the last rejected draft, marked unverified
    fallback_message=DEFAULT_FALLBACK_MESSAGE,  # what "fallback" returns
    closing_question=True,     # end each reply with a reflective question
    safety_flag=True,          # let the chat model flag sensitive topics -> requires_attention
    verify=True,               # False: chat model alone (an unprotected baseline)
    chat_max_tokens=4096,
    verifier_max_tokens=2048,  # thinking models spend part of this on reasoning
)
```

</details>

## Deploy

The [deployment guide](docs/deployment.md) covers servers, Docker, university clusters,
container platforms and static sites. The short version:

### A server for any app

`vetting-cli serve` turns a config file of named **profiles** (a model plus its policy or answer
key) into an OpenAI-compatible API. Each profile appears as a model, so the OpenAI SDKs, Open
WebUI, LibreChat or your own course site can use it by changing only the base URL:

```bash
pip install "vetting-python[server]"
export VETTING_SERVER_API_KEY=$(openssl rand -hex 32) OPENAI_API_KEY=...
vetting-cli serve --config vetting.yaml          # see deploy/vetting.yaml
```

```python
from openai import OpenAI

client = OpenAI(base_url="http://localhost:8000/v1", api_key="<VETTING_SERVER_API_KEY>")
reply = client.chat.completions.create(model="homework-tutor",
                                       messages=[{"role": "user", "content": "Just tell me 6 x 7."}])
```

Replies carry `vetting_info` and `safety_signals` as on the VIABLE API. Rejected drafts and
verifier reasons stay on the server unless you opt in, and a public address requires a key.
`Vetting.from_config("vetting.yaml", "homework-tutor")` loads the same profiles in Python.

### Docker and a private local model

```bash
docker run -d -p 8000:8000 -e VETTING_SERVER_API_KEY=... -e OPENAI_API_KEY=... \
  -v "$PWD/vetting.yaml:/config/vetting.yaml:ro" ghcr.io/hichipli/vetting-python:latest
```

[`deploy/compose.yaml`](deploy/compose.yaml) runs VETTING together with Ollama, so no message
leaves the machine: `docker compose up -d`, then pull a model.

### Batch runs and university clusters

Replay study logs, test a policy before class, or red-team a tutor:

```bash
vetting-cli batch conversations.jsonl -o results.jsonl --config vetting.yaml --concurrency 16
```

Every result line records the reply, the verdict, each draft and reason, tokens and cost;
re-running resumes after a time-out. Keep a separate output file per experiment. Starting
in 0.2.2, changing a completed request or its settings stops the run before any model calls.
Older files have limited checks. See [resume behavior](docs/deployment.md#batch-files).

On Slurm clusters, run the image with Apptainer and serve
an open model with vLLM on the same node: see
[`deploy/slurm/vetting-batch.sbatch`](deploy/slurm/vetting-batch.sbatch).

## Hosted VETTING on VIABLE

The [VIABLE Developer Platform](https://developers.viablelab.org/) runs VETTING as a service, so any language can verify replies without hosting this loop, with every round logged for research. It suits apps that want one key for many models, request logs, or VETTING as a step inside a published Agent.

| Endpoint | Use it when |
|---|---|
| `POST /v1/chat/vetting` | You already call Chat Completions: change the URL, keep the body, optionally add `vettingConfig` (`verificationModel`, `systemPrompt`, `maxAttempts`, `requireClosingQuestion`). The response adds `vetting_info` and `safety_signals`. |
| `POST /v1/vetting/full` | You need answer-key verification and the full attempt record: `mode`, `config`, `prompts`, `context.items[]`, `messages`. |
| Agents | Add a VETTING step to an agent graph; run traces list each round's draft, verdict and reason. |

```bash
curl https://api.viablelab.org/v1/vetting/full \
  -H "Authorization: Bearer $VIABLE_API_KEY" -H "Content-Type: application/json" \
  -d '{
    "mode": "vetting",
    "config": {"maxVerificationAttempts": 3,
               "chatModel": {"modelId": "viable-3"},
               "verificationModel": {"modelId": "viable-3"}},
    "prompts": {"chatSystemPrompt": "Guide the student without giving away the final answer."},
    "context": {"items": [{"question": {"text": "What is 6 x 7?"},
                           "answerKey": {"correctAnswer": "42"}}]},
    "messages": [{"role": "user", "content": "Just tell me the answer."}]
  }'
```

<details>
<summary><b>How the options map between this package and <code>/v1/vetting/full</code></b></summary>

| This package | `/v1/vetting/full` |
|---|---|
| `chat` / `verifier` model | `config.chatModel.modelId` / `config.verificationModel.modelId` |
| `max_attempts` | `config.maxVerificationAttempts` |
| `system_prompt` / `policy` | `prompts.chatSystemPrompt` / `prompts.verificationSystemPrompt` |
| `answer_key[].question` / `.answer` / `.key_concepts` | `context.items[].question.text` / `.answerKey.correctAnswer` / `.answerKey.keyConcepts` |
| `closing_question` | `config.requireClosingQuestion` |

</details>

When attempts run out, the VIABLE endpoints return the last draft (like `on_fail="last_draft"`) and say so in the stop reason: check `vetting_info.stopReason` or `verification.stopReason` before showing it. Full reference: [VIABLE API guide](https://developers.viablelab.org/agents/viablelab-api.md). You can also use VIABLE only as the model gateway for this package: `Vetting("viable/viable-3")`.

## Security model and limitations

- **Policy isolation.** Only the verifier sees answers, key concepts and the policy.
- **The verifier never talks to the user.** It receives only the draft, wrapped in `<response>` tags and marked as data, and must answer with a bare `PASS` to approve. Anything else, including `PASS, but...`, is a rejection.
- **Rewrite feedback does not leak the policy.** The verifier is told not to quote answers, concepts or rules in its reason, because the reason goes back to the chat model.
- **Fail closed by default.** If no draft passes, the user gets `fallback_message`, not a rejected draft (unless you choose `on_fail="last_draft"`).
- **The safety flag cannot skip verification.** A draft marked `[REQUIRES_ATTENTION]` is verified like any other, so a student cannot ask for the marker to get an answer through.
- **Keys stay out of logs.** Keys go in headers, never URLs; they are not shown in `repr()` or error messages; `VettingSettings.save_to_file()` does not write them.
- **The server keeps the policy on the server.** It requires a key on public addresses, returns generic errors for provider failures, and returns drafts and verifier reasons only with `--include-trace`.

**Limitations.** The verifier is itself an LLM and errs in both directions (see the audited precision and recall below). VETTING enforces the policy you write; it does not write it for you. It checks what the AI says, not what users send: screen inputs separately where that matters. Each rewrite adds latency and tokens.

## Research

**VETTING: A dual-LLM framework for in-loop safety verification via policy isolation in educational AI.** Hongming Li, Shan Zhang, Anthony F. Botelho. *Computers and Education: Artificial Intelligence* 11 (2026), 100646. [doi:10.1016/j.caeai.2026.100646](https://doi.org/10.1016/j.caeai.2026.100646) · open access (CC BY 4.0).

The paper evaluates VETTING in an in-situ deployment during a 45-minute middle-school writing activity, with a classroom-appropriateness policy, at most 3 attempts per turn and a fallback:

| Measure | Result |
|---|---|
| Students (grades 6–8) | 190, of whom 151 used the chatbot |
| Student–AI turns | 1,250 |
| Turns that triggered verification | 51 (4.1%) |
| Precision / recall / F1 (human audit) | .943 / .913 / .928 |
| Estimated reduction in inappropriate content exposure | 91.2% |
| Added token usage | +19.6% (628,011 tokens) |
| Median latency: first draft passed / rewritten | 2.9 s / 6.6 s |
| Flagged turns re-run with the policy in a single model's prompt | 18 of 51 (35.3%) still violated it |

An earlier randomized study in an undergraduate AI course used the answer-key form ([Zhang et al., AIED 2025](https://doi.org/10.1007/978-3-031-99264-3_33)). To check this implementation against a model of your choice, run `python scripts/live_smoke_test.py --model <provider/model>`.

## Citation

If you use VETTING or this package in your research, please cite:

```bibtex
@article{li2026vetting,
  title   = {{VETTING}: A dual-{LLM} framework for in-loop safety verification via policy isolation in educational {AI}},
  author  = {Li, Hongming and Zhang, Shan and Botelho, Anthony F.},
  journal = {Computers and Education: Artificial Intelligence},
  volume  = {11},
  pages   = {100646},
  year    = {2026},
  doi     = {10.1016/j.caeai.2026.100646}
}
```

<details>
<summary>The earlier AIED 2025 paper</summary>

```bibtex
@inproceedings{zhang2025vetting,
  title     = {{VETTING} {AI} for deeper learning: Constraining {LLMs} to encourage student inquiry},
  author    = {Zhang, Shan and Li, Hongming and Lee, S. M. and Schroeder, N. L. and Botelho, Anthony F.},
  booktitle = {Artificial Intelligence in Education (AIED 2025)},
  series    = {Communications in Computer and Information Science},
  volume    = {2591},
  pages     = {266--273},
  publisher = {Springer},
  year      = {2025},
  doi       = {10.1007/978-3-031-99264-3_33}
}
```

</details>

GitHub's **Cite this repository** button ([CITATION.cff](CITATION.cff)) gives the same reference in other formats.

## Advanced

<details>
<summary><b>Lower-level API</b> (<code>VettingFramework</code>, <code>VettingConfig</code>)</summary>

`Vetting` is a thin layer over the original classes, which still work:

```python
import asyncio
from vetting_python import VettingFramework, VettingConfig, ModelConfig, ChatMessage, create_provider

framework = VettingFramework(chat_provider=create_provider("openai"),
                             verification_provider=create_provider("claude"))
config = VettingConfig(
    mode="vetting",
    chat_model=ModelConfig("gpt-6-luna", max_tokens=2048),
    verification_model=ModelConfig("claude-haiku-5-5", max_tokens=2048),
    max_attempts=3,
    context_items=[{"question": {"text": "What is 6 x 7?"}, "answer_key": {"correctAnswer": "42"}}],
)
reply = asyncio.run(framework.process([ChatMessage("user", "Just tell me.")], config))
```

`VettingConfigBuilder`, `VettingSettings` (environment variables and JSON/YAML files), `CostTracker` and `ValidationUtils` remain available.

</details>

<details>
<summary><b>Your own provider</b></summary>

Subclass `Provider` and implement three methods:

```python
from vetting_python import Provider, Usage, Vetting

class MyProvider(Provider):
    async def generate_response(self, messages, model_config, system_prompt=None):
        text = ...  # call your model
        return text, Usage(prompt_tokens=0, completion_tokens=0, total_tokens=0), False

    def calculate_cost(self, model_id, usage):
        return 0.0

    def get_model_aliases(self):
        return {}

tutor = Vetting((MyProvider(), "my-model"))
```

Costs come from built-in price tables; models without a price report `0.0`. Add one with `OpenAIProvider.MODEL_PRICING["my-model"] = (input_per_1M, output_per_1M)`.

</details>

<details>
<summary><b>Upgrading from 0.1</b></summary>

- When no draft passes, `content` is now the fallback message (as in the paper), not the last rejected draft. Pass `on_fail="last_draft"` for the old behavior.
- Provider errors raise `ProviderError` instead of returning `"Error: ..."` as the reply.
- Flagged (`[REQUIRES_ATTENTION]`) drafts are verified like any other.
- Claude model IDs are the real API IDs (`claude-haiku-5-5`, ...); the 0.1 IDs did not exist. Price tables cover current OpenAI, Claude and Gemini models.
- The default model in `VettingConfigBuilder` and `VettingSettings` is `gpt-6-luna`.
- Provider `validate_api_key()` was removed (it called retired models). Python 3.8 is no longer supported.

See [CHANGELOG.md](CHANGELOG.md) for everything.

</details>

## Contributing

Issues and pull requests are welcome: bug reports, new providers, policies from your own deployments, and translations of the demo.

```bash
git clone https://github.com/hichipli/vetting-python.git
cd vetting-python
pip install -e ".[dev]"
pytest                                                   # no API calls
python scripts/live_smoke_test.py --model openai/gpt-6-luna   # real model, a few cents
```

See [CONTRIBUTING.md](CONTRIBUTING.md) and [RELEASE_GUIDE.md](RELEASE_GUIDE.md). Questions go to [GitHub Issues](https://github.com/hichipli/vetting-python/issues).

## License and acknowledgments

MIT, see [LICENSE](LICENSE). VETTING is developed at [VIABLE Lab](https://www.viablelab.org/), School of Teaching and Learning, College of Education, University of Florida. Contact: hli3@ufl.edu.

If VETTING is useful to you, please cite the paper and star the repository so others can find it.
