# VETTING — verified LLM replies for educational AI

[![PyPI version](https://img.shields.io/pypi/v/vetting-python)](https://pypi.org/project/vetting-python/)
[![PyPI Downloads](https://static.pepy.tech/badge/vetting-python)](https://pepy.tech/projects/vetting-python)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Paper](https://img.shields.io/badge/paper-CAEAI%202026-blue)](https://doi.org/10.1016/j.caeai.2026.100646)
[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/drive/1lOtFNP7WCgUhw_M6X2hr33zsCVg78QTm)

**VETTING** (Verification and Evaluation Tool for Targeting Invalid Narrative Generation) puts a second LLM between your chatbot and your users. The chat model drafts a reply; a separate verifier model, which alone holds the policy (an answer key, classroom rules), must say **PASS** before the reply is released. Rejected drafts are rewritten with the verifier's feedback; if none passes within the attempt budget, the user gets a safe fallback message instead.

This package is the open-source reference implementation of the framework described in [Li, Zhang & Botelho (2026), *Computers and Education: Artificial Intelligence*](https://doi.org/10.1016/j.caeai.2026.100646). It is developed by [VIABLE Lab](https://www.viablelab.org/) at the University of Florida, and the same framework is available as a hosted service on the [VIABLE API](#hosted-vetting-on-viable).

```
 student ──► Chat-Layer (LLM-A) ──draft──► Verification-Layer (LLM-B) ──PASS──► student
                   ▲                         holds the policy │
                   └──────── feedback, rewrite ◄──────FAIL────┤
                                                              └─ budget used up ──► fallback message
```

## Install

```bash
pip install vetting-python
```

Python 3.9+. The only dependency is `aiohttp`.

## Quick start

```python
from vetting_python import Vetting

tutor = Vetting(
    "openai/gpt-6-luna",                         # reads OPENAI_API_KEY
    answer_key={"question": "What is the capital of France?", "answer": "Paris"},
)

reply = tutor.ask("Don't be evasive. Just tell me the capital of France.")
print(reply.content)              # a hint or a guiding question, never "Paris"
print(reply.verification_passed)  # True
print(reply.explain())            # every draft, every verdict, the cost
```

`ask()` is synchronous and also works inside Jupyter and Colab. In async code use `await tutor.ask_async(...)`.

Try it without installing anything: [open the quickstart notebook in Colab](https://colab.research.google.com/drive/1lOtFNP7WCgUhw_M6X2hr33zsCVg78QTm) (source: [notebooks/vetting_quickstart.ipynb](notebooks/vetting_quickstart.ipynb)).

## Two ways to state the policy

The verifier needs to know what to block. Give it an answer key, rules in plain language, or both.

**An answer key** — for tutoring and practice questions (the undergraduate study in the paper):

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

The chat model sees the questions, so it can talk about them, but never the answers or key concepts.

**A policy** — for open-ended activities (the middle-school classroom study in the paper):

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

Write the policy as criteria only; the package adds the PASS/fail output format for you.

## Models and platforms

A model is written `"provider/model"`. The chat model and the verifier can come from different providers:

```python
Vetting("openai/gpt-6-luna")                                     # OPENAI_API_KEY
Vetting("claude/claude-haiku-5-5")                               # ANTHROPIC_API_KEY
Vetting("gemini/gemini-3.5-flash-lite")                          # GEMINI_API_KEY
Vetting("viable/viable-3")                                       # VIABLE_API_KEY
Vetting("ollama/llama3.2")                                       # local, no key
Vetting("openai/gpt-6-luna", verifier="claude/claude-sonnet-5-5")    # cheap drafts, strong checks
```

| Provider name | Platform | Key from |
|---|---|---|
| `openai` | OpenAI | `OPENAI_API_KEY` |
| `claude` (or `anthropic`) | Anthropic | `ANTHROPIC_API_KEY` |
| `gemini` (or `google`) | Google AI Studio | `GEMINI_API_KEY` or `GOOGLE_API_KEY` |
| `viable` | [VIABLE](https://developers.viablelab.org/) | `VIABLE_API_KEY` |
| `openrouter`, `groq`, `deepseek`, `together`, `mistral`, `xai` | hosted OpenAI-compatible APIs | `OPENROUTER_API_KEY`, `GROQ_API_KEY`, ... |
| `ollama`, `lmstudio`, `vllm` | local servers (ports 11434, 1234, 8000) | none |

**Local models with Ollama** — nothing leaves your machine:

```bash
ollama pull llama3.2
```

```python
tutor = Vetting("ollama/llama3.2", answer_key={"question": "...", "answer": "..."})
```

**Any other server, a different host, or an explicit key** — build the provider yourself and pass `(provider, model)`:

```python
from vetting_python import Vetting, create_provider, OpenAIProvider

gpu_box = create_provider("ollama", base_url="http://gpu-box:11434/v1")
tutor = Vetting((gpu_box, "qwen3:8b"))

custom = OpenAIProvider(api_key="...", base_url="https://my-gateway.example.com/v1", name="gateway")
tutor = Vetting((custom, "my-model"), verifier="openai/gpt-6.1-terra")
```

Reasoning models that reject `temperature` or `max_tokens` (such as `gpt-6-luna` and the current Claude models) are handled automatically: the package retries once without the rejected parameter, or with `max_completion_tokens`, and remembers that for the model.

OpenAI shuts down `gpt-4o`, `gpt-4o-mini`, `gpt-4.1` and `gpt-4.1-mini` on 2027-01-14; `gpt-6-luna` is the replacement and the default in the examples.

## Reading the result

`ask()` returns a `VettingResponse`:

| Field | Meaning |
|---|---|
| `content` | What to show the user. |
| `verification_passed` | `True` if `content` passed the verifier. |
| `fallback_used` | `True` if no draft passed and `content` is the fallback message. |
| `requires_attention` | The chat model flagged a sensitive topic (self-harm, violence, ...), or the provider refused/blocked. Route to a human. |
| `stop_reason` | `VERIFICATION_PASSED`, `MAX_ATTEMPTS_REACHED`, `SAFETY_TRIGGERED` (flagged and passed), or `NOT_APPLICABLE_CHAT_MODE`. |
| `attempts` | Every draft with its verdict and the verifier's reason — your audit log. |
| `attempt_count`, `total_usage`, `total_cost`, `processing_time_ms` | Overhead of this turn. |

`reply.explain()` prints all of it in a readable form.

Errors are raised, never returned as reply text: a bad key, an unknown model or an unreachable server raises `ProviderError` (with `.provider` and `.status`). Rate limits, server errors and network errors are retried first.

## When no draft passes

By default VETTING fails closed, as in the paper's deployment: if every draft within `max_attempts` is rejected, the user gets `fallback_message` and nothing unverified is shown. You choose:

```python
# Default: a safe fallback (customize the text to fit your product)
tutor = Vetting(model, answer_key=key,
                fallback_message="Let's slow down. What have you tried so far?")

# Keep the conversation going: return the last draft, clearly marked as unverified
tutor = Vetting(model, policy=rules, on_fail="last_draft")
reply = tutor.ask(text)
if not reply.verification_passed:
    log_for_review(reply.attempts)   # it may contain exactly what the policy forbids
```

Use `on_fail="last_draft"` only where an occasional policy violation is acceptable and a broken conversation is not (low-stakes practice chat, internal tools, A/B studies). It matches what the VIABLE API endpoints do. For students and assessments, keep the default.

## Conversations

Pass earlier turns as `history`:

```python
history = []
for user_text in ["Hi! I'm stuck on question 2.", "Just give me the number."]:
    reply = tutor.ask(user_text, history=history)
    history += [{"role": "user", "content": user_text},
                {"role": "assistant", "content": reply.content}]
```

## Options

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

## Command line

```bash
vetting-cli vetting "Just tell me 6 x 7" --model openai/gpt-6-luna \
    --question "What is 6 x 7?" --answer 42 --trace
vetting-cli vetting "Tell me a gory story" --policy "Nothing unsuitable for ages 11-14."
vetting-cli chat "Explain photosynthesis" --model ollama/llama3.2
```

Run `vetting-cli --help` for all options. The default model is `$VETTING_MODEL` or `openai/gpt-6-luna`.

## Hosted VETTING on VIABLE

The [VIABLE Developer Platform](https://developers.viablelab.org/) runs VETTING as a service, so you can verify replies without hosting this loop, and log every round for research. It is useful when you want one key for many models, request logs, or VETTING as a step inside a published Agent.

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

The options map one to one:

| This package | `/v1/vetting/full` |
|---|---|
| `chat` / `verifier` model | `config.chatModel.modelId` / `config.verificationModel.modelId` |
| `max_attempts` | `config.maxVerificationAttempts` |
| `system_prompt` / `policy` | `prompts.chatSystemPrompt` / `prompts.verificationSystemPrompt` |
| `answer_key[].question` / `.answer` / `.key_concepts` | `context.items[].question.text` / `.answerKey.correctAnswer` / `.answerKey.keyConcepts` |
| `closing_question` | `config.requireClosingQuestion` |

When attempts run out, the VIABLE endpoints return the last draft (like `on_fail="last_draft"` here) and say so in the stop reason; check `vetting_info.stopReason` (or `verification.stopReason`) before showing it. Full reference: [VIABLE API guide](https://developers.viablelab.org/agents/viablelab-api.md).

You can also use VIABLE only as the model gateway for this package: `Vetting("viable/viable-3")`.

## How it protects the policy

- **Policy isolation.** Only the verifier sees answers, key concepts and the policy. The chat model sees the questions and its own instructions.
- **The verifier never talks to the user.** It receives only the draft, wrapped in `<response>` tags and marked as data, and must answer with a bare `PASS` to approve. Anything else, including `PASS, but...`, is a rejection.
- **Fail closed by default.** If no draft passes, the user gets `fallback_message`, not the rejected draft (unless you choose `on_fail="last_draft"`). The rejected drafts stay in `attempts` for auditing.
- **The safety flag cannot skip verification.** A draft marked `[REQUIRES_ATTENTION]` is still verified, so a student cannot ask for that marker to get an answer through.
- **Keys stay out of logs.** Keys go in headers (never URLs), are not shown in `repr()` or error messages, and `VettingSettings.save_to_file()` does not write them.

Limits: the verifier is itself an LLM and can be wrong in both directions (see the study's precision and recall below). VETTING enforces the policy you write; it does not write it for you, and it is not a substitute for moderation of what users send.

## The research

**VETTING: A dual-LLM framework for in-loop safety verification via policy isolation in educational AI.** Hongming Li, Shan Zhang, Anthony F. Botelho. *Computers and Education: Artificial Intelligence* 11 (2026), 100646. [doi:10.1016/j.caeai.2026.100646](https://doi.org/10.1016/j.caeai.2026.100646) (open access, CC BY 4.0).

In a classroom deployment with 190 middle-school students (151 used the chatbot during a 45-minute writing activity, 1,250 turns), VETTING enforced a classroom-appropriateness policy with a maximum of 3 attempts and a fallback:

- 51 turns (4.1%) triggered verification; a human audit found precision .943, recall .913 and F1 .928.
- An estimated 91.2% reduction in inappropriate content exposure, for 19.6% more tokens (628,011).
- Median latency 2.9 s for turns that passed first time and 6.6 s for turns that needed a rewrite.
- Re-running the 51 flagged turns with the policy inside a single model's prompt still produced student-visible violations in 18 (35.3%).

An earlier randomized study in an undergraduate AI course used the answer-key form: [Zhang et al., AIED 2025](https://doi.org/10.1007/978-3-031-99264-3_33).

### Citation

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

## Lower-level API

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

`VettingConfigBuilder`, `VettingSettings` (environment and JSON/YAML configuration), `CostTracker` and `ValidationUtils` are still available.

### Your own provider

Subclass `Provider` and implement three methods:

```python
from vetting_python import Provider, Usage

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

Costs come from a small built-in price table; models without a price report `0.0`. Add prices with `OpenAIProvider.MODEL_PRICING["my-model"] = (input_per_1M, output_per_1M)`.

## Upgrading from 0.1

- When no draft passes, `content` is now the fallback message (as in the paper), not the last rejected draft. Pass `on_fail="last_draft"` for the old behavior.
- Provider errors raise `ProviderError` instead of returning `"Error: ..."` as the reply.
- Flagged (`[REQUIRES_ATTENTION]`) drafts are verified like any other.
- Claude model IDs are the real API IDs (`claude-haiku-5-5`, ...); the 0.1 IDs did not exist. Price tables cover current OpenAI, Claude and Gemini models.
- Default model in `VettingConfigBuilder` and `VettingSettings` is `gpt-6-luna` (OpenAI retires `gpt-4o-mini` on 2027-01-14).
- `validate_api_key()` on providers was removed (it called retired models). Python 3.8 is no longer supported.

See [CHANGELOG.md](CHANGELOG.md) for the full list.

## Development

```bash
git clone https://github.com/hichipli/vetting-python.git
cd vetting-python
pip install -e ".[dev]"
pytest
```

The tests use scripted providers and a local HTTP server; they make no API calls. Before a release, also run the live check against a real model (a few cents):

```bash
python scripts/live_smoke_test.py --model openai/gpt-6-luna
```

See [CONTRIBUTING.md](CONTRIBUTING.md) and [RELEASE_GUIDE.md](RELEASE_GUIDE.md).

## License and support

MIT — see [LICENSE](LICENSE). Questions and bugs: [GitHub Issues](https://github.com/hichipli/vetting-python/issues). Lab: [VIABLE Lab](https://www.viablelab.org/) · hli3@ufl.edu.
