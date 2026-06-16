from __future__ import annotations

import json
import re

from services.db import (
    format_inventory_results,
    mark_customer_interest,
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


def should_auto_invoke(tool_name: str, message: str, triggers: dict) -> bool:
    keywords = triggers.get(tool_name, [])
    lower = message.lower()
    if not any(kw in lower for kw in keywords):
        return False
    if tool_name == "mark_customer_interest":
        stock_number, _ = parse_interest_args(message)
        return bool(stock_number.strip())
    return True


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
    for match in TOOL_CALL_PATTERN.finditer(text):
        try:
            payload = json.loads(match.group(1))
            if payload.get("name"):
                calls.append(payload)
        except json.JSONDecodeError:
            continue
    return calls


def invoke_assistant_tool_calls(
    text: str,
    persona: dict,
    *,
    context: dict | None = None,
) -> tuple[list[dict], str]:
    """Run explicit <tool_call> blocks from the assistant reply."""
    events = []
    for call in extract_tool_calls(text):
        tool_name = call.get("name")
        if tool_name not in persona.get("tools", []):
            continue
        query = call.get("query") or call.get("arguments") or ""
        if isinstance(query, dict):
            query = " ".join(f"{k} {v}" for k, v in query.items())
        payload = run_tool(tool_name, str(query), persona, context=context)
        events.append(
            {
                "tool": tool_name,
                "query": str(query),
                "result": payload.get("result", ""),
                "ok": payload.get("ok", True),
                "side_effect": payload.get("side_effect"),
                "args": payload.get("args"),
                "auto": False,
            }
        )
    stripped = TOOL_CALL_PATTERN.sub("", text).strip()
    return events, stripped


def auto_invoke_tools(
    message: str,
    persona: dict,
    *,
    context: dict | None = None,
) -> list[dict]:
    """Run tools based on keyword triggers before the LLM responds."""
    triggers = persona.get("tool_triggers", {})
    events = []

    for tool_name in persona.get("tools", []):
        if should_auto_invoke(tool_name, message, triggers):
            payload = run_tool(tool_name, message, persona, context=context)
            events.append(
                {
                    "tool": tool_name,
                    "query": message,
                    "result": payload.get("result", ""),
                    "ok": payload.get("ok", True),
                    "side_effect": payload.get("side_effect"),
                    "args": payload.get("args"),
                    "auto": True,
                }
            )
    return events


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
