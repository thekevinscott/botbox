"""Models the pinned Claude Code must know. Billed; key via conftest.

claude-opus-5-5 needs 2.1.280 or newer. 2.1.296 does not know claude-fable-5-2 and gives it a
200k context window instead of 1M.
"""

import asyncio
import json
from pathlib import Path

import pytest
from conftest import ANTHROPIC_API_KEY

from botbox import Botbox, ClaudeAgent, RunResult


@pytest.fixture(scope="module")
def result(output: Path) -> RunResult:
    agent = ClaudeAgent(model="claude-opus-5-5", api_key=ANTHROPIC_API_KEY)
    return asyncio.run(Botbox(agent).run(agent.command("say ok"), output=output))


def describe_claude_opus_5_5() -> None:
    def it_exits_zero(result: RunResult, output: Path) -> None:
        streams = (output / "stdout.txt").read_text() + (output / "stderr.txt").read_text()
        assert result.exit_code == 0, streams

    @pytest.mark.usefixtures("result")
    def it_reports_no_error(output: Path) -> None:
        stdout = (output / "stdout.txt").read_text()
        assert json.loads(stdout)["is_error"] is False, stdout


def describe_claude_fable_5_2() -> None:
    @pytest.fixture(scope="module")
    def fable_output(tmp_path_factory: pytest.TempPathFactory) -> Path:
        return tmp_path_factory.mktemp("fable")

    @pytest.fixture(scope="module")
    def fable_result(fable_output: Path) -> RunResult:
        agent = ClaudeAgent(model="claude-fable-5-2")
        return asyncio.run(Botbox(agent).run(agent.command("say ok"), output=fable_output))

    @pytest.mark.usefixtures("fable_result")
    def it_gets_a_1m_context_window(fable_output: Path) -> None:
        stdout = (fable_output / "stdout.txt").read_text()
        usage = json.loads(stdout)["modelUsage"]["claude-fable-5-2"]
        assert usage["contextWindow"] == 1_000_000, stdout
