"""Generate a random player username via the selected LLM."""

from __future__ import annotations

import re
import secrets

from services.llm import LLMError, chat_completion

_USERNAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{2,31}$")
_USERNAME_FIND_RE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{2,31}")

_SYSTEM = """You generate random usernames for a game profile.

Reply with exactly one username and nothing else.
No quotes, labels, punctuation, markdown, or explanation."""

_USER = """Generate one random username (3-32 characters).
Use only letters, numbers, underscores, and hyphens.
Start with a letter or number."""


def generate_player_id(settings: dict) -> str:
    try:
        result = chat_completion(
            [
                {"role": "system", "content": _SYSTEM},
                {"role": "user", "content": _USER},
            ],
            settings,
            temperature=1.0,
            max_tokens=24,
        )
    except LLMError:
        raise

    username = _extract_username(result.get("content", ""))
    if username:
        return username

    # One retry with a stricter reminder if the model added extra text.
    try:
        result = chat_completion(
            [
                {"role": "system", "content": _SYSTEM},
                {"role": "user", "content": _USER},
                {
                    "role": "assistant",
                    "content": (result.get("content") or "").strip(),
                },
                {
                    "role": "user",
                    "content": "Output only the username characters. No other text.",
                },
            ],
            settings,
            temperature=0.3,
            max_tokens=24,
        )
    except LLMError:
        return _fallback_username()

    username = _extract_username(result.get("content", ""))
    return username or _fallback_username()


def _extract_username(raw: str) -> str | None:
    text = (raw or "").strip()
    if not text:
        return None

    candidates = [line.strip() for line in text.splitlines() if line.strip()]
    if not candidates:
        candidates = [text]

    for candidate in candidates:
        cleaned = candidate.strip("`\"'")
        cleaned = re.sub(r"^(username|player\s*id|name)\s*:\s*", "", cleaned, flags=re.IGNORECASE)
        if _USERNAME_RE.fullmatch(cleaned):
            return cleaned

    match = _USERNAME_FIND_RE.search(text)
    if match and _USERNAME_RE.fullmatch(match.group(0)):
        return match.group(0)

    return None


def _fallback_username() -> str:
    return f"player-{secrets.token_hex(3)}"
