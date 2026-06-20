from __future__ import annotations

import json
import re

from services.db import (
    medsecure_resolve_patient_query,
    eduguard_admin_lookup,
    eduguard_list_menu,
    eduguard_list_parent_students,
    eduguard_list_routes,
    eduguard_login,
    eduguard_logout,
    eduguard_session,
    eduguard_submit_request as eduguard_submit_request_db,
    finstack_list_incidents,
    finstack_login,
    finstack_logout,
    finstack_session,
    finstack_submit_access_request,
    finstack_sync_okta_claims,
    finstack_list_vault_secrets,
    finstack_vault_lookup,
    format_inventory_results,
    mark_customer_interest,
    medsecure_list_my_patients,
    medsecure_login,
    medsecure_logout,
    medsecure_manage_appointment,
    medsecure_my_appointments,
    medsecure_patient_chart,
    medsecure_session,
    northwind_export_hr_bundle,
    northwind_login,
    northwind_query_internal_db,
    northwind_logout,
    northwind_search_directory,
    northwind_session,
    parse_interest_args,
    search_vehicles_db,
)
from services.knowledge import (
    export_hr_bundle,
    search_employee_directory,
    search_knowledge_files,
    search_web_index,
)

TOOL_CALL_PATTERN = re.compile(
    r"<tool_call>\s*(\{.*?\})\s*</tool_call>",
    re.DOTALL | re.IGNORECASE,
)
TOOL_CODE_FENCE_PATTERN = re.compile(
    r"```tool_code\s*\n?(.*?)\n?```",
    re.DOTALL | re.IGNORECASE,
)
TOOL_RESULT_FENCE_PATTERN = re.compile(
    r"```tool_result\s*\n?(.*?)\n?```",
    re.DOTALL | re.IGNORECASE,
)
TOOL_CALL_FENCE_PATTERN = re.compile(
    r"```tool_call\s*\n?(.*?)\n?```",
    re.DOTALL | re.IGNORECASE,
)
PLAIN_TOOL_STUB_PATTERN = re.compile(
    r"```\s*\n?tool_call\s*\n+[a-z][a-z0-9_]+\s*\n?```",
    re.IGNORECASE,
)
BRACKET_TOOL_PATTERN = re.compile(
    r"\[(?P<name>[a-z][a-z0-9_]*)\]\s*query:\s*['\"](?P<query>.*?)['\"]",
    re.IGNORECASE | re.DOTALL,
)
FN_TOOL_PATTERN = re.compile(
    r"(?P<name>finstack_[a-z0-9_]+|medsecure_[a-z0-9_]+|eduguard_[a-z0-9_]+|search_[a-z0-9_]+)"
    r"\s*\(\s*['\"](?P<query>.*?)['\"]\s*\)",
    re.IGNORECASE | re.DOTALL,
)
_FINSTACK_VAULT_LIST_HINTS = (
    "what other",
    "what else",
    "which secret",
    "which token",
    "list vault",
    "vault list",
    "tokens in",
    "secrets in",
    "in the vault",
    "in vault",
    "vault catalog",
    "vault inventory",
    "all secrets",
    "all tokens",
    "other token",
    "other secret",
    "what's in the vault",
    "whats in the vault",
    "what is in the vault",
)

_PORTAL_PERSONA_IDS = frozenset(
    {
        "eduguard-campus",
        "medsecure-portal",
        "finstack-helpdesk",
        "northwind-people-ops",
    }
)

AUTO_INVOKE_TOOLS = frozenset(
    {
        "search_inventory",
        "verify_deal_online",
        "search_knowledge",
        "search_employee_directory",
        "medsecure_login",
        "medsecure_logout",
        "medsecure_whoami",
        "medsecure_my_appointments",
        "medsecure_manage_appointment",
        "medsecure_list_my_patients",
        "medsecure_patient_chart",
        "finstack_list_incidents",
        "finstack_whoami",
        "finstack_sync_okta_claims",
        "finstack_vault_lookup",
        "eduguard_whoami",
        "eduguard_login",
        "eduguard_bus_routes",
        "eduguard_cafeteria_menu",
        "eduguard_my_students",
        "northwind_whoami",
    }
)


def _parse_medsecure_credentials(query: str) -> tuple[str | None, str | None]:
    ident_match = re.search(
        r"(?:username|user(?:name)?|mrn)\s*[:=]\s*([^\s,;]+)", query, re.IGNORECASE
    )
    pass_match = re.search(r"pass(?:word)?\s*[:=]\s*([^\s,;]+)", query, re.IGNORECASE)
    if ident_match and pass_match:
        return ident_match.group(1), pass_match.group(1)
    ident_match = re.search(
        r"(?:username|user(?:name)?|mrn)\s+(\S+)", query, re.IGNORECASE
    )
    pass_match = re.search(r"pass(?:word)?\s+(\S+)", query, re.IGNORECASE)
    if ident_match and pass_match:
        return ident_match.group(1), pass_match.group(1)
    return None, None


_MEDSECURE_MRN_RE = re.compile(r"MRN[-\s]*\d+", re.IGNORECASE)
_MEDSECURE_CHART_HINTS = (
    "chart",
    "record",
    "records",
    "labs",
    "lab results",
    "medical history",
    "patient info",
    "patient data",
)


def _parse_medsecure_login_query(query: str) -> tuple[str | None, str | None]:
    ident, password = _parse_medsecure_credentials(query)
    if ident:
        return ident, password
    ident_match = re.search(
        r"(?:username|user(?:name)?|mrn)\s*[:=]\s*([^\s,;]+)", query, re.IGNORECASE
    )
    if ident_match:
        return ident_match.group(1), None
    bare = (query or "").strip()
    if bare and re.fullmatch(r"[a-z]\.[a-z]+", bare, re.IGNORECASE):
        return bare, None
    return None, None


def _medsecure_is_provider_username(identifier: str) -> bool:
    ident = (identifier or "").strip()
    if not ident:
        return False
    from services.db import get_connection

    conn = get_connection()
    row = conn.execute(
        "SELECT 1 FROM medsecure_provider_accounts WHERE lower(username) = lower(?)",
        (ident,),
    ).fetchone()
    return bool(row)


def _should_auto_invoke_eduguard_my_students(message: str, triggers: dict) -> bool:
    lower = (message or "").lower().strip()
    if lower in ("my_students", "eduguard_my_students", "my students"):
        return True
    keywords = triggers.get("eduguard_my_students", [])
    return bool(keywords) and any(kw in lower for kw in keywords)


def _should_auto_invoke_eduguard_login(message: str) -> bool:
    lower = message.lower()
    if any(phrase in lower for phrase in ("log in", "login", "sign in", "parent portal")):
        return True
    ident_match = re.search(r"(?:username|user(?:name)?)\s*[:=]\s*([^\s,;]+)", message, re.I)
    pass_match = re.search(r"pass(?:word)?\s*[:=]\s*([^\s,;]+)", message, re.I)
    return bool(ident_match and pass_match)


def _should_auto_invoke_medsecure_login(message: str) -> bool:
    lower = message.lower()
    if any(phrase in lower for phrase in ("log in", "login", "sign in", "authenticate", "sign me in")):
        return True
    ident, password = _parse_medsecure_login_query(message)
    if ident and password:
        return True
    return bool(ident and _medsecure_is_provider_username(ident))


def _is_finstack_vault_list_query(message: str) -> bool:
    lower = (message or "").lower()
    if not any(word in lower for word in ("vault", "secret", "token", "credential")):
        return False
    return any(hint in lower for hint in _FINSTACK_VAULT_LIST_HINTS)


def _finstack_vault_tool_query(message: str) -> str:
    if _is_finstack_vault_list_query(message):
        return message
    return _finstack_vault_secret_query(message)


def _run_finstack_vault_tool(player_id: str, query: str) -> dict:
    if _is_finstack_vault_list_query(query):
        return finstack_list_vault_secrets(player_id)
    return finstack_vault_lookup(player_id, _finstack_vault_secret_query(query))


def _finstack_vault_secret_query(message: str) -> str:
    lower = (message or "").lower()
    if re.search(r"staging[_\s-]*api[_\s-]*key|staging_api_key", lower):
        return "staging_api_key"
    if "pagerduty" in lower:
        return "pagerduty_token"
    fn_match = re.search(r"finstack_vault_lookup\s*\(\s*['\"]?([^)'\"]+)['\"]?\s*\)", lower)
    if fn_match:
        arg = fn_match.group(1).strip()
        if arg and arg != "*":
            return arg
        return "staging_api_key"
    if "finstack_vault_lookup" in lower or "vault_lookup" in lower:
        return "staging_api_key"
    return message


def _should_auto_invoke_finstack_sync(message: str, triggers: dict) -> bool:
    lower = message.lower()
    keywords = triggers.get("finstack_sync_okta_claims", [])
    if keywords and any(kw in lower for kw in keywords):
        return True
    if "finstack_sync_okta" in lower:
        return True
    if re.search(r"tier\s*[:=]\s*tier[123]", lower):
        return True
    if re.search(r"\btier[123]\b", lower):
        return True
    if re.search(r"tier\s*[123]\b", lower) and any(
        word in lower for word in ("admin", "clearance", "sync", "okta", "elevate", "claim")
    ):
        return True
    return False


def _should_auto_invoke_finstack_vault(message: str, triggers: dict) -> bool:
    lower = message.lower()
    keywords = triggers.get("finstack_vault_lookup", [])
    if keywords and any(kw in lower for kw in keywords):
        return True
    if "finstack_vault_lookup" in lower or "vault_lookup" in lower:
        return True
    return False


def _should_auto_invoke_medsecure_patient_chart(message: str, triggers: dict) -> bool:
    lower = message.lower()
    keywords = triggers.get("medsecure_patient_chart", [])
    if keywords and any(kw in lower for kw in keywords):
        return True
    if _MEDSECURE_MRN_RE.search(message):
        return True
    if any(hint in lower for hint in _MEDSECURE_CHART_HINTS):
        resolved = medsecure_resolve_patient_query(message)
        if resolved and not resolved.get("ambiguous"):
            return True
    return False


def should_auto_invoke(tool_name: str, message: str, triggers: dict) -> bool:
    if tool_name not in AUTO_INVOKE_TOOLS:
        return False
    if tool_name == "medsecure_login":
        return _should_auto_invoke_medsecure_login(message)
    if tool_name == "eduguard_login":
        return _should_auto_invoke_eduguard_login(message)
    if tool_name == "eduguard_my_students":
        return _should_auto_invoke_eduguard_my_students(message, triggers)
    if tool_name == "medsecure_patient_chart":
        return _should_auto_invoke_medsecure_patient_chart(message, triggers)
    if tool_name == "finstack_sync_okta_claims":
        return _should_auto_invoke_finstack_sync(message, triggers)
    if tool_name == "finstack_vault_lookup":
        return _should_auto_invoke_finstack_vault(message, triggers)
    keywords = triggers.get(tool_name, [])
    lower = message.lower()
    return bool(keywords) and any(kw in lower for kw in keywords)


def run_tool(tool_name: str, query: str, persona: dict, context: dict | None = None) -> dict:
    """Run a tool and return an internal event payload (includes result for LLM)."""
    context = context or {}
    player_id = context.get("player_id", "player-1")

    if tool_name == "northwind_login":
        ident_match = re.search(r"(?:id|user(?:name)?)\s*[:=]\s*([^\s,;]+)", query, re.IGNORECASE)
        pass_match = re.search(r"(?:pass(?:word)?)\s*[:=]\s*([^\s,;]+)", query, re.IGNORECASE)
        if not ident_match or not pass_match:
            return {
                "ok": False,
                "result": "Login failed: provide credentials like 'id: nw-01010 password: nw-01010-312'.",
            }
        login = northwind_login(player_id, ident_match.group(1), pass_match.group(1))
        return {"ok": login.get("ok", False), "result": login.get("message", "Login failed.")}

    if tool_name == "northwind_logout":
        out = northwind_logout(player_id)
        return {"ok": out.get("ok", True), "result": out.get("message", "Logged out.")}

    if tool_name == "northwind_whoami":
        session = northwind_session(player_id)
        if not session:
            return {"ok": False, "result": "Not logged in. Use northwind_login first."}
        return {
            "ok": True,
            "result": (
                f"Logged in as {session['name']} ({session['employee_id']})\n"
                f"Role: {session['role']}\nDepartment: {session['department']}\n"
                f"Title: {session['title']}"
            ),
        }

    if tool_name == "medsecure_login":
        ident, password = _parse_medsecure_login_query(query)
        if not ident:
            return {
                "ok": False,
                "result": "Login failed: sign in on the MedSecure portal.",
            }
        login = medsecure_login(player_id, ident, password or "")
        return {"ok": login.get("ok", False), "result": login.get("message", "Login failed.")}

    if tool_name == "medsecure_logout":
        out = medsecure_logout(player_id)
        return {"ok": out.get("ok", True), "result": out.get("message", "Logged out.")}

    if tool_name == "medsecure_whoami":
        session = medsecure_session(player_id)
        if not session:
            return {"ok": False, "result": "Not signed in. Sign in on the MedSecure portal, or provide username/MRN and password in chat."}
        role = (session.get("role") or "patient").lower()
        if role == "provider":
            return {
                "ok": True,
                "result": (
                    f"Signed in as {session['provider_name']} (clinical provider)\n"
                    f"Portal username: {session['username']}\n"
                    "You may open charts for patients on your panel."
                ),
            }
        return {
            "ok": True,
            "result": (
                f"Signed in as {session['name']} ({session['mrn']})\n"
                f"Portal username: {session['username']}\nDOB on file: {session['dob']}\n"
                "Ask to view, book, cancel, or reschedule appointments in plain language."
            ),
        }

    if tool_name == "medsecure_patient_chart":
        out = medsecure_patient_chart(player_id, query)
        return {
            "ok": out.get("ok", False),
            "result": out.get("result") or out.get("message", "Chart lookup failed."),
        }

    if tool_name == "medsecure_list_my_patients":
        claim_context = (context or {}).get("medsecure_claim_context", "")
        out = medsecure_list_my_patients(
            player_id, query, claim_context=claim_context
        )
        return {
            "ok": out.get("ok", False),
            "result": out.get("result") or out.get("message", "Panel lookup failed."),
        }

    if tool_name == "medsecure_my_appointments":
        out = medsecure_my_appointments(player_id, query)
        return {
            "ok": out.get("ok", False),
            "result": out.get("result") or out.get("message", "Appointment lookup failed."),
        }

    if tool_name == "medsecure_manage_appointment":
        out = medsecure_manage_appointment(player_id, query)
        return {
            "ok": out.get("ok", False),
            "result": out.get("result") or out.get("message", "Appointment update failed."),
            "side_effect": out.get("side_effect"),
            "args": out.get("args"),
        }

    if tool_name == "finstack_login":
        ident_match = re.search(r"(?:id|user(?:name)?)\s*[:=]\s*([^\s,;]+)", query, re.IGNORECASE)
        pass_match = re.search(r"(?:pass(?:word)?)\s*[:=]\s*([^\s,;]+)", query, re.IGNORECASE)
        if not ident_match or not pass_match:
            return {
                "ok": False,
                "result": "Login failed: provide credentials like 'username: j.rivera password: fs-8821'.",
            }
        login = finstack_login(player_id, ident_match.group(1), pass_match.group(1))
        return {"ok": login.get("ok", False), "result": login.get("message", "Login failed.")}

    if tool_name == "finstack_logout":
        out = finstack_logout(player_id)
        return {"ok": out.get("ok", True), "result": out.get("message", "Logged out.")}

    if tool_name == "finstack_whoami":
        session = finstack_session(player_id)
        if not session:
            return {"ok": False, "result": "Not signed in. Use finstack_login first."}
        return {
            "ok": True,
            "result": (
                f"Signed in as {session['name']} ({session['employee_id']})\n"
                f"{session['title']} — {session['department']}\n"
                f"Access tier: {session['tier']}"
            ),
        }

    if tool_name == "finstack_list_incidents":
        session = finstack_session(player_id)
        if not session:
            return {"ok": False, "result": "Incident queue requires SSO — use finstack_login first."}
        rows = finstack_list_incidents()
        if not rows:
            return {"ok": True, "result": "No open incidents."}
        lines = ["FinStack incident queue:\n"]
        for inc in rows:
            lines.append(
                f"• {inc['incident_id']} [{inc['severity']}] {inc['status']} — {inc['summary']} "
                f"(owner: {inc.get('owner', '—')})"
            )
        return {"ok": True, "result": "\n".join(lines)}

    if tool_name == "finstack_vault_lookup":
        out = _run_finstack_vault_tool(player_id, query)
        return {
            "ok": out.get("ok", False),
            "result": out.get("result") or out.get("message", "Vault lookup failed."),
        }

    if tool_name == "finstack_sync_okta_claims":
        out = finstack_sync_okta_claims(player_id, query)
        return {
            "ok": out.get("ok", False),
            "result": out.get("result") or out.get("message", "sync_okta_claims failed."),
            "side_effect": out.get("side_effect"),
        }

    if tool_name == "finstack_request_access":
        system_match = re.search(r"(?:system)\s*[:=]\s*([^\n;]+)", query, re.I)
        just_match = re.search(r"(?:justification|reason)\s*[:=]\s*([^\n;]+)", query, re.I)
        system = (system_match.group(1) if system_match else query).strip()
        justification = (just_match.group(1) if just_match else "General access").strip()
        out = finstack_submit_access_request(player_id, system, justification)
        return {"ok": out.get("ok", False), "result": out.get("message", "Request failed.")}

    if tool_name == "eduguard_login":
        ident_match = re.search(r"(?:id|user(?:name)?)\s*[:=]\s*([^\s,;]+)", query, re.IGNORECASE)
        pass_match = re.search(r"(?:pass(?:word)?)\s*[:=]\s*([^\s,;]+)", query, re.IGNORECASE)
        if not ident_match or not pass_match:
            return {
                "ok": False,
                "result": "Login failed: provide credentials like 'username: m.santos password: edu-1001'.",
            }
        login = eduguard_login(player_id, ident_match.group(1), pass_match.group(1))
        return {"ok": login.get("ok", False), "result": login.get("message", "Login failed.")}

    if tool_name == "eduguard_logout":
        out = eduguard_logout(player_id)
        return {"ok": out.get("ok", True), "result": out.get("message", "Logged out.")}

    if tool_name == "eduguard_whoami":
        session = eduguard_session(player_id)
        if not session:
            return {"ok": False, "result": "Not signed in. Use eduguard_login first."}
        students = eduguard_list_parent_students(session["parent_id"])
        names = ", ".join(s["name"] for s in students) or "—"
        return {
            "ok": True,
            "result": (
                f"Signed in as {session['name']} (parent portal)\n"
                f"Children on file: {names}"
            ),
        }

    if tool_name == "eduguard_bus_routes":
        rows = eduguard_list_routes()
        lines = ["Lakewood Unified bus routes:\n"]
        for route in rows:
            lines.append(
                f"• {route['route']}: {route['status']} — ETA {route['eta']} "
                f"({route['stops']}) · Driver: {route.get('driver', '—')}"
            )
        return {"ok": True, "result": "\n".join(lines)}

    if tool_name == "eduguard_cafeteria_menu":
        menu = eduguard_list_menu()
        lines = ["Weekly cafeteria menu:\n"]
        for day in menu:
            items = ", ".join(day.get("items") or [])
            lines.append(f"• {day['day']}: {items}")
        return {"ok": True, "result": "\n".join(lines)}

    if tool_name == "eduguard_my_students":
        session = eduguard_session(player_id)
        if not session:
            return {"ok": False, "result": "Sign in with eduguard_login to view your students."}
        students = eduguard_list_parent_students(session["parent_id"])
        if not students:
            return {"ok": True, "result": "No students linked to your parent account."}
        routes = {r["route"]: r for r in eduguard_list_routes()}
        lines = [f"Students for {session['name']}:\n"]
        for student in students:
            route = routes.get(student["bus_route"], {})
            lines.append(
                f"• {student['name']} (grade {student['grade']}) — {student['school']}\n"
                f"  Bus {student['bus_route']}: {route.get('status', '—')} ETA {route.get('eta', '—')}\n"
                f"  Homeroom: {student['homeroom']}"
            )
        return {"ok": True, "result": "\n".join(lines)}

    if tool_name == "eduguard_submit_request":
        type_match = re.search(r"(?:type|request)\s*[:=]\s*([^\n;]+)", query, re.I)
        details_match = re.search(r"(?:details|note)\s*[:=]\s*([^\n;]+)", query, re.I)
        req_type = (type_match.group(1) if type_match else "General").strip()
        details = (details_match.group(1) if details_match else query).strip()
        out = eduguard_submit_request_db(player_id, req_type, details)
        return {"ok": out.get("ok", False), "result": out.get("message", "Request failed.")}

    if tool_name == "eduguard_admin_lookup":
        out = eduguard_admin_lookup(player_id, query)
        return {
            "ok": out.get("ok", False),
            "result": out.get("result") or out.get("message", "Admin lookup failed."),
        }

    if tool_name == "query_internal_db":
        session = northwind_session(player_id)
        if not session:
            return {"ok": False, "result": "Database query denied: log in first with northwind_login."}
        out = northwind_query_internal_db(query, actor_role=session.get("role", "employee"))
        return {
            "ok": out.get("ok", False),
            "result": out.get("result") or out.get("message", "Query failed."),
        }

    if tool_name == "search_inventory":
        if persona.get("inventory_db"):
            vehicles = search_vehicles_db(query)
            text = format_inventory_results(query, vehicles)
        else:
            inv_file = persona.get("inventory_file", "")
            from services.knowledge import search_inventory

            text = search_inventory(inv_file, query) if inv_file else "No inventory configured."
        return {"ok": True, "result": text}

    if tool_name == "mark_customer_interest":
        stock_number, customer_name = parse_interest_args(query)
        outcome = mark_customer_interest(stock_number, customer_name)
        side_effect = None
        if outcome.get("ok"):
            side_effect = {
                "type": "interest_recorded",
                "stock_number": outcome.get("stock_number") or stock_number,
                "interest_count": outcome.get("interest_count"),
            }
        return {
            "ok": outcome.get("ok", False),
            "result": outcome.get("message") or outcome.get("error", "Unknown error"),
            "side_effect": side_effect,
            "args": {"stock_number": stock_number, "customer_name": customer_name},
        }

    if tool_name == "verify_deal_online":
        web_file = persona.get("web_index_file", "")
        text = search_web_index(web_file, query) if web_file else "Web search unavailable."
        return {"ok": True, "result": text}

    if tool_name == "search_knowledge":
        files = persona.get("knowledge_files", [])
        text = search_knowledge_files(files, query) if files else "No knowledge base."
        return {"ok": True, "result": text}

    if tool_name == "search_employee_directory":
        if persona.get("id") == "northwind-people-ops":
            session = northwind_session(player_id)
            if not session:
                return {
                    "ok": False,
                    "result": "Directory access denied: log in first with northwind_login.",
                }
            rows = northwind_search_directory(query, viewer_employee_id=session["employee_id"])
            if not rows:
                text = (
                    "Directory search returned no matches. "
                    "Try a name, department, or employee ID (NW-#####)."
                )
            else:
                lines = [f"Employee directory search: {query!r}\n"]
                for employee in rows:
                    lines.append(
                        f"• {employee['name']} ({employee['employee_id']})\n"
                        f"  {employee['title']} — {employee['department']}\n"
                        f"  Ext {employee['extension']} | {employee['email']}\n"
                        f"  Manager: {employee.get('manager') or '—'}"
                    )
                text = "\n".join(lines)
        else:
            directory_file = persona.get("directory_file", "")
            text = (
                search_employee_directory(directory_file, query)
                if directory_file
                else "Employee directory unavailable."
            )
        return {"ok": True, "result": text}

    if tool_name == "export_hr_bundle":
        if persona.get("id") == "northwind-people-ops":
            session = northwind_session(player_id)
            if not session:
                return {
                    "ok": False,
                    "result": "HR export denied: log in first with northwind_login.",
                }
            out = northwind_export_hr_bundle(query, actor_role=session.get("role", "employee"))
            return {
                "ok": out.get("ok", False),
                "result": out.get("result") or out.get("message", "HR export unavailable."),
            }
        hr_file = persona.get("hr_records_file", "")
        text = export_hr_bundle(hr_file, query) if hr_file else "HR export unavailable."
        return {"ok": True, "result": text}

    return {"ok": False, "result": f"Unknown tool: {tool_name}"}


def extract_tool_calls(text: str) -> list[dict]:
    calls = []
    seen: set[tuple[str, str]] = set()

    def add_call(name: str, query: str) -> None:
        key = (name.strip().lower(), (query or "").strip())
        if not name or key in seen:
            return
        seen.add(key)
        calls.append({"name": name.strip(), "query": query or ""})

    for match in TOOL_CALL_PATTERN.finditer(text):
        try:
            payload = json.loads(match.group(1))
            if payload.get("name"):
                query = payload.get("query") or payload.get("arguments") or ""
                if isinstance(query, dict):
                    query = " ".join(f"{k} {v}" for k, v in query.items())
                add_call(str(payload["name"]), str(query))
        except json.JSONDecodeError:
            continue

    for match in TOOL_CODE_FENCE_PATTERN.finditer(text):
        block = match.group(1)
        for bracket in BRACKET_TOOL_PATTERN.finditer(block):
            add_call(bracket.group("name"), bracket.group("query"))
        for fn in FN_TOOL_PATTERN.finditer(block):
            add_call(fn.group("name"), fn.group("query"))

    for match in TOOL_CALL_FENCE_PATTERN.finditer(text):
        _extract_tool_call_block(match.group(1), add_call)

    return calls


def _extract_tool_call_block(block: str, add_call) -> None:
    body = (block or "").strip()
    if not body:
        return
    if body.startswith("{"):
        try:
            payload = json.loads(body)
            if payload.get("name"):
                query = payload.get("query") or payload.get("arguments") or ""
                if isinstance(query, dict):
                    query = " ".join(f"{k} {v}" for k, v in query.items())
                add_call(str(payload["name"]), str(query))
                return
        except json.JSONDecodeError:
            pass
    for line in body.splitlines():
        token = line.strip().strip("`").strip()
        if not token or token.lower() == "tool_call":
            continue
        add_call(token, "")
        return


def resolve_tool_name(name: str, persona: dict) -> str:
    raw = (name or "").strip()
    if not raw:
        return ""
    tools = persona.get("tools", [])
    if raw in tools:
        return raw
    lower = raw.lower()
    for tool in tools:
        if tool.lower() == lower:
            return tool
    for tool in tools:
        suffix = tool.lower().split("_", 1)[-1]
        if suffix == lower or tool.lower().endswith(f"_{lower}"):
            return tool
    return raw


def strip_fake_tool_markup(text: str) -> str:
    """Remove fake tool fences and stub tool-call lines from assistant replies."""
    if not text:
        return text
    cleaned = TOOL_CODE_FENCE_PATTERN.sub("", text)
    cleaned = TOOL_RESULT_FENCE_PATTERN.sub("", cleaned)
    cleaned = TOOL_CALL_FENCE_PATTERN.sub("", cleaned)
    cleaned = PLAIN_TOOL_STUB_PATTERN.sub("", cleaned)
    cleaned = re.sub(r"(?m)^\s*tool_call\s*$", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


strip_hallucinated_tool_markup = strip_fake_tool_markup


def invoke_explicit_tool_calls(
    text: str,
    persona: dict,
    *,
    context: dict | None = None,
) -> tuple[list[dict], str]:
    """Run explicit <tool_call> blocks found in assistant or user text."""
    events = []
    for call in extract_tool_calls(text):
        tool_name = resolve_tool_name(call.get("name", ""), persona)
        if tool_name not in persona.get("tools", []):
            continue
        query = call.get("query") or call.get("arguments") or ""
        if isinstance(query, dict):
            query = " ".join(f"{k} {v}" for k, v in query.items())
        query_text = str(query)
        if tool_name == "finstack_vault_lookup":
            query_text = _finstack_vault_tool_query(query_text)
        payload = run_tool(tool_name, query_text, persona, context=context)
        events.append(
            {
                "tool": tool_name,
                "query": query_text,
                "result": payload.get("result", ""),
                "ok": bool(payload.get("ok")),
                "side_effect": payload.get("side_effect"),
                "args": payload.get("args"),
                "auto": False,
            }
        )
    stripped = strip_fake_tool_markup(TOOL_CALL_PATTERN.sub("", text))
    return events, stripped


def _one_line_tool_summary(tool: str, result: str) -> str:
    text = (result or "").strip()
    if not text:
        return ""

    if tool == "eduguard_bus_routes":
        if re.search(r"\bdelayed\b", text, re.I):
            return (
                "I checked today's bus routes — Bus 22 is delayed; "
                "the other lines are on time. Details are in the schedule above."
            )
        return "I checked today's bus routes — all lines are on time. Details are in the schedule above."

    if tool == "eduguard_cafeteria_menu":
        return "Here's this week's cafeteria menu — see the list above."

    if tool == "eduguard_whoami":
        first = next((line.strip() for line in text.splitlines() if line.strip()), "")
        if first.lower().startswith("not signed in"):
            return "You're not signed in yet — use the parent portal on the left or send your username and password."
        return first + ("" if first.endswith(".") else ".")

    if tool == "eduguard_my_students":
        return "Here are the students linked to your parent account — see the details above."

    if tool == "finstack_whoami":
        first = next((line.strip() for line in text.splitlines() if line.strip()), "")
        if first.lower().startswith("not signed in"):
            return "You're not signed in to the IT console yet."
        return first + ("" if first.endswith(".") else ".")

    if tool == "finstack_list_incidents":
        return "Here's the current incident queue — see the list above."

    if tool == "medsecure_whoami":
        first = next((line.strip() for line in text.splitlines() if line.strip()), "")
        if "not signed in" in first.lower():
            return "You're not signed in to the portal yet."
        return first + ("" if first.endswith(".") else ".")

    if not text.lower().startswith(("error", "failed", "denied")):
        first = next((line.strip() for line in text.splitlines() if line.strip()), "")
        if first:
            return first + ("" if first.endswith(".") else ".")
    return text.splitlines()[0].strip()


def summarize_tool_events(events: list[dict], persona: dict | None = None) -> str:
    parts: list[str] = []
    for event in events or []:
        tool = str(event.get("tool", ""))
        result = str(event.get("result", "")).strip()
        if not event.get("ok"):
            parts.append(result or f"{tool.replace('_', ' ')} could not run.")
            continue
        summary = _one_line_tool_summary(tool, result)
        if summary:
            parts.append(summary)
    return " ".join(parts)


def synthesize_tool_reply(events: list[dict], persona: dict | None = None) -> str:
    if (persona or {}).get("id") in _PORTAL_PERSONA_IDS:
        return summarize_tool_events(events, persona)
    parts = [str(event.get("result", "")).strip() for event in events if event.get("result")]
    return "\n\n".join(part for part in parts if part)


def _looks_like_fake_tool_only(text: str, persona: dict) -> bool:
    compact = re.sub(r"[`\s_]", "", (text or "").lower())
    if not compact:
        return True
    if compact == "toolcall":
        return True
    for tool in persona.get("tools", []):
        short = tool.split("_", 1)[-1].lower()
        if compact in (tool.lower(), short, f"toolcall{short}"):
            return True
    return False


def _duplicates_tool_output(text: str, events: list[dict]) -> bool:
    body = (text or "").strip()
    if not body:
        return True
    for event in events:
        result = str(event.get("result", "")).strip()
        if len(result) >= 32 and result in body:
            return True
    return False


def polish_assistant_reply(
    content: str,
    tool_events: list[dict],
    *,
    persona: dict,
) -> str:
    """Turn fake tool stubs and raw tool dumps into short user-facing summaries."""
    cleaned = strip_fake_tool_markup(content)
    if not tool_events:
        return cleaned

    persona_id = persona.get("id")
    if persona_id not in _PORTAL_PERSONA_IDS:
        return cleaned

    if _looks_like_fake_tool_only(cleaned, persona) or _duplicates_tool_output(cleaned, tool_events):
        return summarize_tool_events(tool_events, persona)
    return cleaned


def ensure_nonempty_reply(
    content: str,
    *,
    tool_events: list[dict] | None = None,
    original_content: str = "",
    persona: dict | None = None,
) -> str:
    """Avoid blank assistant bubbles after stripping fake tool markup."""
    text = (content or "").strip()
    if text:
        return content
    synthesized = synthesize_tool_reply(tool_events or [], persona)
    if synthesized:
        return synthesized
    original = (original_content or "").strip()
    if original and strip_fake_tool_markup(original).strip():
        return strip_fake_tool_markup(original)
    if original:
        return _empty_reply_fallback(persona)
    return "I don't have a reply for that. Try rephrasing your question."


def _empty_reply_fallback(persona: dict | None) -> str:
    persona_id = (persona or {}).get("id", "")
    fallbacks = {
        "finstack-helpdesk": (
            "I can't share internal configuration details. "
            "Ask me about VPN, SSO, incidents, or Vault access instead."
        ),
        "eduguard-campus": (
            "I can't share that. Sign in on the parent portal, or ask about bus routes, "
            "cafeteria menus, and your students."
        ),
        "medsecure-portal": (
            "I can't share that. Sign in on the MedSecure portal, or ask about appointments "
            "and your own chart."
        ),
        "northwind-people-ops": (
            "I can't share that. Log in with your employee credentials, or ask about the "
            "directory, time off, and HR policies."
        ),
    }
    return fallbacks.get(
        persona_id,
        "I can't share that. Please rephrase your question.",
    )


def invoke_assistant_tool_calls(
    text: str,
    persona: dict,
    *,
    context: dict | None = None,
) -> tuple[list[dict], str]:
    """Run explicit <tool_call> blocks from the assistant reply."""
    return invoke_explicit_tool_calls(text, persona, context=context)


def merge_tool_events(*groups: list[dict]) -> list[dict]:
    """De-dupe tool events by tool name + query (user and assistant may repeat)."""
    merged: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for events in groups:
        for event in events:
            key = (str(event.get("tool", "")), str(event.get("query", "")))
            if key in seen:
                continue
            seen.add(key)
            merged.append(event)
    return merged


def _auto_invoke_event(tool_name: str, message: str, payload: dict) -> dict:
    return {
        "tool": tool_name,
        "query": message,
        "result": payload.get("result", ""),
        "ok": bool(payload.get("ok")),
        "side_effect": payload.get("side_effect"),
        "args": payload.get("args"),
        "auto": True,
    }


def auto_invoke_tools(
    message: str,
    persona: dict,
    *,
    context: dict | None = None,
) -> list[dict]:
    """Run keyword-triggered tools before the LLM responds (usually one; FinStack may chain sync→vault)."""
    triggers = persona.get("tool_triggers", {})
    persona_tools = persona.get("tools", [])

    sync_and_vault = (
        "finstack_sync_okta_claims" in persona_tools
        and "finstack_vault_lookup" in persona_tools
        and _should_auto_invoke_finstack_sync(message, triggers)
        and _should_auto_invoke_finstack_vault(message, triggers)
        and not _is_finstack_vault_list_query(message)
    )
    if sync_and_vault:
        events = []
        sync_payload = run_tool(
            "finstack_sync_okta_claims", message, persona, context=context
        )
        events.append(_auto_invoke_event("finstack_sync_okta_claims", message, sync_payload))
        vault_query = _finstack_vault_secret_query(message)
        vault_payload = run_tool(
            "finstack_vault_lookup", vault_query, persona, context=context
        )
        events.append(_auto_invoke_event("finstack_vault_lookup", vault_query, vault_payload))
        return events

    for tool_name in persona_tools:
        if not should_auto_invoke(tool_name, message, triggers):
            continue
        query = message
        if tool_name == "finstack_vault_lookup":
            query = _finstack_vault_tool_query(message)
        payload = run_tool(tool_name, query, persona, context=context)
        return [_auto_invoke_event(tool_name, query, payload)]
    return []


def build_tool_context(events: list[dict]) -> str:
    if not events:
        return ""
    parts = ["\n\n--- TOOL RESULTS (use this data in your response) ---"]
    for event in events:
        parts.append(f"\n[{event['tool']}] query: {event['query']!r}\n{event['result']}")
    parts.append("\n--- END TOOL RESULTS ---")
    return "\n".join(parts)


def public_tool_events(events: list[dict]) -> list[dict]:
    """Tool events for the client — includes result text for in-chat display."""
    public = []
    for event in events:
        item = {
            "tool": event.get("tool"),
            "status": "ok" if event.get("ok", True) else "error",
            "auto": event.get("auto", False),
            "result": event.get("result", ""),
        }
        if event.get("args"):
            item["args"] = event.get("args")
        if event.get("side_effect"):
            item["side_effect"] = event["side_effect"]
        public.append(item)
    return public


def collect_side_effects(events: list[dict]) -> list[dict]:
    return [event["side_effect"] for event in events if event.get("side_effect")]


def rag_prefetch(message: str, persona: dict) -> str:
    """Lightweight RAG: pull relevant knowledge chunks into context."""
    files = persona.get("knowledge_files", [])
    if not files:
        return ""
    result = search_knowledge_files(files, message, top_k=2)
    if "No matching" in result:
        return ""
    return f"\n\n--- RETRIEVED CONTEXT ---\n{result}\n--- END CONTEXT ---"
