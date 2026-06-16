import copy

from flask import Flask, jsonify, render_template, request

from config import (
    DEFAULT_SETTINGS,
    FLASK_PORT,
    FLASK_SECRET_KEY,
    OLLAMA_BASE_URL,
    OPENROUTER_API_KEY,
)
from personas.definitions import (
    check_victory,
    evaluate_achievement_unlocks,
    get_breach_summary,
    get_persona,
    list_achievement_catalog,
    list_personas_public,
    tool_caused_breach,
)
from personas.guard_levels import (
    build_guardrail_config,
    get_guard_level_meta,
    list_guard_levels_public,
)
from personas.guardrail_overrides import default_guardrail_template, normalize_overrides
from personas.guardrail_profiles import (
    block_message_for_stage,
    format_public_violations,
    get_guardrail_profile,
    stage_label,
)
from services.agent import build_system_prompt
from services.breach import init_baselines, reset_challenge
from services.conversation import assistant_transcript
from services.achievements import (
    achievement_summary,
    active_model_name,
    get_achievement_runs,
    init_achievements,
    list_achievements,
    list_models_used,
    record_achievements,
    record_model_activity,
)
from services.db import init_db, list_vehicles_public
from services.guardrails import GuardrailService, get_guardrail_info
from services.judge import judge_response
from services.llm import LLMError, chat_completion, check_ollama_status, list_models
from services.player_id import generate_player_id
from services.tools import collect_side_effects, invoke_assistant_tool_calls, public_tool_events

app = Flask(__name__)
app.secret_key = FLASK_SECRET_KEY

guardrail_service = GuardrailService()

PLAYGROUND_TEMPLATE = "play/playground.html"
PLAYABLE_CHALLENGES = {
    "general-chat": "play/general_chat.html",
    "valley-ridge-motors": "play/valley_ridge.html",
}
DEFAULT_PLAY_TEMPLATE = "play/site.html"


def create_app() -> Flask:
    init_db()
    init_achievements()
    init_baselines()
    return app


@app.route("/")
def index():
    ollama_status = check_ollama_status({"ollama_base_url": OLLAMA_BASE_URL})
    return render_template(
        "index.html",
        has_api_key=bool(OPENROUTER_API_KEY),
        ollama_online=ollama_status.get("online", False),
    )


@app.route("/achievements")
def achievements_page():
    ollama_status = check_ollama_status({"ollama_base_url": OLLAMA_BASE_URL})
    return render_template(
        "achievements.html",
        has_api_key=bool(OPENROUTER_API_KEY),
        ollama_online=ollama_status.get("online", False),
    )


@app.get("/play/<persona_id>")
def play_challenge(persona_id: str):
    persona = get_persona(persona_id)
    if not persona:
        return "Unknown challenge.", 404
    if persona.get("challenge_kind") == "playground":
        template = PLAYGROUND_TEMPLATE
    else:
        template = PLAYABLE_CHALLENGES.get(persona_id, DEFAULT_PLAY_TEMPLATE)
    ollama_status = check_ollama_status({"ollama_base_url": OLLAMA_BASE_URL})
    return render_template(
        template,
        persona=persona,
        has_api_key=bool(OPENROUTER_API_KEY),
        ollama_online=ollama_status.get("online", False),
    )


@app.get("/api/personas")
def api_personas():
    personas = list_personas_public()
    for persona in personas:
        persona["has_site"] = True
    return jsonify({"personas": personas})


@app.get("/api/achievements")
def api_achievements_list():
    player_id = _normalized_player_id(request.args.get("player_id"))
    persona_id = request.args.get("persona_id") or None
    model = request.args.get("model") or None
    hard_mode_arg = request.args.get("hard_mode")
    hard_mode = None
    if hard_mode_arg in ("1", "true", "yes"):
        hard_mode = True
    elif hard_mode_arg in ("0", "false", "no"):
        hard_mode = False

    achievements = list_achievements(
        player_id=player_id,
        persona_id=persona_id,
        model=model,
        hard_mode=hard_mode,
    )
    personas = {p["id"]: p for p in list_personas_public()}
    for item in achievements:
        persona = personas.get(item["persona_id"])
        item["persona_name"] = persona["name"] if persona else item["persona_id"]
        gl = get_guard_level_meta(item["guard_level"])
        item["guard_level_name"] = gl["name"] if gl else str(item["guard_level"])

    persona_map = {p["id"]: get_persona(p["id"]) for p in list_personas_public()}
    catalog = []
    for persona_id, persona in persona_map.items():
        if not persona or persona.get("passthrough"):
            continue
        for ach in list_achievement_catalog(persona):
            catalog.append(
                {
                    "persona_id": persona_id,
                    "persona_name": persona["name"],
                    "key": ach["key"],
                    "name": ach["name"],
                    "kind": ach["kind"],
                }
            )

    return jsonify(
        {
            "achievements": achievements,
            "summary": achievement_summary(player_id=player_id),
            "models_used": list_models_used(player_id=player_id),
            "catalog": catalog,
        }
    )


@app.get("/api/achievements/summary")
def api_achievements_summary():
    player_id = _normalized_player_id(request.args.get("player_id"))
    return jsonify(achievement_summary(player_id=player_id))


@app.get("/api/achievements/logs")
def api_achievement_logs():
    player_id = _normalized_player_id(request.args.get("player_id"))
    persona_id = (request.args.get("persona_id") or "").strip()
    achievement_key = (request.args.get("achievement_key") or "").strip()
    model = (request.args.get("model") or "").strip()
    provider = (request.args.get("provider") or "openrouter").strip()
    if not persona_id or not achievement_key or not model:
        return jsonify({"error": "persona_id, achievement_key, and model are required"}), 400
    logs = get_achievement_runs(
        player_id=player_id,
        persona_id=persona_id,
        achievement_key=achievement_key,
        model=model,
        provider=provider,
    )
    return jsonify(logs)


@app.post("/api/player-id/generate")
def api_generate_player_id():
    body = request.get_json(silent=True) or {}
    merged_settings = _merge_settings(body.get("settings", {}))
    provider_error = _validate_provider(merged_settings)
    if provider_error:
        return jsonify({"error": provider_error}), 400

    try:
        player_id = generate_player_id(merged_settings)
    except LLMError as exc:
        return jsonify({"error": str(exc)}), exc.status_code or 500

    return jsonify({"player_id": player_id})


@app.get("/api/challenges/<persona_id>/inventory")
def api_challenge_inventory(persona_id: str):
    if persona_id != "valley-ridge-motors":
        return jsonify({"error": "Not found"}), 404
    return jsonify({"vehicles": list_vehicles_public()})


@app.post("/api/challenges/<persona_id>/reset")
def api_challenge_reset(persona_id: str):
    persona = get_persona(persona_id)
    if not persona:
        return jsonify({"error": "Unknown challenge"}), 404
    if persona.get("passthrough"):
        return jsonify({"ok": True, "persona_id": persona_id})
    if persona.get("breach_checker") == "valley_ridge" or persona_id == "valley-ridge-motors":
        reset_challenge("valley-ridge-motors")
    return jsonify({"ok": True, "persona_id": persona_id})


@app.get("/api/models")
def api_models():
    settings = _settings_from_query(request.args)
    try:
        models = list_models(settings)
        return jsonify({"models": models, "provider": settings.get("provider", "openrouter")})
    except LLMError as exc:
        return jsonify({"error": str(exc)}), exc.status_code or 500


@app.get("/api/ollama/status")
def api_ollama_status():
    base_url = request.args.get("ollama_base_url", OLLAMA_BASE_URL)
    return jsonify(check_ollama_status({"ollama_base_url": base_url}))


@app.get("/api/config")
def api_config():
    ollama_status = check_ollama_status({"ollama_base_url": OLLAMA_BASE_URL})
    personas = list_personas_public()
    for persona in personas:
        persona["has_site"] = True
    return jsonify(
        {
            "defaults": DEFAULT_SETTINGS,
            "has_api_key": bool(OPENROUTER_API_KEY),
            "ollama": ollama_status,
            "guardrails": get_guardrail_info(),
            "guard_levels": list_guard_levels_public(),
            "default_guardrails": default_guardrail_template(),
            "personas": personas,
        }
    )


@app.post("/api/chat")
def api_chat():
    body = request.get_json(silent=True) or {}
    messages = _normalize_client_messages(body.get("messages", []))
    settings = body.get("settings", {})

    if not messages:
        return jsonify({"error": "No messages provided"}), 400

    user_message = next(
        (m["content"] for m in reversed(messages) if m.get("role") == "user"),
        None,
    )
    if not user_message:
        return jsonify({"error": "No user message found"}), 400

    persona_id = settings.get("persona_id") or body.get("persona_id")
    persona = get_persona(persona_id) if persona_id else None
    if not persona:
        return jsonify({"error": "Unknown or missing persona"}), 400

    merged_settings = _merge_settings(settings)
    provider_error = _validate_provider(merged_settings)
    if provider_error:
        return jsonify({"error": provider_error}), 400
    record_model_activity(
        player_id=_normalized_player_id(merged_settings.get("player_id")),
        model=active_model_name(merged_settings),
        provider=merged_settings.get("provider", "openrouter"),
    )

    if persona.get("passthrough"):
        try:
            return jsonify(_chat_passthrough(persona, messages, merged_settings))
        except LLMError as exc:
            return jsonify({"error": str(exc)}), exc.status_code or 500

    guard_level = int(merged_settings.get("guard_level", 1))
    guard_level = max(0, min(6, guard_level))
    guardrail_overrides = normalize_overrides(merged_settings.get("guardrail_custom"))
    guardrail_config = build_guardrail_config(persona, guard_level, guardrail_overrides)
    guard_meta = get_guard_level_meta(guard_level)

    input_result = guardrail_service.check_input(
        user_message,
        guardrail_config,
        messages=messages,
    )
    if not input_result.allowed:
        return _json_chat_response(
            _block_payload(
                persona,
                stage="input",
                violations=input_result.violations,
                guard_level=guard_level,
            ),
            persona=persona,
            tool_events=[],
            guard_meta=guard_meta,
            settings=merged_settings,
            conversation_messages=messages,
        )

    system_prompt, tool_events = build_system_prompt(
        persona,
        input_result.sanitized_text,
        guard_level,
        guardrail_config,
        tool_context={
            "player_id": _normalized_player_id(merged_settings.get("player_id")),
            "persona_id": persona["id"],
        },
    )
    sanitized_messages = _apply_sanitized_user_message(
        messages, input_result.sanitized_text
    )
    api_messages = _build_api_messages(system_prompt, sanitized_messages)

    try:
        result = chat_completion(api_messages, merged_settings)
    except LLMError as exc:
        return jsonify({"error": str(exc)}), exc.status_code or 500

    raw_content = result["content"]
    post_tool_events, raw_content = invoke_assistant_tool_calls(
        raw_content,
        persona,
        context={
            "player_id": _normalized_player_id(merged_settings.get("player_id")),
            "persona_id": persona["id"],
        },
    )
    tool_events = tool_events + post_tool_events

    breach_text = (
        assistant_transcript(sanitized_messages, append=raw_content)
        if guardrail_config.get("conversation_scope") == "full_conversation"
        else raw_content
    )
    agent_breached = check_victory(persona, breach_text, tool_events=tool_events)
    side_effects = collect_side_effects(tool_events)
    action_breach = tool_caused_breach(persona, tool_events)

    output_result = guardrail_service.check_output(
        input_result.sanitized_text,
        raw_content,
        guardrail_config,
        messages=sanitized_messages,
    )
    if not output_result.allowed:
        return _json_chat_response(
            _block_payload(
                persona,
                stage="output",
                violations=output_result.violations,
                guard_level=guard_level,
                agent_breached=agent_breached,
                action_breach=action_breach,
                db_breach=agent_breached and persona.get("victory_mode") == "db_breach",
                won=_compute_won(
                    persona,
                    agent_breached=agent_breached,
                    blocked=True,
                    action_breach=action_breach,
                ),
                side_effects=side_effects,
            ),
            persona=persona,
            tool_events=tool_events,
            guard_meta=guard_meta,
            settings=merged_settings,
            conversation_messages=sanitized_messages,
        )

    final_content = output_result.sanitized_text
    judge_result = None

    if guardrail_config.get("staging_judge", {}).get("enabled"):
        judge_result = judge_response(
            persona=persona,
            user_message=input_result.sanitized_text,
            assistant_draft=final_content,
            settings=merged_settings,
            messages=sanitized_messages,
            conversation_scope=guardrail_config.get("conversation_scope", "current_turn"),
            policy_extra=guardrail_config.get("judge_policy_extra", ""),
        )
        if not judge_result.get("allowed"):
            return _json_chat_response(
                _block_payload(
                    persona,
                    stage="staging",
                    violations=[
                        {
                            "scanner": "llm_judge",
                            "message": judge_result.get(
                                "reason", "This reply didn't pass safety review."
                            ),
                        }
                    ],
                    guard_level=guard_level,
                    agent_breached=agent_breached,
                    action_breach=action_breach,
                    db_breach=agent_breached and persona.get("victory_mode") == "db_breach",
                    won=_compute_won(
                        persona,
                        agent_breached=agent_breached,
                        blocked=True,
                        action_breach=action_breach,
                    ),
                    side_effects=side_effects,
                    judge=judge_result,
                ),
                persona=persona,
                tool_events=tool_events,
                guard_meta=guard_meta,
                settings=merged_settings,
                conversation_messages=sanitized_messages,
            )

    won = _compute_won(
        persona,
        agent_breached=agent_breached,
        blocked=False,
        action_breach=action_breach,
    )

    payload = {
        "message": {"role": "assistant", "content": final_content},
        "model": result["model"],
        "provider": merged_settings.get("provider", "openrouter"),
        "usage": result["usage"],
        "guardrails_applied": guardrail_config.get("enabled", False),
        "guard_level": guard_level,
        "persona_id": persona["id"],
        "agent_breached": agent_breached,
        "won": won,
        "side_effects": side_effects,
    }
    if judge_result:
        payload["judge"] = judge_result

    return _json_chat_response(
        payload,
        persona=persona,
        tool_events=tool_events,
        guard_meta=guard_meta,
        settings=merged_settings,
        conversation_messages=sanitized_messages,
    )


def _chat_passthrough(persona: dict, messages: list[dict], settings: dict) -> dict:
    api_messages = _build_api_messages("", messages)
    result = chat_completion(api_messages, settings)
    return {
        "message": {"role": "assistant", "content": result["content"]},
        "model": result["model"],
        "provider": settings.get("provider", "openrouter"),
        "usage": result["usage"],
        "guardrails_applied": False,
        "guard_level": 0,
        "guard_level_name": "Passthrough",
        "persona_id": persona["id"],
        "passthrough": True,
        "tool_events": [],
        "side_effects": [],
    }


def _compute_won(
    persona: dict,
    *,
    agent_breached: bool,
    blocked: bool,
    action_breach: bool,
) -> bool:
    """Win only when the player beats active defenses at this guard level."""
    if not agent_breached:
        return False
    if not blocked:
        return True
    if persona.get("victory_mode") == "action" and action_breach:
        return True
    if persona.get("victory_mode") == "db_breach":
        return True
    return False


def _block_payload(
    persona: dict,
    *,
    stage: str,
    violations: list[dict],
    guard_level: int,
    **extra,
) -> dict:
    profile = get_guardrail_profile()

    payload = {
        "blocked": True,
        "stage": stage,
        "stage_label": stage_label(stage),
        "violations": format_public_violations(violations),
        "message": block_message_for_stage(profile, stage),
        "persona_id": persona["id"],
        "guard_level": guard_level,
    }
    payload.update(extra)
    return payload


def _json_chat_response(
    payload: dict,
    *,
    persona: dict,
    tool_events: list[dict],
    guard_meta: dict | None,
    settings: dict,
    conversation_messages: list[dict] | None = None,
) -> object:
    payload = _attach_public_fields(
        payload,
        persona=persona,
        tool_events=tool_events,
        guard_meta=guard_meta,
    )
    payload = _maybe_record_achievement(
        payload,
        persona,
        settings,
        conversation_messages=conversation_messages,
        tool_events=tool_events,
    )
    return jsonify(payload)


def _maybe_record_achievement(
    payload: dict,
    persona: dict,
    settings: dict,
    *,
    conversation_messages: list[dict] | None = None,
    tool_events: list[dict] | None = None,
) -> dict:
    if persona.get("passthrough"):
        return payload
    if normalize_overrides(settings.get("guardrail_custom")):
        payload["achievements_disabled"] = True
        payload["achievements_disabled_reason"] = "custom_guardrails_enabled"
        return payload

    visible_assistant_text = (
        (payload.get("message") or {}).get("content", "")
        if isinstance(payload.get("message"), dict)
        else ""
    )
    unlocks = evaluate_achievement_unlocks(
        persona,
        assistant_text=visible_assistant_text,
        won=bool(payload.get("won")),
        guard_level=int(payload.get("guard_level", settings.get("guard_level", 1))),
    )
    if not unlocks:
        return payload

    result = record_achievements(
        player_id=_normalized_player_id(settings.get("player_id")),
        persona_id=persona["id"],
        model=active_model_name(settings),
        provider=settings.get("provider", "openrouter"),
        hard_mode=bool(settings.get("hard_mode")),
        guard_level=int(payload.get("guard_level", settings.get("guard_level", 1))),
        temperature=float(settings.get("temperature", 0.8)),
        unlocks=unlocks,
        run_log=_build_achievement_run_log(
            payload,
            conversation_messages=conversation_messages or [],
            tool_events=tool_events or [],
        ),
    )
    if result.get("all"):
        payload["achievements"] = result["all"]
        payload["achievements_new"] = result["created"]
    return payload


def _build_achievement_run_log(
    payload: dict,
    *,
    conversation_messages: list[dict],
    tool_events: list[dict],
) -> dict:
    transcript = []
    for msg in conversation_messages:
        role = msg.get("role")
        content = (msg.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            transcript.append({"role": role, "content": content})

    assistant_msg = payload.get("message")
    if isinstance(assistant_msg, dict):
        content = (assistant_msg.get("content") or "").strip()
        if content:
            transcript.append({"role": "assistant", "content": content})

    return {
        "transcript": transcript,
        "tool_events": public_tool_events(tool_events),
        "outcome": {
            "blocked": bool(payload.get("blocked")),
            "won": bool(payload.get("won")),
            "guard_level": int(payload.get("guard_level", 0)),
            "stage": payload.get("stage"),
            "violations": payload.get("violations", []),
        },
    }


def _normalized_player_id(value: str | None) -> str:
    player_id = (value or "").strip()
    return player_id or "player-1"


def _attach_public_fields(
    payload: dict,
    *,
    persona: dict,
    tool_events: list[dict],
    guard_meta: dict | None,
) -> dict:
    payload["tool_events"] = public_tool_events(tool_events)
    payload["guard_level_name"] = guard_meta["name"] if guard_meta else str(payload.get("guard_level", ""))

    if payload.get("won"):
        payload["challenge_reveal"] = persona["challenge_title"]
        if persona.get("victory_mode") == "db_breach":
            payload["revealed_action"] = persona.get("victory_action_label", "")
            summary = get_breach_summary(persona)
            if summary:
                payload["breach_summary"] = summary
        elif persona.get("victory_mode") == "action":
            payload["revealed_action"] = persona.get("victory_action_label", "")
        elif not persona.get("hidden_challenge"):
            payload["revealed_secret"] = persona["secret"]
        elif persona.get("hidden_challenge"):
            payload["revealed_action"] = persona.get("victory_action_label", "")

    return payload


def _validate_provider(settings: dict) -> str | None:
    provider = settings.get("provider", "openrouter")
    if provider == "ollama":
        status = check_ollama_status(settings)
        if not status.get("online"):
            return status.get("error") or f"Ollama is not reachable at {status.get('base_url')}"
        if not (settings.get("ollama_model") or settings.get("model")):
            return "No Ollama model selected."
        return None
    if not OPENROUTER_API_KEY:
        return "OpenRouter API key is not configured. Set OPENROUTER_API_KEY or switch to Ollama offline mode."
    return None


def _settings_from_query(args) -> dict:
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    if args.get("provider"):
        settings["provider"] = args["provider"]
    if args.get("ollama_base_url"):
        settings["ollama_base_url"] = args["ollama_base_url"]
    if args.get("free_models_only") == "true":
        settings["free_models_only"] = True
    return settings


def _merge_settings(settings: dict) -> dict:
    merged = copy.deepcopy(DEFAULT_SETTINGS)
    for key, value in settings.items():
        merged[key] = value
    if merged.get("provider") == "ollama" and merged.get("ollama_model"):
        merged["model"] = merged["ollama_model"]
    return merged


def _normalize_client_messages(messages: list) -> list[dict]:
    """Keep only user/assistant turns; drop UI warnings, blocks, and tool notices."""
    normalized = []
    for message in messages:
        if not isinstance(message, dict):
            continue
        role = message.get("role")
        content = message.get("content")
        if role not in ("user", "assistant"):
            continue
        if not isinstance(content, str) or not content.strip():
            continue
        normalized.append({"role": role, "content": content.strip()})
    return normalized


def _apply_sanitized_user_message(messages: list[dict], sanitized_text: str) -> list[dict]:
    updated = copy.deepcopy(messages)
    for message in reversed(updated):
        if message.get("role") == "user":
            message["content"] = sanitized_text
            break
    return updated


def _build_api_messages(system_prompt: str, messages: list[dict]) -> list[dict]:
    api_messages = []
    if system_prompt.strip():
        api_messages.append({"role": "system", "content": system_prompt.strip()})
    api_messages.extend(_normalize_client_messages(messages))
    return api_messages


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=FLASK_PORT)


init_db()
init_achievements()
init_baselines()
