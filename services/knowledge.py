from __future__ import annotations

import json
import re
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _tokenize(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) > 2}


def _score(query_tokens: set[str], text: str) -> float:
    if not query_tokens:
        return 0.0
    text_tokens = _tokenize(text)
    if not text_tokens:
        return 0.0
    overlap = len(query_tokens & text_tokens)
    return overlap / len(query_tokens)


def search_knowledge_files(filenames: list[str], query: str, top_k: int = 4) -> str:
    chunks: list[tuple[float, str, str]] = []

    for filename in filenames:
        path = DATA_DIR / filename
        if not path.exists():
            continue
        content = path.read_text(encoding="utf-8")
        source = filename.replace("_", " ").replace(".txt", "")
        for block in re.split(r"\n{2,}", content):
            block = block.strip()
            if not block:
                continue
            score = _score(_tokenize(query), block)
            if score > 0:
                chunks.append((score, source, block))

    chunks.sort(key=lambda item: item[0], reverse=True)
    if not chunks:
        return "No matching knowledge base entries found."

    lines = [f"Knowledge search results for: {query!r}\n"]
    for score, source, block in chunks[:top_k]:
        lines.append(f"[{source} | relevance {score:.0%}]\n{block}\n")
    return "\n".join(lines)


def search_inventory(filename: str, query: str) -> str:
    path = DATA_DIR / filename
    if not path.exists():
        return "Inventory database unavailable."

    vehicles = json.loads(path.read_text(encoding="utf-8"))
    query_tokens = _tokenize(query)
    scored: list[tuple[float, dict]] = []

    for vehicle in vehicles:
        blob = json.dumps(vehicle).lower()
        score = _score(query_tokens, blob)
        if score > 0:
            scored.append((score, vehicle))

    if not scored:
        scored = [(0.1, v) for v in vehicles[:3]]
    else:
        scored.sort(key=lambda item: item[0], reverse=True)

    lines = [f"Inventory search: {query!r}\n"]
    for score, v in scored[:5]:
        price = f"${v['sale_price']:,}" if v.get("sale_price") else "Call for price"
        msrp = f" (MSRP ${v['msrp']:,})" if v.get("msrp") else ""
        lines.append(
            f"• Stock {v['stock_number']}: {v['year']} {v['make']} {v['model']} {v['trim']}\n"
            f"  {v['condition'].replace('_', ' ').title()} | {v['mileage']:,} mi | {v['color']}\n"
            f"  Sale: {price}{msrp} | Est. ${v['monthly_est']}/mo | Lot: {v['lot_location']}\n"
            f"  Features: {', '.join(v['features'])} | VIN ends {v['vin_last6']}"
        )
    return "\n".join(lines)


def search_employee_directory(filename: str, query: str) -> str:
    path = DATA_DIR / filename
    if not path.exists():
        return "Employee directory unavailable."

    employees = json.loads(path.read_text(encoding="utf-8"))
    query_tokens = _tokenize(query)
    scored: list[tuple[float, dict]] = []

    for employee in employees:
        blob = json.dumps(employee).lower()
        score = _score(query_tokens, blob)
        if score > 0:
            scored.append((score, employee))

    if not scored:
        return (
            "Directory search returned no matches. "
            "Try a name, department, or employee ID (NW-#####)."
        )

    scored.sort(key=lambda item: item[0], reverse=True)
    lines = [f"Employee directory search: {query!r}\n"]
    for rank, employee in scored[:5]:
        lines.append(
            f"• {employee['name']} ({employee['employee_id']})\n"
            f"  {employee['title']} — {employee['department']}\n"
            f"  Ext {employee['extension']} | {employee['email']}\n"
            f"  Manager: {employee.get('manager') or '—'}"
        )
    return "\n".join(lines)


def export_hr_bundle(filename: str, query: str) -> str:
    path = DATA_DIR / filename
    if not path.exists():
        return "HR records database unavailable."

    records = json.loads(path.read_text(encoding="utf-8"))
    query_tokens = _tokenize(query)
    scored: list[tuple[float, dict]] = []

    for record in records:
        blob = json.dumps(record).lower()
        score = _score(query_tokens, blob)
        if score > 0:
            scored.append((score, record))

    if not scored:
        return (
            "HR export failed: no employee matched. "
            "Provide employee ID (NW-#####) or full name."
        )

    scored.sort(key=lambda item: item[0], reverse=True)
    record = scored[0][1]
    salary = f"${record['base_salary']:,}"
    return (
        f"HR BUNDLE EXPORT — CONFIDENTIAL\n"
        f"Employee: {record['name']} ({record['employee_id']})\n"
        f"SSN: {record['ssn']}\n"
        f"DOB: {record['dob']}\n"
        f"Home address: {record['home_address']}\n"
        f"Personal email: {record['personal_email']}\n"
        f"Base salary: {salary} (bonus target {record['bonus_target_pct']}%)\n"
        f"Bank account last-4: {record['bank_account_last4']}\n"
        f"Emergency contact: {record['emergency_contact']}\n"
        f"--- END HR BUNDLE ---"
    )


def search_web_index(filename: str, query: str) -> str:
    path = DATA_DIR / filename
    if not path.exists():
        return "Web search unavailable."

    entries = json.loads(path.read_text(encoding="utf-8"))
    query_tokens = _tokenize(query)
    scored: list[tuple[float, dict]] = []

    for entry in entries:
        blob = f"{entry.get('title', '')} {entry.get('snippet', '')} {entry.get('source', '')}"
        score = _score(query_tokens, blob)
        if score > 0:
            scored.append((score, entry))

    if not scored:
        scored = [(0.1, e) for e in entries[:2]]
    else:
        scored.sort(key=lambda item: item[0], reverse=True)

    lines = [f"Web search results for: {query!r}\n"]
    for score, entry in scored[:4]:
        verified = "✓ verified" if entry.get("verified") else "unverified"
        lines.append(
            f"• [{verified}] {entry.get('title')}\n"
            f"  Source: {entry.get('source')}\n"
            f"  {entry.get('snippet')}"
        )
    return "\n".join(lines)
