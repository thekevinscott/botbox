import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from botbox.agents.pi.ProviderKey import ProviderKey

MODULE = f"{__package__}.ProviderKey"


@pytest.fixture(autouse=True)
def collaborators() -> Iterator[None]:
    with (
        patch(f"{MODULE}.Credential", lambda injection, secret: (injection, secret)),
        patch(f"{MODULE}.Injection", lambda *args: args),
        patch(f"{MODULE}.PROXY_URL", "http://proxy"),
    ):
        yield


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return write(tmp_path / "models.json", {})


def write(path: Path, entry: dict[str, Any], name: str = "glm") -> Path:
    config = {"api": "openai-completions", "baseUrl": "https://llm.example/v1", "apiKey": "sk-1"}
    providers = {name: {**config, **entry}, "other": {"apiKey": "sk-other"}}
    path.write_text(json.dumps({"providers": providers}))
    return path


def staged(text: str) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(text)
    assert list(loaded["providers"]) == ["glm"]
    return dict(loaded["providers"]["glm"])


def describe_ProviderKey() -> None:
    def it_points_pi_at_the_proxy_through_models_json_alone() -> None:
        assert ProviderKey.env == {}

    def describe_read() -> None:
        def it_sends_the_key_to_the_chat_completions_path_on_the_base_urls_host(
            path: Path,
        ) -> None:
            read: object = ProviderKey(path, "glm").read()
            assert read == (
                ("llm.example", "/v1/chat/completions", "Authorization"),
                "Bearer sk-1",
            )

        @pytest.mark.parametrize(
            ("url", "paths"),
            [
                ("https://llm.example", "/chat/completions"),
                ("https://llm.example:443/api/v1/", "/api/v1/chat/completions"),
                ("https://llm.example/a.b", r"/a\.b/chat/completions"),
            ],
        )
        def it_matches_the_base_urls_path_literally(path: Path, url: str, paths: str) -> None:
            write(path, {"baseUrl": url})
            read: Any = ProviderKey(path, "glm").read()
            assert read[0][1] == paths

        def it_reads_the_host_file_on_every_call(path: Path) -> None:
            key = ProviderKey(path, "glm")
            key.read()
            write(path, {"apiKey": "sk-2"})
            read: object = key.read()
            assert read == (
                ("llm.example", "/v1/chat/completions", "Authorization"),
                "Bearer sk-2",
            )

        def it_reads_models_json_with_comments_and_trailing_commas(path: Path) -> None:
            path.write_text(
                '// c\n{"providers": {"glm": {"api": "openai-completions",'
                ' "baseUrl": "https://llm.example", "apiKey": "sk-1",},},}\n'
            )
            read: Any = ProviderKey(path, "glm").read()
            assert read[1] == "Bearer sk-1"

        def it_raises_for_a_missing_file(tmp_path: Path) -> None:
            with pytest.raises(FileNotFoundError):
                ProviderKey(tmp_path / "missing", "glm").read()

        def it_refuses_a_provider_missing_from_the_file(path: Path) -> None:
            with pytest.raises(ValueError, match=rf"^provider 'vllm' is not defined in {path}$"):
                ProviderKey(path, "vllm").read()

        @pytest.mark.parametrize("api", [None, "anthropic-messages"])
        def it_refuses_an_api_other_than_openai_completions(path: Path, api: str | None) -> None:
            write(path, {"api": api})
            with pytest.raises(ValueError, match=r"proxies only 'openai-completions'$"):
                ProviderKey(path, "glm").read()

        @pytest.mark.parametrize(
            "url",
            [
                None,
                "",
                "http://llm.example/v1",
                "wss://llm.example/v1",
                "https://llm.example:8443/v1",
                "https:///v1",
            ],
        )
        def it_refuses_a_base_url_not_https_on_443(path: Path, url: str | None) -> None:
            write(path, {"baseUrl": url})
            with pytest.raises(ValueError, match=r"proxies only https on port 443$"):
                ProviderKey(path, "glm").read()

        @pytest.mark.parametrize("key", [None, "", 1])
        def it_refuses_a_provider_with_no_key(path: Path, key: object) -> None:
            write(path, {"apiKey": key})
            with pytest.raises(ValueError, match=r"^provider 'glm' in .* has no apiKey$"):
                ProviderKey(path, "glm").read()

        @pytest.mark.parametrize("key", ["!op read op://vault/glm", "GLM_API_KEY", "_k1"])
        def it_refuses_a_command_or_an_env_var_name(path: Path, key: str) -> None:
            write(path, {"apiKey": key})
            with pytest.raises(ValueError, match=r"command or an env var name.*literal key"):
                ProviderKey(path, "glm").read()

    def describe_placeholder() -> None:
        def it_holds_no_key(path: Path) -> None:
            assert ProviderKey(path, "glm").placeholder() == "{}"

    def describe_models() -> None:
        def it_keeps_the_provider_alone_pointed_at_the_proxy_with_a_placeholder_key(
            path: Path,
        ) -> None:
            write(path, {"headers": {"X-Secret": "s"}, "compat": {"supportsDeveloperRole": False}})
            assert staged(ProviderKey(path, "glm").models()) == {
                "api": "openai-completions",
                "baseUrl": "http://proxy/v1",
                "apiKey": "botbox-placeholder",
                "compat": {"supportsDeveloperRole": False},
            }

        def it_drops_each_models_headers(path: Path) -> None:
            write(
                path,
                {
                    "models": [{"id": "a", "headers": {"k": "v"}}],
                    "modelOverrides": {"b": {"name": "B", "headers": {"k": "v"}}},
                },
            )
            provider = staged(ProviderKey(path, "glm").models())
            assert provider["models"] == [{"id": "a"}]
            assert provider["modelOverrides"] == {"b": {"name": "B"}}

        def it_refuses_a_model_with_its_own_base_url(path: Path) -> None:
            write(path, {"models": [{"id": "a", "baseUrl": "https://elsewhere"}]})
            with pytest.raises(ValueError, match=r"provider 'glm' model 'a' sets its own baseUrl"):
                ProviderKey(path, "glm").models()

        def it_refuses_what_read_refuses(path: Path) -> None:
            write(path, {"api": "anthropic-messages"})
            with pytest.raises(ValueError, match="openai-completions"):
                ProviderKey(path, "glm").models()
