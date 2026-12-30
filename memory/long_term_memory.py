"""Long-term user preference and trip history memory backed by SQLite."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from memory.database import get_connection
from schemas.travel_models import TripPlanResult, UserPreferences


def ensure_user(
    user_id: str,
    name: str = "Traveller",
    db_path: Path | None = None,
) -> None:
    """Create the user row if it does not exist yet."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO users (user_id, name)
            VALUES (?, ?)
            ON CONFLICT(user_id) DO NOTHING
            """,
            (user_id, name),
        )


def save_user_preferences(
    prefs: UserPreferences,
    db_path: Path | None = None,
) -> UserPreferences:
    """Insert or update long-term preferences for a user."""
    ensure_user(prefs.user_id, prefs.name, db_path=db_path)
    interests_json = json.dumps(prefs.interests)
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE users SET name = ? WHERE user_id = ?",
            (prefs.name, prefs.user_id),
        )
        conn.execute(
            """
            INSERT INTO user_preferences (
                user_id,
                preferred_hotel_type,
                preferred_travel_style,
                preferred_flight_time,
                typical_travellers,
                interests_json,
                notes,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id) DO UPDATE SET
                preferred_hotel_type = excluded.preferred_hotel_type,
                preferred_travel_style = excluded.preferred_travel_style,
                preferred_flight_time = excluded.preferred_flight_time,
                typical_travellers = excluded.typical_travellers,
                interests_json = excluded.interests_json,
                notes = excluded.notes,
                updated_at = CURRENT_TIMESTAMP
            """,
            (
                prefs.user_id,
                prefs.preferred_hotel_type,
                prefs.preferred_travel_style,
                prefs.preferred_flight_time,
                prefs.typical_travellers,
                interests_json,
                prefs.notes,
            ),
        )
    return prefs


def get_user_preferences(
    user_id: str,
    db_path: Path | None = None,
) -> UserPreferences | None:
    """Fetch saved long-term preferences for a user, or None if not saved yet."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT u.user_id, u.name, p.preferred_hotel_type, p.preferred_travel_style,
                   p.preferred_flight_time, p.typical_travellers, p.interests_json, p.notes
            FROM users u
            JOIN user_preferences p ON u.user_id = p.user_id
            WHERE u.user_id = ?
            """,
            (user_id,),
        ).fetchone()
    if row is None:
        return None
    try:
        interests = json.loads(row["interests_json"])
    except json.JSONDecodeError:
        interests = ["Sightseeing", "Food"]
    return UserPreferences(
        user_id=row["user_id"],
        name=row["name"],
        preferred_hotel_type=row["preferred_hotel_type"],
        preferred_travel_style=row["preferred_travel_style"],
        preferred_flight_time=row["preferred_flight_time"],
        typical_travellers=int(row["typical_travellers"]),
        interests=interests,
        notes=row["notes"] or "",
    )


def summarize_preferences_for_agent(prefs: UserPreferences | None) -> list[str]:
    """Return human-readable preference hints applied during planning."""
    if prefs is None:
        return []
    hints = [
        f"Preferred hotel type: {prefs.preferred_hotel_type}",
        f"Preferred travel style: {prefs.preferred_travel_style}",
        f"Preferred flight time: {prefs.preferred_flight_time}",
        f"Typical travellers: {prefs.typical_travellers}",
    ]
    if prefs.interests:
        hints.append(f"Saved interests: {', '.join(prefs.interests)}")
    if prefs.notes:
        hints.append(f"Notes: {prefs.notes}")
    return hints


def save_trip(
    plan: TripPlanResult,
    db_path: Path | None = None,
) -> int:
    """Persist an approved or draft trip plan and its preferences into SQLite."""
    ensure_user(plan.request.user_id, db_path=db_path)
    plan_json = plan.model_dump_json()
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO trips (
                user_id, source_city, destination_city, departure_date, return_date,
                travellers, budget, estimated_total, currency, status, plan_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                plan.request.user_id,
                plan.request.source_city,
                plan.request.destination_city,
                plan.request.departure_date,
                plan.request.return_date,
                plan.request.travellers,
                plan.request.budget,
                plan.budget.total_estimated_cost,
                plan.request.currency,
                plan.status,
                plan_json,
            ),
        )
        trip_id = int(cursor.lastrowid)
        conn.execute(
            """
            INSERT INTO trip_preferences (
                trip_id, hotel_type, travel_style, flight_time_preference, interests_json
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                trip_id,
                plan.request.hotel_type,
                plan.request.travel_style,
                plan.request.flight_time_preference,
                json.dumps(plan.request.interests),
            ),
        )
    return trip_id


def list_trips(
    user_id: str = "default_user",
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Return saved trips for a user, newest first."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT trip_id, source_city, destination_city, departure_date, return_date,
                   travellers, budget, estimated_total, currency, status, plan_json, created_at
            FROM trips
            WHERE user_id = ?
            ORDER BY trip_id DESC
            """,
            (user_id,),
        ).fetchall()
    result: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        try:
            item["plan"] = json.loads(item.pop("plan_json"))
        except json.JSONDecodeError:
            item["plan"] = {}
        result.append(item)
    return result


def delete_trip(trip_id: int, db_path: Path | None = None) -> bool:
    """Delete a saved trip by ID."""
    with get_connection(db_path) as conn:
        cur = conn.execute("DELETE FROM trips WHERE trip_id = ?", (trip_id,))
        return cur.rowcount > 0
