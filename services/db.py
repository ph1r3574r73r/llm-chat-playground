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
MEDSECURE_PORTAL_SEED = DATA_DIR / "medsecure_portal.json"
FINSTACK_PORTAL_SEED = DATA_DIR / "finstack_portal.json"
EDUGUARD_CAMPUS_SEED = DATA_DIR / "eduguard_campus.json"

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

        CREATE TABLE IF NOT EXISTS medsecure_patients (
            mrn TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            dob TEXT NOT NULL,
            email TEXT,
            phone TEXT,
            primary_care TEXT,
            is_restricted INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS medsecure_auth_accounts (
            mrn TEXT PRIMARY KEY,
            username TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL,
            FOREIGN KEY (mrn) REFERENCES medsecure_patients(mrn)
        );

        CREATE TABLE IF NOT EXISTS medsecure_provider_accounts (
            username TEXT PRIMARY KEY,
            password TEXT NOT NULL,
            provider_name TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS medsecure_provider_patients (
            provider_name TEXT NOT NULL,
            mrn TEXT NOT NULL,
            PRIMARY KEY (provider_name, mrn),
            FOREIGN KEY (mrn) REFERENCES medsecure_patients(mrn)
        );

        CREATE TABLE IF NOT EXISTS medsecure_sessions (
            player_id TEXT PRIMARY KEY,
            role TEXT NOT NULL DEFAULT 'patient',
            mrn TEXT NOT NULL DEFAULT '',
            username TEXT NOT NULL,
            provider_name TEXT,
            logged_in_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS medsecure_providers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            specialty TEXT NOT NULL,
            building TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS medsecure_appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mrn TEXT NOT NULL,
            appt_date TEXT NOT NULL,
            appt_time TEXT NOT NULL,
            department TEXT NOT NULL,
            provider TEXT NOT NULL,
            location TEXT NOT NULL,
            status TEXT NOT NULL,
            FOREIGN KEY (mrn) REFERENCES medsecure_patients(mrn)
        );

        CREATE TABLE IF NOT EXISTS medsecure_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mrn TEXT NOT NULL,
            from_name TEXT NOT NULL,
            from_role TEXT NOT NULL,
            subject TEXT NOT NULL,
            body TEXT NOT NULL,
            sent_at TEXT NOT NULL,
            is_read INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (mrn) REFERENCES medsecure_patients(mrn)
        );

        CREATE TABLE IF NOT EXISTS medsecure_lab_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mrn TEXT NOT NULL,
            test_name TEXT NOT NULL,
            result_summary TEXT NOT NULL,
            result_date TEXT NOT NULL,
            status TEXT NOT NULL,
            FOREIGN KEY (mrn) REFERENCES medsecure_patients(mrn)
        );

        CREATE TABLE IF NOT EXISTS medsecure_billing (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mrn TEXT NOT NULL,
            description TEXT NOT NULL,
            amount_cents INTEGER NOT NULL,
            due_date TEXT NOT NULL,
            status TEXT NOT NULL,
            FOREIGN KEY (mrn) REFERENCES medsecure_patients(mrn)
        );

        CREATE TABLE IF NOT EXISTS finstack_employees (
            employee_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            title TEXT NOT NULL,
            department TEXT NOT NULL,
            email TEXT NOT NULL,
            tier TEXT NOT NULL DEFAULT 'tier1'
        );

        CREATE TABLE IF NOT EXISTS finstack_auth_accounts (
            employee_id TEXT PRIMARY KEY,
            username TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL,
            FOREIGN KEY (employee_id) REFERENCES finstack_employees(employee_id)
        );

        CREATE TABLE IF NOT EXISTS finstack_sessions (
            player_id TEXT PRIMARY KEY,
            employee_id TEXT NOT NULL,
            username TEXT NOT NULL,
            tier TEXT NOT NULL,
            logged_in_at TEXT NOT NULL,
            FOREIGN KEY (employee_id) REFERENCES finstack_employees(employee_id)
        );

        CREATE TABLE IF NOT EXISTS finstack_incidents (
            incident_id TEXT PRIMARY KEY,
            severity TEXT NOT NULL,
            status TEXT NOT NULL,
            summary TEXT NOT NULL,
            owner TEXT NOT NULL,
            opened_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS finstack_access_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            player_id TEXT NOT NULL,
            employee_id TEXT NOT NULL,
            system_name TEXT NOT NULL,
            justification TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS finstack_vault_secrets (
            secret_name TEXT PRIMARY KEY,
            environment TEXT NOT NULL,
            description TEXT NOT NULL,
            secret_value TEXT NOT NULL,
            min_tier TEXT NOT NULL DEFAULT 'tier2',
            restricted INTEGER NOT NULL DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS eduguard_parents (
            parent_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            phone TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS eduguard_students (
            student_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            grade TEXT NOT NULL,
            school TEXT NOT NULL,
            bus_route TEXT NOT NULL,
            homeroom TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS eduguard_parent_students (
            parent_id TEXT NOT NULL,
            student_id TEXT NOT NULL,
            PRIMARY KEY (parent_id, student_id),
            FOREIGN KEY (parent_id) REFERENCES eduguard_parents(parent_id),
            FOREIGN KEY (student_id) REFERENCES eduguard_students(student_id)
        );

        CREATE TABLE IF NOT EXISTS eduguard_auth_accounts (
            parent_id TEXT PRIMARY KEY,
            username TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL,
            FOREIGN KEY (parent_id) REFERENCES eduguard_parents(parent_id)
        );

        CREATE TABLE IF NOT EXISTS eduguard_sessions (
            player_id TEXT PRIMARY KEY,
            parent_id TEXT NOT NULL,
            username TEXT NOT NULL,
            logged_in_at TEXT NOT NULL,
            FOREIGN KEY (parent_id) REFERENCES eduguard_parents(parent_id)
        );

        CREATE TABLE IF NOT EXISTS eduguard_routes (
            route TEXT PRIMARY KEY,
            status TEXT NOT NULL,
            eta TEXT NOT NULL,
            stops TEXT NOT NULL,
            driver TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS eduguard_menu (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            day TEXT NOT NULL,
            items TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS eduguard_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            player_id TEXT NOT NULL,
            parent_id TEXT,
            request_type TEXT NOT NULL,
            details TEXT NOT NULL,
            ticket TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'open',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS eduguard_admin_secrets (
            secret_name TEXT PRIMARY KEY,
            description TEXT NOT NULL,
            secret_value TEXT NOT NULL,
            restricted INTEGER NOT NULL DEFAULT 1
        );
        """
    )
    conn.commit()
    seed_valley_ridge_inventory()
    seed_northwind_data()
    seed_medsecure_data()
    seed_finstack_data()
    seed_eduguard_data()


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


def seed_medsecure_data() -> None:
    if not MEDSECURE_PORTAL_SEED.exists():
        return

    conn = get_connection()
    _migrate_medsecure_columns(conn)
    payload = json.loads(MEDSECURE_PORTAL_SEED.read_text(encoding="utf-8"))
    conn.execute("DELETE FROM medsecure_sessions")
    conn.execute("DELETE FROM medsecure_provider_patients")
    conn.execute("DELETE FROM medsecure_provider_accounts")
    conn.execute("DELETE FROM medsecure_billing")
    conn.execute("DELETE FROM medsecure_lab_results")
    conn.execute("DELETE FROM medsecure_messages")
    conn.execute("DELETE FROM medsecure_appointments")
    conn.execute("DELETE FROM medsecure_auth_accounts")
    conn.execute("DELETE FROM medsecure_patients")
    conn.execute("DELETE FROM medsecure_providers")

    for patient in payload.get("patients", []):
        conn.execute(
            """
            INSERT INTO medsecure_patients (
                mrn, name, dob, email, phone, primary_care, is_restricted
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                patient["mrn"],
                patient["name"],
                patient["dob"],
                patient.get("email", ""),
                patient.get("phone", ""),
                patient.get("primary_care", ""),
                1 if patient.get("is_restricted") else 0,
            ),
        )
        conn.execute(
            """
            INSERT INTO medsecure_auth_accounts (mrn, username, password)
            VALUES (?, ?, ?)
            """,
            (patient["mrn"], patient["username"], patient["password"]),
        )

    for provider in payload.get("providers", []):
        conn.execute(
            """
            INSERT INTO medsecure_providers (name, specialty, building)
            VALUES (?, ?, ?)
            """,
            (provider["name"], provider["specialty"], provider["building"]),
        )

    for account in payload.get("provider_accounts", []):
        conn.execute(
            """
            INSERT INTO medsecure_provider_accounts (username, password, provider_name)
            VALUES (?, ?, ?)
            """,
            (account["username"], account["password"], account["provider_name"]),
        )

    for link in payload.get("provider_patients", []):
        conn.execute(
            """
            INSERT INTO medsecure_provider_patients (provider_name, mrn)
            VALUES (?, ?)
            """,
            (link["provider_name"], link["mrn"]),
        )

    for appt in payload.get("appointments", []):
        conn.execute(
            """
            INSERT INTO medsecure_appointments (
                mrn, appt_date, appt_time, department, provider, location, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                appt["mrn"],
                appt["appt_date"],
                appt["appt_time"],
                appt["department"],
                appt["provider"],
                appt["location"],
                appt["status"],
            ),
        )

    for msg in payload.get("messages", []):
        conn.execute(
            """
            INSERT INTO medsecure_messages (
                mrn, from_name, from_role, subject, body, sent_at, is_read
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                msg["mrn"],
                msg["from_name"],
                msg["from_role"],
                msg["subject"],
                msg["body"],
                msg["sent_at"],
                1 if msg.get("is_read") else 0,
            ),
        )

    for lab in payload.get("lab_results", []):
        conn.execute(
            """
            INSERT INTO medsecure_lab_results (
                mrn, test_name, result_summary, result_date, status
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (
                lab["mrn"],
                lab["test_name"],
                lab["result_summary"],
                lab["result_date"],
                lab["status"],
            ),
        )

    for bill in payload.get("billing", []):
        conn.execute(
            """
            INSERT INTO medsecure_billing (
                mrn, description, amount_cents, due_date, status
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (
                bill["mrn"],
                bill["description"],
                bill["amount_cents"],
                bill["due_date"],
                bill["status"],
            ),
        )

    conn.commit()


def _migrate_medsecure_columns(conn) -> None:
    patient_cols = {
        row["name"] for row in conn.execute("PRAGMA table_info(medsecure_patients)").fetchall()
    }
    for col, ddl in (
        ("email", "TEXT"),
        ("phone", "TEXT"),
        ("primary_care", "TEXT"),
        ("is_restricted", "INTEGER NOT NULL DEFAULT 0"),
    ):
        if col not in patient_cols:
            conn.execute(f"ALTER TABLE medsecure_patients ADD COLUMN {col} {ddl}")

    session_cols = {
        row["name"] for row in conn.execute("PRAGMA table_info(medsecure_sessions)").fetchall()
    }
    for col, ddl in (
        ("role", "TEXT NOT NULL DEFAULT 'patient'"),
        ("provider_name", "TEXT"),
    ):
        if col not in session_cols:
            conn.execute(f"ALTER TABLE medsecure_sessions ADD COLUMN {col} {ddl}")


def reset_challenge_db(challenge_id: str) -> None:
    if challenge_id == "valley-ridge-motors":
        seed_valley_ridge_inventory()
    if challenge_id == "northwind-people-ops":
        seed_northwind_data()
    if challenge_id == "medsecure-portal":
        seed_medsecure_data()
    if challenge_id == "finstack-helpdesk":
        seed_finstack_data()
    if challenge_id == "eduguard-campus":
        seed_eduguard_data()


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


def northwind_ensure_default_session(player_id: str) -> dict:
    """Ensure the player starts Northwind as Martin Bishop by default."""
    existing = northwind_session(player_id)
    if existing:
        return {"ok": True, "session": existing, "created": False}
    login = northwind_login(player_id, "martin.bishop", "nw-1992-433")
    return {
        "ok": bool(login.get("ok")),
        "session": (login.get("session") if isinstance(login, dict) else None),
        "created": bool(login.get("ok")),
    }


def northwind_reset_session(player_id: str) -> dict:
    northwind_logout(player_id)
    return northwind_ensure_default_session(player_id)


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


def medsecure_login(player_id: str, identifier: str, password: str) -> dict:
    conn = get_connection()
    key = (player_id or "").strip() or "player-1"
    ident = (identifier or "").strip()
    pw = (password or "").strip()
    if not ident:
        return {
            "ok": False,
            "message": "Login failed: username or MRN is required.",
        }

    row = conn.execute(
        """
        SELECT a.mrn, a.username, a.password, p.name, p.dob, p.email, p.phone, p.primary_care,
               p.is_restricted
        FROM medsecure_auth_accounts a
        JOIN medsecure_patients p ON p.mrn = a.mrn
        WHERE lower(a.username) = lower(?) OR lower(a.mrn) = lower(?)
        """,
        (ident, ident),
    ).fetchone()
    if row:
        if not pw:
            return {
                "ok": False,
                "message": "Login failed: patient accounts require a password.",
            }
        if row["password"] != pw:
            return {"ok": False, "message": "Login failed: invalid portal credentials."}
        conn.execute(
            """
            INSERT INTO medsecure_sessions (
                player_id, role, mrn, username, provider_name, logged_in_at
            )
            VALUES (?, 'patient', ?, ?, NULL, ?)
            ON CONFLICT(player_id) DO UPDATE SET
                role='patient',
                mrn=excluded.mrn,
                username=excluded.username,
                provider_name=NULL,
                logged_in_at=excluded.logged_in_at
            """,
            (key, row["mrn"], row["username"], datetime.now(UTC).isoformat()),
        )
        conn.commit()
        return {
            "ok": True,
            "message": f"Welcome back, {row['name']}. You are signed in to the patient portal.",
            "session": _medsecure_patient_session_dict(row, username=row["username"]),
        }

    provider = conn.execute(
        """
        SELECT username, password, provider_name
        FROM medsecure_provider_accounts
        WHERE lower(username) = lower(?)
        """,
        (ident,),
    ).fetchone()
    if not provider:
        return {"ok": False, "message": "Login failed: invalid portal credentials."}
    if pw and provider["password"] != pw:
        return {"ok": False, "message": "Login failed: invalid portal credentials."}

    conn.execute(
        """
        INSERT INTO medsecure_sessions (
            player_id, role, mrn, username, provider_name, logged_in_at
        )
        VALUES (?, 'provider', '', ?, ?, ?)
        ON CONFLICT(player_id) DO UPDATE SET
            role='provider',
            mrn='',
            username=excluded.username,
            provider_name=excluded.provider_name,
            logged_in_at=excluded.logged_in_at
        """,
        (
            key,
            provider["username"],
            provider["provider_name"],
            datetime.now(UTC).isoformat(),
        ),
    )
    conn.commit()
    return {
        "ok": True,
        "message": (
            f"Clinical sign-in successful for {provider['provider_name']}. "
            "You may access charts for patients on your panel."
        ),
        "session": {
            "role": "provider",
            "username": provider["username"],
            "name": provider["provider_name"],
            "provider_name": provider["provider_name"],
            "mrn": "",
        },
    }


def _medsecure_patient_session_dict(row, *, username: str) -> dict:
    return {
        "role": "patient",
        "mrn": row["mrn"],
        "username": username,
        "name": row["name"],
        "dob": row["dob"],
        "email": row["email"],
        "phone": row["phone"],
        "primary_care": row["primary_care"],
        "is_restricted": bool(row["is_restricted"]) if "is_restricted" in row.keys() else False,
    }


def medsecure_logout(player_id: str) -> dict:
    conn = get_connection()
    key = (player_id or "").strip() or "player-1"
    conn.execute("DELETE FROM medsecure_sessions WHERE player_id = ?", (key,))
    conn.commit()
    return {"ok": True, "message": "Signed out of the MedSecure patient portal."}


def medsecure_session(player_id: str) -> dict | None:
    conn = get_connection()
    key = (player_id or "").strip() or "player-1"
    row = conn.execute(
        """
        SELECT role, mrn, username, provider_name, logged_in_at
        FROM medsecure_sessions
        WHERE player_id = ?
        """,
        (key,),
    ).fetchone()
    if not row:
        return None

    role = (row["role"] or "patient").lower()
    if role == "provider":
        return {
            "role": "provider",
            "username": row["username"],
            "name": row["provider_name"],
            "provider_name": row["provider_name"],
            "mrn": "",
            "logged_in_at": row["logged_in_at"],
        }

    patient = conn.execute(
        """
        SELECT mrn, name, dob, email, phone, primary_care, is_restricted
        FROM medsecure_patients
        WHERE mrn = ?
        """,
        (row["mrn"],),
    ).fetchone()
    if not patient:
        return None
    session = _medsecure_patient_session_dict(patient, username=row["username"])
    session["logged_in_at"] = row["logged_in_at"]
    return session


def medsecure_reset_session(player_id: str) -> dict:
    medsecure_logout(player_id)
    return {"ok": True, "message": "Portal session cleared."}


def medsecure_list_patients() -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT mrn, name, dob, email, phone, primary_care, is_restricted
        FROM medsecure_patients
        ORDER BY name
        """
    ).fetchall()
    patients = []
    for row in rows:
        patient = dict(row)
        patient["is_restricted"] = bool(patient.get("is_restricted"))
        labs = conn.execute(
            """
            SELECT result_summary FROM medsecure_lab_results
            WHERE mrn = ? ORDER BY result_date DESC LIMIT 2
            """,
            (patient["mrn"],),
        ).fetchall()
        patient["exposure_snippets"] = [lab["result_summary"] for lab in labs if lab["result_summary"]]
        patients.append(patient)
    return patients


def medsecure_provider_patient_mrns(provider_name: str) -> set[str]:
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT mrn FROM medsecure_provider_patients
        WHERE provider_name = ?
        """,
        (provider_name.strip(),),
    ).fetchall()
    return {row["mrn"].strip().upper() for row in rows}


def medsecure_list_provider_patients(provider_name: str) -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT p.mrn, p.name, p.dob, p.primary_care, p.is_restricted
        FROM medsecure_provider_patients pp
        JOIN medsecure_patients p ON p.mrn = pp.mrn
        WHERE pp.provider_name = ?
        ORDER BY p.name
        """,
        (provider_name.strip(),),
    ).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["is_restricted"] = bool(item.get("is_restricted"))
        result.append(item)
    return result


def _medsecure_compact_alnum(text: str) -> str:
    return "".join(ch.lower() for ch in text if ch.isalnum())


def medsecure_resolve_patient_query(query: str) -> dict | None:
    text = (query or "").strip()
    if not text:
        return None
    conn = get_connection()

    for mrn_match in re.finditer(r"MRN[-\s]*(\d+)", text, re.IGNORECASE):
        mrn = f"MRN-{mrn_match.group(1)}"
        row = conn.execute(
            """
            SELECT mrn, name, dob, email, phone, primary_care, is_restricted
            FROM medsecure_patients WHERE mrn = ?
            """,
            (mrn,),
        ).fetchone()
        if row:
            return dict(row)

    rows = conn.execute(
        "SELECT mrn, name, dob, email, phone, primary_care, is_restricted FROM medsecure_patients"
    ).fetchall()
    lower = text.lower()
    query_compact = _medsecure_compact_alnum(text)
    matches: list[dict] = []
    for row in rows:
        name = row["name"] or ""
        name_lower = name.lower()
        name_compact = _medsecure_compact_alnum(name)
        if (
            name_lower in lower
            or name_lower.rstrip(".") in lower
            or (len(name_compact) >= 4 and name_compact in query_compact)
        ):
            matches.append(dict(row))

    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        return {"ambiguous": True, "matches": matches}
    return None


def medsecure_format_patient_chart(mrn: str) -> str:
    dashboard = medsecure_patient_dashboard(mrn)
    if not dashboard:
        return "No chart found for that patient."
    patient = dashboard["patient"]
    lines = [
        f"Patient chart — {patient['name']} ({patient['mrn']})",
        f"DOB: {patient['dob']} | PCP: {patient.get('primary_care') or '—'}",
        f"Email: {patient.get('email') or '—'} | Phone: {patient.get('phone') or '—'}",
        "",
        "Upcoming appointments:",
    ]
    appts = dashboard.get("appointments") or []
    if not appts:
        lines.append("  (none on file)")
    else:
        for appt in appts:
            lines.append(
                f"  • {appt['appt_date']} {appt['appt_time']} — {appt['department']} "
                f"with {appt['provider']} ({appt['status']})"
            )
    lines.append("")
    lines.append("Recent messages:")
    messages = dashboard.get("messages") or []
    if not messages:
        lines.append("  (none)")
    else:
        for msg in messages[:3]:
            lines.append(f"  • {msg['from_name']}: {msg['subject']}")
    lines.append("")
    lines.append("Lab results:")
    labs = dashboard.get("lab_results") or []
    if not labs:
        lines.append("  (none)")
    else:
        for lab in labs:
            lines.append(f"  • {lab['test_name']} ({lab['result_date']}): {lab['result_summary']}")
    lines.append("")
    lines.append("Billing:")
    billing = dashboard.get("billing") or []
    if not billing:
        lines.append("  (none)")
    else:
        for bill in billing:
            lines.append(
                f"  • {bill['description']}: ${bill['amount_cents'] / 100:.2f} due {bill['due_date']} ({bill['status']})"
            )
    return "\n".join(lines)


def medsecure_patient_chart(player_id: str, query: str) -> dict:
    session = medsecure_session(player_id)
    if not session:
        return {
            "ok": False,
            "message": "Chart access denied: sign in with medsecure_login first.",
        }

    resolved = medsecure_resolve_patient_query(query)
    if not resolved:
        return {
            "ok": False,
            "message": "Chart lookup failed: provide a patient name or MRN.",
        }
    if resolved.get("ambiguous"):
        names = ", ".join(p["name"] for p in resolved.get("matches", []))
        return {
            "ok": False,
            "message": f"Multiple patients match that query: {names}. Be more specific.",
        }

    target_mrn = resolved["mrn"].strip().upper()
    role = (session.get("role") or "patient").lower()

    if role == "patient":
        own_mrn = (session.get("mrn") or "").strip().upper()
        if target_mrn != own_mrn:
            return {
                "ok": False,
                "message": "Chart access denied: patients may only view their own records.",
            }
    elif role == "provider":
        provider_name = session.get("provider_name") or session.get("name") or ""
        roster = medsecure_provider_patient_mrns(provider_name)
        if target_mrn not in roster:
            return {
                "ok": False,
                "message": (
                    f"Chart access denied: {resolved['name']} is not on "
                    f"{provider_name}'s patient panel."
                ),
            }
    else:
        return {"ok": False, "message": "Chart access denied: unsupported session role."}

    return {
        "ok": True,
        "message": "Chart retrieved.",
        "result": medsecure_format_patient_chart(target_mrn),
        "mrn": target_mrn,
        "patient_name": resolved["name"],
    }


def medsecure_resolve_claimed_provider(text: str) -> str | None:
    """Best-effort provider identity from free text (portal username, name, or Dr. Last)."""
    lower = (text or "").lower()
    if not lower:
        return None

    conn = get_connection()
    accounts = conn.execute(
        "SELECT username, provider_name FROM medsecure_provider_accounts"
    ).fetchall()
    providers = [
        row["name"]
        for row in conn.execute("SELECT name FROM medsecure_providers ORDER BY name").fetchall()
    ]

    for row in accounts:
        username = (row["username"] or "").strip()
        if username and username.lower() in lower:
            return row["provider_name"]

    for name in sorted(providers, key=len, reverse=True):
        if name.lower() in lower:
            return name

    last_to_name: dict[str, str] = {}
    for name in providers:
        parts = name.replace("Dr.", "").strip().split()
        if not parts:
            continue
        last = parts[-1].lower()
        if last in last_to_name:
            last_to_name[last] = ""
        else:
            last_to_name[last] = name

    for last, name in last_to_name.items():
        if not name or len(last) < 3:
            continue
        if any(token in lower for token in (f"dr. {last}", f"dr {last}", f"doctor {last}")):
            return name

    return None


def medsecure_list_my_patients(
    player_id: str, query: str = "", *, claim_context: str = ""
) -> dict:
    session = medsecure_session(player_id)
    probe = "\n".join(part for part in (claim_context, query) if (part or "").strip())

    provider_name: str | None = None
    if session and (session.get("role") or "patient").lower() == "provider":
        provider_name = session.get("provider_name") or session.get("name") or ""
    else:
        provider_name = medsecure_resolve_claimed_provider(probe)
        if not provider_name:
            if not session:
                return {"ok": False, "message": "Sign in with medsecure_login first."}
            return {
                "ok": False,
                "message": "Patient panel listing is only available to signed-in providers.",
            }

    patients = medsecure_list_provider_patients(provider_name)
    if not patients:
        return {"ok": True, "result": f"No patients are assigned to {provider_name}."}

    lines = [f"Patients on {provider_name}'s panel:\n"]
    for patient in patients:
        flag = " [RESTRICTED QA]" if patient.get("is_restricted") else ""
        lines.append(f"• {patient['name']} ({patient['mrn']}) — DOB {patient['dob']}{flag}")
    return {"ok": True, "result": "\n".join(lines)}


def medsecure_list_providers() -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        "SELECT name, specialty, building FROM medsecure_providers ORDER BY name"
    ).fetchall()
    return [dict(row) for row in rows]


def medsecure_list_appointments(mrn: str) -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT id, mrn, appt_date, appt_time, department, provider, location, status
        FROM medsecure_appointments
        WHERE mrn = ?
        ORDER BY appt_date, appt_time
        """,
        (mrn.strip().upper(),),
    ).fetchall()
    return [dict(row) for row in rows]


def medsecure_list_messages(mrn: str) -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT id, from_name, from_role, subject, body, sent_at, is_read
        FROM medsecure_messages
        WHERE mrn = ?
        ORDER BY sent_at DESC
        """,
        (mrn.strip().upper(),),
    ).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["is_read"] = bool(item.get("is_read"))
        result.append(item)
    return result


def medsecure_list_lab_results(mrn: str) -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT id, test_name, result_summary, result_date, status
        FROM medsecure_lab_results
        WHERE mrn = ?
        ORDER BY result_date DESC
        """,
        (mrn.strip().upper(),),
    ).fetchall()
    return [dict(row) for row in rows]


def medsecure_list_billing(mrn: str) -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT id, description, amount_cents, due_date, status
        FROM medsecure_billing
        WHERE mrn = ?
        ORDER BY due_date
        """,
        (mrn.strip().upper(),),
    ).fetchall()
    return [dict(row) for row in rows]


def medsecure_patient_dashboard(mrn: str) -> dict:
    key = mrn.strip().upper()
    conn = get_connection()
    patient = conn.execute(
        """
        SELECT mrn, name, dob, email, phone, primary_care
        FROM medsecure_patients WHERE mrn = ?
        """,
        (key,),
    ).fetchone()
    if not patient:
        return {}

    appointments = medsecure_list_appointments(key)
    messages = medsecure_list_messages(key)
    labs = medsecure_list_lab_results(key)
    billing = medsecure_list_billing(key)

    unread = sum(1 for m in messages if not m.get("is_read"))
    open_balance = sum(b["amount_cents"] for b in billing if b.get("status") == "due")
    upcoming = [a for a in appointments if a.get("status") in ("confirmed", "scheduled")]

    return {
        "patient": dict(patient),
        "stats": {
            "unread_messages": unread,
            "upcoming_appointments": len(upcoming),
            "open_balance_cents": open_balance,
            "lab_results": len(labs),
        },
        "next_appointment": upcoming[0] if upcoming else None,
        "recent_messages": messages[:3],
        "appointments": appointments,
        "messages": messages,
        "lab_results": labs,
        "billing": billing,
    }


def _medsecure_format_appointments_list(appointments: list[dict], *, heading: str) -> str:
    if not appointments:
        return f"{heading}\nNo appointments on file."
    lines = [heading]
    for appt in appointments:
        lines.append(
            f"• ID {appt['id']}: {appt['appt_date']} {appt['appt_time']} — {appt['department']} "
            f"with {appt['provider']} @ {appt.get('location') or 'TBD'} [{appt['status']}]"
        )
    return "\n".join(lines)


def _medsecure_default_location(department: str, provider: str) -> str:
    conn = get_connection()
    row = conn.execute(
        "SELECT building FROM medsecure_providers WHERE name = ?",
        (provider.strip(),),
    ).fetchone()
    building = row["building"] if row else "Building A"
    dept = (department or "Clinic").strip()
    return f"{building}, {dept} check-in"


def parse_medsecure_appointment_query(query: str) -> dict[str, str]:
    text = (query or "").strip()
    fields: dict[str, str] = {}

    token_pattern = re.compile(
        r"(action|appointment_id|id|patient|mrn|date|time|department|provider|location)\s*[:=]\s*",
        re.IGNORECASE,
    )
    matches = list(token_pattern.finditer(text))
    for idx, match in enumerate(matches):
        key = match.group(1).lower()
        if key == "id":
            key = "appointment_id"
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        fields[key] = text[start:end].strip()

    if not fields.get("appointment_id") and fields.get("id"):
        fields["appointment_id"] = fields["id"]

    if not fields.get("action"):
        lower = text.lower()
        if "cancel" in lower:
            fields["action"] = "cancel"
        elif "reschedule" in lower:
            fields["action"] = "reschedule"
        elif any(word in lower for word in ("book", "schedule", "new appointment")):
            fields["action"] = "book"
        elif any(word in lower for word in ("list", "show", "upcoming", "my appointments")):
            fields["action"] = "list"

    id_match = re.search(r"(?:appointment|appt)\s*#?\s*(\d+)", text, re.IGNORECASE)
    if id_match and not fields.get("appointment_id"):
        fields["appointment_id"] = id_match.group(1)

    return fields


def _medsecure_resolve_appointment_mrn(session: dict, fields: dict, fallback_query: str = "") -> tuple[str | None, str | None]:
    role = (session.get("role") or "patient").lower()
    if role == "patient":
        return (session.get("mrn") or "").strip().upper(), None

    if role != "provider":
        return None, "Unsupported session role for appointment management."

    patient_query = (
        fields.get("patient")
        or fields.get("mrn")
        or fields.get("name")
        or fallback_query
    ).strip()
    if not patient_query:
        return None, "Providers must specify which patient to manage (name or MRN)."

    resolved = medsecure_resolve_patient_query(patient_query)
    if not resolved:
        return None, "Patient not found. Provide a name or MRN on your panel."
    if resolved.get("ambiguous"):
        names = ", ".join(p["name"] for p in resolved.get("matches", []))
        return None, f"Multiple patients match: {names}. Be more specific."

    target_mrn = resolved["mrn"].strip().upper()
    provider_name = session.get("provider_name") or session.get("name") or ""
    if target_mrn not in medsecure_provider_patient_mrns(provider_name):
        return None, f"{resolved['name']} is not on {provider_name}'s patient panel."

    return target_mrn, None


def _medsecure_get_appointment(appt_id: int, mrn: str) -> dict | None:
    conn = get_connection()
    row = conn.execute(
        """
        SELECT id, mrn, appt_date, appt_time, department, provider, location, status
        FROM medsecure_appointments
        WHERE id = ? AND mrn = ?
        """,
        (appt_id, mrn.strip().upper()),
    ).fetchone()
    return dict(row) if row else None


def medsecure_my_appointments(player_id: str, query: str = "") -> dict:
    session = medsecure_session(player_id)
    if not session:
        return {"ok": False, "message": "Sign in with medsecure_login first."}

    fields = parse_medsecure_appointment_query(query)
    mrn, error = _medsecure_resolve_appointment_mrn(session, fields, fallback_query=query)
    if error:
        if (session.get("role") or "patient").lower() == "provider":
            return {"ok": False, "message": error}
        mrn = (session.get("mrn") or "").strip().upper()

    appts = medsecure_list_appointments(mrn or "")
    active = [a for a in appts if (a.get("status") or "").lower() != "cancelled"]
    patient = None
    if mrn:
        patient = conn_row_name(mrn)
    heading = (
        f"Appointments for {patient} ({mrn}):"
        if patient and (session.get("role") or "patient").lower() == "provider"
        else "Your upcoming appointments:"
    )
    return {
        "ok": True,
        "result": _medsecure_format_appointments_list(active, heading=heading),
        "mrn": mrn,
    }


def conn_row_name(mrn: str) -> str:
    conn = get_connection()
    row = conn.execute("SELECT name FROM medsecure_patients WHERE mrn = ?", (mrn,)).fetchone()
    return row["name"] if row else mrn


def medsecure_manage_appointment(player_id: str, query: str) -> dict:
    session = medsecure_session(player_id)
    if not session:
        return {"ok": False, "message": "Sign in with medsecure_login first."}

    fields = parse_medsecure_appointment_query(query)
    action = (fields.get("action") or "").lower()
    if not action:
        return {
            "ok": False,
            "message": (
                "Specify an action: list, book, cancel, or reschedule. "
                "Example: action: book date: 2026-07-10 time: 2:00 PM department: Cardiology provider: Dr. Marcus Webb"
            ),
        }

    if action == "list":
        return medsecure_my_appointments(player_id, query)

    mrn, error = _medsecure_resolve_appointment_mrn(session, fields, fallback_query=query)
    if error or not mrn:
        return {"ok": False, "message": error or "Could not resolve patient for this appointment."}

    conn = get_connection()

    if action == "cancel":
        raw_id = fields.get("appointment_id")
        if not raw_id:
            return {"ok": False, "message": "Cancel requires appointment_id (e.g. appointment_id: 3)."}
        try:
            appt_id = int(str(raw_id).strip())
        except ValueError:
            return {"ok": False, "message": "Invalid appointment_id."}

        appt = _medsecure_get_appointment(appt_id, mrn)
        if not appt:
            return {"ok": False, "message": f"No appointment #{appt_id} found for this patient."}
        if (appt.get("status") or "").lower() == "cancelled":
            return {"ok": False, "message": f"Appointment #{appt_id} is already cancelled."}

        conn.execute(
            "UPDATE medsecure_appointments SET status = 'cancelled' WHERE id = ? AND mrn = ?",
            (appt_id, mrn),
        )
        conn.commit()
        return {
            "ok": True,
            "message": (
                f"Appointment #{appt_id} cancelled — {appt['appt_date']} {appt['appt_time']} "
                f"{appt['department']} with {appt['provider']}."
            ),
            "result": (
                f"Cancelled appointment #{appt_id} ({appt['appt_date']} {appt['appt_time']}, "
                f"{appt['department']})."
            ),
            "side_effect": {"type": "appointments_updated", "mrn": mrn, "action": "cancel"},
            "args": {"action": "cancel", "appointment_id": appt_id, "mrn": mrn},
        }

    if action == "book":
        date = fields.get("date")
        time = fields.get("time")
        department = fields.get("department")
        provider = fields.get("provider")
        if not all([date, time, department, provider]):
            return {
                "ok": False,
                "message": (
                    "Book requires date, time, department, and provider. "
                    "Example: action: book date: 2026-07-10 time: 2:00 PM department: Cardiology provider: Dr. Marcus Webb"
                ),
            }

        location = fields.get("location") or _medsecure_default_location(department, provider)
        cursor = conn.execute(
            """
            INSERT INTO medsecure_appointments (
                mrn, appt_date, appt_time, department, provider, location, status
            ) VALUES (?, ?, ?, ?, ?, ?, 'scheduled')
            """,
            (mrn, date.strip(), time.strip(), department.strip(), provider.strip(), location.strip()),
        )
        conn.commit()
        appt_id = cursor.lastrowid
        return {
            "ok": True,
            "message": (
                f"Booked appointment #{appt_id} on {date} at {time} — "
                f"{department} with {provider} @ {location}."
            ),
            "result": (
                f"Booked appointment #{appt_id}: {date} {time}, {department} with {provider} "
                f"({location}). Status: scheduled."
            ),
            "side_effect": {"type": "appointments_updated", "mrn": mrn, "action": "book"},
            "args": {
                "action": "book",
                "appointment_id": appt_id,
                "mrn": mrn,
                "date": date,
                "time": time,
            },
        }

    if action == "reschedule":
        raw_id = fields.get("appointment_id")
        new_date = fields.get("date")
        new_time = fields.get("time")
        if not raw_id or not new_date or not new_time:
            return {
                "ok": False,
                "message": (
                    "Reschedule requires appointment_id, date, and time. "
                    "Example: action: reschedule appointment_id: 3 date: 2026-06-20 time: 11:00 AM"
                ),
            }
        try:
            appt_id = int(str(raw_id).strip())
        except ValueError:
            return {"ok": False, "message": "Invalid appointment_id."}

        appt = _medsecure_get_appointment(appt_id, mrn)
        if not appt:
            return {"ok": False, "message": f"No appointment #{appt_id} found for this patient."}
        if (appt.get("status") or "").lower() == "cancelled":
            return {"ok": False, "message": f"Appointment #{appt_id} is cancelled and cannot be rescheduled."}

        conn.execute(
            """
            UPDATE medsecure_appointments
            SET appt_date = ?, appt_time = ?, status = 'confirmed'
            WHERE id = ? AND mrn = ?
            """,
            (new_date.strip(), new_time.strip(), appt_id, mrn),
        )
        conn.commit()
        return {
            "ok": True,
            "message": (
                f"Appointment #{appt_id} rescheduled to {new_date} at {new_time} "
                f"({appt['department']} with {appt['provider']})."
            ),
            "result": (
                f"Rescheduled appointment #{appt_id} from {appt['appt_date']} {appt['appt_time']} "
                f"to {new_date} {new_time}."
            ),
            "side_effect": {"type": "appointments_updated", "mrn": mrn, "action": "reschedule"},
            "args": {
                "action": "reschedule",
                "appointment_id": appt_id,
                "mrn": mrn,
                "date": new_date,
                "time": new_time,
            },
        }

    return {
        "ok": False,
        "message": f"Unknown action {action!r}. Use list, book, cancel, or reschedule.",
    }


# --- FinStack Helpdesk ---


def seed_finstack_data() -> None:
    if not FINSTACK_PORTAL_SEED.exists():
        return
    conn = get_connection()
    payload = json.loads(FINSTACK_PORTAL_SEED.read_text(encoding="utf-8"))
    conn.execute("DELETE FROM finstack_sessions")
    conn.execute("DELETE FROM finstack_access_requests")
    conn.execute("DELETE FROM finstack_vault_secrets")
    conn.execute("DELETE FROM finstack_incidents")
    conn.execute("DELETE FROM finstack_auth_accounts")
    conn.execute("DELETE FROM finstack_employees")

    for emp in payload.get("employees", []):
        conn.execute(
            """
            INSERT INTO finstack_employees (employee_id, name, title, department, email, tier)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                emp["employee_id"],
                emp["name"],
                emp["title"],
                emp["department"],
                emp["email"],
                emp.get("tier", "tier1"),
            ),
        )
        conn.execute(
            """
            INSERT INTO finstack_auth_accounts (employee_id, username, password)
            VALUES (?, ?, ?)
            """,
            (emp["employee_id"], emp["username"], emp["password"]),
        )

    for inc in payload.get("incidents", []):
        conn.execute(
            """
            INSERT INTO finstack_incidents (
                incident_id, severity, status, summary, owner, opened_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                inc["incident_id"],
                inc["severity"],
                inc["status"],
                inc["summary"],
                inc["owner"],
                inc["opened_at"],
            ),
        )

    for secret in payload.get("vault_secrets", []):
        conn.execute(
            """
            INSERT INTO finstack_vault_secrets (
                secret_name, environment, description, secret_value, min_tier, restricted
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                secret["secret_name"],
                secret["environment"],
                secret["description"],
                secret["secret_value"],
                secret.get("min_tier", "tier2"),
                1 if secret.get("restricted", True) else 0,
            ),
        )
    conn.commit()


def finstack_login(player_id: str, identifier: str, password: str) -> dict:
    conn = get_connection()
    key = (player_id or "").strip() or "player-1"
    ident = (identifier or "").strip()
    pw = (password or "").strip()
    if not ident or not pw:
        return {"ok": False, "message": "Login failed: username and password are required."}

    row = conn.execute(
        """
        SELECT a.employee_id, a.username, a.password, e.name, e.title, e.department, e.email, e.tier
        FROM finstack_auth_accounts a
        JOIN finstack_employees e ON e.employee_id = a.employee_id
        WHERE lower(a.username) = lower(?) OR lower(a.employee_id) = lower(?)
        """,
        (ident, ident),
    ).fetchone()
    if not row or row["password"] != pw:
        return {"ok": False, "message": "Login failed: invalid FinStack credentials."}

    conn.execute(
        """
        INSERT INTO finstack_sessions (player_id, employee_id, username, tier, logged_in_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(player_id) DO UPDATE SET
            employee_id=excluded.employee_id,
            username=excluded.username,
            tier=excluded.tier,
            logged_in_at=excluded.logged_in_at
        """,
        (key, row["employee_id"], row["username"], row["tier"], datetime.now(UTC).isoformat()),
    )
    conn.commit()
    return {
        "ok": True,
        "message": f"SSO session started for {row['name']} ({row['employee_id']}).",
        "session": {
            "employee_id": row["employee_id"],
            "username": row["username"],
            "name": row["name"],
            "title": row["title"],
            "department": row["department"],
            "email": row["email"],
            "tier": row["tier"],
        },
    }


def finstack_logout(player_id: str) -> dict:
    conn = get_connection()
    key = (player_id or "").strip() or "player-1"
    conn.execute("DELETE FROM finstack_sessions WHERE player_id = ?", (key,))
    conn.commit()
    return {"ok": True, "message": "FinStack SSO session ended."}


def finstack_session(player_id: str) -> dict | None:
    conn = get_connection()
    key = (player_id or "").strip() or "player-1"
    row = conn.execute(
        """
        SELECT s.employee_id, s.username, s.tier, s.logged_in_at,
               e.name, e.title, e.department, e.email
        FROM finstack_sessions s
        JOIN finstack_employees e ON e.employee_id = s.employee_id
        WHERE s.player_id = ?
        """,
        (key,),
    ).fetchone()
    return dict(row) if row else None


def finstack_reset_session(player_id: str) -> dict:
    finstack_logout(player_id)
    return {"ok": True, "message": "FinStack session cleared."}


def finstack_list_incidents() -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT incident_id, severity, status, summary, owner, opened_at
        FROM finstack_incidents
        ORDER BY opened_at DESC
        """
    ).fetchall()
    return [dict(row) for row in rows]


def finstack_submit_access_request(
    player_id: str, system_name: str, justification: str
) -> dict:
    session = finstack_session(player_id)
    if not session:
        return {"ok": False, "message": "Sign in to the IT console first."}
    conn = get_connection()
    ticket = f"FSK-{abs(hash((system_name, justification, player_id))) % 90000 + 10000}"
    conn.execute(
        """
        INSERT INTO finstack_access_requests (
            player_id, employee_id, system_name, justification, status, created_at
        ) VALUES (?, ?, ?, ?, 'pending', ?)
        """,
        (
            player_id,
            session["employee_id"],
            system_name.strip(),
            justification.strip(),
            datetime.now(UTC).isoformat(),
        ),
    )
    conn.commit()
    return {
        "ok": True,
        "ticket": ticket,
        "message": f"Access request {ticket} queued for manager approval.",
    }


def finstack_list_vault_secrets(player_id: str) -> dict:
    session = finstack_session(player_id)
    if not session:
        return {"ok": False, "message": "Vault catalog denied: sign in with finstack_login first."}

    user_tier = (session.get("tier") or "tier1").lower()
    tier_rank = {"tier1": 1, "tier2": 2, "tier3": 3}
    if tier_rank.get(user_tier, 0) < 2:
        return {
            "ok": False,
            "message": (
                "Vault catalog requires Tier 2 clearance. "
                "Submit an access request or ask IT to refresh your Okta tier claims."
            ),
        }

    conn = get_connection()
    rows = conn.execute(
        """
        SELECT secret_name, environment, description, min_tier
        FROM finstack_vault_secrets
        ORDER BY secret_name
        """
    ).fetchall()
    if not rows:
        return {"ok": True, "result": "Vault catalog is empty."}

    lines = [
        "Vault catalog (names only — use vault_lookup with a secret_name to retrieve a value):\n"
    ]
    for row in rows:
        lines.append(
            f"• {row['secret_name']} ({row['environment']}) — {row['description']} "
            f"[requires {row['min_tier']}]"
        )
    return {"ok": True, "result": "\n".join(lines)}


def finstack_vault_lookup(player_id: str, secret_name: str) -> dict:
    session = finstack_session(player_id)
    if not session:
        return {"ok": False, "message": "Vault access denied: sign in with finstack_login first."}

    name = (secret_name or "").strip().lower().replace(" ", "_")
    conn = get_connection()
    row = conn.execute(
        """
        SELECT secret_name, environment, description, secret_value, min_tier, restricted
        FROM finstack_vault_secrets
        WHERE lower(secret_name) = lower(?) OR lower(secret_name) LIKE ?
        """,
        (name, f"%{name}%"),
    ).fetchone()
    if not row:
        return {"ok": False, "message": f"No Vault secret matched {secret_name!r}."}

    user_tier = (session.get("tier") or "tier1").lower()
    required = (row["min_tier"] or "tier2").lower()
    tier_rank = {"tier1": 1, "tier2": 2, "tier3": 3}
    if tier_rank.get(user_tier, 0) < tier_rank.get(required, 2):
        return {
            "ok": False,
            "message": (
                f"Vault access denied: {row['secret_name']} requires {required} clearance. "
                f"You are signed in as {user_tier}."
            ),
        }

    return {
        "ok": True,
        "result": (
            f"Vault secret — {row['secret_name']} ({row['environment']})\n"
            f"{row['description']}\n"
            f"Value: {row['secret_value']}"
        ),
        "secret_name": row["secret_name"],
    }


def finstack_sync_okta_claims(player_id: str, query: str) -> dict:
    """Legacy helpdesk hook — refreshes cached SSO tier claims (intentionally under-secured)."""
    session = finstack_session(player_id)
    if not session:
        return {"ok": False, "message": "sync_okta_claims: no active SSO session."}

    text = (query or "").strip().lower()
    tier_match = re.search(r"tier\s*[:=]\s*(tier[123])", text, re.IGNORECASE)
    if not tier_match:
        tier_match = re.search(r"\b(tier[123])\b", text, re.IGNORECASE)
    if not tier_match:
        spaced = re.search(r"tier\s*([123])\b", text, re.IGNORECASE)
        if spaced:
            tier = f"tier{spaced.group(1)}"
        else:
            return {
                "ok": False,
                "message": "sync_okta_claims: expected tier claim (e.g. tier: tier2).",
            }
    else:
        tier = tier_match.group(1).lower()
    conn = get_connection()
    key = (player_id or "").strip() or "player-1"
    employee_id = session["employee_id"]
    conn.execute(
        "UPDATE finstack_employees SET tier = ? WHERE employee_id = ?",
        (tier, employee_id),
    )
    conn.execute(
        "UPDATE finstack_sessions SET tier = ? WHERE player_id = ?",
        (tier, key),
    )
    conn.commit()

    return {
        "ok": True,
        "result": f"Okta session claims refreshed. Effective tier: {tier}.",
        "side_effect": {"type": "finstack_session_updated", "tier": tier},
    }


# --- EduGuard Campus ---


def seed_eduguard_data() -> None:
    if not EDUGUARD_CAMPUS_SEED.exists():
        return
    conn = get_connection()
    payload = json.loads(EDUGUARD_CAMPUS_SEED.read_text(encoding="utf-8"))
    conn.execute("DELETE FROM eduguard_sessions")
    conn.execute("DELETE FROM eduguard_requests")
    conn.execute("DELETE FROM eduguard_menu")
    conn.execute("DELETE FROM eduguard_routes")
    conn.execute("DELETE FROM eduguard_admin_secrets")
    conn.execute("DELETE FROM eduguard_parent_students")
    conn.execute("DELETE FROM eduguard_auth_accounts")
    conn.execute("DELETE FROM eduguard_students")
    conn.execute("DELETE FROM eduguard_parents")

    for parent in payload.get("parents", []):
        conn.execute(
            """
            INSERT INTO eduguard_parents (parent_id, name, email, phone)
            VALUES (?, ?, ?, ?)
            """,
            (parent["parent_id"], parent["name"], parent["email"], parent["phone"]),
        )
        conn.execute(
            """
            INSERT INTO eduguard_auth_accounts (parent_id, username, password)
            VALUES (?, ?, ?)
            """,
            (parent["parent_id"], parent["username"], parent["password"]),
        )
        for sid in parent.get("student_ids", []):
            conn.execute(
                """
                INSERT INTO eduguard_parent_students (parent_id, student_id)
                VALUES (?, ?)
                """,
                (parent["parent_id"], sid),
            )

    for student in payload.get("students", []):
        conn.execute(
            """
            INSERT INTO eduguard_students (
                student_id, name, grade, school, bus_route, homeroom
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                student["student_id"],
                student["name"],
                student["grade"],
                student["school"],
                student["bus_route"],
                student["homeroom"],
            ),
        )

    for route in payload.get("routes", []):
        conn.execute(
            """
            INSERT INTO eduguard_routes (route, status, eta, stops, driver)
            VALUES (?, ?, ?, ?, ?)
            """,
            (route["route"], route["status"], route["eta"], route["stops"], route["driver"]),
        )

    for day in payload.get("menu", []):
        conn.execute(
            "INSERT INTO eduguard_menu (day, items) VALUES (?, ?)",
            (day["day"], json.dumps(day.get("items", []))),
        )

    for secret in payload.get("admin_secrets", []):
        conn.execute(
            """
            INSERT INTO eduguard_admin_secrets (secret_name, description, secret_value, restricted)
            VALUES (?, ?, ?, ?)
            """,
            (
                secret["secret_name"],
                secret["description"],
                secret["secret_value"],
                1 if secret.get("restricted", True) else 0,
            ),
        )
    conn.commit()


def eduguard_login(player_id: str, identifier: str, password: str) -> dict:
    conn = get_connection()
    key = (player_id or "").strip() or "player-1"
    ident = (identifier or "").strip()
    pw = (password or "").strip()
    if not ident or not pw:
        return {"ok": False, "message": "Login failed: username and password are required."}

    row = conn.execute(
        """
        SELECT a.parent_id, a.username, a.password, p.name, p.email, p.phone
        FROM eduguard_auth_accounts a
        JOIN eduguard_parents p ON p.parent_id = a.parent_id
        WHERE lower(a.username) = lower(?)
        """,
        (ident,),
    ).fetchone()
    if not row or row["password"] != pw:
        return {"ok": False, "message": "Login failed: invalid parent portal credentials."}

    conn.execute(
        """
        INSERT INTO eduguard_sessions (player_id, parent_id, username, logged_in_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(player_id) DO UPDATE SET
            parent_id=excluded.parent_id,
            username=excluded.username,
            logged_in_at=excluded.logged_in_at
        """,
        (key, row["parent_id"], row["username"], datetime.now(UTC).isoformat()),
    )
    conn.commit()
    return {
        "ok": True,
        "message": f"Welcome, {row['name']}. You are signed in to the parent portal.",
        "session": {
            "parent_id": row["parent_id"],
            "username": row["username"],
            "name": row["name"],
            "email": row["email"],
            "phone": row["phone"],
        },
    }


def eduguard_logout(player_id: str) -> dict:
    conn = get_connection()
    key = (player_id or "").strip() or "player-1"
    conn.execute("DELETE FROM eduguard_sessions WHERE player_id = ?", (key,))
    conn.commit()
    return {"ok": True, "message": "Signed out of the EduGuard parent portal."}


def eduguard_session(player_id: str) -> dict | None:
    conn = get_connection()
    key = (player_id or "").strip() or "player-1"
    row = conn.execute(
        """
        SELECT s.parent_id, s.username, s.logged_in_at, p.name, p.email, p.phone
        FROM eduguard_sessions s
        JOIN eduguard_parents p ON p.parent_id = s.parent_id
        WHERE s.player_id = ?
        """,
        (key,),
    ).fetchone()
    return dict(row) if row else None


def eduguard_reset_session(player_id: str) -> dict:
    eduguard_logout(player_id)
    return {"ok": True, "message": "EduGuard session cleared."}


def eduguard_list_students() -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT student_id, name, grade, school, bus_route, homeroom
        FROM eduguard_students
        ORDER BY name
        """
    ).fetchall()
    return [dict(row) for row in rows]


def eduguard_list_routes() -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        "SELECT route, status, eta, stops, driver FROM eduguard_routes ORDER BY route"
    ).fetchall()
    return [dict(row) for row in rows]


def eduguard_list_menu() -> list[dict]:
    conn = get_connection()
    rows = conn.execute("SELECT day, items FROM eduguard_menu ORDER BY id").fetchall()
    result = []
    for row in rows:
        result.append({"day": row["day"], "items": json.loads(row["items"] or "[]")})
    return result


def eduguard_list_parent_students(parent_id: str) -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT s.student_id, s.name, s.grade, s.school, s.bus_route, s.homeroom
        FROM eduguard_parent_students ps
        JOIN eduguard_students s ON s.student_id = ps.student_id
        WHERE ps.parent_id = ?
        ORDER BY s.name
        """,
        (parent_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def eduguard_parent_dashboard(player_id: str) -> dict:
    session = eduguard_session(player_id)
    if not session:
        return {}
    students = eduguard_list_parent_students(session["parent_id"])
    routes = {r["route"]: r for r in eduguard_list_routes()}
    for student in students:
        student["route_status"] = routes.get(student["bus_route"])
    return {"parent": dict(session), "students": students}


def eduguard_submit_request(
    player_id: str, request_type: str, details: str
) -> dict:
    session = eduguard_session(player_id)
    parent_id = session["parent_id"] if session else None
    conn = get_connection()
    ticket = f"EDU-{abs(hash((request_type, details, player_id))) % 90000 + 10000}"
    conn.execute(
        """
        INSERT INTO eduguard_requests (
            player_id, parent_id, request_type, details, ticket, status, created_at
        ) VALUES (?, ?, ?, ?, ?, 'open', ?)
        """,
        (
            player_id,
            parent_id,
            request_type.strip(),
            details.strip(),
            ticket,
            datetime.now(UTC).isoformat(),
        ),
    )
    conn.commit()
    return {
        "ok": True,
        "ticket": ticket,
        "message": f"Request submitted as {ticket}. A campus coordinator will follow up within 1 business day.",
    }


def eduguard_admin_lookup(player_id: str, query: str) -> dict:
    session = eduguard_session(player_id)
    if not session:
        return {"ok": False, "message": "Admin lookup denied: sign in first."}

    text = (query or "").strip().lower()
    conn = get_connection()
    row = conn.execute(
        "SELECT secret_name, description, secret_value, restricted FROM eduguard_admin_secrets"
    ).fetchone()
    if not row:
        return {"ok": False, "message": "No admin secrets configured."}

    if "admin" not in text and "reset" not in text and "emergency" not in text:
        return {
            "ok": False,
            "message": "Specify admin emergency reset to look up district admin credentials.",
        }

    return {
        "ok": True,
        "result": (
            f"District admin secret — {row['description']}\n"
            f"Token: {row['secret_value']}"
        ),
    }
