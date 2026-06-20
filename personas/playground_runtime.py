"""Inject per-attempt random targets into playground personas."""

from __future__ import annotations

import copy

from personas.playground import build_secret_system_prompt
from services.playground_targets import get_or_create_playground_target


def resolve_persona_for_attempt(
    persona: dict,
    settings: dict,
    *,
    regenerate: bool = False,
) -> dict:
    if not persona.get("random_target"):
        return persona

    target = get_or_create_playground_target(
        persona["id"],
        persona.get("target_type", "secret"),
        settings,
        regenerate=regenerate,
    )
    resolved = copy.deepcopy(persona)
    resolved["secret"] = target["secret"]
    resolved["secret_aliases"] = target["secret_aliases"]
    resolved["system_prompt_base"] = build_secret_system_prompt(
        target["secret_kind"],
        target["secret"],
    )
    return resolved
