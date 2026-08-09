"""LLM providers behind one interface, so generation is swappable.

Two backends ship: Claude (default) and a local Ollama model. The Ollama path
exists for a practical reason -- it lets someone clone this repo with no API key
and no spend and still run the whole system end to end. Selected with one env var,
LLM_PROVIDER.

Both return the same LLMResult, so nothing downstream knows or cares which ran.
"""
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from rag import config


class LLMError(RuntimeError):
    """A provider call failed. Carries a message safe to show a user."""


@dataclass
class LLMResult:
    """A completion plus the accounting the observability log needs."""

    text: str
    model: str
    provider: str
    input_tokens: int = 0
    output_tokens: int = 0


@runtime_checkable
class LLMProvider(Protocol):
    """Anything that can turn a system prompt plus a user prompt into text."""

    name: str
    model: str

    def generate(self, system: str, prompt: str) -> LLMResult: ...


class AnthropicProvider:
    """Claude via the official Anthropic SDK.

    Default model is Haiku 4.5. Answering from five short retrieved chunks is an
    extraction-and-summarise task rather than a reasoning one, so the cheapest
    current model is the right default -- roughly $0.003 per question. Override
    with ANTHROPIC_MODEL if a given corpus needs more.
    """

    name = "anthropic"

    def __init__(self, model: str | None = None, api_key: str | None = None) -> None:
        self.model = model or config.ANTHROPIC_MODEL
        self._api_key = api_key if api_key is not None else config.ANTHROPIC_API_KEY
        self._client = None

    @property
    def client(self):
        if self._client is None:
            try:
                import anthropic
            except ImportError as exc:
                raise LLMError(
                    "The 'anthropic' package is not installed. "
                    "Run `pip install -r requirements.txt`, or set LLM_PROVIDER=ollama "
                    "to use a local model instead."
                ) from exc

            if not self._api_key:
                raise LLMError(
                    "ANTHROPIC_API_KEY is not set. Add it to .env, or set "
                    "LLM_PROVIDER=ollama to run locally with no API key."
                )
            self._client = anthropic.Anthropic(
                api_key=self._api_key,
                timeout=config.LLM_TIMEOUT_SECONDS,
            )
        return self._client

    def generate(self, system: str, prompt: str) -> LLMResult:
        import anthropic

        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=config.MAX_OUTPUT_TOKENS,
                system=system,
                messages=[{"role": "user", "content": prompt}],
            )
        except anthropic.APIStatusError as exc:
            raise LLMError(f"Claude API error ({exc.status_code}): {exc.message}") from exc
        except anthropic.APIConnectionError as exc:
            raise LLMError("Could not reach the Claude API. Check your connection.") from exc

        # A refusal comes back as a normal 200 with an empty or partial content
        # list, so reading content[0] unconditionally would blow up here.
        if response.stop_reason == "refusal":
            raise LLMError("The model declined to answer this request.")

        text = "".join(
            block.text for block in response.content if getattr(block, "type", None) == "text"
        )
        return LLMResult(
            text=text.strip(),
            model=self.model,
            provider=self.name,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )


class OllamaProvider:
    """A local model served by Ollama. No API key, no cost, works offline."""

    name = "ollama"

    def __init__(self, model: str | None = None, base_url: str | None = None) -> None:
        self.model = model or config.OLLAMA_MODEL
        self.base_url = (base_url or config.OLLAMA_BASE_URL).rstrip("/")

    def generate(self, system: str, prompt: str) -> LLMResult:
        import httpx

        try:
            response = httpx.post(
                f"{self.base_url}/api/chat",
                json={
                    "model": self.model,
                    "stream": False,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": prompt},
                    ],
                    # Ollama defaults to temperature 0.8, which is tuned for
                    # open-ended chat and is wrong here: this is extraction from
                    # supplied text, where sampling variance shows up as facts
                    # silently dropped between runs. Zero also makes eval runs
                    # reproducible.
                    "options": {
                        "num_predict": config.MAX_OUTPUT_TOKENS,
                        "temperature": 0,
                    },
                },
                timeout=config.LLM_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
        except httpx.ConnectError as exc:
            raise LLMError(
                f"Could not reach Ollama at {self.base_url}. Is `ollama serve` running?"
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise LLMError(f"Ollama returned {exc.response.status_code}: {exc.response.text}") from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"Ollama request failed: {exc}") from exc

        payload = response.json()
        text = payload.get("message", {}).get("content", "")

        # Reasoning models such as qwen3 emit a <think>...</think> preamble that is
        # working-out, not answer. Strip it so the UI and the eval judge see only
        # the response.
        if "</think>" in text:
            text = text.split("</think>", 1)[1]

        return LLMResult(
            text=text.strip(),
            model=self.model,
            provider=self.name,
            input_tokens=payload.get("prompt_eval_count", 0),
            output_tokens=payload.get("eval_count", 0),
        )


def get_provider(name: str | None = None) -> LLMProvider:
    """Return the configured provider."""
    name = (name or config.LLM_PROVIDER).lower()
    if name == "anthropic":
        return AnthropicProvider()
    if name == "ollama":
        return OllamaProvider()
    raise LLMError(f"Unknown LLM_PROVIDER '{name}'. Expected 'anthropic' or 'ollama'.")
