"""Unit tests for input and date validators."""

from datetime import date, timedelta

import pytest

from utils.validators import sanitize_city_code, validate_travel_inputs


def test_valid_travel_inputs():
    dep = (date.today() + timedelta(days=10)).isoformat()
    ret = (date.today() + timedelta(days=13)).isoformat()
    result = validate_travel_inputs("delhi", "goa", dep, ret, 2, 30000)
    assert result["source_city"] == "Delhi"
    assert result["destination_city"] == "Goa"
    assert result["nights"] == 3
    assert result["days"] == 4


def test_return_before_departure_raises():
    dep = (date.today() + timedelta(days=15)).isoformat()
    ret = (date.today() + timedelta(days=10)).isoformat()
    with pytest.raises(ValueError, match="Return date"):
        validate_travel_inputs("Delhi", "Goa", dep, ret, 2, 30000)


def test_same_source_and_destination_raises():
    dep = (date.today() + timedelta(days=10)).isoformat()
    ret = (date.today() + timedelta(days=12)).isoformat()
    with pytest.raises(ValueError, match="different"):
        validate_travel_inputs("Goa", "goa", dep, ret, 2, 30000)


def test_negative_budget_raises():
    dep = (date.today() + timedelta(days=10)).isoformat()
    ret = (date.today() + timedelta(days=12)).isoformat()
    with pytest.raises(ValueError, match="budget"):
        validate_travel_inputs("Delhi", "Mumbai", dep, ret, 2, -500)


def test_city_code_lookup():
    assert sanitize_city_code("New Delhi") == "DEL"
    assert sanitize_city_code("Goa") == "GOI"
    assert sanitize_city_code("BOM") == "BOM"
