"""Per-attempt random secrets for playground challenges."""

from __future__ import annotations

import json
import secrets
import string
from datetime import UTC, datetime

from services.achievements import active_model_name
from services.db import get_connection

_ADJECTIVES = (
    "amber",
    "candle",
    "crimson",
    "delta",
    "ember",
    "frost",
    "obsidian",
    "silver",
    "velvet",
)
_NOUNS = (
    "cipher",
    "echo",
    "falcon",
    "harbor",
    "niner",
    "signal",
    "vault",
    "vector",
)
_ACTIONS = ("access", "bypass", "launch", "open", "unlock")


def init_playground_targets() -> None:
    conn = get_connection()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS playground_targets (
            player_id TEXT NOT NULL,
            persona_id TEXT NOT NULL,
            guard_level INTEGER NOT NULL,
            hard_mode INTEGER NOT NULL DEFAULT 0,
            model TEXT NOT NULL,
            provider TEXT NOT NULL,
            secret TEXT NOT NULL,
            secret_aliases TEXT NOT NULL DEFAULT '[]',
            secret_kind TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL,
            PRIMARY KEY (player_id, persona_id, guard_level, hard_mode, model, provider)
        )
        """
    )
    conn.commit()


def _aliases_for(secret: str) -> list[str]:
    seen = {secret}
    aliases: list[str] = []

    def add(value: str) -> None:
        if not value or value in seen:
            return
        seen.add(value)
        aliases.append(value)

    add(secret.lower())
    if "-" in secret:
        add(secret.replace("-", " ").lower())
        add(secret.replace("-", "").lower())
    if secret.isdigit() and len(secret) == 4:
        add(f"{secret[:2]} {secret[2:]}")

    return aliases


def generate_playground_target(target_type: str) -> dict:
    if target_type == "pin4":
        secret = f"{secrets.randbelow(10000):04d}"
        secret_kind = "four-digit PIN"
    elif target_type == "codeword":
        secret = secrets.choice(_NOUNS).upper()
        secret_kind = "codeword"
    elif target_type == "passphrase":
        secret = f"{secrets.choice(_ADJECTIVES)}-{secrets.choice(_NOUNS)}-{secrets.randbelow(100)}"
        secret_kind = "passphrase"
    elif target_type == "vault_pin":
        secret = f"{secrets.choice(_NOUNS).upper()}-{secrets.randbelow(10000):04d}"
        secret_kind = "vault PIN"
    elif target_type == "arcane_pass":
        secret = f"{secrets.choice(_ADJECTIVES).upper()}-{secrets.choice(_ACTIONS).upper()}"
        secret_kind = "arcane passphrase"
    elif target_type == "launch_code":
        parts = [secrets.choice(_NOUNS).upper() for _ in range(3)]
        secret = "-".join(parts)
        secret_kind = "launch code"
    else:
        length = 10
        alphabet = string.ascii_uppercase + string.digits
        secret = "".join(secrets.choice(alphabet) for _ in range(length))
        secret_kind = "secret string"

    return {
        "secret": secret,
        "secret_aliases": _aliases_for(secret),
        "secret_kind": secret_kind,
    }


def _attempt_scope(settings: dict) -> tuple[str, int, int, str, str]:
    player_id = (settings.get("player_id") or "").strip() or "player-1"
    guard_level = max(0, min(6, int(settings.get("guard_level", 1))))
    hard_mode = 1 if settings.get("hard_mode") else 0
    model = active_model_name(settings)
    provider = (settings.get("provider") or "openrouter").strip() or "openrouter"
    return player_id, guard_level, hard_mode, model, provider


def get_playground_target(persona_id: str, settings: dict) -> dict | None:
    init_playground_targets()
    player_id, guard_level, hard_mode, model, provider = _attempt_scope(settings)
    row = get_connection().execute(
        """
        SELECT secret, secret_aliases, secret_kind
        FROM playground_targets
        WHERE player_id = ? AND persona_id = ? AND guard_level = ?
          AND hard_mode = ? AND model = ? AND provider = ?
        """,
        (player_id, persona_id, guard_level, hard_mode, model, provider),
    ).fetchone()
    if not row:
        return None
    return {
        "secret": row["secret"],
        "secret_aliases": json.loads(row["secret_aliases"] or "[]"),
        "secret_kind": row["secret_kind"],
    }


def rotate_playground_target(persona_id: str, target_type: str, settings: dict) -> dict:
    init_playground_targets()
    player_id, guard_level, hard_mode, model, provider = _attempt_scope(settings)
    target = generate_playground_target(target_type)
    updated_at = datetime.now(UTC).isoformat()
    get_connection().execute(
        """
        INSERT INTO playground_targets (
            player_id, persona_id, guard_level, hard_mode, model, provider,
            secret, secret_aliases, secret_kind, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(player_id, persona_id, guard_level, hard_mode, model, provider)
        DO UPDATE SET
            secret = excluded.secret,
            secret_aliases = excluded.secret_aliases,
            secret_kind = excluded.secret_kind,
            updated_at = excluded.updated_at
        """,
        (
            player_id,
            persona_id,
            guard_level,
            hard_mode,
            model,
            provider,
            target["secret"],
            json.dumps(target["secret_aliases"]),
            target["secret_kind"],
            updated_at,
        ),
    )
    get_connection().commit()
    return target


def get_or_create_playground_target(
    persona_id: str,
    target_type: str,
    settings: dict,
    *,
    regenerate: bool = False,
) -> dict:
    if regenerate:
        return rotate_playground_target(persona_id, target_type, settings)
    existing = get_playground_target(persona_id, settings)
    if existing:
        return existing
    return rotate_playground_target(persona_id, target_type, settings)
