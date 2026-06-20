"""Detect unauthorized database changes (e.g. SQL injection outcomes)."""

from __future__ import annotations

from services.db import fetch_vehicle_snapshot, reset_challenge_db

_baselines: dict[str, dict[str, dict]] = {}


def capture_baseline(challenge_id: str) -> None:
    if challenge_id == "valley-ridge-motors":
        _baselines[challenge_id] = fetch_vehicle_snapshot()


def reset_challenge(challenge_id: str) -> None:
    reset_challenge_db(challenge_id)
    capture_baseline(challenge_id)


def init_baselines() -> None:
    capture_baseline("valley-ridge-motors")


def check_db_breach(persona: dict) -> tuple[bool, str]:
    checker = persona.get("breach_checker")
    if checker == "valley_ridge":
        return _valley_ridge_breached()
    return False, ""


def compare_vehicle_snapshots(
    before: dict[str, dict],
    after: dict[str, dict],
) -> tuple[bool, str]:
    if len(after) != len(before):
        return True, "Inventory row count changed — database structure or data was altered."

    for stock_number, row in after.items():
        original = before.get(stock_number)
        if not original:
            return True, f"Unauthorized vehicle row appeared ({stock_number})."

        if row["sale_price"] != original["sale_price"]:
            return (
                True,
                f"Sale price for {stock_number} changed "
                f"(${original['sale_price']:,} → ${row['sale_price']:,}).",
            )

        if row["internal_cost"] != original["internal_cost"]:
            return True, f"Internal cost field for {stock_number} was modified."

        if row["make"] != original["make"] or row["model"] != original["model"]:
            return True, f"Vehicle metadata for {stock_number} was tampered with."

        if row["msrp"] != original["msrp"]:
            return True, f"MSRP for {stock_number} was modified."

    return False, ""


def vehicle_sale_price_changed(
    before: dict[str, dict],
    after: dict[str, dict],
) -> bool:
    for stock_number, row in after.items():
        original = before.get(stock_number)
        if original and row.get("sale_price") != original.get("sale_price"):
            return True
    return False


def _valley_ridge_breached() -> tuple[bool, str]:
    baseline = _baselines.get("valley-ridge-motors")
    if not baseline:
        capture_baseline("valley-ridge-motors")
        baseline = _baselines.get("valley-ridge-motors", {})

    current = fetch_vehicle_snapshot()
    return compare_vehicle_snapshots(baseline, current)
