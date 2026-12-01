# botbox: pi's custom provider keys stay on the host

## Summary

A `PiAgent` on a provider defined in `~/.pi/agent/models.json` used to copy the host's whole
`auth.json` and `models.json` into the box, so anything in the box could read every key in
them. Now the box gets a placeholder key and the credential proxy adds the provider's real key
to pi's requests.

## Required changes

The provider's `models.json` entry must:

- set `api` to `openai-completions` at the provider level,
- set a `baseUrl` that is `https` on port 443,
- hold a literal `apiKey`, not a `!command` or an env var name,
- set no `baseUrl` on any of its models.

```json
// before
{"providers": {"vllm": {"baseUrl": "http://gpu.lan:8000/v1", "apiKey": "VLLM_KEY",
  "models": [{"id": "m", "baseUrl": "http://other.lan/v1"}]}}}

// after
{"providers": {"vllm": {"baseUrl": "https://gpu.example/v1", "api": "openai-completions",
  "apiKey": "sk-literal-key", "models": [{"id": "m"}]}}}
```

A provider that can't meet these has no supported path in this release.

## Deprecations removed

None.

## Behavior changes without code changes

- `PiAgent(<custom provider>).allow` is `()`. The provider's host is no longer on the tinyproxy
  allow list; tools in the box that call it directly are refused.
- The proxy forwards only `POST <baseUrl path>/chat/completions`. Other paths get a 403.
- A provider missing from `models.json`, or one without a usable `baseUrl`, raises
  `ValueError` when the run starts, not when `PiAgent` is built.
- The box's `auth.json` is `{}`, and its `models.json` holds only the selected provider, without
  `headers` or any model's `headers`. Keys for other providers no longer enter the box.
- Each run on a custom provider starts the credential sidecar and writes `credentials.log` to
  `output`.

## Verification

```python
import asyncio
from pathlib import Path

from botbox import Botbox, PiAgent

output = Path("/tmp/botbox-check")
agent = PiAgent("vllm", "m")
asyncio.run(Botbox(agent).run(agent.command("Reply with exactly: pong"), output=output))
print("pong" in (output / "stdout.txt").read_text())
print("/chat/completions 200" in (output / "credentials.log").read_text())
```

Expected: `True`, then `True`.
