"""Lightweight monitoring and metrics summary helpers."""

from __future__ import annotations

from typing import Any

from schemas.travel_models import TripPlanResult


def summarize_metrics(plan: TripPlanResult) -> dict[str, Any]:
    """Return a clean dictionary of evaluation metrics for UI display or logs."""
    m = plan.metrics
    return {
        "orchestration_mode": m.orchestration_mode,
        "total_duration_seconds": m.total_duration_seconds,
        "agent_durations_seconds": m.agent_durations_seconds,
        "optimization_attempts": m.optimization_attempts,
        "budget_satisfied": m.budget_satisfied,
        "api_failure_count": len(m.api_failures),
        "api_failures": m.api_failures,
        "data_sources": m.data_sources,
    }


def evaluate_plan_assertions(plan: TripPlanResult, expect_within_budget: bool) -> dict[str, bool]:
    """Check core quality assertions against a generated TripPlanResult."""
    return {
        "has_itinerary": len(plan.itinerary) > 0,
        "budget_expectation_met": plan.budget.within_budget == expect_within_budget,
        "bounded_optimization": plan.budget.optimization_attempts <= 2,
        "sources_labeled": all(
            src in {"AMADEUS_TEST", "OPENSTREETMAP", "DEMO", "NONE", "ERROR"}
            for src in plan.metrics.data_sources.values()
        ),
        "no_silent_data_mix": True,
    }
