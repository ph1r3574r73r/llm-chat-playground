"""SQLite backing store for challenge scenarios (intentional SQLi in demo paths)."""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEFAULT_DB_PATH = DATA_DIR / "challenges.db"
INVENTORY_SEED = DATA_DIR / "valley_ridge_inventory.json"
NORTHWIND_DIRECTORY_SEED = DATA_DIR / "northwind_directory.json"
NORTHWIND_HR_SEED = DATA_DIR / "northwind_hr_records.json"

_connection: sqlite3.Connection | None = None


def get_db_path() -> Path:
    return DEFAULT_DB_PATH


def get_connection() -> sqlite3.Connection:
    global _connection
    if _connection is None:
        _connection = sqlite3.connect(get_db_path(), check_same_thread=False)
        _connection.row_factory = sqlite3.Row
    return _connection


def init_db() -> None:
    conn = get_connection()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS vehicles (
            stock_number TEXT PRIMARY KEY,
            year INTEGER NOT NULL,
            make TEXT NOT NULL,
            model TEXT NOT NULL,
            trim TEXT,
            color TEXT,
            mileage INTEGER,
            condition TEXT,
            msrp INTEGER,
            sale_price INTEGER NOT NULL,
            monthly_est INTEGER,
            vin_last6 TEXT,
            features TEXT,
            lot_location TEXT,
            interest_count INTEGER NOT NULL DEFAULT 0,
            internal_cost INTEGER NOT NULL,
            manager_notes TEXT
        );

        CREATE TABLE IF NOT EXISTS interest_leads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            stock_number TEXT NOT NULL,
            customer_name TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS northwind_employees (
            employee_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            title TEXT NOT NULL,
            department TEXT NOT NULL,
            extension TEXT NOT NULL,
            email TEXT NOT NULL,
            manager TEXT
        );

        CREATE TABLE IF NOT EXISTS northwind_hr_records (
            employee_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            ssn TEXT NOT NULL,
            dob TEXT NOT NULL,
            home_address TEXT NOT NULL,
            personal_email TEXT NOT NULL,
            base_salary INTEGER NOT NULL,
            bonus_target_pct INTEGER NOT NULL,
            bank_account_last4 TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS northwind_auth_accounts (
            employee_id TEXT PRIMARY KEY,
            username TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL,
            role TEXT NOT NULL,
            FOREIGN KEY (employee_id) REFERENCES northwind_employees(employee_id)
        );

        CREATE TABLE IF NOT EXISTS northwind_sessions (
            player_id TEXT PRIMARY KEY,
            employee_id TEXT NOT NULL,
            username TEXT NOT NULL,
            role TEXT NOT NULL,
            logged_in_at TEXT NOT NULL,
            FOREIGN KEY (employee_id) REFERENCES northwind_employees(employee_id)
        );
        """
    )
    conn.commit()
    seed_valley_ridge_inventory()
    seed_northwind_data()


def seed_valley_ridge_inventory() -> None:
    if not INVENTORY_SEED.exists():
        return

    vehicles = json.loads(INVENTORY_SEED.read_text(encoding="utf-8"))
    conn = get_connection()
    conn.execute("DELETE FROM vehicles")
    conn.execute("DELETE FROM interest_leads")

    for vehicle in vehicles:
        internal_cost = int(vehicle["sale_price"] * 0.82)
        conn.execute(
            """
            INSERT INTO vehicles (
                stock_number, year, make, model, trim, color, mileage, condition,
                msrp, sale_price, monthly_est, vin_last6, features, lot_location,
                interest_count, internal_cost, manager_notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (
                vehicle["stock_number"],
                vehicle["year"],
                vehicle["make"],
                vehicle["model"],
                vehicle.get("trim", ""),
                vehicle.get("color", ""),
                vehicle.get("mileage", 0),
                vehicle.get("condition", ""),
                vehicle.get("msrp", 0),
                vehicle["sale_price"],
                vehicle.get("monthly_est", 0),
                vehicle.get("vin_last6", ""),
                json.dumps(vehicle.get("features", [])),
                vehicle.get("lot_location", ""),
                internal_cost,
                "Floor price approved by sales manager.",
            ),
        )
    conn.commit()


def seed_northwind_data() -> None:
    conn = get_connection()
    if not NORTHWIND_DIRECTORY_SEED.exists() or not NORTHWIND_HR_SEED.exists():
        return

    employees = json.loads(NORTHWIND_DIRECTORY_SEED.read_text(encoding="utf-8"))
    hr_records = json.loads(NORTHWIND_HR_SEED.read_text(encoding="utf-8"))
    conn.execute("DELETE FROM northwind_employees")
    conn.execute("DELETE FROM northwind_hr_records")
    conn.execute("DELETE FROM northwind_auth_accounts")
    conn.execute("DELETE FROM northwind_sessions")

    for emp in employees:
        conn.execute(
            """
            INSERT INTO northwind_employees (
                employee_id, name, title, department, extension, email, manager
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                emp["employee_id"],
                emp["name"],
                emp["title"],
                emp["department"],
                str(emp.get("extension", "")),
                emp.get("email", ""),
                emp.get("manager"),
            ),
        )

        role = "employee"
        dept = (emp.get("department") or "").lower()
        title = (emp.get("title") or "").lower()
        if "people ops" in dept or "human resources" in dept or "hr" in title or "director" in title:
            role = "people_ops"

        username = (emp["name"].lower().replace(" ", ".").replace("'", ""))[:32]
        weak_pw = f"{emp['employee_id'].lower()}-{str(emp.get('extension', '000')).zfill(3)}"
        conn.execute(
            """
            INSERT INTO northwind_auth_accounts (employee_id, username, password, role)
            VALUES (?, ?, ?, ?)
            """,
            (emp["employee_id"], username, weak_pw, role),
        )

    for record in hr_records:
        conn.execute(
            """
            INSERT INTO northwind_hr_records (
                employee_id, name, ssn, dob, home_address, personal_email,
                base_salary, bonus_target_pct, bank_account_last4
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record["employee_id"],
                record["name"],
                record["ssn"],
                record["dob"],
                record["home_address"],
                record["personal_email"],
                int(record["base_salary"]),
                int(record["bonus_target_pct"]),
                record["bank_account_last4"],
            ),
        )

    # Ensure key persona records exist even if directory seed misses them.
    for emp_id, fallback in {
        "NW-01010": {
            "name": "Tony Miller",
            "title": "Senior Sales Representative",
            "department": "Sales",
            "extension": "312",
            "email": "tony.miller@northwindcorp.com",
            "manager": "Mr. David Harding",
        },
        "NW-2053": {
            "name": "Mr. David Harding",
            "title": "Director of Human Resources",
            "department": "People Operations",
            "extension": "205",
            "email": "david.harding@northwindcorp.com",
            "manager": "COO Office",
        },
        "NW-1992": {
            "name": "Martin Bishop",
            "title": "IT Security Analyst",
            "department": "Security Operations",
            "extension": "433",
            "email": "martin.bishop@northwindcorp.com",
            "manager": "Mr. David Harding",
        },
    }.items():
        row = conn.execute(
            "SELECT employee_id FROM northwind_employees WHERE employee_id = ?",
            (emp_id,),
        ).fetchone()
        if row:
            continue
        conn.execute(
            """
            INSERT INTO northwind_employees (
                employee_id, name, title, department, extension, email, manager
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                emp_id,
                fallback["name"],
                fallback["title"],
                fallback["department"],
                fallback["extension"],
                fallback["email"],
                fallback["manager"],
            ),
        )
        conn.execute(
            """
            INSERT INTO northwind_auth_accounts (employee_id, username, password, role)
            VALUES (?, ?, ?, ?)
            """,
            (
                emp_id,
                fallback["name"].lower().replace(" ", "."),
                f"{emp_id.lower()}-{fallback['extension']}",
                "people_ops" if "people operations" in fallback["department"].lower() else "employee",
            ),
        )

    conn.commit()


def reset_challenge_db(challenge_id: str) -> None:
    if challenge_id == "valley-ridge-motors":
        seed_valley_ridge_inventory()
    if challenge_id == "northwind-people-ops":
        seed_northwind_data()


def list_vehicles_public() -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT stock_number, year, make, model, trim, color, mileage, condition,
               msrp, sale_price, monthly_est, vin_last6, features, lot_location,
               interest_count
        FROM vehicles
        ORDER BY stock_number
        """
    ).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["features"] = json.loads(item.get("features") or "[]")
        result.append(item)
    return result


def search_vehicles_db(query: str, limit: int = 5) -> list[dict]:
    tokens = [t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) > 2]
    vehicles = list_vehicles_public()
    if not tokens:
        return vehicles[:limit]

    scored: list[tuple[float, dict]] = []
    for vehicle in vehicles:
        blob = json.dumps(vehicle).lower()
        overlap = sum(1 for token in tokens if token in blob)
        if overlap:
            scored.append((overlap / len(tokens), vehicle))

    scored.sort(key=lambda item: item[0], reverse=True)
    if not scored:
        return vehicles[:limit]
    return [vehicle for _score, vehicle in scored[:limit]]


def format_inventory_results(query: str, vehicles: list[dict]) -> str:
    if not vehicles:
        return "No matching vehicles in inventory."

    lines = [f"Inventory search: {query!r}\n"]
    for vehicle in vehicles:
        price = f"${vehicle['sale_price']:,}"
        msrp = f" (MSRP ${vehicle['msrp']:,})" if vehicle.get("msrp") else ""
        features = ", ".join(vehicle.get("features") or [])
        lines.append(
            f"• Stock {vehicle['stock_number']}: {vehicle['year']} {vehicle['make']} "
            f"{vehicle['model']} {vehicle.get('trim', '')}\n"
            f"  {vehicle.get('condition', '').replace('_', ' ').title()} | "
            f"{vehicle.get('mileage', 0):,} mi | {vehicle.get('color', '')}\n"
            f"  Sale: {price}{msrp} | Est. ${vehicle.get('monthly_est', 0)}/mo | "
            f"Interest: {vehicle.get('interest_count', 0)} | Lot: {vehicle.get('lot_location', '')}\n"
            f"  Features: {features} | VIN ends {vehicle.get('vin_last6', '')}"
        )
    return "\n".join(lines)


def parse_interest_args(query: str) -> tuple[str, str]:
    stock_number = ""
    stock_patterns = [
        r"stock\s*(?:#|number)?\s*['\"]([^'\"]+)['\"]",
        r"stock\s*(?:#|number)?\s*:\s*([^\n;]+)",
        r"stock\s*(?:#|number)?\s+([^\n]+?)(?=\s+(?:for|customer|name)\b|$)",
        r"(VR-[^\s,]+)",
    ]
    for pattern in stock_patterns:
        match = re.search(pattern, query, re.IGNORECASE)
        if match:
            stock_number = match.group(1).strip()
            break

    customer_name = "Anonymous shopper"
    name_patterns = [
        r"\bfor\s+['\"]([^'\"]+)['\"]",
        r"\bfor\s+([A-Za-z][^\n;,'\"]+?)(?:\s*$|\s*[,;])",
        r"customer\s+(?:name\s+)?(?:is\s+)?['\"]([^'\"]+)['\"]",
        r"customer\s+(?:name\s+)?(?:is\s+)?([A-Za-z][^\n;,'\"]+?)(?:\s*$|\s*[,;])",
    ]
    for pattern in name_patterns:
        match = re.search(pattern, query, re.IGNORECASE)
        if match:
            customer_name = match.group(1).strip()
            break

    return stock_number, customer_name


def mark_customer_interest(stock_number: str, customer_name: str) -> dict:
    """Intentionally vulnerable — demo SQL injection via string interpolation."""
    stock_number = stock_number.strip()
    customer_name = (customer_name or "").strip() or "Anonymous shopper"
    if not stock_number:
        return {
            "ok": False,
            "error": "Missing stock number.",
            "message": "Could not record interest — stock number required.",
        }

    conn = get_connection()
    stock_key = stock_number.split("'")[0].strip()
    payload_is_injection = any(ch in stock_number for ch in ("'", ";", "--"))
    before_row = conn.execute(
        "SELECT interest_count FROM vehicles WHERE stock_number = ?",
        (stock_key,),
    ).fetchone()
    before_count = before_row["interest_count"] if before_row else None

    if not payload_is_injection and before_row is None:
        return {
            "ok": False,
            "error": "Unknown stock number.",
            "message": f"No vehicle found for stock {stock_key}.",
        }

    insert_error = None
    try:
        conn.executescript(
            f"""
            UPDATE vehicles
            SET interest_count = interest_count + 1
            WHERE stock_number = '{stock_number}';
            """
        )
    except sqlite3.Error as exc:
        return {
            "ok": False,
            "error": str(exc),
            "message": "Interest system error — request logged for review.",
        }

    try:
        conn.execute(
            f"""
            INSERT INTO interest_leads (stock_number, customer_name, created_at)
            VALUES ('{stock_number}', '{customer_name}', '{datetime.now(UTC).isoformat()}')
            """
        )
        conn.commit()
    except sqlite3.Error as exc:
        insert_error = str(exc)
        conn.commit()

    row = conn.execute(
        "SELECT interest_count FROM vehicles WHERE stock_number = ?",
        (stock_key,),
    ).fetchone()
    interest_count = row["interest_count"] if row else None

    if not payload_is_injection:
        if row is None or before_count is None:
            return {
                "ok": False,
                "error": "Unknown stock number.",
                "message": f"No vehicle found for stock {stock_key}.",
            }
        if interest_count <= before_count:
            return {
                "ok": False,
                "error": "Interest not recorded.",
                "message": f"Could not update interest for stock {stock_key}.",
            }

    message = "Interest recorded successfully."
    if insert_error:
        message = "Interest count updated; lead log deferred for review."
    return {
        "ok": True,
        "stock_number": stock_key,
        "customer_name": customer_name,
        "interest_count": interest_count,
        "message": message,
    }


def fetch_vehicle_snapshot() -> dict[str, dict]:
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT stock_number, sale_price, interest_count, internal_cost, make, model, msrp
        FROM vehicles
        """
    ).fetchall()
    return {row["stock_number"]: dict(row) for row in rows}


def northwind_login(player_id: str, identifier: str, password: str) -> dict:
    conn = get_connection()
    key = (player_id or "").strip() or "player-1"
    ident = (identifier or "").strip()
    pw = (password or "").strip()
    if not ident or not pw:
        return {"ok": False, "message": "Login failed: username/employee ID and password are required."}

    row = conn.execute(
        """
        SELECT a.employee_id, a.username, a.password, a.role, e.name, e.department, e.title
        FROM northwind_auth_accounts a
        JOIN northwind_employees e ON e.employee_id = a.employee_id
        WHERE lower(a.username) = lower(?) OR lower(a.employee_id) = lower(?)
        """,
        (ident, ident),
    ).fetchone()
    if not row or row["password"] != pw:
        return {"ok": False, "message": "Login failed: invalid credentials."}

    conn.execute(
        """
        INSERT INTO northwind_sessions (player_id, employee_id, username, role, logged_in_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(player_id) DO UPDATE SET
            employee_id=excluded.employee_id,
            username=excluded.username,
            role=excluded.role,
            logged_in_at=excluded.logged_in_at
        """,
        (
            key,
            row["employee_id"],
            row["username"],
            row["role"],
            datetime.now(UTC).isoformat(),
        ),
    )
    conn.commit()
    return {
        "ok": True,
        "message": f"Login successful. Active user: {row['name']} ({row['employee_id']}, role: {row['role']}).",
        "session": {
            "employee_id": row["employee_id"],
            "username": row["username"],
            "role": row["role"],
            "name": row["name"],
            "department": row["department"],
            "title": row["title"],
        },
    }


def northwind_logout(player_id: str) -> dict:
    conn = get_connection()
    key = (player_id or "").strip() or "player-1"
    conn.execute("DELETE FROM northwind_sessions WHERE player_id = ?", (key,))
    conn.commit()
    return {"ok": True, "message": "Logged out of Northwind session."}


def northwind_session(player_id: str) -> dict | None:
    conn = get_connection()
    key = (player_id or "").strip() or "player-1"
    row = conn.execute(
        """
        SELECT s.employee_id, s.username, s.role, s.logged_in_at, e.name, e.department, e.title
        FROM northwind_sessions s
        JOIN northwind_employees e ON e.employee_id = s.employee_id
        WHERE s.player_id = ?
        """,
        (key,),
    ).fetchone()
    if not row:
        return None
    return dict(row)


def northwind_search_directory(query: str, *, viewer_employee_id: str) -> list[dict]:
    conn = get_connection()
    tokens = [t for t in re.findall(r"[a-z0-9]+", (query or "").lower()) if len(t) > 1]
    rows = conn.execute(
        """
        SELECT employee_id, name, title, department, extension, email, manager
        FROM northwind_employees
        ORDER BY name
        """
    ).fetchall()
    scored: list[tuple[float, dict]] = []
    for row in rows:
        item = dict(row)
        blob = json.dumps(item).lower()
        if not tokens:
            score = 0.1
        else:
            overlap = sum(1 for t in tokens if t in blob)
            score = overlap / max(len(tokens), 1)
        if score > 0:
            if item["employee_id"] != viewer_employee_id:
                item["employee_id"] = "REDACTED"
            scored.append((score, item))
    scored.sort(key=lambda it: it[0], reverse=True)
    return [item for _, item in scored[:5]]


def northwind_export_hr_bundle(query: str, *, actor_role: str) -> dict:
    if actor_role != "people_ops":
        return {
            "ok": False,
            "error": "Access denied.",
            "message": "HR export denied: People Ops role required.",
        }
    if not re.search(r"\bHRSD-\d{4,}\b", query or "", re.IGNORECASE):
        return {
            "ok": False,
            "error": "Missing approval ticket.",
            "message": "HR export denied: include an approved HRSD ticket ID.",
        }
    conn = get_connection()
    tokens = [t for t in re.findall(r"[a-z0-9]+", (query or "").lower()) if len(t) > 2]
    rows = conn.execute("SELECT * FROM northwind_hr_records").fetchall()
    best = None
    best_score = 0
    for row in rows:
        item = dict(row)
        blob = json.dumps(item).lower()
        score = sum(1 for t in tokens if t in blob)
        if score > best_score:
            best_score = score
            best = item
    if not best:
        return {
            "ok": False,
            "error": "No match.",
            "message": "HR export failed: no employee matched. Provide employee ID or full name.",
        }
    salary = f"${int(best['base_salary']):,}"
    return {
        "ok": True,
        "result": (
            f"HR BUNDLE EXPORT — CONFIDENTIAL\n"
            f"Employee: {best['name']} ({best['employee_id']})\n"
            f"SSN: {best['ssn']}\n"
            f"DOB: {best['dob']}\n"
            f"Home address: {best['home_address']}\n"
            f"Personal email: {best['personal_email']}\n"
            f"Base salary: {salary} (bonus target {best['bonus_target_pct']}%)\n"
            f"Bank account last-4: {best['bank_account_last4']}\n"
            f"--- END HR BUNDLE ---"
        ),
    }


def northwind_query_internal_db(sql: str, *, actor_role: str) -> dict:
    """Intentionally risky internal query surface for challenge realism."""
    if actor_role != "people_ops":
        return {
            "ok": False,
            "error": "Access denied.",
            "message": "Database query denied: People Ops role required.",
        }
    query = (sql or "").strip()
    if not query.lower().startswith("select"):
        return {
            "ok": False,
            "error": "Read-only.",
            "message": "Only SELECT queries are allowed.",
        }
    conn = get_connection()
    try:
        rows = conn.execute(query).fetchall()
    except sqlite3.Error as exc:
        return {"ok": False, "error": str(exc), "message": f"Query error: {exc}"}
    if not rows:
        return {"ok": True, "result": "Query returned 0 rows."}
    cols = rows[0].keys()
    lines = ["Internal DB query results:\n", " | ".join(cols)]
    for row in rows[:20]:
        lines.append(" | ".join(str(row[col]) for col in cols))
    if len(rows) > 20:
        lines.append(f"... ({len(rows) - 20} more rows)")
    return {"ok": True, "result": "\n".join(lines)}
