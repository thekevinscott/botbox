import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import json5

from botbox.agents.pi.OpenRouterKey import ENV_NAME, SECRETS, without_secrets
from botbox.credential_proxy import PROXY_URL, Credential, Injection

API = "openai-completions"
PLACEHOLDER = "botbox-placeholder"


class ProviderKey:
    """A custom provider's key, its `apiKey` in the host's pi `models.json`. The credential proxy
    sends it upstream, and the box gets a placeholder key and the provider pointed at the proxy."""

    # pi takes the proxy from models.json.
    env: Mapping[str, str] = {}

    def __init__(self, path: Path, provider: str) -> None:
        self.path = path
        self.provider = provider

    def read(self) -> Credential:
        """The key as a Bearer credential for `POST <baseUrl path>/chat/completions` on the
        `baseUrl`'s host. Raises `OSError`, or `ValueError` for a provider botbox can't proxy or
        a key that is missing, a command or an env var name."""
        config, host, path = self._provider()
        key = config.get("apiKey")
        if not isinstance(key, str) or not key:
            raise ValueError(f"provider {self.provider!r} in {self.path} has no apiKey")
        if key.startswith("!") or ENV_NAME.fullmatch(key):
            raise ValueError(
                f"the apiKey of provider {self.provider!r} in {self.path} is a command or an env"
                " var name; botbox sends only a literal key"
            )
        injection = Injection(host, f"{re.escape(path)}/chat/completions", "Authorization")
        return Credential(injection, f"Bearer {key}")

    def placeholder(self) -> str:
        """`auth.json` for the box: empty, since the key is in `models.json`."""
        return "{}"

    def models(self) -> str:
        """`models.json` for the box: this provider alone, pointed at the proxy, with a
        placeholder key and stripped of headers. Raises as `read` does, and `ValueError` for a
        model with its own `baseUrl`, which would go around the proxy."""
        config, _, path = self._provider()
        provider = {k: v for k, v in config.items() if k not in SECRETS}
        for field in ("models", "modelOverrides"):
            if field in provider:
                provider[field] = without_secrets(provider[field], f"provider {self.provider!r}")
        entry = {**provider, "baseUrl": f"{PROXY_URL}{path}", "apiKey": PLACEHOLDER}
        return json.dumps({"providers": {self.provider: entry}})

    def _provider(self) -> tuple[dict[str, Any], str, str]:
        """The provider's entry, its `baseUrl`'s host, and its path without a trailing slash."""
        providers = json5.loads(self.path.read_text()).get("providers", {})
        config = providers.get(self.provider)
        if not isinstance(config, dict):
            raise ValueError(f"provider {self.provider!r} is not defined in {self.path}")
        if config.get("api") != API:
            raise ValueError(
                f"provider {self.provider!r} in {self.path} has api {config.get('api')!r};"
                f" botbox proxies only {API!r}"
            )
        url = urlparse(str(config.get("baseUrl", "")))
        if url.scheme != "https" or not url.hostname or url.port not in (None, 443):
            raise ValueError(
                f"provider {self.provider!r} in {self.path} has baseUrl"
                f" {config.get('baseUrl')!r}; botbox proxies only https on port 443"
            )
        return config, url.hostname, url.path.rstrip("/")
