# pi

`PiAgent` runs the pi coding agent against a model provider: one of pi's built-ins, or one you define in `~/.pi/agent/models.json`.

```python
PiAgent(
    provider: str,
    model: str | None = None,
    *,
    api_key: str | None = None,
    tool_timeout: float = 0,
)
```

| Option         | Default       | Meaning                                                  |
| -------------- | ------------- | -------------------------------------------------------- |
| `provider`     | required      | passed as `--provider`, with `model` only                |
| `model`        | the CLI's own | passed as `--model`                                      |
| `api_key`      | `None`        | the OpenRouter key, instead of the host login            |
| `tool_timeout` | `0`, no limit | seconds per bash call; see [Tool timeout](#tool-timeout) |

`provider` comes first because it decides which host the proxy admits. pi takes `--provider` only with `--model`, so with no `model` pi picks its own default model, which may belong to another provider in `auth.json`.

```python
agent = PiAgent("openrouter", "qwen/qwen3-coder")
async with Botbox(agent) as box:
    result = await box.run(agent.command("Fix the tests"), output="runs/fix")
```

## Providers

- `openrouter`: OpenRouter, reached through the credential proxy. The CONNECT proxy admits no host for it.
- Any other name: a provider defined in `~/.pi/agent/models.json`, reached through the credential proxy. It must use `api` `openai-completions` and an `https` `baseUrl` on port 443. `models.json` may carry comments and trailing commas, as pi allows. `api_key` raises `ValueError`: the key comes from `models.json`.

## Credentials

On `openrouter`, the key stays on the host. By default it is the `openrouter` key in `~/.pi/agent/auth.json`, read on the host; pass `api_key` to use another. The box gets a placeholder key, and a `models.json` holding only `openrouter`, from the host's `models.json` if it has one, with its `apiKey` and `headers` dropped, each model's `headers` dropped, and its `baseUrl` at the credential proxy. A model there that sets its own `baseUrl` raises `ValueError` when the run starts, since it would go around the proxy. The proxy adds `Authorization: Bearer <key>` to `POST /api/v1/chat/completions` and refuses every other path, so the box can't read the key's metadata or balance. The key must be a literal. One that is a `!command` or an env var name raises `ValueError` when the run starts.

For any other provider, the key is the provider's `apiKey` in `~/.pi/agent/models.json`, read on the host. The box gets an empty `auth.json`, and a `models.json` holding only that provider, with a placeholder `apiKey`, its `headers` and each model's `headers` dropped, and its `baseUrl` at the credential proxy. The proxy adds `Authorization: Bearer <key>` to `POST <baseUrl path>/chat/completions` on the `baseUrl`'s host and refuses every other path. When the run starts, `ValueError` is raised for a provider missing from `models.json`, another `api`, a `baseUrl` that is not `https` on 443, a model with its own `baseUrl`, or a key that is missing, a `!command` or an env var name.

With `output`, `transcripts/` there is mounted over `~/.pi/agent/sessions`. The staged credentials sit outside it.

`agent.command(prompt, resume=True)` continues the latest session;
`agent.command(prompt, resume="<session-id>")` resumes a specific session. Keep the earlier run's
transcripts in `output/transcripts/` (or copy them there) and use the same `workdir` on both runs.
With no `resume`, `command()` starts a new session.

## Tool timeout

pi's bash tool has no timeout unless the model asks for one. `tool_timeout` caps every bash call at that many seconds, whatever the model asks for. A call that runs out has its process tree killed, and the model gets "Command timed out after N seconds" and carries on. botbox does this with a pi extension baked into the image, loaded with `-e` only when `tool_timeout` is set.

## Stdout events

The pi image drops `tool_execution_update` events from pi's JSON stdout before Docker captures it. These events repeat the partial tool output and can grow large. `tool_execution_end` still carries the tool's final result, and other events and stderr are unchanged. pi's exit code is preserved.

What runs in the container: [How It Works](../explanation/#pi).
