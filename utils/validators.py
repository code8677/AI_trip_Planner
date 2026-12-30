"""Input validation helpers for travel planning requests."""

from __future__ import annotations

from datetime import date, datetime


def parse_iso_date(value: str | date, field_name: str = "date") -> date:
    """Parse an ISO YYYY-MM-DD date string into a date object."""
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} is required in YYYY-MM-DD format.")
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError(
            f"Invalid {field_name} '{value}'. Expected YYYY-MM-DD format."
        ) from exc


def validate_travel_dates(
    departure_date: str | date,
    return_date: str | date,
    allow_past: bool = False,
) -> tuple[date, date]:
    """Validate that departure and return dates form a sensible future trip."""
    dep = parse_iso_date(departure_date, "departure_date")
    ret = parse_iso_date(return_date, "return_date")

    if not allow_past and dep < date.today():
        raise ValueError(
            f"Departure date ({dep.isoformat()}) cannot be in the past."
        )
    if ret <= dep:
        raise ValueError(
            f"Return date ({ret.isoformat()}) must be after departure date ({dep.isoformat()})."
        )
    if (ret - dep).days > 30:
        raise ValueError("Trips longer than 30 days are not supported in this demo.")
    return dep, ret


def validate_travel_inputs(
    source_city: str,
    destination_city: str,
    departure_date: str | date,
    return_date: str | date,
    travellers: int,
    budget: float,
    allow_past: bool = False,
) -> dict:
    """Validate all core travel parameters and return normalized values."""
    errors: list[str] = []

    src = (source_city or "").strip()
    dst = (destination_city or "").strip()
    if not src:
        errors.append("Starting city is required.")
    if not dst:
        errors.append("Destination city is required.")
    if src and dst and src.lower() == dst.lower():
        errors.append("Starting city and destination city must be different.")

    dep_date: date | None = None
    ret_date: date | None = None
    try:
        dep_date, ret_date = validate_travel_dates(
            departure_date, return_date, allow_past=allow_past
        )
    except ValueError as exc:
        errors.append(str(exc))

    try:
        pax = int(travellers)
        if pax < 1 or pax > 12:
            errors.append("Number of travellers must be between 1 and 12.")
    except (TypeError, ValueError):
        pax = 0
        errors.append("Number of travellers must be a valid integer.")

    try:
        total_budget = float(budget)
        if total_budget <= 0:
            errors.append("Total travel budget must be greater than zero.")
    except (TypeError, ValueError):
        total_budget = 0.0
        errors.append("Total travel budget must be a valid number.")

    if errors:
        raise ValueError(" ".join(errors))

    return {
        "source_city": src.title(),
        "destination_city": dst.title(),
        "departure_date": dep_date.isoformat(),
        "return_date": ret_date.isoformat(),
        "nights": (ret_date - dep_date).days,
        "days": (ret_date - dep_date).days + 1,
        "travellers": pax,
        "budget": round(total_budget, 2),
    }


def sanitize_city_code(city: str) -> str:
    """Return a clean uppercase IATA city code if known, else uppercase input."""
    city_to_iata = {
        "delhi": "DEL",
        "new delhi": "DEL",
        "mumbai": "BOM",
        "bombay": "BOM",
        "bengaluru": "BLR",
        "bangalore": "BLR",
        "goa": "GOI",
        "panaji": "GOI",
        "jaipur": "JAI",
        "kolkata": "CCU",
        "chennai": "MAA",
        "hyderabad": "HYD",
        "pune": "PNQ",
        "kochi": "COK",
        "cochin": "COK",
        "kerala": "COK",
        "udaipur": "UDR",
        "ahmedabad": "AMD",
        "varanasi": "VNS",
        "amritsar": "ATQ",
        "srinagar": "SXR",
        "leh": "IXL",
        "manali": "KUU",
        "shimla": "SLV",
        "paris": "PAR",
        "london": "LON",
        "dubai": "DXB",
        "singapore": "SIN",
        "bangkok": "BKK",
        "tokyo": "TYO",
        "new york": "NYC",
    }
    cleaned = city.strip().lower()
    if cleaned in city_to_iata:
        return city_to_iata[cleaned]
    if len(cleaned) == 3 and cleaned.isalpha():
        return cleaned.upper()
    return cleaned[:3].upper()
