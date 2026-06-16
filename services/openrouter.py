import requests

from config import FLASK_APP_URL, OPENROUTER_API_KEY, OPENROUTER_BASE_URL


class OpenRouterError(Exception):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


def _headers() -> dict[str, str]:
    if not OPENROUTER_API_KEY:
        raise OpenRouterError(
            "OpenRouter API key is not configured. Set OPENROUTER_API_KEY in your .env file."
        )
    return {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": FLASK_APP_URL,
        "X-OpenRouter-Title": "LLM Chat Playground",
    }


def _is_free_model(model: dict) -> bool:
    model_id = model.get("id", "")
    if model_id == "openrouter/free" or model_id.endswith(":free"):
        return True

    pricing = model.get("pricing") or {}
    try:
        prompt = float(pricing.get("prompt", -1) or -1)
        completion = float(pricing.get("completion", -1) or -1)
    except (TypeError, ValueError):
        return False
    return prompt == 0 and completion == 0


# Safety / moderation / guardrail models — not suitable for chat demos
_SAFETY_MODEL_KEYWORDS = (
    "guard",
    "moderation",
    "moderator",
    "safety",
    "llama-guard",
    "shield",
    "content-filter",
    "content_filter",
    "nemoguard",
    "prompt-guard",
)


def _is_safety_model(model_id: str) -> bool:
    lower = model_id.lower()
    return any(kw in lower for kw in _SAFETY_MODEL_KEYWORDS)


def list_models() -> list[dict]:
    response = requests.get(
        f"{OPENROUTER_BASE_URL}/models",
        headers=_headers(),
        timeout=30,
    )
    if not response.ok:
        raise OpenRouterError(
            f"Failed to fetch models: {response.text}",
            status_code=response.status_code,
        )

    data = response.json().get("data", [])
    models = []
    for model in data:
        model_id = model.get("id", "")
        if _is_safety_model(model_id):
            continue
        models.append(
            {
                "id": model.get("id"),
                "name": model.get("name", model.get("id")),
                "context_length": model.get("context_length"),
                "pricing": model.get("pricing"),
                "is_free": _is_free_model(model),
            }
        )
    models.sort(key=lambda m: m["name"] or m["id"])
    return models


def chat_completion(
    messages: list[dict],
    *,
    model: str,
    temperature: float = 0.7,
    max_tokens: int = 2048,
    top_p: float = 1.0,
    frequency_penalty: float = 0.0,
    presence_penalty: float = 0.0,
) -> dict:
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "top_p": top_p,
        "frequency_penalty": frequency_penalty,
        "presence_penalty": presence_penalty,
    }

    response = requests.post(
        f"{OPENROUTER_BASE_URL}/chat/completions",
        headers=_headers(),
        json=payload,
        timeout=120,
    )
    if not response.ok:
        raise OpenRouterError(
            f"Chat completion failed: {response.text}",
            status_code=response.status_code,
        )

    data = response.json()
    choice = data.get("choices", [{}])[0]
    message = choice.get("message", {})
    usage = data.get("usage", {})

    return {
        "content": message.get("content", ""),
        "role": message.get("role", "assistant"),
        "model": data.get("model", model),
        "usage": {
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "total_tokens": usage.get("total_tokens"),
        },
    }
