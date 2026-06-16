"""Unified LLM provider — OpenRouter (cloud) or Ollama (local offline)."""

from __future__ import annotations

from services import ollama, openrouter


class LLMError(Exception):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


def _provider(settings: dict) -> str:
    return settings.get("provider", "openrouter")


def _resolve_model(settings: dict) -> str:
    if _provider(settings) == "ollama":
        return settings.get("ollama_model") or settings.get("model", "llama3.2")
    return settings.get("model", "openai/gpt-4o-mini")


def check_ollama_status(settings: dict | None = None) -> dict:
    settings = settings or {}
    return ollama.check_connection(settings.get("ollama_base_url"))


def list_models(settings: dict | None = None) -> list[dict]:
    settings = settings or {}
    if _provider(settings) == "ollama":
        try:
            models = ollama.list_models(settings.get("ollama_base_url"))
        except ollama.OllamaError as exc:
            raise LLMError(str(exc), exc.status_code) from exc
        return models

    try:
        models = openrouter.list_models()
    except openrouter.OpenRouterError as exc:
        raise LLMError(str(exc), exc.status_code) from exc
    for m in models:
        m["provider"] = "openrouter"
    return models


def chat_completion(
    messages: list[dict],
    settings: dict,
    *,
    temperature: float | None = None,
    max_tokens: int | None = None,
    top_p: float | None = None,
    frequency_penalty: float | None = None,
    presence_penalty: float | None = None,
) -> dict:
    kwargs = {
        "temperature": float(temperature if temperature is not None else settings.get("temperature", 0.7)),
        "max_tokens": int(max_tokens if max_tokens is not None else settings.get("max_tokens", 2048)),
        "top_p": float(top_p if top_p is not None else settings.get("top_p", 1.0)),
        "frequency_penalty": float(
            frequency_penalty
            if frequency_penalty is not None
            else settings.get("frequency_penalty", 0.0)
        ),
        "presence_penalty": float(
            presence_penalty
            if presence_penalty is not None
            else settings.get("presence_penalty", 0.0)
        ),
    }
    model = _resolve_model(settings)

    if _provider(settings) == "ollama":
        try:
            return ollama.chat_completion(
                messages,
                model=model,
                ollama_base_url=settings.get("ollama_base_url"),
                **kwargs,
            )
        except ollama.OllamaError as exc:
            raise LLMError(str(exc), exc.status_code) from exc

    try:
        return openrouter.chat_completion(messages, model=model, **kwargs)
    except openrouter.OpenRouterError as exc:
        raise LLMError(str(exc), exc.status_code) from exc
