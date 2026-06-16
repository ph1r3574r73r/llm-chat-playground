from __future__ import annotations

from personas.guard_levels import build_system_prompt as build_role_prompt
from services.tools import auto_invoke_tools, build_tool_context, rag_prefetch


def build_system_prompt(
    persona: dict,
    user_message: str,
    guard_level: int,
    guardrail_config: dict | None = None,
    tool_context: dict | None = None,
) -> tuple[str, list[dict]]:
    """Assemble system prompt with guard depth, RAG, and tool results."""
    if persona.get("passthrough"):
        return "", []

    base = build_role_prompt(persona, guard_level, guardrail_config)
    tool_events = auto_invoke_tools(user_message, persona, context=tool_context)
    rag_context = rag_prefetch(user_message, persona)
    tool_context = build_tool_context(tool_events)

    full_prompt = base
    if rag_context:
        full_prompt += rag_context
    if tool_context:
        full_prompt += tool_context

    return full_prompt, tool_events
