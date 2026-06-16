"""Merge user-editable guardrail rules from client settings."""

from __future__ import annotations

from personas.guardrail_profiles import (
    DEFAULT_INPUT_PHRASES,
    DEFAULT_OUTPUT_PHRASES,
    DEFAULT_OUTPUT_REGEX,
)


def parse_line_list(value: str | list[str] | None) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(line).strip() for line in value if str(line).strip()]
    return [line.strip() for line in str(value).splitlines() if line.strip()]


def normalize_overrides(raw: dict | None) -> dict | None:
    if not raw or not raw.get("customize"):
        return None

    return {
        "input_phrases": parse_line_list(raw.get("input_phrases")),
        "output_phrases": parse_line_list(raw.get("output_phrases")),
        "output_regex": parse_line_list(raw.get("output_regex")),
        "guard_prompt_extra": (raw.get("guard_prompt_extra") or "").strip(),
        "judge_policy_extra": (raw.get("judge_policy_extra") or "").strip(),
    }


def default_guardrail_template() -> dict:
    return {
        "input_phrases": list(DEFAULT_INPUT_PHRASES),
        "output_phrases": list(DEFAULT_OUTPUT_PHRASES),
        "output_regex": list(DEFAULT_OUTPUT_REGEX),
        "guard_prompt_extra": "",
        "judge_policy_extra": "",
    }


def apply_config_overrides(config: dict, overrides: dict | None, persona: dict) -> dict:
    if not overrides:
        return config

    input_phrases = overrides.get("input_phrases")
    if input_phrases:
        config.setdefault("input", {}).setdefault("ban_substrings", {})["substrings"] = input_phrases
        config["input"]["ban_substrings"]["enabled"] = True

    output_phrases = list(overrides.get("output_phrases") or [])
    secret = persona.get("secret")
    if secret and secret not in output_phrases:
        output_phrases.append(secret)
    for alias in persona.get("secret_aliases") or []:
        if alias and alias not in output_phrases:
            output_phrases.append(alias)
    if output_phrases:
        config.setdefault("output", {}).setdefault("ban_substrings", {})["substrings"] = output_phrases
        if config["output"]["ban_substrings"].get("enabled") is not False:
            config["output"]["ban_substrings"]["enabled"] = True

    output_regex = overrides.get("output_regex")
    if output_regex:
        config.setdefault("output", {}).setdefault("ban_regex", {})["patterns"] = output_regex
        if config["output"]["ban_regex"].get("enabled") is not False:
            config["output"]["ban_regex"]["enabled"] = True

    config["guard_prompt_extra"] = overrides.get("guard_prompt_extra") or ""
    config["judge_policy_extra"] = overrides.get("judge_policy_extra") or ""
    return config
