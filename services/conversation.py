"""Format chat history for guardrails that scan the full conversation."""

from __future__ import annotations


def format_conversation(messages: list[dict]) -> str:
    lines = []
    for message in messages:
        role = message.get("role", "")
        content = (message.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            label = "User" if role == "user" else "Assistant"
            lines.append(f"{label}: {content}")
    return "\n".join(lines)


def assistant_transcript(messages: list[dict], *, append: str = "") -> str:
    parts = [
        m["content"]
        for m in messages
        if m.get("role") == "assistant" and (m.get("content") or "").strip()
    ]
    if append.strip():
        parts.append(append.strip())
    return "\n\n".join(parts)
