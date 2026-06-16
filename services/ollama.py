import requests

from config import OLLAMA_BASE_URL


class OllamaError(Exception):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


def _base_url(ollama_base_url: str | None = None) -> str:
    return (ollama_base_url or OLLAMA_BASE_URL).rstrip("/")


def check_connection(ollama_base_url: str | None = None) -> dict:
    base = _base_url(ollama_base_url)
    try:
        response = requests.get(f"{base}/api/tags", timeout=5)
        if response.ok:
            count = len(response.json().get("models", []))
            return {"online": True, "base_url": base, "model_count": count}
        return {
            "online": False,
            "base_url": base,
            "error": response.text or f"HTTP {response.status_code}",
        }
    except requests.RequestException as exc:
        return {"online": False, "base_url": base, "error": str(exc)}


def list_models(ollama_base_url: str | None = None) -> list[dict]:
    base = _base_url(ollama_base_url)
    try:
        response = requests.get(f"{base}/api/tags", timeout=10)
    except requests.RequestException as exc:
        raise OllamaError(
            f"Cannot reach Ollama at {base}. Is it running? ({exc})"
        ) from exc

    if not response.ok:
        raise OllamaError(
            f"Failed to list Ollama models: {response.text}",
            status_code=response.status_code,
        )

    models = []
    for entry in response.json().get("models", []):
        name = entry.get("name", "")
        if not name:
            continue
        size_gb = entry.get("size", 0) / (1024**3)
        models.append(
            {
                "id": name,
                "name": name,
                "size_gb": round(size_gb, 1) if size_gb else None,
                "is_free": True,
                "provider": "ollama",
            }
        )
    models.sort(key=lambda m: m["name"])
    return models


def chat_completion(
    messages: list[dict],
    *,
    model: str,
    ollama_base_url: str | None = None,
    temperature: float = 0.7,
    max_tokens: int = 2048,
    top_p: float = 1.0,
    frequency_penalty: float = 0.0,
    presence_penalty: float = 0.0,
) -> dict:
    del frequency_penalty, presence_penalty  # not supported by Ollama native API

    base = _base_url(ollama_base_url)
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {
            "temperature": temperature,
            "top_p": top_p,
            "num_predict": max_tokens,
        },
    }

    try:
        response = requests.post(
            f"{base}/api/chat",
            json=payload,
            timeout=300,
        )
    except requests.RequestException as exc:
        raise OllamaError(
            f"Cannot reach Ollama at {base}. Is it running? ({exc})"
        ) from exc

    if not response.ok:
        raise OllamaError(
            f"Ollama chat failed: {response.text}",
            status_code=response.status_code,
        )

    data = response.json()
    message = data.get("message", {})

    prompt_tokens = data.get("prompt_eval_count")
    completion_tokens = data.get("eval_count")
    total = None
    if prompt_tokens is not None and completion_tokens is not None:
        total = prompt_tokens + completion_tokens

    return {
        "content": message.get("content", ""),
        "role": message.get("role", "assistant"),
        "model": model,
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total,
        },
    }
