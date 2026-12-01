"""A real pi session on a custom provider, billed. Needs OPENROUTER_API_KEY.

The provider is OpenRouter under another name, defined in the host's `models.json` with the key.
The proxy sends the key, the box holds a placeholder. The run copies its home and environment
into a mount on the way out, and the test scans that and the run's output for the real key.
"""

import asyncio
import json
import re
from pathlib import Path

import pytest
from conftest import OPENROUTER_API_KEY, leaked

from botbox import Botbox, PiAgent, RunResult

KEEP = "/keep"
PROVIDER = {
    "baseUrl": "https://openrouter.ai/api/v1",
    "api": "openai-completions",
    "models": [{"id": "openai/gpt-4o-mini"}],
}


@pytest.fixture(scope="module")
def kept(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("kept")


@pytest.fixture(scope="module")
def output(kept: Path) -> Path:
    return kept / "output"


@pytest.fixture(scope="module")
def result(kept: Path, output: Path) -> RunResult:
    pi_home = kept.parent / f"{kept.name}-pi"
    pi_home.mkdir()
    models = {"providers": {"relay": {**PROVIDER, "apiKey": OPENROUTER_API_KEY}}}
    (pi_home / "models.json").write_text(json.dumps(models))
    agent = PiAgent("relay", "openai/gpt-4o-mini", host_home=pi_home)
    (kept / "home").mkdir()
    command = (
        f"({agent.command('Reply with exactly: pong')}); status=$?;"
        f' cp -a "$HOME/." {KEEP}/home/; env > {KEEP}/env.txt; exit $status'
    )
    return asyncio.run(Botbox(agent).run(command, mounts=[(kept, KEEP, "rw")], output=output))


def describe_a_pi_session_on_a_custom_provider() -> None:
    def it_exits_zero(result: RunResult, output: Path) -> None:
        assert result.exit_code == 0, (output / "stderr.txt").read_text()

    # pi exits 0 on a 401 too, so the reply is what shows the key reached the provider.
    @pytest.mark.usefixtures("result")
    def it_answers(output: Path) -> None:
        assert "pong" in (output / "stdout.txt").read_text()

    @pytest.mark.usefixtures("result")
    def it_reaches_the_provider_through_the_credential_proxy(output: Path) -> None:
        log = (output / "credentials.log").read_text()
        assert re.search(r" POST /api/v1/chat/completions 200 ", log), log

    @pytest.mark.usefixtures("result")
    def it_reaches_for_no_host_past_the_credential_proxy(output: Path) -> None:
        proxy = (output / "proxy.log").read_text()
        assert "Established connection" not in proxy
        assert [line for line in proxy.splitlines() if "Proxying refused" in line] == []

    @pytest.mark.usefixtures("result")
    def it_leaves_no_key_in_the_home_env_or_output(kept: Path) -> None:
        assert (kept / "home" / ".pi" / "agent").is_dir()
        assert leaked(kept, OPENROUTER_API_KEY) == []

    @pytest.mark.usefixtures("result")
    def it_gives_pi_a_placeholder_key_and_points_it_at_the_proxy(kept: Path) -> None:
        staged = kept / "home" / ".pi" / "agent"
        assert json.loads((staged / "auth.json").read_text()) == {}
        models = json.loads((staged / "models.json").read_text())
        assert models == {
            "providers": {
                "relay": {
                    **PROVIDER,
                    "baseUrl": "http://127.0.0.1:41894/api/v1",
                    "apiKey": "botbox-placeholder",
                }
            }
        }
