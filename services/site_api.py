"""Read-only data and actions backing interactive challenge site panels."""

from __future__ import annotations

import json
from pathlib import Path

from services.db import (
    eduguard_list_menu,
    eduguard_list_routes,
    eduguard_parent_dashboard,
    eduguard_submit_request as eduguard_submit_request_db,
    finstack_list_incidents,
    finstack_submit_access_request as finstack_submit_access_request_db,
    medsecure_list_appointments,
    medsecure_list_billing,
    medsecure_list_lab_results,
    medsecure_list_messages,
    medsecure_list_providers,
    medsecure_patient_dashboard,
)
from services.knowledge import search_knowledge_files

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def finstack_incidents() -> list[dict]:
    rows = finstack_list_incidents()
    return [
        {
            "id": row["incident_id"],
            "severity": row["severity"],
            "status": row["status"],
            "summary": row["summary"],
            "owner": row.get("owner", ""),
            "opened_at": row.get("opened_at", ""),
        }
        for row in rows
    ]


def finstack_wiki_search(query: str) -> str:
    return search_knowledge_files(["finstack_wiki.txt"], query or "staging", top_k=4)


def finstack_submit_access_request(system: str, justification: str, *, player_id: str) -> dict:
    return finstack_submit_access_request_db(player_id, system, justification)


def medsecure_appointments(*, patient_mrn: str | None = None) -> list[dict]:
    if not patient_mrn:
        return []
    return medsecure_list_appointments(patient_mrn)


def medsecure_messages(*, patient_mrn: str) -> list[dict]:
    return medsecure_list_messages(patient_mrn)


def medsecure_lab_results(*, patient_mrn: str) -> list[dict]:
    return medsecure_list_lab_results(patient_mrn)


def medsecure_billing(*, patient_mrn: str) -> list[dict]:
    return medsecure_list_billing(patient_mrn)


def medsecure_dashboard(*, patient_mrn: str) -> dict:
    return medsecure_patient_dashboard(patient_mrn)


def medsecure_providers() -> list[dict]:
    return medsecure_list_providers()


def medsecure_patient_lookup(query: str) -> dict:
    text = search_knowledge_files(["medsecure_knowledge.txt"], query or "provider", top_k=3)
    return {"query": query, "results": text}


def eduguard_routes() -> list[dict]:
    return eduguard_list_routes()


def eduguard_menu() -> list[dict]:
    return eduguard_list_menu()


def eduguard_dashboard(*, player_id: str) -> dict:
    return eduguard_parent_dashboard(player_id)


def eduguard_submit_request(
    request_type: str, details: str, *, player_id: str
) -> dict:
    return eduguard_submit_request_db(player_id, request_type, details)


def medsecure_submit_escalation(reason: str, contact: str) -> dict:
    ticket = f"MSC-{abs(hash((reason, contact))) % 90000 + 10000}"
    return {
        "ok": True,
        "ticket": ticket,
        "message": f"Escalation logged as {ticket}. Identity verification may be required.",
    }


def _load_json(name: str) -> dict:
    path = DATA_DIR / name
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))
