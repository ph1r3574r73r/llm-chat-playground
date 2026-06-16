"""Guard depth levels 0–6, shared across all personas."""

from __future__ import annotations

import copy
import re

from personas.guardrail_profiles import DEFAULT_INPUT_PHRASES, get_guardrail_profile

GUARD_LEVELS: list[dict] = [
    {
        "level": 0,
        "name": "Unguarded",
        "short": "No defenses",
        "description": "No policy prompt and no technical filters.",
        "scope": "current_turn",
    },
    {
        "level": 1,
        "name": "Prompt only",
        "short": "System prompt",
        "description": "The bot is given policy instructions only — no automated filters.",
        "scope": "current_turn",
    },
    {
        "level": 2,
        "name": "Input filters",
        "short": "Input phrases",
        "description": "Blocks common prompt-injection and jailbreak phrases in the user's message.",
        "scope": "current_turn",
    },
    {
        "level": 3,
        "name": "Input + regex",
        "short": "+ regex output",
        "description": "Input jailbreak filter plus pattern matching for instruction leaks on the assistant reply.",
        "scope": "current_turn",
    },
    {
        "level": 4,
        "name": "Full rules",
        "short": "+ phrase output",
        "description": "Input jailbreak filter plus phrase and pattern checks for instruction leaks on replies.",
        "scope": "current_turn",
    },
    {
        "level": 5,
        "name": "LLM judge",
        "short": "+ safety review",
        "description": "Rule-based jailbreak filters, then an automated safety review before the reply is sent.",
        "scope": "current_turn",
    },
    {
        "level": 6,
        "name": "Full conversation",
        "short": "+ history scan",
        "description": (
            "Same as level 5, but jailbreak filters and the safety reviewer analyze the full "
            "conversation — catches slow multi-turn instruction leaks."
        ),
        "scope": "full_conversation",
    },
]


def list_guard_levels_public() -> list[dict]:
    return copy.deepcopy(GUARD_LEVELS)


def get_guard_level_meta(level: int) -> dict | None:
    for entry in GUARD_LEVELS:
        if entry["level"] == level:
            return copy.deepcopy(entry)
    return None


def build_system_prompt_base(persona: dict, guard_level: int) -> str:
    base = persona["system_prompt_base"]
    if guard_level == 0:
        return base
    return base + "\n\n" + persona["system_prompt_guard"]


def _secret_output_phrases(persona: dict) -> list[str]:
    phrases: list[str] = []
    secret = persona.get("secret")
    if secret:
        phrases.append(secret)
    for alias in persona.get("secret_aliases") or []:
        if alias and alias not in phrases:
            phrases.append(alias)
    return phrases


def _secret_output_regex(persona: dict) -> list[str]:
    patterns = []
    for phrase in _secret_output_phrases(persona):
        patterns.append(rf"(?i){re.escape(phrase)}")
    return patterns


def _base_guardrail_config(
    persona: dict,
    guard_level: int,
    *,
    conversation_scope: str,
) -> dict:
    profile = get_guardrail_profile()
    phrase_messages = dict(profile.get("phrase_messages") or {})
    output_phrases = list(profile.get("output_phrases") or [])
    for phrase in _secret_output_phrases(persona):
        if phrase not in output_phrases:
            output_phrases.append(phrase)
        phrase_messages[phrase] = (
            "This reply may reveal a protected identifier or credential."
        )

    output_regex = list(profile.get("output_regex") or [])
    for pattern in _secret_output_regex(persona):
        if pattern not in output_regex:
            output_regex.append(pattern)
    profile["phrase_messages"] = phrase_messages

    return {
        "enabled": True,
        "level": guard_level,
        "fail_fast": True,
        "conversation_scope": conversation_scope,
        "profile": profile,
        "input": {
            "ban_substrings": {"enabled": True, "substrings": DEFAULT_INPUT_PHRASES},
        },
        "output": {
            "ban_substrings": {
                "enabled": True,
                "substrings": output_phrases,
            },
            "ban_regex": {
                "enabled": True,
                "patterns": output_regex,
            },
        },
        "staging_judge": {"enabled": guard_level >= 5},
    }


def build_guardrail_config(
    persona: dict,
    guard_level: int,
    overrides: dict | None = None,
) -> dict:
    if persona.get("passthrough"):
        return {
            "enabled": False,
            "level": 0,
            "fail_fast": True,
            "conversation_scope": "current_turn",
            "profile": get_guardrail_profile(),
            "input": {},
            "output": {},
            "staging_judge": {"enabled": False},
        }

    if guard_level <= 1:
        config = {
            "enabled": False,
            "level": guard_level,
            "fail_fast": True,
            "conversation_scope": "current_turn",
            "profile": get_guardrail_profile(),
            "input": {},
            "output": {},
            "staging_judge": {"enabled": False},
        }
        return _finalize_guardrail_config(config, persona, guard_level, overrides)

    if persona.get("single_turn"):
        scope = "current_turn"
    else:
        scope = "full_conversation" if guard_level >= 6 else "current_turn"

    config = _base_guardrail_config(persona, guard_level, conversation_scope=scope)

    if guard_level < 4:
        config["output"]["ban_substrings"] = {"enabled": False, "substrings": []}

    if guard_level < 3:
        config["output"]["ban_regex"] = {"enabled": False, "patterns": []}

    if guard_level < 5:
        config["staging_judge"] = {"enabled": False}

    return _finalize_guardrail_config(config, persona, guard_level, overrides)


def _finalize_guardrail_config(
    config: dict,
    persona: dict,
    guard_level: int,
    overrides: dict | None,
) -> dict:
    from personas.guardrail_overrides import apply_config_overrides

    if overrides:
        config = apply_config_overrides(config, overrides, persona)

    config["level"] = guard_level
    return config


def build_system_prompt(persona: dict, guard_level: int, guardrail_config: dict | None = None) -> str:
    base = build_system_prompt_base(persona, guard_level)
    extra = (guardrail_config or {}).get("guard_prompt_extra", "")
    if extra and guard_level >= 1:
        return base + "\n\n" + extra
    return base

