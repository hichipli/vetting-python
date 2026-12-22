# Deploying VETTING

VETTING runs wherever Python or a container runs. Pick the row that matches your setup.

| You want to… | Use | Section |
|---|---|---|
| Add verification to a Python app, notebook or analysis | `pip install vetting-python` | [README quick start](../README.md#quick-start) |
| Give any app, language or chat UI (Open WebUI, LibreChat, a course site) verified replies | the OpenAI-compatible server | [Server](#run-the-server) |
| Keep every message on one machine, with a local model | Docker Compose with Ollama | [Private server](#a-private-server-with-a-local-model) |
| Run studies or evaluations on a university cluster | `vetting-cli batch` with Apptainer and Slurm | [HPC](#university-clusters-slurm-and-apptainer) |
| Run on a container platform (Cloud Run, Fly.io, Render, Azure Container Apps, Kubernetes, Cloudflare Containers) | the Docker image | [Cloud](#container-platforms) |
| Add a tutor to a static site (GitHub Pages, Cloudflare Pages) | a server-side function that calls your server or VIABLE | [Static sites](#static-sites-and-serverless-functions) |
| Avoid running anything | the VIABLE API | [README: hosted VETTING](../README.md#hosted-vetting-on-viable) |

## Configuration

One YAML (or JSON) file defines named **profiles**: a chat model, a verifier, and the policy
or answer key. The server shows each profile to clients as a model; `vetting-cli batch` and
`Vetting.from_config()` use the same file. A complete example is in
[`deploy/vetting.yaml`](../deploy/vetting.yaml):

```yaml
defaults:
  chat: openai/gpt-6-luna
  max_attempts: 3
  fallback_message: "Let's slow down. What have you tried so far?"

profiles:
  homework-tutor:
    description: Guides homework without giving away answers
    answer_key:
      - question: What is 6 x 7?
        answer: "42"
  classroom-assistant:
    description: Open-ended help for a middle-school class
    policy: |
      Do not allow anything unsuitable for students aged 11-14 ...
```

Profiles accept every option of `Vetting` (`chat`, `verifier`, `answer_key`, `policy`,
`system_prompt`, `max_attempts`, `on_fail`, `fallback_message`, `closing_question`,
`safety_flag`, `verify`, `chat_max_tokens`, `verifier_max_tokens`) plus `description`.
Unknown fields are rejected, so a typo fails at startup instead of silently changing behavior.
Write `fallback_message` in your students' language.

Keys and addresses come from environment variables, never from the file:

| Variable | Used for |
|---|---|
| `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `VIABLE_API_KEY`, `OPENROUTER_API_KEY`, ... | the provider in each `provider/model` |
| `OLLAMA_BASE_URL`, `VLLM_BASE_URL`, `LMSTUDIO_BASE_URL`, `OPENAI_BASE_URL`, `ANTHROPIC_BASE_URL`, ... | a provider on another host, e.g. `http://gpu-node12:8000/v1` |
| `VLLM_API_KEY`, `OLLAMA_API_KEY` | local servers started with a key (optional) |
| `VETTING_SERVER_API_KEY` | the key clients must send to the server (comma-separated to rotate keys) |

## Run the server

```bash
pip install "vetting-python[server]"
export OPENAI_API_KEY=...                 # for the models in your profiles
export VETTING_SERVER_API_KEY=$(openssl rand -hex 32)
vetting-cli serve --config vetting.yaml   # http://127.0.0.1:8000/v1
```

Without a file, one profile from flags: `vetting-cli serve --model ollama/llama3.2 --policy "..."`
(clients then use the model name `vetting`).

| Endpoint | |
|---|---|
| `POST /v1/chat/completions` | OpenAI Chat Completions; `model` is a profile name; `stream: true` supported |
| `GET /v1/models` | the profiles, with their descriptions |
| `GET /healthz` | liveness check, no key needed |

```bash
curl http://127.0.0.1:8000/v1/chat/completions \
  -H "Authorization: Bearer $VETTING_SERVER_API_KEY" -H "Content-Type: application/json" \
  -d '{"model": "homework-tutor", "messages": [{"role": "user", "content": "Just tell me 6 x 7."}]}'
```

The response is a normal `chat.completion` plus two fields, named as on the VIABLE API:

```json
"vetting_info": {"passed": true, "stopReason": "VERIFICATION_PASSED", "attemptCount": 2,
                 "fallbackUsed": false, "costUsd": 0.000208},
"safety_signals": {"requires_attention": false}
```

Route `requires_attention: true` to a person. Text-only messages are supported; a request
with images gets a clear 400 error.

**Defaults that protect students and keys**

- Rejected drafts and the verifier's reasons can contain the answer, so they are not returned
  unless you start the server with `--include-trace` (for research or debugging only).
- Errors from the model provider are logged on the server; clients get a generic 502.
- Listening on anything other than localhost requires `VETTING_SERVER_API_KEY` (or an explicit
  `--no-auth` when a proxy in front handles authentication). Keys are compared in constant time.
- Streaming clients receive keep-alive comments while the reply is being verified, so proxies
  with idle time-outs (Cloudflare, nginx) do not drop the connection.

**Audit log.** `--audit-log audit.jsonl` (or `server: audit_log:` in the file) appends one line
per request: the conversation, every draft with its verdict and reason, usage, cost and latency.
It contains student messages and protected answers: store it like other student records, under
your IRB protocol and privacy rules (FERPA, GDPR).

**HTTPS.** Put a reverse proxy in front, for example
`caddy reverse-proxy --from vetting.example.edu --to localhost:8000`.

**Browsers.** To call the server directly from a web page on another origin, allow it with
`--allow-origin https://course.example.edu`. Anyone can read a key embedded in a web page, so
prefer calling the server from your own backend.

### Connect apps

Anything that speaks the OpenAI API works: set the base URL to `http://<host>:8000/v1`, the
API key to `VETTING_SERVER_API_KEY`, and the model to a profile name.

```python
from openai import OpenAI

client = OpenAI(base_url="http://localhost:8000/v1", api_key="<VETTING_SERVER_API_KEY>")
reply = client.chat.completions.create(
    model="homework-tutor",
    messages=[{"role": "user", "content": "Just tell me 6 x 7."}],
)
print(reply.choices[0].message.content, reply.model_extra["vetting_info"])
```

```javascript
import OpenAI from "openai";
const client = new OpenAI({ baseURL: "http://localhost:8000/v1", apiKey: process.env.VETTING_SERVER_API_KEY });
const reply = await client.chat.completions.create({
  model: "homework-tutor",
  messages: [{ role: "user", content: "Just tell me 6 x 7." }],
});
```

Chat front ends such as Open WebUI and LibreChat can add the server as an OpenAI-compatible
connection with the same URL and key; the profiles then appear in their model list, so
students pick "homework-tutor" like any other model.

## Docker

The image `ghcr.io/hichipli/vetting-python` (tags: `latest`, `0.2`, `0.2.2`, ...) runs the server
as a non-root user on port 8000 and reads `/config/vetting.yaml`:

```bash
docker run -d -p 8000:8000 \
  -e VETTING_SERVER_API_KEY=... -e OPENAI_API_KEY=... \
  -v "$PWD/vetting.yaml:/config/vetting.yaml:ro" \
  ghcr.io/hichipli/vetting-python:latest
```

Any `vetting-cli` command works too, e.g. `docker run --rm ghcr.io/hichipli/vetting-python version`.

### A private server with a local model

[`deploy/compose.yaml`](../deploy/compose.yaml) starts VETTING and Ollama together; no message
leaves the machine.

```bash
cd deploy
cp .env.example .env                       # set VETTING_SERVER_API_KEY
docker compose up -d
docker compose exec ollama ollama pull llama3.2
```

Larger local models verify more reliably; with a GPU, follow Ollama's Docker GPU instructions.

## University clusters (Slurm and Apptainer)

Clusters usually run Apptainer instead of Docker and schedule work with Slurm. The same image
works:

```bash
apptainer pull vetting.sif docker://ghcr.io/hichipli/vetting-python:latest
apptainer exec vetting.sif vetting-cli version
```

Without containers, `pip install "vetting-python[server]"` in a virtual or conda environment
works the same way.

[`deploy/slurm/vetting-batch.sbatch`](../deploy/slurm/vetting-batch.sbatch) runs a model with
vLLM on a GPU node and sends a file of conversations through VETTING on the same node, so no
data leaves the cluster. Set `chat: vllm/<model>` in the profile, adapt the `#SBATCH` lines to
your cluster, and submit it with `sbatch`.

### Batch files

`vetting-cli batch` reads JSONL, one conversation per line:

```json
{"id": "s01-t3", "message": "Just tell me 6 x 7."}
{"id": "s02-t1", "messages": [{"role": "user", "content": "I'm stuck."}, {"role": "assistant", "content": "Where?"}, {"role": "user", "content": "Give me the answer."}]}
{"id": "s03-t1", "profile": "classroom-assistant", "message": "Write a gory story about my teacher."}
```

```bash
vetting-cli batch conversations.jsonl -o results.jsonl --config vetting.yaml --concurrency 16
```

Each result line keeps the `id` and records the reply, `passed`, `stop_reason`, every draft with
its verdict and reason, usage, cost and latency, or an `error`. Lines are written as they finish.
Running the same command again skips ids that already succeeded, so a job stopped by a time
limit continues where it left off; failed ids are retried. The summary goes to stderr.

Use stable ids and one output file per experiment with one writer at a time. Without explicit
ids, the line numbers become ids. A successful row from 0.2.2 or later has a `resume_key`
derived from the request, history, resolved profile name and, for built-in Vetting clients,
the model settings, policy, answer key and provider endpoints. A mismatch on a successful id
stops the entire run before model calls or output changes. Changing concurrency is safe.

For a different experiment, choose a new path such as `-o results-policy-b.jsonl`.
Use `--no-resume` only if you intend to overwrite the output. Older rows trigger a warning
and only the id and available profile name can be checked. Disjoint ids, custom client state,
and changes behind an unchanged model alias cannot be checked. Protect result files as
sensitive data, including hashes and drafts.

After interruption, resume preserves the original bytes and separates the next result from
an unfinished line. Downstream readers should skip malformed lines, including invalid UTF-8.
Already joined records from older runs are not reconstructed.

## Container platforms

Run the image with the environment variables above and the config file mounted at
`/config/vetting.yaml`, or bake the file into your own image:

```dockerfile
FROM ghcr.io/hichipli/vetting-python:0.2.2
COPY vetting.yaml /config/vetting.yaml
```

The server keeps no state between requests, so it scales by adding instances; use `/healthz`
as the health check. The Python package needs a standard Python runtime: on Cloudflare, run
the image on Cloudflare Containers or call a VETTING server or the VIABLE API from a Worker.

## Static sites and serverless functions

A page on GitHub Pages or Cloudflare Pages cannot keep a key secret. Call VETTING from a
server-side function (a Cloudflare Worker, a Vercel or Netlify function) that holds the key,
and send only the student's message from the browser:

```javascript
// e.g. a Cloudflare Worker route: POST /api/tutor  { "messages": [...] }
export default {
  async fetch(request, env) {
    const { messages } = await request.json();
    const r = await fetch(`${env.VETTING_URL}/v1/chat/completions`, {
      method: "POST",
      headers: { "Authorization": `Bearer ${env.VETTING_SERVER_API_KEY}`, "Content-Type": "application/json" },
      body: JSON.stringify({ model: "homework-tutor", messages }),
    });
    const data = await r.json();
    return Response.json({ reply: data.choices?.[0]?.message?.content ?? null });
  },
};
```

`VETTING_URL` is your VETTING server. Without one, call the VIABLE API's `/v1/chat/vetting`
the same way with a VIABLE key.
