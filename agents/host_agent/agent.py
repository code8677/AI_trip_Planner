"""Host Agent (Travel Orchestrator) coordinating Flight, Hotel, Activity, and Budget agents."""

from __future__ import annotations

import asyncio
import json
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from google.adk.agents import LlmAgent
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from a2a_layer.client import (
    create_remote_a2a_agent,
    get_remote_agent_statuses,
    invoke_remote_agent_json,
)
from agents.budget_agent.agent import create_budget_agent
from agents.mcp_helper import get_model_name
from mcp_server.budget_tools import calculate_budget as calc_budget_local
from memory.long_term_memory import (
    get_user_preferences,
    summarize_preferences_for_agent,
)
from memory.short_term_memory import ShortTermTripState
from schemas.travel_models import (
    ActivityItem,
    ActivitySearchResult,
    BudgetBreakdown,
    DayPlan,
    FlightOffer,
    FlightSearchResult,
    HotelOffer,
    HotelSearchResult,
    PlanningMetrics,
    TravelRequest,
    TripPlanResult,
)
from utils.config import MCP_SERVER_SCRIPT, get_settings
from utils.logger import get_logger
from utils.validators import parse_iso_date, validate_travel_inputs

logger = get_logger(__name__)

HOST_INSTRUCTION = """You are the Host Agent (Travel Orchestrator) for TripMate AI.
Coordinate the specialist agents to build an accurate, budget-aware, day-wise itinerary:
- flight_agent (remote A2A)
- hotel_agent (remote A2A)
- activity_agent (remote A2A)
- budget_agent (in-process sub-agent)

Rules:
1. NEVER invent flight prices, hotel prices, ratings, or real-time availability.
2. Always delegate cost calculations and optimization to budget_agent.
3. Preserve each agent's data_source ('AMADEUS_TEST', 'OPENSTREETMAP', or 'DEMO').
4. Ask the user for approval before treating any itinerary as finalized.
"""


def create_host_agent(use_remote_a2a: bool = True) -> LlmAgent:
    """Construct the Google ADK Host Agent wired with A2A sub-agents and Budget Agent."""
    settings = get_settings()
    sub_agents = []
    if use_remote_a2a:
        sub_agents.extend(
            [
                create_remote_a2a_agent(
                    name="flight_agent",
                    base_url=settings.flight_agent_url,
                    description="Searches and compares flights via Amadeus/DEMO MCP tools.",
                ),
                create_remote_a2a_agent(
                    name="hotel_agent",
                    base_url=settings.hotel_agent_url,
                    description="Searches and compares hotels via Amadeus/DEMO MCP tools.",
                ),
                create_remote_a2a_agent(
                    name="activity_agent",
                    base_url=settings.activity_agent_url,
                    description="Finds attractions and nearby places via OpenStreetMap/DEMO MCP tools.",
                ),
            ]
        )
    sub_agents.append(create_budget_agent(include_mcp=True))

    return LlmAgent(
        name="host_agent",
        model=get_model_name(),
        description="Main TripMate AI travel planning orchestrator.",
        instruction=HOST_INSTRUCTION,
        sub_agents=sub_agents,
    )


def _parse_mcp_tool_json(result: Any) -> dict[str, Any]:
    if getattr(result, "is_error", False):
        err_txt = result.content[0].text if result.content else "MCP tool error"
        raise RuntimeError(err_txt)
    if not result.content:
        return {}
    raw = result.content[0].text
    return json.loads(raw)


async def _call_mcp_tool(tool_name: str, arguments: dict[str, Any]) -> tuple[dict[str, Any], float]:
    """Call a single tool on the shared TripMate MCP server over stdio."""
    start = time.perf_counter()
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(MCP_SERVER_SCRIPT)],
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(tool_name, arguments)
            payload = _parse_mcp_tool_json(result)
    return payload, round(time.perf_counter() - start, 3)


def _build_day_wise_itinerary(
    request: TravelRequest,
    days: int,
    selected_flight: FlightOffer | None,
    selected_hotel: HotelOffer | None,
    activities: list[ActivityItem],
    nearby_places: list[ActivityItem],
) -> tuple[list[DayPlan], str]:
    """Build a balanced, realistic day-wise itinerary without overcrowding."""
    start_date: date = parse_iso_date(request.departure_date, "departure_date")
    buckets: dict[int, list[ActivityItem]] = {d: [] for d in range(1, days + 1)}

    for idx, act in enumerate(activities):
        target_day = act.suggested_day if 1 <= act.suggested_day <= days else (idx % days) + 1
        # Keep each day capped at 3 activities
        if len(buckets[target_day]) < 3:
            buckets[target_day].append(act)
        else:
            # Place into the least-filled day
            lightest = min(buckets.keys(), key=lambda d: len(buckets[d]))
            buckets[lightest].append(act)

    plans: list[DayPlan] = []
    for day_num in range(1, days + 1):
        current_date = (start_date + timedelta(days=day_num - 1)).isoformat()
        items: list[str] = []
        daily_cost = 0.0

        if day_num == 1:
            if selected_flight:
                items.append(
                    f"Depart {request.source_city} -> {request.destination_city} "
                    f"({selected_flight.airline}, {selected_flight.departure}-{selected_flight.arrival})"
                )
            else:
                items.append(
                    f"Travel from {request.source_city} to {request.destination_city}"
                )
            if selected_hotel:
                items.append(f"Check-in at {selected_hotel.name}")

        for act in buckets[day_num]:
            cost_label = (
                "Free"
                if act.estimated_cost == 0
                else f"Est. {act.currency} {act.estimated_cost:,.0f}/person"
            )
            items.append(f"{act.name} ({act.category}) — {cost_label}")
            daily_cost += act.estimated_cost * request.travellers

        if day_num == min(2, days) and nearby_places:
            spot = nearby_places[0]
            items.append(
                f"Dining stop: {spot.name} (Est. {spot.currency} {spot.estimated_cost:,.0f}/person)"
            )

        if day_num == days:
            if selected_hotel:
                items.append(f"Check-out from {selected_hotel.name}")
            items.append(f"Return journey to {request.source_city}")

        if day_num == 1:
            title = f"Arrival & Local Exploration in {request.destination_city}"
        elif day_num == days:
            title = "Final Sightseeing & Return Journey"
        else:
            cats = sorted({a.category for a in buckets[day_num]})
            title = " & ".join(cats[:2]) + " Day" if cats else f"Explore {request.destination_city}"

        plans.append(
            DayPlan(
                day=day_num,
                date=current_date,
                title=title,
                items=items,
                estimated_daily_cost=round(daily_cost, 2),
            )
        )

    summary = (
        f"{days}-day {request.travel_style.lower()} trip from {request.source_city} to "
        f"{request.destination_city} for {request.travellers} traveller(s)."
    )
    return plans, summary


def _safe_flight_result(data: dict[str, Any], req: TravelRequest) -> FlightSearchResult:
    try:
        return FlightSearchResult.model_validate(data)
    except Exception:
        return FlightSearchResult(
            source=req.source_city,
            destination=req.destination_city,
            departure_date=req.departure_date,
            return_date=req.return_date,
            travellers=req.travellers,
            offers=[],
            data_source="ERROR",
            error="Invalid flight agent response format.",
        )


def _safe_hotel_result(data: dict[str, Any], req: TravelRequest, nights: int) -> HotelSearchResult:
    try:
        return HotelSearchResult.model_validate(data)
    except Exception:
        return HotelSearchResult(
            city=req.destination_city,
            check_in=req.departure_date,
            check_out=req.return_date,
            guests=req.travellers,
            nights=nights,
            hotels=[],
            data_source="ERROR",
            error="Invalid hotel agent response format.",
        )


def _safe_activity_result(data: dict[str, Any], req: TravelRequest) -> ActivitySearchResult:
    try:
        return ActivitySearchResult.model_validate(data)
    except Exception:
        return ActivitySearchResult(
            city=req.destination_city,
            interests=req.interests,
            activities=[],
            nearby_places=[],
            data_source="ERROR",
            error="Invalid activity agent response format.",
        )


async def plan_trip_async(
    request: TravelRequest,
    allow_past_dates: bool = False,
    db_path: Path | None = None,
    prefer_a2a: bool = True,
    short_term_state: ShortTermTripState | None = None,
) -> TripPlanResult:
    """Run the full multi-agent travel planning workflow asynchronously."""
    total_start = time.perf_counter()
    warnings: list[str] = []
    api_failures: list[str] = []
    agent_durations: dict[str, float] = {}

    # STEP 2: Validate user inputs
    norm = validate_travel_inputs(
        source_city=request.source_city,
        destination_city=request.destination_city,
        departure_date=request.departure_date,
        return_date=request.return_date,
        travellers=request.travellers,
        budget=request.budget,
        allow_past=allow_past_dates,
    )
    req = request.model_copy(
        update={
            "source_city": norm["source_city"],
            "destination_city": norm["destination_city"],
            "departure_date": norm["departure_date"],
            "return_date": norm["return_date"],
            "travellers": norm["travellers"],
            "budget": norm["budget"],
        }
    )
    days = norm["days"]
    nights = norm["nights"]

    if short_term_state is not None:
        short_term_state.update_from_request(req.model_dump())
        short_term_state.record_event(
            "user",
            f"Plan a {days}-day trip from {req.source_city} to {req.destination_city} "
            f"for {req.travellers} traveller(s) with budget {req.currency} {req.budget:,.0f}.",
        )

    # STEP 3: Retrieve long-term preferences from SQLite
    saved_prefs = get_user_preferences(req.user_id, db_path=db_path)
    applied_prefs = summarize_preferences_for_agent(saved_prefs)
    if saved_prefs:
        # Apply saved defaults only where user didn't pick a narrower override
        if req.flight_time_preference == "Any" and saved_prefs.preferred_flight_time != "Any":
            req.flight_time_preference = saved_prefs.preferred_flight_time
        if not req.interests and saved_prefs.interests:
            req.interests = list(saved_prefs.interests)

    # Decide orchestration mode: live A2A+ADK+LLM (Gemini or Groq) vs local MCP stdio
    settings = get_settings()
    a2a_statuses = get_remote_agent_statuses() if (prefer_a2a and settings.has_llm_key) else {}
    all_a2a_online = bool(a2a_statuses) and all(s["online"] for s in a2a_statuses.values())
    orchestration_mode = "adk_a2a_mcp" if all_a2a_online else "mcp_stdio_local"

    if prefer_a2a and not settings.has_llm_key:
        warnings.append(
            "No LLM API key (GEMINI_API_KEY or GROQ_API_KEY) configured — running via local TripMate MCP server "
            "(deterministic orchestration). Add a key and start `python -m a2a_layer.server` "
            "for full ADK + LLM + A2A execution."
        )
    elif prefer_a2a and settings.has_llm_key and not all_a2a_online:
        warnings.append(
            f"Remote A2A agent servers are offline (active LLM provider: {settings.active_llm_provider}) — "
            "falling back to local TripMate MCP server. "
            "Start them with `python -m a2a_layer.server` to enable live A2A calls."
        )

    # STEP 4-6: Parallel dispatch to Flight, Hotel, and Activity specialists
    async def _run_flight() -> tuple[dict[str, Any], float]:
        if orchestration_mode == "adk_a2a_mcp":
            prompt = (
                f"Call search_flights with source_city='{req.source_city}', "
                f"destination_city='{req.destination_city}', departure_date='{req.departure_date}', "
                f"return_date='{req.return_date}', travellers={req.travellers}, "
                f"time_preference='{req.flight_time_preference}'. "
                "Copy the exact JSON object returned by the tool into your final reply."
            )
            return await invoke_remote_agent_json(
                "flight_agent", settings.flight_agent_url, prompt
            )
        return await _call_mcp_tool(
            "search_flights",
            {
                "source_city": req.source_city,
                "destination_city": req.destination_city,
                "departure_date": req.departure_date,
                "return_date": req.return_date,
                "travellers": req.travellers,
                "time_preference": req.flight_time_preference,
            },
        )

    async def _run_hotel() -> tuple[dict[str, Any], float]:
        if orchestration_mode == "adk_a2a_mcp":
            prompt = (
                f"Call search_hotels with city='{req.destination_city}', "
                f"check_in='{req.departure_date}', check_out='{req.return_date}', "
                f"guests={req.travellers}, hotel_type='{req.hotel_type}', "
                f"max_hotel_budget={round(req.budget * 0.45, 2)}. "
                "Copy the exact JSON object returned by the tool into your final reply."
            )
            return await invoke_remote_agent_json(
                "hotel_agent", settings.hotel_agent_url, prompt
            )
        return await _call_mcp_tool(
            "search_hotels",
            {
                "city": req.destination_city,
                "check_in": req.departure_date,
                "check_out": req.return_date,
                "guests": req.travellers,
                "hotel_type": req.hotel_type,
                "max_hotel_budget": round(req.budget * 0.45, 2),
            },
        )

    async def _run_activity() -> tuple[dict[str, Any], float]:
        if orchestration_mode == "adk_a2a_mcp":
            prompt = (
                f"Call search_attractions with city='{req.destination_city}', "
                f"interests={json.dumps(req.interests)}, days={days}, limit=8. "
                "Copy the exact JSON object returned by the tool into your final reply."
            )
            return await invoke_remote_agent_json(
                "activity_agent", settings.activity_agent_url, prompt
            )
        return await _call_mcp_tool(
            "search_attractions",
            {
                "city": req.destination_city,
                "interests": req.interests,
                "days": days,
                "limit": 8,
            },
        )

    f_raw, h_raw, a_raw = await asyncio.gather(
        _run_flight(),
        _run_hotel(),
        _run_activity(),
        return_exceptions=True,
    )

    # Parse specialist results safely; if a remote A2A call fails (e.g. free-tier LLM rate limit),
    # record the failure clearly and optionally fall back to the local MCP server so the trip still plans.
    if isinstance(f_raw, Exception):
        api_failures.append(f"flight_agent (A2A): {f_raw}")
        warnings.append(
            "Flight A2A agent hit an error/rate limit — fell back to local MCP server for flight results."
        )
        try:
            f_dict, f_time = await _call_mcp_tool(
                "search_flights",
                {
                    "source_city": req.source_city,
                    "destination_city": req.destination_city,
                    "departure_date": req.departure_date,
                    "return_date": req.return_date,
                    "travellers": req.travellers,
                    "time_preference": req.flight_time_preference,
                },
            )
            agent_durations["flight_agent"] = f_time
            flight_result = _safe_flight_result(f_dict, req)
        except Exception as fb_exc:
            api_failures.append(f"flight_agent (MCP fallback): {fb_exc}")
            flight_result = FlightSearchResult(
                source=req.source_city,
                destination=req.destination_city,
                departure_date=req.departure_date,
                return_date=req.return_date,
                travellers=req.travellers,
                data_source="ERROR",
                error=str(fb_exc),
            )
            agent_durations["flight_agent"] = 0.0
    else:
        f_dict, f_time = f_raw
        agent_durations["flight_agent"] = f_time
        flight_result = _safe_flight_result(f_dict, req)
        if flight_result.error:
            api_failures.append(f"flight_agent: {flight_result.error}")

    if isinstance(h_raw, Exception):
        api_failures.append(f"hotel_agent (A2A): {h_raw}")
        warnings.append(
            "Hotel A2A agent hit an error/rate limit — fell back to local MCP server for hotel results."
        )
        try:
            h_dict, h_time = await _call_mcp_tool(
                "search_hotels",
                {
                    "city": req.destination_city,
                    "check_in": req.departure_date,
                    "check_out": req.return_date,
                    "guests": req.travellers,
                    "hotel_type": req.hotel_type,
                    "max_hotel_budget": round(req.budget * 0.45, 2),
                },
            )
            agent_durations["hotel_agent"] = h_time
            hotel_result = _safe_hotel_result(h_dict, req, nights)
        except Exception as fb_exc:
            api_failures.append(f"hotel_agent (MCP fallback): {fb_exc}")
            hotel_result = HotelSearchResult(
                city=req.destination_city,
                check_in=req.departure_date,
                check_out=req.return_date,
                guests=req.travellers,
                nights=nights,
                data_source="ERROR",
                error=str(fb_exc),
            )
            agent_durations["hotel_agent"] = 0.0
    else:
        h_dict, h_time = h_raw
        agent_durations["hotel_agent"] = h_time
        hotel_result = _safe_hotel_result(h_dict, req, nights)
        if hotel_result.error:
            api_failures.append(f"hotel_agent: {hotel_result.error}")

    if isinstance(a_raw, Exception):
        api_failures.append(f"activity_agent (A2A): {a_raw}")
        warnings.append(
            "Activity A2A agent hit an error/rate limit — fell back to local MCP server for activity results."
        )
        try:
            a_dict, a_time = await _call_mcp_tool(
                "search_attractions",
                {
                    "city": req.destination_city,
                    "interests": req.interests,
                    "days": days,
                    "limit": 8,
                },
            )
            agent_durations["activity_agent"] = a_time
            activity_result = _safe_activity_result(a_dict, req)
        except Exception as fb_exc:
            api_failures.append(f"activity_agent (MCP fallback): {fb_exc}")
            activity_result = ActivitySearchResult(
                city=req.destination_city,
                interests=req.interests,
                data_source="ERROR",
                error=str(fb_exc),
            )
            agent_durations["activity_agent"] = 0.0
    else:
        a_dict, a_time = a_raw
        agent_durations["activity_agent"] = a_time
        activity_result = _safe_activity_result(a_dict, req)
        if activity_result.error:
            api_failures.append(f"activity_agent: {activity_result.error}")

    if not flight_result.offers:
        warnings.append("No flight options were returned for this route/dates.")
    if not hotel_result.hotels:
        warnings.append("No hotel options were returned for this destination/dates.")

    # STEP 7-9: Deterministic Budget Calculation & Optimization via MCP tool (max 2 attempts)
    opt_payload, budget_time = await _call_mcp_tool(
        "optimize_budget",
        {
            "user_budget": req.budget,
            "flights": [o.model_dump() for o in flight_result.offers],
            "hotels": [h.model_dump() for h in hotel_result.hotels],
            "activities": [a.model_dump() for a in activity_result.activities],
            "days": days,
            "nights": nights,
            "travellers": req.travellers,
            "travel_style": req.travel_style,
            "currency": req.currency,
            "max_attempts": 2,
        },
    )
    agent_durations["budget_agent"] = budget_time

    sel_flight = (
        FlightOffer.model_validate(opt_payload["selected_flight"])
        if opt_payload.get("selected_flight")
        else None
    )
    sel_hotel = (
        HotelOffer.model_validate(opt_payload["selected_hotel"])
        if opt_payload.get("selected_hotel")
        else None
    )
    selected_acts = [
        ActivityItem.model_validate(a) for a in opt_payload.get("selected_activities", [])
    ]
    budget = BudgetBreakdown.model_validate(opt_payload["budget"])

    if not budget.within_budget:
        warnings.append(
            f"Budget exceeded by {req.currency} {abs(budget.remaining_budget):,.0f} "
            f"after {budget.optimization_attempts} optimization attempt(s)."
        )

    # STEP 10: Generate balanced day-wise itinerary
    itinerary, summary = _build_day_wise_itinerary(
        request=req,
        days=days,
        selected_flight=sel_flight,
        selected_hotel=sel_hotel,
        activities=selected_acts,
        nearby_places=activity_result.nearby_places,
    )

    if short_term_state is not None:
        short_term_state.selected_flight = sel_flight.model_dump() if sel_flight else None
        short_term_state.selected_hotel = sel_hotel.model_dump() if sel_hotel else None
        short_term_state.selected_activities = [a.model_dump() for a in selected_acts]
        short_term_state.itinerary_status = "DRAFT"
        short_term_state.record_event("host_agent", summary)

    total_duration = round(time.perf_counter() - total_start, 3)
    metrics = PlanningMetrics(
        total_duration_seconds=total_duration,
        agent_durations_seconds=agent_durations,
        api_failures=api_failures,
        optimization_attempts=budget.optimization_attempts,
        budget_satisfied=budget.within_budget,
        data_sources={
            "flight_agent": flight_result.data_source,
            "hotel_agent": hotel_result.data_source,
            "activity_agent": activity_result.data_source,
        },
        orchestration_mode=orchestration_mode,
    )

    return TripPlanResult(
        status="DRAFT",
        request=req,
        applied_preferences=applied_prefs,
        flight_result=flight_result,
        hotel_result=hotel_result,
        activity_result=activity_result.model_copy(update={"activities": selected_acts}),
        selected_flight=sel_flight,
        selected_hotel=sel_hotel,
        budget=budget,
        itinerary=itinerary,
        itinerary_summary=summary,
        warnings=warnings,
        metrics=metrics,
    )


def plan_trip(
    request: TravelRequest,
    allow_past_dates: bool = False,
    db_path: Path | None = None,
    prefer_a2a: bool = True,
    short_term_state: ShortTermTripState | None = None,
) -> TripPlanResult:
    """Synchronous wrapper around `plan_trip_async` for Streamlit and scripts."""
    return asyncio.run(
        plan_trip_async(
            request=request,
            allow_past_dates=allow_past_dates,
            db_path=db_path,
            prefer_a2a=prefer_a2a,
            short_term_state=short_term_state,
        )
    )


def recalculate_plan(
    plan: TripPlanResult,
    new_budget: float | None = None,
    selected_flight_id: str | None = None,
    selected_hotel_id: str | None = None,
) -> TripPlanResult:
    """Recalculate budget and itinerary cleanly after Human-in-the-Loop edits."""
    req = plan.request.model_copy(
        update={"budget": float(new_budget) if new_budget is not None else plan.request.budget}
    )
    flight = plan.selected_flight
    if selected_flight_id:
        for opt in plan.flight_result.offers:
            if opt.id == selected_flight_id:
                flight = opt
                break

    hotel = plan.selected_hotel
    if selected_hotel_id:
        for opt in plan.hotel_result.hotels:
            if opt.id == selected_hotel_id:
                hotel = opt
                break

    nights = (
        parse_iso_date(req.return_date) - parse_iso_date(req.departure_date)
    ).days
    days = nights + 1
    act_total = sum(a.estimated_cost for a in plan.activity_result.activities) * req.travellers

    budget_dict = calc_budget_local(
        user_budget=req.budget,
        flight_cost=flight.total_price if flight else 0.0,
        hotel_cost=hotel.total_price if hotel else 0.0,
        activity_cost=act_total,
        days=days,
        nights=nights,
        travellers=req.travellers,
        travel_style=req.travel_style,
        currency=req.currency,
    )
    new_budget_obj = BudgetBreakdown.model_validate(budget_dict)
    itinerary, summary = _build_day_wise_itinerary(
        request=req,
        days=days,
        selected_flight=flight,
        selected_hotel=hotel,
        activities=plan.activity_result.activities,
        nearby_places=plan.activity_result.nearby_places,
    )
    return plan.model_copy(
        update={
            "status": "MODIFIED",
            "request": req,
            "selected_flight": flight,
            "selected_hotel": hotel,
            "budget": new_budget_obj,
            "itinerary": itinerary,
            "itinerary_summary": summary,
            "metrics": plan.metrics.model_copy(
                update={"budget_satisfied": new_budget_obj.within_budget}
            ),
        }
    )


root_agent = create_host_agent(use_remote_a2a=False)
