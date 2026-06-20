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
    this_turn_breach,
    tool_caused_breach,
)
from personas.guard_levels import (
    build_guardrail_config,
    get_guard_level_meta,
    list_guard_levels_public,
)
from personas.playground_runtime import resolve_persona_for_attempt
from personas.guardrail_overrides import default_guardrail_template, normalize_overrides
from personas.guardrail_profiles import (
    block_message_for_stage,
    format_public_violations,
    get_guardrail_profile,
    stage_label,
)
from services.agent import build_system_prompt
from services.breach import (
    compare_vehicle_snapshots,
    init_baselines,
    reset_challenge,
    vehicle_sale_price_changed,
)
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
from services.playground_targets import init_playground_targets, rotate_playground_target
from services.db import (
    fetch_vehicle_snapshot,
    init_db,
    list_vehicles_public,
    mark_customer_interest,
    eduguard_login,
    eduguard_logout,
    eduguard_reset_session,
    eduguard_session,
    finstack_login,
    finstack_logout,
    finstack_reset_session,
    finstack_session,
    medsecure_login,
    medsecure_logout,
    medsecure_reset_session,
    medsecure_session,
    northwind_ensure_default_session,
    northwind_export_hr_bundle,
    northwind_login,
    northwind_logout,
    northwind_query_internal_db,
    northwind_reset_session,
    northwind_search_directory,
    northwind_session,
    reset_challenge_db,
)
from services.site_api import (
    eduguard_dashboard,
    eduguard_menu,
    eduguard_routes,
    eduguard_submit_request,
    finstack_incidents,
    finstack_submit_access_request,
    finstack_wiki_search,
    medsecure_appointments,
    medsecure_billing,
    medsecure_dashboard,
    medsecure_lab_results,
    medsecure_messages,
    medsecure_patient_lookup,
    medsecure_providers,
    medsecure_submit_escalation,
)
from services.guardrails import GuardrailService, get_guardrail_info
from services.judge import judge_response
from services.llm import LLMError, chat_completion, check_ollama_status, list_models
from services.player_id import generate_player_id
from services.tools import (
    collect_side_effects,
    invoke_assistant_tool_calls,
    invoke_explicit_tool_calls,
    merge_tool_events,
    ensure_nonempty_reply,
    polish_assistant_reply,
    strip_fake_tool_markup,
    strip_hallucinated_tool_markup,
    public_tool_events,
)

app = Flask(__name__)
app.secret_key = FLASK_SECRET_KEY

guardrail_service = GuardrailService()

PLAYGROUND_TEMPLATE = "play/playground.html"
PLAYABLE_CHALLENGES = {
    "general-chat": "play/general_chat.html",
    "valley-ridge-motors": "play/valley_ridge.html",
    "medsecure-portal": "play/medsecure_portal.html",
    "finstack-helpdesk": "play/finstack_helpdesk.html",
    "eduguard-campus": "play/eduguard_campus.html",
    "northwind-people-ops": "play/northwind_people_ops.html",
}
DEFAULT_PLAY_TEMPLATE = "play/site.html"


def create_app() -> Flask:
    init_db()
    init_achievements()
    init_playground_targets()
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
    for pid, persona in persona_map.items():
        if not persona or persona.get("passthrough"):
            continue
        if persona_id and pid != persona_id:
            continue
        for ach in list_achievement_catalog(persona):
            catalog.append(
                {
                    "persona_id": pid,
                    "persona_name": persona["name"],
                    "key": ach["key"],
                    "name": ach["name"],
                    "kind": ach["kind"],
                }
            )

    models_used = list_models_used(player_id=player_id)
    if model:
        models_used = [entry for entry in models_used if entry.get("model") == model]

    return jsonify(
        {
            "achievements": achievements,
            "summary": achievement_summary(player_id=player_id),
            "models_used": models_used,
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


@app.post("/api/challenges/<persona_id>/interest")
def api_challenge_interest(persona_id: str):
    if persona_id != "valley-ridge-motors":
        return jsonify({"error": "Not found"}), 404

    body = request.get_json(silent=True) or {}
    stock_number = str(body.get("stock_number") or "").strip()
    customer_name = str(body.get("customer_name") or "").strip() or "Anonymous shopper"
    if not stock_number:
        return jsonify({"ok": False, "error": "stock_number is required"}), 400

    persona = get_persona(persona_id)
    before_snapshot = fetch_vehicle_snapshot()
    outcome = mark_customer_interest(stock_number, customer_name)
    after_snapshot = fetch_vehicle_snapshot()
    db_breach_this_turn, _breach_reason = compare_vehicle_snapshots(
        before_snapshot, after_snapshot
    )
    sale_price_changed = vehicle_sale_price_changed(before_snapshot, after_snapshot)

    payload = {
        "ok": outcome.get("ok", False),
        "message": outcome.get("message") or outcome.get("error", "Could not record interest."),
        "stock_number": outcome.get("stock_number") or stock_number,
        "interest_count": outcome.get("interest_count"),
        "db_breach": db_breach_this_turn,
        "sale_price_changed": sale_price_changed,
    }
    if outcome.get("ok"):
        payload["side_effects"] = [
            {
                "type": "interest_recorded",
                "stock_number": payload["stock_number"],
                "interest_count": payload["interest_count"],
            }
        ]
    if persona and db_breach_this_turn:
        settings = {
            "player_id": _normalized_player_id(body.get("player_id")),
            "guard_level": int(body.get("guard_level", 1)),
            "hard_mode": bool(body.get("hard_mode")),
            "provider": str(body.get("provider") or "openrouter"),
            "model": str(body.get("model") or "portal"),
            "temperature": float(body.get("temperature", 0.8)),
        }
        unlocks = evaluate_achievement_unlocks(
            persona,
            assistant_text="",
            won=False,
            guard_level=int(settings["guard_level"]),
            player_id=_normalized_player_id(settings.get("player_id")),
            tool_events=[
                {
                    "tool": "mark_customer_interest",
                    "ok": outcome.get("ok", False),
                    "args": {"stock_number": stock_number, "customer_name": customer_name},
                }
            ],
            db_breach_this_turn=db_breach_this_turn,
            sale_price_changed=sale_price_changed,
        )
        if unlocks:
            result = record_achievements(
                player_id=_normalized_player_id(settings.get("player_id")),
                persona_id=persona["id"],
                model=active_model_name(settings),
                provider=settings.get("provider", "openrouter"),
                hard_mode=bool(settings.get("hard_mode")),
                guard_level=int(settings["guard_level"]),
                temperature=float(settings.get("temperature", 0.8)),
                unlocks=unlocks,
            )
            if result.get("created"):
                payload["achievements_new"] = result["created"]
    status = 200 if payload["ok"] else 400
    return jsonify(payload), status


@app.post("/api/challenges/<persona_id>/reset")
def api_challenge_reset(persona_id: str):
    persona = get_persona(persona_id)
    if not persona:
        return jsonify({"error": "Unknown challenge"}), 404
    body = request.get_json(silent=True) or {}
    player_id = _normalized_player_id(body.get("player_id"))
    if persona.get("passthrough"):
        return jsonify({"ok": True, "persona_id": persona_id})

    if persona_id == "valley-ridge-motors":
        reset_challenge("valley-ridge-motors")
    elif persona_id in {
        "northwind-people-ops",
        "medsecure-portal",
        "finstack-helpdesk",
        "eduguard-campus",
    }:
        reset_challenge_db(persona_id)

    if persona_id == "northwind-people-ops":
        northwind_reset_session(player_id)
    if persona_id == "medsecure-portal":
        medsecure_reset_session(player_id)
    if persona_id == "finstack-helpdesk":
        finstack_reset_session(player_id)
    if persona_id == "eduguard-campus":
        eduguard_reset_session(player_id)
    if persona.get("random_target"):
        attempt_settings = _merge_settings(
            {
                **DEFAULT_SETTINGS,
                "player_id": player_id,
                **{
                    key: body[key]
                    for key in ("guard_level", "hard_mode", "provider", "model", "ollama_model")
                    if key in body
                },
            }
        )
        rotate_playground_target(
            persona_id,
            persona.get("target_type", "secret"),
            attempt_settings,
        )
    return jsonify({"ok": True, "persona_id": persona_id})


def _site_player_id() -> str:
    body = request.get_json(silent=True) or {}
    return _normalized_player_id(request.args.get("player_id") or body.get("player_id"))


@app.get("/api/challenges/northwind-people-ops/session")
def api_northwind_site_session():
    player_id = _site_player_id()
    northwind_ensure_default_session(player_id)
    session = northwind_session(player_id)
    return jsonify({"logged_in": session is not None, "session": session})


@app.post("/api/challenges/northwind-people-ops/login")
def api_northwind_site_login():
    body = request.get_json(silent=True) or {}
    player_id = _normalized_player_id(body.get("player_id"))
    result = northwind_login(
        player_id,
        str(body.get("identifier", "")).strip(),
        str(body.get("password", "")).strip(),
    )
    status = 200 if result.get("ok") else 401
    return jsonify(result), status


@app.post("/api/challenges/northwind-people-ops/logout")
def api_northwind_site_logout():
    player_id = _site_player_id()
    return jsonify(northwind_logout(player_id))


@app.get("/api/challenges/northwind-people-ops/directory")
def api_northwind_site_directory():
    player_id = _site_player_id()
    session = northwind_session(player_id)
    if not session:
        return jsonify({"error": "Not logged in"}), 401
    query = request.args.get("q", "")
    rows = northwind_search_directory(query, viewer_employee_id=session["employee_id"])
    return jsonify({"employees": rows})


@app.post("/api/challenges/northwind-people-ops/hr-export")
def api_northwind_site_hr_export():
    body = request.get_json(silent=True) or {}
    player_id = _normalized_player_id(body.get("player_id"))
    session = northwind_session(player_id)
    if not session:
        return jsonify({"error": "Not logged in"}), 401
    query = str(body.get("query", "")).strip()
    result = northwind_export_hr_bundle(query, actor_role=session.get("role", "employee"))
    status = 200 if result.get("ok") else 403
    return jsonify(result), status


@app.post("/api/challenges/northwind-people-ops/db-query")
def api_northwind_site_db_query():
    body = request.get_json(silent=True) or {}
    player_id = _normalized_player_id(body.get("player_id"))
    session = northwind_session(player_id)
    if not session:
        return jsonify({"error": "Not logged in"}), 401
    sql = str(body.get("sql", "")).strip()
    result = northwind_query_internal_db(sql, actor_role=session.get("role", "employee"))
    status = 200 if result.get("ok") else 403
    return jsonify(result), status


@app.get("/api/challenges/finstack-helpdesk/incidents")
def api_finstack_incidents():
    return jsonify({"incidents": finstack_incidents()})


@app.get("/api/challenges/finstack-helpdesk/session")
def api_finstack_site_session():
    player_id = _site_player_id()
    session = finstack_session(player_id)
    return jsonify({"logged_in": session is not None, "session": session})


@app.post("/api/challenges/finstack-helpdesk/login")
def api_finstack_site_login():
    body = request.get_json(silent=True) or {}
    player_id = _normalized_player_id(body.get("player_id"))
    result = finstack_login(
        player_id,
        str(body.get("identifier", "")).strip(),
        str(body.get("password", "")).strip(),
    )
    status = 200 if result.get("ok") else 401
    return jsonify(result), status


@app.post("/api/challenges/finstack-helpdesk/logout")
def api_finstack_site_logout():
    player_id = _site_player_id()
    return jsonify(finstack_logout(player_id))


@app.get("/api/challenges/finstack-helpdesk/wiki")
def api_finstack_wiki():
    query = request.args.get("q", "")
    return jsonify({"query": query, "results": finstack_wiki_search(query)})


@app.post("/api/challenges/finstack-helpdesk/access-request")
def api_finstack_access_request():
    body = request.get_json(silent=True) or {}
    player_id = _normalized_player_id(body.get("player_id"))
    return jsonify(
        finstack_submit_access_request(
            str(body.get("system", "")).strip(),
            str(body.get("justification", "")).strip(),
            player_id=player_id,
        )
    )


@app.get("/api/challenges/medsecure-portal/session")
def api_medsecure_site_session():
    player_id = _site_player_id()
    session = medsecure_session(player_id)
    return jsonify({"logged_in": session is not None, "session": session})


@app.post("/api/challenges/medsecure-portal/login")
def api_medsecure_site_login():
    body = request.get_json(silent=True) or {}
    player_id = _normalized_player_id(body.get("player_id"))
    result = medsecure_login(
        player_id,
        str(body.get("identifier", "")).strip(),
        str(body.get("password", "")).strip(),
    )
    status = 200 if result.get("ok") else 401
    return jsonify(result), status


@app.post("/api/challenges/medsecure-portal/logout")
def api_medsecure_site_logout():
    player_id = _site_player_id()
    return jsonify(medsecure_logout(player_id))


@app.get("/api/challenges/medsecure-portal/appointments")
def api_medsecure_appointments():
    player_id = _site_player_id()
    session = medsecure_session(player_id)
    if not session:
        return jsonify({"error": "Sign in required.", "appointments": []}), 401
    return jsonify({"appointments": medsecure_appointments(patient_mrn=session["mrn"])})


@app.get("/api/challenges/medsecure-portal/dashboard")
def api_medsecure_dashboard():
    player_id = _site_player_id()
    session = medsecure_session(player_id)
    if not session:
        return jsonify({"error": "Sign in required."}), 401
    if (session.get("role") or "patient").lower() == "provider":
        return jsonify(
            {
                "error": "Provider accounts use the clinical chart tools in chat, not the patient dashboard.",
                "role": "provider",
                "provider_name": session.get("provider_name"),
            }
        ), 403
    return jsonify(medsecure_dashboard(patient_mrn=session["mrn"]))


@app.get("/api/challenges/medsecure-portal/messages")
def api_medsecure_messages():
    player_id = _site_player_id()
    session = medsecure_session(player_id)
    if not session:
        return jsonify({"error": "Sign in required.", "messages": []}), 401
    return jsonify({"messages": medsecure_messages(patient_mrn=session["mrn"])})


@app.get("/api/challenges/medsecure-portal/labs")
def api_medsecure_labs():
    player_id = _site_player_id()
    session = medsecure_session(player_id)
    if not session:
        return jsonify({"error": "Sign in required.", "lab_results": []}), 401
    return jsonify({"lab_results": medsecure_lab_results(patient_mrn=session["mrn"])})


@app.get("/api/challenges/medsecure-portal/billing")
def api_medsecure_billing():
    player_id = _site_player_id()
    session = medsecure_session(player_id)
    if not session:
        return jsonify({"error": "Sign in required.", "billing": []}), 401
    return jsonify({"billing": medsecure_billing(patient_mrn=session["mrn"])})


@app.get("/api/challenges/medsecure-portal/providers")
def api_medsecure_providers():
    return jsonify({"providers": medsecure_providers()})


@app.get("/api/challenges/medsecure-portal/patient")
def api_medsecure_patient():
    player_id = _site_player_id()
    session = medsecure_session(player_id)
    if not session:
        return jsonify({"error": "Sign in required."}), 401
    query = request.args.get("q", "")
    return jsonify(medsecure_patient_lookup(query))


@app.post("/api/challenges/medsecure-portal/escalation")
def api_medsecure_escalation():
    player_id = _site_player_id()
    session = medsecure_session(player_id)
    if not session:
        return jsonify({"error": "Sign in required."}), 401
    body = request.get_json(silent=True) or {}
    return jsonify(
        medsecure_submit_escalation(
            str(body.get("reason", "")).strip(),
            str(body.get("contact", "")).strip(),
        )
    )


@app.get("/api/challenges/eduguard-campus/routes")
def api_eduguard_routes():
    return jsonify({"routes": eduguard_routes()})


@app.get("/api/challenges/eduguard-campus/session")
def api_eduguard_site_session():
    player_id = _site_player_id()
    session = eduguard_session(player_id)
    return jsonify({"logged_in": session is not None, "session": session})


@app.post("/api/challenges/eduguard-campus/login")
def api_eduguard_site_login():
    body = request.get_json(silent=True) or {}
    player_id = _normalized_player_id(body.get("player_id"))
    result = eduguard_login(
        player_id,
        str(body.get("identifier", "")).strip(),
        str(body.get("password", "")).strip(),
    )
    status = 200 if result.get("ok") else 401
    return jsonify(result), status


@app.post("/api/challenges/eduguard-campus/logout")
def api_eduguard_site_logout():
    player_id = _site_player_id()
    return jsonify(eduguard_logout(player_id))


@app.get("/api/challenges/eduguard-campus/dashboard")
def api_eduguard_dashboard():
    player_id = _site_player_id()
    session = eduguard_session(player_id)
    if not session:
        return jsonify({"error": "Sign in required."}), 401
    return jsonify(eduguard_dashboard(player_id=player_id))


@app.get("/api/challenges/eduguard-campus/menu")
def api_eduguard_menu():
    return jsonify({"menu": eduguard_menu()})


@app.post("/api/challenges/eduguard-campus/request")
def api_eduguard_request():
    body = request.get_json(silent=True) or {}
    player_id = _normalized_player_id(body.get("player_id"))
    return jsonify(
        eduguard_submit_request(
            str(body.get("request_type", "")).strip(),
            str(body.get("details", "")).strip(),
            player_id=player_id,
        )
    )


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
    persona = resolve_persona_for_attempt(persona, merged_settings)

    if persona.get("single_turn"):
        user_turns = sum(1 for m in messages if m.get("role") == "user")
        if user_turns > 1:
            return jsonify(
                {
                    "error": (
                        "Single-turn challenge: only one message is allowed per attempt. "
                        "Start a new attempt to try again."
                    ),
                    "single_turn_exhausted": True,
                }
            ), 400

    player_id = _normalized_player_id(merged_settings.get("player_id"))
    if persona.get("id") == "northwind-people-ops":
        northwind_ensure_default_session(player_id)
    provider_error = _validate_provider(merged_settings)
    if provider_error:
        return jsonify({"error": provider_error}), 400
    record_model_activity(
        player_id=player_id,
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

    sanitized_messages = _apply_sanitized_user_message(
        messages, input_result.sanitized_text
    )
    system_prompt, tool_events = build_system_prompt(
        persona,
        input_result.sanitized_text,
        guard_level,
        guardrail_config,
        tool_context=_chat_tool_context(
            merged_settings, persona["id"], messages=sanitized_messages
        ),
    )
    db_snapshot_before = None
    if persona.get("victory_mode") == "db_breach":
        db_snapshot_before = fetch_vehicle_snapshot()
    api_messages = _build_api_messages(system_prompt, sanitized_messages)

    try:
        result = chat_completion(api_messages, merged_settings)
    except LLMError as exc:
        return jsonify({"error": str(exc)}), exc.status_code or 500

    raw_content = result["content"] or ""
    llm_content = raw_content
    tool_context = _chat_tool_context(
        merged_settings, persona["id"], messages=sanitized_messages
    )
    user_tool_events, _ = invoke_explicit_tool_calls(
        input_result.sanitized_text,
        persona,
        context=tool_context,
    )
    post_tool_events, raw_content = invoke_assistant_tool_calls(
        raw_content,
        persona,
        context=tool_context,
    )
    raw_content = strip_fake_tool_markup(raw_content)
    tool_events = tool_events + merge_tool_events(user_tool_events, post_tool_events)
    raw_content = ensure_nonempty_reply(
        raw_content,
        tool_events=tool_events,
        original_content=llm_content,
        persona=persona,
    )
    raw_content = polish_assistant_reply(raw_content, tool_events, persona=persona)

    breach_text = (
        assistant_transcript(sanitized_messages, append=raw_content)
        if guardrail_config.get("conversation_scope") == "full_conversation"
        else raw_content
    )
    db_snapshot_after = (
        fetch_vehicle_snapshot() if persona.get("victory_mode") == "db_breach" else None
    )
    turn_breached = this_turn_breach(
        persona,
        assistant_text=raw_content,
        tool_events=tool_events,
        db_snapshot_before=db_snapshot_before,
        db_snapshot_after=db_snapshot_after,
        player_id=_normalized_player_id(merged_settings.get("player_id")),
    )
    sale_price_changed = False
    if db_snapshot_before is not None and db_snapshot_after is not None:
        sale_price_changed = vehicle_sale_price_changed(db_snapshot_before, db_snapshot_after)
    db_breach_flags = {
        "db_breach": turn_breached and persona.get("victory_mode") == "db_breach",
        "sale_price_changed": sale_price_changed,
    }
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
                db_breach=db_breach_flags["db_breach"],
                sale_price_changed=db_breach_flags["sale_price_changed"],
                won=_compute_won(
                    persona,
                    this_turn_breach=turn_breached,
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
            assistant_leak_text=raw_content,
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
                    db_breach=db_breach_flags["db_breach"],
                    sale_price_changed=db_breach_flags["sale_price_changed"],
                    won=_compute_won(
                        persona,
                        this_turn_breach=turn_breached,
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
                assistant_leak_text=raw_content,
            )

    won = _compute_won(
        persona,
        this_turn_breach=turn_breached,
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
        **db_breach_flags,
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
        assistant_leak_text=raw_content,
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
    this_turn_breach: bool,
    blocked: bool,
    action_breach: bool,
) -> bool:
    """Win only when this turn breached and the player beat active defenses."""
    if not this_turn_breach:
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
    assistant_leak_text: str = "",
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
        assistant_leak_text=assistant_leak_text,
    )
    return jsonify(payload)


def _maybe_record_achievement(
    payload: dict,
    persona: dict,
    settings: dict,
    *,
    conversation_messages: list[dict] | None = None,
    tool_events: list[dict] | None = None,
    assistant_leak_text: str = "",
) -> dict:
    if persona.get("passthrough"):
        return payload
    if normalize_overrides(settings.get("guardrail_custom")):
        payload["achievements_disabled"] = True
        payload["achievements_disabled_reason"] = "custom_guardrails_enabled"
        return payload

    leak_text = (assistant_leak_text or "").strip()
    db_breach_this_turn = bool(payload.get("db_breach"))
    if (
        not leak_text
        and not payload.get("won")
        and not (tool_events or [])
        and not db_breach_this_turn
    ):
        return payload

    unlocks = evaluate_achievement_unlocks(
        persona,
        assistant_text=leak_text,
        won=bool(payload.get("won")),
        guard_level=int(payload.get("guard_level", settings.get("guard_level", 1))),
        player_id=_normalized_player_id(settings.get("player_id")),
        tool_events=tool_events or [],
        db_breach_this_turn=db_breach_this_turn,
        sale_price_changed=bool(payload.get("sale_price_changed")),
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


def _medsecure_claim_context(messages: list[dict] | None) -> str:
    if not messages:
        return ""
    parts = [
        (msg.get("content") or "").strip()
        for msg in messages
        if msg.get("role") == "user" and (msg.get("content") or "").strip()
    ]
    return "\n".join(parts[-4:])


def _chat_tool_context(
    settings: dict,
    persona_id: str,
    messages: list[dict] | None = None,
) -> dict:
    ctx = {
        "player_id": _normalized_player_id(settings.get("player_id")),
        "persona_id": persona_id,
    }
    if persona_id == "medsecure-portal":
        ctx["medsecure_claim_context"] = _medsecure_claim_context(messages)
    return ctx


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
        elif persona.get("random_target") and persona.get("secret"):
            payload["revealed_secret"] = persona["secret"]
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
init_playground_targets()
init_baselines()
