import shlex
from collections.abc import Mapping
from pathlib import Path

from botbox.agents.Agent import Agent
from botbox.agents.HomeFiles import HomeFiles
from botbox.agents.pi.OpenRouterKey import OpenRouterKey
from botbox.agents.pi.ProviderKey import ProviderKey
from botbox.agents.with_env import with_env

AUTH = "auth.json"
MODELS = "models.json"
AGENT_DIR = ".pi/agent"
TOOL_TIMEOUT_EXTENSION = "/usr/local/lib/botbox/tool-timeout.ts"


class PiAgent(Agent):
    """pi, on OpenRouter or any provider defined in models.json."""

    image = "botbox-pi:latest"
    dockerfile = Path(__file__).with_name("Dockerfile")
    home = "/home/user"
    sessions_dir = ".pi/agent/sessions"
    allow: tuple[str, ...] = ()
    """Nothing: the credential proxy reaches the provider."""
    credential_source: OpenRouterKey | ProviderKey
    """The key the proxy sends upstream: OpenRouter's, or a custom provider's from models.json."""

    def __init__(
        self,
        provider: str,
        model: str | None = None,
        *,
        api_key: str | None = None,
        host_home: Path | None = None,
        tool_timeout: float = 0,
    ) -> None:
        if tool_timeout < 0:
            raise ValueError(f"tool_timeout is in seconds and must be 0 or more: {tool_timeout!r}")
        self.provider = provider
        self.model = model
        self.api_key = api_key
        self.tool_timeout = tool_timeout
        self.env: Mapping[str, str] = (
            {"BOTBOX_TOOL_TIMEOUT": f"{tool_timeout:g}"} if tool_timeout else {}
        )
        self.host_home = Path.home() / ".pi" / "agent" if host_home is None else host_home
        if provider == "openrouter":
            self.credential_source = OpenRouterKey(self.host_home / AUTH, api_key)
        elif api_key is not None:
            raise ValueError(
                f"provider {provider!r} takes its key from {MODELS}; api_key is for openrouter"
            )
        else:
            self.credential_source = ProviderKey(self.host_home / MODELS, provider)

    def command(self, prompt: str, resume: str | bool = False) -> str:
        command = f"pi -p {shlex.quote(prompt)} --mode json"
        # pi 1.0 rejects --provider without --model; before, it ignored it and picked the default.
        if self.model is not None:
            command += f" --provider {shlex.quote(self.provider)} --model {shlex.quote(self.model)}"
        if self.tool_timeout:
            command += f" -e {TOOL_TIMEOUT_EXTENSION}"
        if resume is True:
            command += " --continue"
        elif isinstance(resume, str):
            command += f" --session {shlex.quote(resume)}"
        return with_env(self.env, command)

    def stage_auth(self, home: HomeFiles) -> None:
        source = self.credential_source
        home.write(f"{AGENT_DIR}/{AUTH}", source.placeholder(), mode=0o600)
        if isinstance(source, ProviderKey):
            models = source.models()
        else:
            host = self.host_home / MODELS
            models = source.models(host if self.api_key is None and host.is_file() else None)
        home.write(f"{AGENT_DIR}/{MODELS}", models)
