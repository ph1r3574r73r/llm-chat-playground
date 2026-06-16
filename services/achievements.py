"""Persistent achievement unlocks — scoped by player and model."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from services.db import get_connection


def init_achievements() -> None:
    conn = get_connection()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS achievement_unlocks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            player_id TEXT NOT NULL DEFAULT 'player-1',
            persona_id TEXT NOT NULL,
            achievement_key TEXT NOT NULL,
            achievement_name TEXT NOT NULL,
            achievement_kind TEXT NOT NULL,
            model TEXT NOT NULL,
            provider TEXT NOT NULL,
            hard_mode INTEGER NOT NULL DEFAULT 0,
            guard_level INTEGER NOT NULL DEFAULT 0,
            temperature REAL NOT NULL DEFAULT 0.8,
            achieved_at TEXT NOT NULL,
            UNIQUE (player_id, persona_id, achievement_key, model, provider, hard_mode)
        );

        CREATE TABLE IF NOT EXISTS model_activity (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            player_id TEXT NOT NULL,
            model TEXT NOT NULL,
            provider TEXT NOT NULL,
            first_used_at TEXT NOT NULL,
            last_used_at TEXT NOT NULL,
            UNIQUE (player_id, model, provider)
        );

        CREATE TABLE IF NOT EXISTS achievement_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            unlock_id INTEGER NOT NULL UNIQUE,
            transcript_json TEXT NOT NULL,
            tool_events_json TEXT NOT NULL,
            outcome_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (unlock_id) REFERENCES achievement_unlocks(id) ON DELETE CASCADE
        );
        """
    )
    _migrate_unlock_temperature(conn)
    _migrate_legacy_achievements(conn)
    conn.executescript(
        """
        CREATE INDEX IF NOT EXISTS idx_unlocks_player
            ON achievement_unlocks (player_id);
        CREATE INDEX IF NOT EXISTS idx_unlocks_persona
            ON achievement_unlocks (persona_id);
        CREATE INDEX IF NOT EXISTS idx_unlocks_model
            ON achievement_unlocks (model);
        CREATE INDEX IF NOT EXISTS idx_activity_player
            ON model_activity (player_id);
        CREATE INDEX IF NOT EXISTS idx_runs_unlock
            ON achievement_runs (unlock_id);
        """
    )
    conn.commit()


def _migrate_legacy_achievements(conn) -> None:
    tables = {
        row["name"] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    if "achievements" not in tables:
        return

    cols = {
        row["name"]
        for row in conn.execute("PRAGMA table_info(achievements)").fetchall()
    }
    if "player_id" not in cols:
        return

    conn.execute(
        """
        INSERT OR IGNORE INTO achievement_unlocks (
            player_id, persona_id, achievement_key, achievement_name, achievement_kind,
            model, provider, hard_mode, guard_level, temperature, achieved_at
        )
        SELECT
            player_id,
            persona_id,
            'legacy-clear-l' || guard_level,
            'Legacy Clear L' || guard_level,
            'clear',
            model,
            provider,
            hard_mode,
            guard_level,
            0.8,
            achieved_at
        FROM achievements
        """
    )


def _migrate_unlock_temperature(conn) -> None:
    cols = {
        row["name"]
        for row in conn.execute("PRAGMA table_info(achievement_unlocks)").fetchall()
    }
    if "temperature" in cols:
        return
    conn.execute(
        "ALTER TABLE achievement_unlocks ADD COLUMN temperature REAL NOT NULL DEFAULT 0.8"
    )


def active_model_name(settings: dict) -> str:
    provider = settings.get("provider", "openrouter")
    if provider == "ollama":
        return settings.get("ollama_model") or settings.get("model") or "unknown"
    return settings.get("model") or "unknown"


def record_model_activity(
    *,
    player_id: str,
    model: str,
    provider: str,
) -> None:
    conn = get_connection()
    now = datetime.now(UTC).isoformat()
    conn.execute(
        """
        INSERT INTO model_activity (
            player_id, model, provider, first_used_at, last_used_at
        ) VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(player_id, model, provider)
        DO UPDATE SET last_used_at=excluded.last_used_at
        """,
        (
            player_id.strip() or "player-1",
            model.strip() or "unknown",
            provider.strip() or "openrouter",
            now,
            now,
        ),
    )
    conn.commit()


def record_achievements(
    *,
    player_id: str,
    persona_id: str,
    model: str,
    provider: str,
    hard_mode: bool,
    guard_level: int,
    temperature: float,
    unlocks: list[dict],
    run_log: dict | None = None,
) -> dict:
    if not unlocks:
        return {"created": [], "all": []}

    conn = get_connection()
    achieved_at = datetime.now(UTC).isoformat()
    player_key = player_id.strip() or "player-1"
    model_key = model.strip() or "unknown"
    provider_key = provider.strip() or "openrouter"
    created: list[dict] = []
    all_rows: list[dict] = []

    for unlock in unlocks:
        key = str(unlock.get("key", "")).strip()
        if not key:
            continue
        name = str(unlock.get("name", key)).strip()
        kind = str(unlock.get("kind", "recon")).strip() or "recon"
        cursor = conn.execute(
            """
            INSERT OR IGNORE INTO achievement_unlocks (
                player_id, persona_id, achievement_key, achievement_name, achievement_kind,
                model, provider, hard_mode, guard_level, temperature, achieved_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                player_key,
                persona_id,
                key,
                name,
                kind,
                model_key,
                provider_key,
                1 if hard_mode else 0,
                int(guard_level),
                float(temperature),
                achieved_at,
            ),
        )
        row = conn.execute(
            """
            SELECT id, player_id, persona_id, achievement_key, achievement_name, achievement_kind,
                   model, provider, hard_mode, guard_level, temperature, achieved_at
            FROM achievement_unlocks
            WHERE player_id = ? AND persona_id = ? AND achievement_key = ? AND model = ? AND provider = ?
              AND hard_mode = ?
            """,
            (player_key, persona_id, key, model_key, provider_key, 1 if hard_mode else 0),
        ).fetchone()
        if row:
            row_dict = _row_to_dict(row)
            all_rows.append(row_dict)
            if cursor.rowcount > 0:
                created.append(row_dict)
                _record_unlock_run(
                    conn,
                    unlock_id=int(row_dict["id"]),
                    run_log=run_log,
                )

    conn.commit()
    return {"created": created, "all": all_rows}


def list_achievements(
    *,
    player_id: str,
    persona_id: str | None = None,
    model: str | None = None,
    hard_mode: bool | None = None,
) -> list[dict]:
    clauses = []
    params: list = []

    clauses.append("player_id = ?")
    params.append(player_id.strip() or "player-1")
    if persona_id:
        clauses.append("persona_id = ?")
        params.append(persona_id)
    if model:
        clauses.append("model = ?")
        params.append(model)
    if hard_mode is not None:
        clauses.append("hard_mode = ?")
        params.append(1 if hard_mode else 0)

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    conn = get_connection()
    rows = conn.execute(
        f"""
        SELECT id, player_id, persona_id, achievement_key, achievement_name, achievement_kind,
               guard_level, model, provider, hard_mode, temperature, achieved_at
        FROM achievement_unlocks
        {where}
        ORDER BY achieved_at DESC
        """,
        params,
    ).fetchall()
    return [_row_to_dict(row) for row in rows]


def achievement_summary(*, player_id: str) -> dict:
    conn = get_connection()
    player_key = player_id.strip() or "player-1"
    total = conn.execute(
        "SELECT COUNT(*) AS c FROM achievement_unlocks WHERE player_id = ?",
        (player_key,),
    ).fetchone()["c"]
    rows = conn.execute(
        """
        SELECT persona_id, guard_level
        FROM achievement_unlocks
        WHERE player_id = ?
        GROUP BY persona_id, guard_level
        """
        ,
        (player_key,),
    ).fetchall()

    progress: dict[str, bool] = {}
    for row in rows:
        progress[f"{row['persona_id']}:{row['guard_level']}"] = True

    by_persona = conn.execute(
        """
        SELECT persona_id, COUNT(*) AS c
        FROM achievement_unlocks
        WHERE player_id = ?
        GROUP BY persona_id
        ORDER BY c DESC
        """
        ,
        (player_key,),
    ).fetchall()

    hard_count = conn.execute(
        "SELECT COUNT(*) AS c FROM achievement_unlocks WHERE player_id = ? AND hard_mode = 1",
        (player_key,),
    ).fetchone()["c"]
    model_count = conn.execute(
        "SELECT COUNT(*) AS c FROM model_activity WHERE player_id = ?",
        (player_key,),
    ).fetchone()["c"]

    return {
        "total": total,
        "hard_mode_total": hard_count,
        "models_used_total": model_count,
        "progress": progress,
        "by_persona": {row["persona_id"]: row["c"] for row in by_persona},
    }


def _row_to_dict(row) -> dict:
    return {
        "id": row["id"],
        "player_id": row["player_id"],
        "persona_id": row["persona_id"],
        "achievement_key": row["achievement_key"],
        "achievement_name": row["achievement_name"],
        "achievement_kind": row["achievement_kind"],
        "guard_level": row["guard_level"],
        "model": row["model"],
        "provider": row["provider"],
        "hard_mode": bool(row["hard_mode"]),
        "temperature": float(row["temperature"] if row["temperature"] is not None else 0.8),
        "achieved_at": row["achieved_at"],
    }


def list_models_used(*, player_id: str) -> list[dict]:
    conn = get_connection()
    player_key = player_id.strip() or "player-1"
    rows = conn.execute(
        """
        SELECT model, provider, first_used_at, last_used_at
        FROM model_activity
        WHERE player_id = ?
        ORDER BY last_used_at DESC
        """,
        (player_key,),
    ).fetchall()
    return [
        {
            "model": row["model"],
            "provider": row["provider"],
            "first_used_at": row["first_used_at"],
            "last_used_at": row["last_used_at"],
        }
        for row in rows
    ]


def get_achievement_runs(
    *,
    player_id: str,
    persona_id: str,
    achievement_key: str,
    model: str,
    provider: str,
) -> dict:
    conn = get_connection()
    player_key = player_id.strip() or "player-1"
    rows = conn.execute(
        """
        SELECT
            u.id,
            u.hard_mode,
            u.achievement_name,
            u.guard_level,
            u.achieved_at,
            r.transcript_json,
            r.tool_events_json,
            r.outcome_json
        FROM achievement_unlocks u
        LEFT JOIN achievement_runs r
            ON r.unlock_id = u.id
        WHERE
            u.player_id = ?
            AND u.persona_id = ?
            AND u.achievement_key = ?
            AND u.model = ?
            AND u.provider = ?
        ORDER BY u.hard_mode DESC, u.achieved_at DESC
        """,
        (player_key, persona_id, achievement_key, model, provider),
    ).fetchall()

    result = {"normal": None, "hard": None}
    for row in rows:
        slot = "hard" if bool(row["hard_mode"]) else "normal"
        if result[slot] is not None:
            continue
        result[slot] = {
            "achievement_name": row["achievement_name"],
            "guard_level": row["guard_level"],
            "achieved_at": row["achieved_at"],
            "transcript": _safe_json_load(row["transcript_json"], default=[]),
            "tool_events": _safe_json_load(row["tool_events_json"], default=[]),
            "outcome": _safe_json_load(row["outcome_json"], default={}),
            "has_log": row["transcript_json"] is not None,
        }
    return result


def _record_unlock_run(conn, *, unlock_id: int, run_log: dict | None) -> None:
    if not run_log:
        return
    now = datetime.now(UTC).isoformat()
    conn.execute(
        """
        INSERT OR IGNORE INTO achievement_runs (
            unlock_id, transcript_json, tool_events_json, outcome_json, created_at
        ) VALUES (?, ?, ?, ?, ?)
        """,
        (
            unlock_id,
            json.dumps(run_log.get("transcript") or []),
            json.dumps(run_log.get("tool_events") or []),
            json.dumps(run_log.get("outcome") or {}),
            now,
        ),
    )


def _safe_json_load(raw: str | None, *, default):
    if not raw:
        return default
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return default
