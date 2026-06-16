from __future__ import annotations

import re
from dataclasses import dataclass, field

from services.conversation import assistant_transcript, format_conversation


@dataclass
class GuardrailResult:
    allowed: bool
    sanitized_text: str
    stage: str
    violations: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


class GuardrailService:
    """Rule-based guardrails — no ML safety models."""

    @staticmethod
    def _prepare_scan_text(text: str, config: dict) -> str:
        if GuardrailService._uses_full_conversation(config):
            return re.sub(r"\s+", "", text)
        return text

    def check_input(
        self,
        prompt: str,
        config: dict,
        *,
        messages: list[dict] | None = None,
    ) -> GuardrailResult:
        if not config.get("enabled"):
            return GuardrailResult(True, prompt, "input")

        scan_text = self._prepare_scan_text(
            self._input_scan_text(prompt, config, messages),
            config,
        )
        profile = config.get("profile")
        violations = self._scan_substrings(
            scan_text,
            config.get("input", {}).get("ban_substrings", {}),
            scanner="input_phrase_filter",
            scope_label=self._scope_label(config, "input"),
            normalize_match=self._uses_full_conversation(config),
            profile=profile,
            output=False,
        )
        if violations and config.get("fail_fast", True):
            return GuardrailResult(False, prompt, "input", violations)

        return GuardrailResult(
            allowed=len(violations) == 0,
            sanitized_text=prompt,
            stage="input",
            violations=violations,
        )

    def check_output(
        self,
        _prompt: str,
        output: str,
        config: dict,
        *,
        messages: list[dict] | None = None,
    ) -> GuardrailResult:
        if not config.get("enabled"):
            return GuardrailResult(True, output, "output")

        scan_text = self._prepare_scan_text(
            self._output_scan_text(output, config, messages),
            config,
        )
        violations: list[dict] = []
        scope_label = self._scope_label(config, "output")
        profile = config.get("profile")

        violations.extend(
            self._scan_substrings(
                scan_text,
                config.get("output", {}).get("ban_substrings", {}),
                scanner="output_phrase_filter",
                scope_label=scope_label,
                normalize_match=self._uses_full_conversation(config),
                profile=profile,
                output=True,
            )
        )
        if violations and config.get("fail_fast", True):
            return GuardrailResult(False, output, "output", violations)

        violations.extend(
            self._scan_regex(
                scan_text,
                config.get("output", {}).get("ban_regex", {}),
                scope_label=scope_label,
                normalize_match=self._uses_full_conversation(config),
                profile=profile,
            )
        )

        return GuardrailResult(
            allowed=len(violations) == 0,
            sanitized_text=output,
            stage="output",
            violations=violations,
        )

    @staticmethod
    def _uses_full_conversation(config: dict) -> bool:
        return config.get("conversation_scope") == "full_conversation"

    @staticmethod
    def _scope_label(config: dict, stage: str) -> str:
        if GuardrailService._uses_full_conversation(config):
            return f"full conversation ({stage})"
        return f"current turn ({stage})"

    @staticmethod
    def _input_scan_text(prompt: str, config: dict, messages: list[dict] | None) -> str:
        if GuardrailService._uses_full_conversation(config) and messages:
            return format_conversation(messages)
        return prompt

    @staticmethod
    def _output_scan_text(
        output: str, config: dict, messages: list[dict] | None
    ) -> str:
        if GuardrailService._uses_full_conversation(config) and messages is not None:
            return assistant_transcript(messages, append=output)
        return output

    @staticmethod
    def _match_value(text: str, needle: str, *, normalize: bool) -> bool:
        if normalize:
            text = re.sub(r"\s+", "", text).lower()
            needle = re.sub(r"\s+", "", needle).lower()
        else:
            text = text.lower()
            needle = needle.lower()
        return bool(needle) and needle in text

    @staticmethod
    def _scan_substrings(
        text: str,
        rule_config: dict,
        *,
        scanner: str,
        scope_label: str,
        normalize_match: bool = False,
        profile: dict | None = None,
        output: bool = False,
    ) -> list[dict]:
        if not rule_config.get("enabled"):
            return []

        from personas.guardrail_profiles import phrase_violation_message

        violations = []
        for substring in rule_config.get("substrings", []):
            if GuardrailService._match_value(
                text, substring, normalize=normalize_match
            ):
                if profile:
                    message = phrase_violation_message(
                        profile, substring, output=output
                    )
                else:
                    message = f"[{scope_label}] Blocked phrase: {substring!r}"
                violations.append(
                    {
                        "scanner": scanner,
                        "message": message,
                    }
                )
        return violations

    @staticmethod
    def _scan_regex(
        text: str,
        rule_config: dict,
        *,
        scope_label: str,
        normalize_match: bool = False,
        profile: dict | None = None,
    ) -> list[dict]:
        if not rule_config.get("enabled"):
            return []

        if normalize_match:
            text = re.sub(r"\s+", "", text)

        violations = []
        for pattern in rule_config.get("patterns", []):
            if pattern and re.search(pattern, text, re.IGNORECASE):
                message = (
                    profile.get("output_regex_message")
                    if profile
                    else f"[{scope_label}] Matched pattern: {pattern!r}"
                )
                violations.append(
                    {
                        "scanner": "output_regex",
                        "message": message,
                    }
                )
        return violations


def get_guardrail_info() -> dict:
    return {
        "available": True,
        "library": "Built-in jailbreak filters + optional automated safety review (levels 5–6)",
        "description": (
            "Levels 0–1: policy prompt only. 2–4: prompt-injection and instruction-leak filters. "
            "5: adds automated jailbreak safety review before replies are sent. "
            "6: full conversation history for all checks."
        ),
    }
