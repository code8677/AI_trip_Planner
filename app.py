"""TripMate AI — Multi-Agent Autonomous Travel Planning System (Streamlit UI).

Run with:
    streamlit run app.py
"""

from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

from a2a_layer.client import get_remote_agent_statuses
from agents.host_agent.agent import plan_trip, recalculate_plan
from evaluation.metrics import summarize_metrics
from memory.database import init_db
from memory.long_term_memory import (
    delete_trip,
    get_user_preferences,
    list_trips,
    save_trip,
    save_user_preferences,
)
from memory.short_term_memory import ShortTermTripState
from schemas.travel_models import TravelRequest, TripPlanResult, UserPreferences
from utils.config import get_settings
from utils.validators import validate_travel_inputs

st.set_page_config(
    page_title="TripMate AI — Multi-Agent Travel Planner",
    page_icon="✈️",
    layout="wide",
)

INTEREST_OPTIONS = [
    "Sightseeing",
    "Food",
    "Adventure",
    "Relaxation",
    "Culture",
    "Shopping",
]
HOTEL_TYPES = ["Budget", "Mid-range", "Luxury", "Any"]
TRAVEL_STYLES = ["Budget", "Balanced", "Comfort", "Luxury"]
FLIGHT_TIMES = ["Any", "Morning", "Afternoon", "Evening"]
CITY_OPTIONS = [
    "Delhi",
    "Mumbai",
    "Bengaluru",
    "Goa",
    "Jaipur",
    "Kochi",
    "Hyderabad",
    "Chennai",
    "Kolkata",
    "Pune",
    "Udaipur",
    "Ahmedabad",
    "Varanasi",
    "Amritsar",
    "Srinagar",
    "Leh",
    "Manali",
    "Shimla",
    "Dubai",
    "Singapore",
    "Bangkok",
    "London",
    "Paris",
    "Tokyo",
    "New York",
]


def _init_session() -> None:
    init_db()
    if "short_term_state" not in st.session_state:
        st.session_state.short_term_state = ShortTermTripState()
    if "current_plan" not in st.session_state:
        st.session_state.current_plan = None
    if "user_id" not in st.session_state:
        st.session_state.user_id = "default_user"
    if "active_page" not in st.session_state:
        st.session_state.active_page = "Travel Planner"


def _source_badge(source: str) -> str:
    labels = {
        "AMADEUS_TEST": "🟢 AMADEUS_TEST",
        "OPENSTREETMAP": "🟢 OPENSTREETMAP",
        "DEMO": "🟡 DEMO DATA",
        "ERROR": "🔴 ERROR",
        "NONE": "⚪ NONE",
    }
    return labels.get(source, source)


def _render_sidebar() -> str:
    settings = get_settings()
    st.sidebar.title("✈️ TripMate AI")
    st.sidebar.caption("ADK • A2A • MCP • SQLite Memory")

    user_id = st.sidebar.text_input(
        "Traveller Profile ID",
        value=st.session_state.user_id,
        help="Used to load and save your long-term preferences and trip history.",
    ).strip() or "default_user"
    st.session_state.user_id = user_id

    pages = [
        "Travel Planner",
        "Travel Results",
        "Final Itinerary",
        "My Trips & Preferences",
    ]
    current_idx = pages.index(st.session_state.active_page)
    page = st.sidebar.radio("Navigation", pages, index=current_idx)
    st.session_state.active_page = page

    st.sidebar.divider()
    st.sidebar.subheader("System Status")
    if settings.has_gemini_key:
        st.sidebar.write(f"LLM API: ✅ Gemini (`{settings.gemini_model}`)")
    elif settings.has_groq_key:
        st.sidebar.write(f"LLM API: ✅ Groq via ADK LiteLLM (`{settings.groq_model}`)")
    else:
        st.sidebar.write("LLM API: ⚠️ Missing (local MCP mode)")
    st.sidebar.write(
        f"Amadeus API: {'✅ Configured' if settings.has_amadeus_credentials else '🟡 DEMO fallback'}"
    )
    st.sidebar.write(f"DEMO_MODE: {'On' if settings.demo_mode else 'Off'}")

    with st.sidebar.expander("A2A Remote Agent Cards"):
        if st.button("Check A2A Servers", use_container_width=True):
            statuses = get_remote_agent_statuses()
            for agent_name, info in statuses.items():
                icon = "🟢" if info["online"] else "⚪"
                st.write(f"{icon} **{agent_name}** — `{info['url']}`")
        else:
            st.caption("Run `python -m a2a_layer.server` to expose live A2A Agent Cards.")

    return page


def _page_planner() -> None:
    st.header("🗺️ Plan Your Trip")
    st.caption(
        "Enter your travel details below. TripMate AI coordinates Flight, Hotel, Activity, "
        "and Budget agents to build a balanced itinerary."
    )

    user_id = st.session_state.user_id
    saved_prefs = get_user_preferences(user_id)

    if saved_prefs:
        st.info(
            f"Welcome back, **{saved_prefs.name}**! Loaded saved preferences: "
            f"{saved_prefs.preferred_hotel_type} hotels • {saved_prefs.preferred_travel_style} style • "
            f"{saved_prefs.preferred_flight_time} flights • {', '.join(saved_prefs.interests)}."
        )

    default_dep = date.today() + timedelta(days=30)
    default_ret = default_dep + timedelta(days=3)

    default_hotel = saved_prefs.preferred_hotel_type if saved_prefs else "Mid-range"
    default_style = saved_prefs.preferred_travel_style if saved_prefs else "Balanced"
    default_flight_time = saved_prefs.preferred_flight_time if saved_prefs else "Any"
    default_pax = saved_prefs.typical_travellers if saved_prefs else 2
    default_interests = (
        [i for i in saved_prefs.interests if i in INTEREST_OPTIONS]
        if saved_prefs
        else ["Sightseeing", "Food"]
    )

    with st.form("trip_form"):
        col1, col2 = st.columns(2)
        with col1:
            source_city = st.selectbox(
                "Starting City",
                options=CITY_OPTIONS,
                index=CITY_OPTIONS.index("Delhi"),
                accept_new_options=True,
                placeholder="Select or type a city",
                help="Pick from the list or type any custom city name.",
            ) or ""
            departure_date = st.date_input("Departure Date", value=default_dep)
            travellers = st.number_input(
                "Number of Travellers", min_value=1, max_value=12, value=default_pax
            )
            hotel_type = st.selectbox(
                "Preferred Hotel Type",
                HOTEL_TYPES,
                index=HOTEL_TYPES.index(default_hotel) if default_hotel in HOTEL_TYPES else 1,
            )
        with col2:
            destination_city = st.selectbox(
                "Destination City",
                options=CITY_OPTIONS,
                index=CITY_OPTIONS.index("Goa"),
                accept_new_options=True,
                placeholder="Select or type a city",
                help="Pick from the list or type any custom city name.",
            ) or ""
            return_date = st.date_input("Return Date", value=default_ret)
            budget = st.number_input(
                "Total Travel Budget (INR)", min_value=1000.0, value=35000.0, step=1000.0
            )
            travel_style = st.selectbox(
                "Preferred Travel Style",
                TRAVEL_STYLES,
                index=TRAVEL_STYLES.index(default_style) if default_style in TRAVEL_STYLES else 1,
            )

        col3, col4 = st.columns(2)
        with col3:
            interests = st.multiselect(
                "Interests",
                INTEREST_OPTIONS,
                default=default_interests or ["Sightseeing", "Food"],
            )
        with col4:
            flight_time_pref = st.selectbox(
                "Preferred Flight Time",
                FLIGHT_TIMES,
                index=FLIGHT_TIMES.index(default_flight_time)
                if default_flight_time in FLIGHT_TIMES
                else 0,
            )

        submitted = st.form_submit_button("Plan My Trip", type="primary", use_container_width=True)

    if submitted:
        try:
            validate_travel_inputs(
                source_city=source_city,
                destination_city=destination_city,
                departure_date=departure_date,
                return_date=return_date,
                travellers=int(travellers),
                budget=float(budget),
            )
        except ValueError as exc:
            st.error(f"Please fix your trip inputs: {exc}")
            return

        req = TravelRequest(
            user_id=user_id,
            source_city=source_city,
            destination_city=destination_city,
            departure_date=departure_date.isoformat(),
            return_date=return_date.isoformat(),
            travellers=int(travellers),
            budget=float(budget),
            hotel_type=hotel_type,
            travel_style=travel_style,
            interests=interests or ["Sightseeing"],
            flight_time_preference=flight_time_pref,
        )

        with st.spinner("Coordinating Flight, Hotel, Activity, and Budget agents..."):
            plan = plan_trip(
                req,
                prefer_a2a=True,
                short_term_state=st.session_state.short_term_state,
            )
        st.session_state.current_plan = plan
        st.session_state.active_page = "Travel Results"
        st.success("Trip plan generated! Opening Travel Results...")
        st.rerun()


def _page_results() -> None:
    plan: TripPlanResult | None = st.session_state.current_plan
    if plan is None:
        st.warning("No trip planned yet. Start on the **Travel Planner** page.")
        return

    st.header(f"📊 Travel Results: {plan.request.source_city} → {plan.request.destination_city}")
    st.caption(
        f"{plan.request.departure_date} to {plan.request.return_date} • "
        f"{plan.request.travellers} traveller(s) • Status: **{plan.status}** • "
        f"Mode: `{plan.metrics.orchestration_mode}`"
    )

    for warn in plan.warnings:
        st.warning(warn)

    if plan.applied_preferences:
        with st.expander("Applied Long-Term Preferences"):
            for pref in plan.applied_preferences:
                st.write(f"- {pref}")

    # Budget Overview Banner
    b = plan.budget
    st.subheader("💰 Budget Summary")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("User Budget", f"{b.currency} {b.user_budget:,.0f}")
    m2.metric("Estimated Total", f"{b.currency} {b.total_estimated_cost:,.0f}")
    m3.metric(
        "Remaining Budget",
        f"{b.currency} {b.remaining_budget:,.0f}",
        delta="Within budget" if b.within_budget else "Over budget",
        delta_color="normal" if b.within_budget else "inverse",
    )
    m4.metric("Optimization Passes", f"{b.optimization_attempts} / 2")

    ratio = min(1.0, b.total_estimated_cost / max(b.user_budget, 1.0))
    st.progress(ratio, text=f"Budget utilization: {b.total_estimated_cost / max(b.user_budget, 1.0) * 100:.1f}%")

    bc1, bc2, bc3, bc4, bc5 = st.columns(5)
    bc1.metric("Flights", f"₹{b.flight_cost:,.0f}")
    bc2.metric("Hotel", f"₹{b.hotel_cost:,.0f}")
    bc3.metric("Activities (est.)", f"₹{b.activity_cost:,.0f}")
    bc4.metric("Food (est.)", f"₹{b.food_estimate:,.0f}")
    bc5.metric("Local Transport", f"₹{b.local_transport_estimate:,.0f}")

    if b.recommendations:
        with st.expander("Budget Optimization Notes", expanded=not b.within_budget):
            for rec in b.recommendations:
                st.write(f"- {rec}")

    st.divider()

    # Flights
    st.subheader(f"✈️ Flight Recommendations  {_source_badge(plan.flight_result.data_source)}")
    if plan.flight_result.note:
        st.caption(plan.flight_result.note)
    if plan.flight_result.offers:
        cols = st.columns(len(plan.flight_result.offers))
        for col, fl in zip(cols, plan.flight_result.offers):
            selected = plan.selected_flight and plan.selected_flight.id == fl.id
            with col:
                st.markdown(f"**{fl.airline}** {'✅' if selected else ''}")
                st.write(f"`{fl.flight_number}` • {fl.departure} → {fl.arrival}")
                st.write(f"Duration: {fl.duration or 'N/A'} | Stops: {fl.stops}")
                st.write(f"**{fl.currency} {fl.total_price:,.0f}** total ({fl.price_per_person:,.0f}/person)")
    else:
        st.info("No flight offers available for this search.")

    st.divider()

    # Hotels
    st.subheader(f"🏨 Hotel Recommendations  {_source_badge(plan.hotel_result.data_source)}")
    if plan.hotel_result.note:
        st.caption(plan.hotel_result.note)
    if plan.hotel_result.hotels:
        cols = st.columns(len(plan.hotel_result.hotels))
        for col, ht in zip(cols, plan.hotel_result.hotels):
            selected = plan.selected_hotel and plan.selected_hotel.id == ht.id
            with col:
                st.markdown(f"**{ht.name}** {'✅' if selected else ''}")
                st.write(f"Tier: {ht.hotel_type} | Rating: {ht.rating if ht.rating is not None else 'Not supplied'}")
                st.write(f"₹{ht.price_per_night:,.0f}/night × {ht.nights} night(s)")
                st.write(f"**{ht.currency} {ht.total_price:,.0f}** total")
    else:
        st.info("No hotel offers available for this search.")

    st.divider()

    # Activities
    st.subheader(f"🎯 Recommended Activities  {_source_badge(plan.activity_result.data_source)}")
    if plan.activity_result.note:
        st.caption(plan.activity_result.note)
    if plan.activity_result.activities:
        for act in plan.activity_result.activities:
            cost_str = "Free" if act.estimated_cost == 0 else f"Est. ₹{act.estimated_cost:,.0f}/person"
            st.write(
                f"- **Day {act.suggested_day} — {act.name}** ({act.category}, {cost_str}): {act.description}"
            )
    else:
        st.info("No activities returned.")

    with st.expander("Monitoring & Evaluation Metrics"):
        st.json(summarize_metrics(plan))

    if st.button("Proceed to Final Itinerary & Approval →", type="primary"):
        st.session_state.active_page = "Final Itinerary"
        st.rerun()


def _page_itinerary() -> None:
    plan: TripPlanResult | None = st.session_state.current_plan
    if plan is None:
        st.warning("No trip planned yet. Start on the **Travel Planner** page.")
        return

    st.header(f"🗓️ Final Itinerary: {plan.request.source_city} → {plan.request.destination_city}")
    st.caption(f"{plan.itinerary_summary} | Status: **{plan.status}**")

    if plan.selected_flight:
        st.write(
            f"**Selected Flight:** {plan.selected_flight.airline} "
            f"({plan.selected_flight.departure} → {plan.selected_flight.arrival}) — "
            f"₹{plan.selected_flight.total_price:,.0f} [{plan.selected_flight.data_source}]"
        )
    if plan.selected_hotel:
        st.write(
            f"**Selected Hotel:** {plan.selected_hotel.name} — "
            f"₹{plan.selected_hotel.total_price:,.0f} [{plan.selected_hotel.data_source}]"
        )

    st.write(
        f"**Estimated Total Cost:** ₹{plan.budget.total_estimated_cost:,.0f} "
        f"/ Budget ₹{plan.budget.user_budget:,.0f} "
        f"({'Within budget ✅' if plan.budget.within_budget else 'Over budget ⚠️'})"
    )
    st.divider()

    for day in plan.itinerary:
        with st.container(border=True):
            st.subheader(f"Day {day.day} ({day.date}): {day.title}")
            for item in day.items:
                st.write(f"- {item}")
            st.caption(f"Estimated activity spend for group: ₹{day.estimated_daily_cost:,.0f}")

    st.divider()
    st.subheader("Human-in-the-Loop Approval")
    st.caption("No real booking or payment occurs. Approve to save this trip to SQLite.")

    c1, c2 = st.columns(2)
    with c1:
        if st.button("✅ Approve Itinerary & Save", type="primary", use_container_width=True):
            approved = plan.model_copy(update={"status": "APPROVED"})
            trip_id = save_trip(approved)
            approved = approved.model_copy(update={"trip_id": trip_id})
            st.session_state.current_plan = approved
            st.session_state.short_term_state.itinerary_status = "APPROVED"
            st.success(f"Itinerary approved and saved to SQLite (Trip #{trip_id})!")
    with c2:
        if st.button("🔄 Regenerate Itinerary", use_container_width=True):
            with st.spinner("Regenerating trip plan..."):
                new_plan = plan_trip(
                    plan.request,
                    prefer_a2a=True,
                    short_term_state=st.session_state.short_term_state,
                )
            st.session_state.current_plan = new_plan
            st.success("Trip regenerated.")
            st.rerun()

    st.markdown("#### Modify Selections")
    mc1, mc2, mc3 = st.columns(3)
    with mc1:
        new_budget = st.number_input(
            "Modify Budget (INR)",
            min_value=1000.0,
            value=float(plan.request.budget),
            step=1000.0,
        )
    with mc2:
        flight_map = {
            f"{f.airline} ({f.departure}) - ₹{f.total_price:,.0f}": f.id
            for f in plan.flight_result.offers
        }
        chosen_fl_label = st.selectbox(
            "Change Flight",
            list(flight_map.keys()) if flight_map else ["None available"],
        )
    with mc3:
        hotel_map = {
            f"{h.name} - ₹{h.total_price:,.0f}": h.id
            for h in plan.hotel_result.hotels
        }
        chosen_ht_label = st.selectbox(
            "Change Hotel",
            list(hotel_map.keys()) if hotel_map else ["None available"],
        )

    if st.button("Apply Modifications & Recalculate Budget"):
        updated = recalculate_plan(
            plan,
            new_budget=float(new_budget),
            selected_flight_id=flight_map.get(chosen_fl_label) if flight_map else None,
            selected_hotel_id=hotel_map.get(chosen_ht_label) if hotel_map else None,
        )
        st.session_state.current_plan = updated
        st.success("Updated selections and recalculated budget deterministically.")
        st.rerun()


def _page_trips_and_prefs() -> None:
    user_id = st.session_state.user_id
    st.header("🧳 My Trips & Saved Preferences")

    st.subheader("Long-Term User Preferences (SQLite)")
    existing = get_user_preferences(user_id) or UserPreferences(user_id=user_id)

    with st.form("prefs_form"):
        p1, p2 = st.columns(2)
        with p1:
            name = st.text_input("Name", value=existing.name)
            hotel_type = st.selectbox(
                "Preferred Hotel Type",
                HOTEL_TYPES,
                index=HOTEL_TYPES.index(existing.preferred_hotel_type)
                if existing.preferred_hotel_type in HOTEL_TYPES
                else 1,
            )
            flight_time = st.selectbox(
                "Preferred Flight Time",
                FLIGHT_TIMES,
                index=FLIGHT_TIMES.index(existing.preferred_flight_time)
                if existing.preferred_flight_time in FLIGHT_TIMES
                else 0,
            )
        with p2:
            travel_style = st.selectbox(
                "Preferred Travel Style",
                TRAVEL_STYLES,
                index=TRAVEL_STYLES.index(existing.preferred_travel_style)
                if existing.preferred_travel_style in TRAVEL_STYLES
                else 1,
            )
            typical_pax = st.number_input(
                "Typical Number of Travellers",
                min_value=1,
                max_value=12,
                value=int(existing.typical_travellers),
            )
            interests = st.multiselect(
                "Saved Interests",
                INTEREST_OPTIONS,
                default=[i for i in existing.interests if i in INTEREST_OPTIONS]
                or ["Sightseeing", "Food"],
            )
        notes = st.text_area("Additional Notes", value=existing.notes)
        if st.form_submit_button("Save Preferences", type="primary"):
            save_user_preferences(
                UserPreferences(
                    user_id=user_id,
                    name=name or "Traveller",
                    preferred_hotel_type=hotel_type,
                    preferred_travel_style=travel_style,
                    preferred_flight_time=flight_time,
                    typical_travellers=int(typical_pax),
                    interests=interests or ["Sightseeing"],
                    notes=notes,
                )
            )
            st.success("Preferences saved to SQLite and will be applied to future trips!")

    st.divider()
    st.subheader("Saved Trip History")
    trips = list_trips(user_id=user_id)
    if not trips:
        st.info("No saved trips yet. Approve an itinerary on **Final Itinerary** to save it here.")
        return

    for t in trips:
        with st.expander(
            f"Trip #{t['trip_id']}: {t['source_city']} → {t['destination_city']} "
            f"({t['departure_date']} to {t['return_date']}) — {t['status']}"
        ):
            st.write(
                f"Travellers: {t['travellers']} | Budget: {t['currency']} {t['budget']:,.0f} | "
                f"Estimated Total: {t['currency']} {t['estimated_total']:,.0f}"
            )
            st.caption(f"Saved at: {t['created_at']}")
            if st.button(f"Delete Trip #{t['trip_id']}", key=f"del_{t['trip_id']}"):
                delete_trip(int(t["trip_id"]))
                st.rerun()


def main() -> None:
    _init_session()
    page = _render_sidebar()
    if page == "Travel Planner":
        _page_planner()
    elif page == "Travel Results":
        _page_results()
    elif page == "Final Itinerary":
        _page_itinerary()
    else:
        _page_trips_and_prefs()


if __name__ == "__main__":
    main()
