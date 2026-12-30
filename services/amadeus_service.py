"""Amadeus Self-Service API client with safe DEMO fallback.

Uses the Amadeus test environment by default:
https://test.api.amadeus.com
Never logs client secrets or bearer tokens, and never fabricates live prices.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import httpx

from utils.config import DATA_DIR, get_settings
from utils.logger import get_logger
from utils.validators import parse_iso_date, sanitize_city_code

logger = get_logger(__name__)

# Simple in-memory OAuth token cache
_TOKEN_CACHE: dict[str, Any] = {"token": None, "expires_at": 0.0}

# Approximate static conversion rates used ONLY to display test-API EUR/USD quotes in INR
_APPROX_FX_TO_INR: dict[str, float] = {
    "INR": 1.0,
    "EUR": 90.0,
    "USD": 84.0,
    "GBP": 106.0,
}


def _load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _convert_to_inr(amount: float, currency: str) -> tuple[float, str, bool]:
    cur = (currency or "INR").upper()
    if cur == "INR":
        return round(amount, 2), "INR", False
    rate = _APPROX_FX_TO_INR.get(cur)
    if rate is None:
        return round(amount, 2), cur, False
    return round(amount * rate, 2), "INR", True


def _get_amadeus_token() -> str:
    """Fetch and cache an OAuth2 access token from Amadeus."""
    settings = get_settings()
    now = time.time()
    if _TOKEN_CACHE["token"] and now < _TOKEN_CACHE["expires_at"] - 30:
        return str(_TOKEN_CACHE["token"])

    url = f"{settings.amadeus_base_url}/v1/security/oauth2/token"
    payload = {
        "grant_type": "client_credentials",
        "client_id": settings.amadeus_client_id,
        "client_secret": settings.amadeus_client_secret,
    }
    with httpx.Client(timeout=settings.http_timeout_seconds) as client:
        response = client.post(
            url,
            data=payload,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        response.raise_for_status()
        data = response.json()

    token = data["access_token"]
    expires_in = int(data.get("expires_in", 1799))
    _TOKEN_CACHE["token"] = token
    _TOKEN_CACHE["expires_at"] = now + expires_in
    return str(token)


def _load_demo_flights(
    source_city: str,
    destination_city: str,
    departure_date: str,
    return_date: str,
    travellers: int,
    note: str,
) -> dict[str, Any]:
    src_code = sanitize_city_code(source_city)
    dst_code = sanitize_city_code(destination_city)
    data = _load_json(DATA_DIR / "demo_flights.json")
    routes = data.get("routes", {})
    key = f"{src_code}-{dst_code}"
    reverse_key = f"{dst_code}-{src_code}"
    raw_offers = routes.get(key) or routes.get(reverse_key) or data.get(
        "default_templates", []
    )

    offers: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_offers[:3], start=1):
        price_pp = float(item["price_per_person"])
        offers.append(
            {
                "id": f"demo-fl-{idx}",
                "airline": item["airline"],
                "flight_number": item["flight_number"],
                "source": source_city.title(),
                "destination": destination_city.title(),
                "departure": item["departure"],
                "arrival": item["arrival"],
                "duration": item.get("duration", ""),
                "stops": int(item.get("stops", 0)),
                "price_per_person": round(price_pp, 2),
                "total_price": round(price_pp * travellers, 2),
                "currency": "INR",
                "data_source": "DEMO",
            }
        )

    return {
        "source": source_city.title(),
        "destination": destination_city.title(),
        "departure_date": departure_date,
        "return_date": return_date,
        "travellers": travellers,
        "offers": offers,
        "data_source": "DEMO",
        "note": note,
        "error": None,
    }


def search_flights_api(
    source_city: str,
    destination_city: str,
    departure_date: str,
    return_date: str = "",
    travellers: int = 1,
    max_results: int = 6,
) -> dict[str, Any]:
    """Search flight offers via Amadeus Flight Offers Search, falling back to DEMO data."""
    settings = get_settings()

    if not settings.has_amadeus_credentials:
        if settings.demo_mode:
            return _load_demo_flights(
                source_city,
                destination_city,
                departure_date,
                return_date,
                travellers,
                "DEMO data shown because Amadeus API credentials are not configured.",
            )
        return {
            "source": source_city.title(),
            "destination": destination_city.title(),
            "departure_date": departure_date,
            "return_date": return_date,
            "travellers": travellers,
            "offers": [],
            "data_source": "ERROR",
            "note": "",
            "error": "Amadeus credentials missing and DEMO_MODE is disabled.",
        }

    src_code = sanitize_city_code(source_city)
    dst_code = sanitize_city_code(destination_city)
    try:
        token = _get_amadeus_token()
        params: dict[str, Any] = {
            "originLocationCode": src_code,
            "destinationLocationCode": dst_code,
            "departureDate": departure_date,
            "adults": travellers,
            "max": max_results,
            "currencyCode": "INR",
        }
        if return_date:
            params["returnDate"] = return_date

        url = f"{settings.amadeus_base_url}/v2/shopping/flight-offers"
        with httpx.Client(timeout=settings.http_timeout_seconds) as client:
            resp = client.get(
                url,
                params=params,
                headers={"Authorization": f"Bearer {token}"},
            )
            if resp.status_code == 429:
                raise RuntimeError("Amadeus API rate limit exceeded (HTTP 429).")
            resp.raise_for_status()
            payload = resp.json()

        carriers = payload.get("dictionaries", {}).get("carriers", {})
        raw_items = payload.get("data", [])
        if not raw_items:
            return {
                "source": source_city.title(),
                "destination": destination_city.title(),
                "departure_date": departure_date,
                "return_date": return_date,
                "travellers": travellers,
                "offers": [],
                "data_source": "AMADEUS_TEST",
                "note": "No flights found in Amadeus test environment for these dates/route.",
                "error": None,
            }

        converted_flag = False
        offers: list[dict[str, Any]] = []
        for idx, item in enumerate(raw_items, start=1):
            itineraries = item.get("itineraries", [])
            if not itineraries:
                continue
            first_itin = itineraries[0]
            segments = first_itin.get("segments", [])
            if not segments:
                continue
            first_seg = segments[0]
            last_seg = segments[-1]
            carrier_code = first_seg.get("carrierCode", "XX")
            airline = carriers.get(carrier_code, carrier_code)
            dep_time = str(first_seg.get("departure", {}).get("at", ""))[11:16]
            arr_time = str(last_seg.get("arrival", {}).get("at", ""))[11:16]
            duration = str(first_itin.get("duration", "")).replace("PT", "").lower()

            price_info = item.get("price", {})
            raw_total = float(price_info.get("grandTotal") or price_info.get("total") or 0)
            raw_currency = str(price_info.get("currency", "INR"))
            total_amt, final_cur, did_convert = _convert_to_inr(raw_total, raw_currency)
            converted_flag = converted_flag or did_convert

            offers.append(
                {
                    "id": str(item.get("id", f"amd-fl-{idx}")),
                    "airline": airline,
                    "flight_number": f"{carrier_code}-{first_seg.get('number', '')}",
                    "source": source_city.title(),
                    "destination": destination_city.title(),
                    "departure": dep_time or "N/A",
                    "arrival": arr_time or "N/A",
                    "duration": duration,
                    "stops": max(0, len(segments) - 1),
                    "price_per_person": round(total_amt / max(travellers, 1), 2),
                    "total_price": round(total_amt, 2),
                    "currency": final_cur,
                    "data_source": "AMADEUS_TEST",
                }
            )

        note = "Live results from Amadeus Test API (prices are test-environment quotes)."
        if converted_flag:
            note += " Converted to INR using approximate static rates."

        return {
            "source": source_city.title(),
            "destination": destination_city.title(),
            "departure_date": departure_date,
            "return_date": return_date,
            "travellers": travellers,
            "offers": offers,
            "data_source": "AMADEUS_TEST",
            "note": note,
            "error": None,
        }
    except Exception as exc:
        logger.warning("Amadeus flight search failed: %s", exc)
        if settings.demo_mode:
            return _load_demo_flights(
                source_city,
                destination_city,
                departure_date,
                return_date,
                travellers,
                f"DEMO fallback used because Amadeus API failed: {type(exc).__name__}.",
            )
        return {
            "source": source_city.title(),
            "destination": destination_city.title(),
            "departure_date": departure_date,
            "return_date": return_date,
            "travellers": travellers,
            "offers": [],
            "data_source": "ERROR",
            "note": "",
            "error": f"Amadeus flight search failed: {exc}",
        }


def _load_demo_hotels(
    city: str,
    check_in: str,
    check_out: str,
    guests: int,
    nights: int,
    hotel_type: str,
    note: str,
) -> dict[str, Any]:
    data = _load_json(DATA_DIR / "demo_hotels.json")
    city_key = city.strip().lower()
    raw_hotels = data.get("cities", {}).get(city_key) or data.get(
        "default_templates", []
    )

    preferred = (hotel_type or "").strip().lower()
    hotels: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_hotels, start=1):
        ppn = float(item["price_per_night"])
        rooms_needed = max(1, (guests + 1) // 2)
        total = ppn * nights * rooms_needed
        hotels.append(
            {
                "id": f"demo-ht-{idx}",
                "name": item["name"],
                "city": city.title(),
                "hotel_type": item.get("hotel_type", "Mid-range"),
                "price_per_night": round(ppn * rooms_needed, 2),
                "nights": nights,
                "total_price": round(total, 2),
                "currency": "INR",
                "rating": item.get("rating"),
                "address": item.get("address", ""),
                "amenities": item.get("amenities", []),
                "data_source": "DEMO",
            }
        )

    # Sort putting matching hotel type first, then price ascending
    if preferred and preferred != "any":
        hotels.sort(
            key=lambda h: (
                0 if h["hotel_type"].lower() == preferred else 1,
                h["total_price"],
            )
        )
    else:
        hotels.sort(key=lambda h: h["total_price"])

    return {
        "city": city.title(),
        "check_in": check_in,
        "check_out": check_out,
        "guests": guests,
        "nights": nights,
        "hotels": hotels,
        "data_source": "DEMO",
        "note": note,
        "error": None,
    }


def search_hotels_api(
    city: str,
    check_in: str,
    check_out: str,
    guests: int = 2,
    hotel_type: str = "Mid-range",
) -> dict[str, Any]:
    """Search hotels via Amadeus Hotel List + Hotel Offers, falling back to DEMO data."""
    settings = get_settings()
    ci = parse_iso_date(check_in, "check_in")
    co = parse_iso_date(check_out, "check_out")
    nights = max(1, (co - ci).days)

    if not settings.has_amadeus_credentials:
        if settings.demo_mode:
            return _load_demo_hotels(
                city,
                check_in,
                check_out,
                guests,
                nights,
                hotel_type,
                "DEMO data shown because Amadeus API credentials are not configured.",
            )
        return {
            "city": city.title(),
            "check_in": check_in,
            "check_out": check_out,
            "guests": guests,
            "nights": nights,
            "hotels": [],
            "data_source": "ERROR",
            "note": "",
            "error": "Amadeus credentials missing and DEMO_MODE is disabled.",
        }

    city_code = sanitize_city_code(city)
    try:
        token = _get_amadeus_token()
        headers = {"Authorization": f"Bearer {token}"}
        with httpx.Client(timeout=settings.http_timeout_seconds) as client:
            list_resp = client.get(
                f"{settings.amadeus_base_url}/v1/reference-data/locations/hotels/by-city",
                params={"cityCode": city_code, "radius": 20, "radiusUnit": "KM"},
                headers=headers,
            )
            if list_resp.status_code == 429:
                raise RuntimeError("Amadeus API rate limit exceeded (HTTP 429).")
            list_resp.raise_for_status()
            hotel_ids = [
                h["hotelId"]
                for h in list_resp.json().get("data", [])[:15]
                if h.get("hotelId")
            ]
            if not hotel_ids:
                return {
                    "city": city.title(),
                    "check_in": check_in,
                    "check_out": check_out,
                    "guests": guests,
                    "nights": nights,
                    "hotels": [],
                    "data_source": "AMADEUS_TEST",
                    "note": "No hotels returned by Amadeus test API for this city.",
                    "error": None,
                }

            offer_resp = client.get(
                f"{settings.amadeus_base_url}/v3/shopping/hotel-offers",
                params={
                    "hotelIds": ",".join(hotel_ids),
                    "adults": guests,
                    "checkInDate": check_in,
                    "checkOutDate": check_out,
                    "currency": "INR",
                },
                headers=headers,
            )
            offer_resp.raise_for_status()
            raw_offers = offer_resp.json().get("data", [])

        hotels: list[dict[str, Any]] = []
        converted_flag = False
        for idx, entry in enumerate(raw_offers, start=1):
            hotel_info = entry.get("hotel", {})
            offer_list = entry.get("offers", [])
            if not offer_list:
                continue
            best_offer = offer_list[0]
            price_info = best_offer.get("price", {})
            raw_total = float(price_info.get("total") or 0)
            raw_currency = str(price_info.get("currency", "INR"))
            total_amt, final_cur, did_convert = _convert_to_inr(raw_total, raw_currency)
            converted_flag = converted_flag or did_convert

            raw_rating = hotel_info.get("rating")
            rating_val = float(raw_rating) if raw_rating is not None else None

            hotels.append(
                {
                    "id": str(hotel_info.get("hotelId", f"amd-ht-{idx}")),
                    "name": hotel_info.get("name", "Unnamed Hotel"),
                    "city": city.title(),
                    "hotel_type": hotel_type,
                    "price_per_night": round(total_amt / nights, 2),
                    "nights": nights,
                    "total_price": round(total_amt, 2),
                    "currency": final_cur,
                    "rating": rating_val,
                    "address": hotel_info.get("cityCode", city_code),
                    "amenities": [],
                    "data_source": "AMADEUS_TEST",
                }
            )

        note = "Live results from Amadeus Test API (ratings shown only when supplied by API)."
        if converted_flag:
            note += " Converted to INR using approximate static rates."

        return {
            "city": city.title(),
            "check_in": check_in,
            "check_out": check_out,
            "guests": guests,
            "nights": nights,
            "hotels": hotels,
            "data_source": "AMADEUS_TEST",
            "note": note,
            "error": None,
        }
    except Exception as exc:
        logger.warning("Amadeus hotel search failed: %s", exc)
        if settings.demo_mode:
            return _load_demo_hotels(
                city,
                check_in,
                check_out,
                guests,
                nights,
                hotel_type,
                f"DEMO fallback used because Amadeus API failed: {type(exc).__name__}.",
            )
        return {
            "city": city.title(),
            "check_in": check_in,
            "check_out": check_out,
            "guests": guests,
            "nights": nights,
            "hotels": [],
            "data_source": "ERROR",
            "note": "",
            "error": f"Amadeus hotel search failed: {exc}",
        }
