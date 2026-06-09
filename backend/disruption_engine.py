import json
import os
from datetime import datetime
from typing import Any

import httpx


def _dt(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _fmt(minutes: int) -> str:
    hours, mins = divmod(max(minutes, 0), 60)
    if hours:
        return f"{hours}h {mins}m"
    return f"{mins}m"


def _minimum_connection_minutes(route_type: str, scenario: dict[str, Any]) -> int:
    return scenario["minimum_connection_minutes"].get(route_type, 60)


def _cabin_rank(cabin: str, scenario: dict[str, Any]) -> int:
    return scenario["cabin_rank"].get(cabin, 0)


def _highest_available_cabin(flight: dict[str, Any], booked_cabin: str, allow_downgrade: bool, scenario: dict[str, Any]) -> str | None:
    cabins = flight.get("available_cabins", {})
    ranked = sorted(cabins.items(), key=lambda item: _cabin_rank(item[0], scenario), reverse=True)
    booked_rank = _cabin_rank(booked_cabin, scenario)

    for cabin, seats in ranked:
        if seats <= 0:
            continue
        rank = _cabin_rank(cabin, scenario)
        if rank >= booked_rank:
            return cabin

    if allow_downgrade:
        for cabin, seats in ranked:
            if seats > 0:
                return cabin
    return None


def _build_candidate(passenger: dict[str, Any], inbound: dict[str, Any], protected_outbound: dict[str, Any], candidate: dict[str, Any], scenario: dict[str, Any]) -> dict[str, Any] | None:
    reasons: list[str] = []
    constraints: list[str] = []
    score = 1000
    mct = _minimum_connection_minutes(candidate["route_type"], scenario)
    baggage_buffer = scenario["disruption"].get("baggage_delay_minutes", 0)
    earliest_departure = _dt(inbound["estimated_arrival"]).timestamp() + ((mct + baggage_buffer) * 60)

    if _dt(candidate["scheduled_departure"]).timestamp() < earliest_departure:
        return None

    assigned_cabin = _highest_available_cabin(
        candidate,
        passenger["booked_cabin"],
        passenger["allow_cabin_downgrade"],
        scenario,
    )
    if not assigned_cabin:
        return None

    if passenger["special_service"] not in candidate.get("supports_special_services", []):
        return None

    if passenger["bags_checked_to_final"] and passenger["baggage_count"] > 0 and not candidate.get("baggage_interline_supported", False):
        return None

    departure_delay = int((_dt(candidate["scheduled_departure"]) - _dt(protected_outbound["scheduled_departure"])).total_seconds() // 60)
    arrival_delay = int((_dt(candidate["scheduled_arrival"]) - _dt(protected_outbound["scheduled_arrival"])).total_seconds() // 60)
    connection_buffer = int((_dt(candidate["scheduled_departure"]) - _dt(inbound["estimated_arrival"])).total_seconds() // 60) - mct

    score -= departure_delay
    score -= arrival_delay
    score += min(connection_buffer, 180)
    score += passenger["priority_score"] // 2
    score += candidate["available_cabins"].get(assigned_cabin, 0) * 5

    reasons.append(f"Departure is {_fmt(departure_delay)} later than the protected outbound.")
    reasons.append(f"Arrival is {_fmt(arrival_delay)} later than the original itinerary.")
    reasons.append(f"Legal connection buffer after minimum connect time is {_fmt(connection_buffer)}.")

    if assigned_cabin == passenger["booked_cabin"]:
        score += 60
        reasons.append(f"Cabin preserved in {assigned_cabin.replace('_', ' ')}.")
    else:
        score -= 90
        constraints.append(f"Cabin downgrade from {passenger['booked_cabin']} to {assigned_cabin}.")

    if candidate["is_partner"]:
        score -= 20
        reasons.append(f"Partner airline option via {candidate['carrier']}.")
    else:
        score += 15
        reasons.append("Mainline same-carrier protection available.")

    if passenger["preferred_airline_only"] and candidate["is_partner"]:
        return None

    if passenger["medical_condition"] != "None":
        score += 35
        reasons.append(f"Medical need considered: {passenger['medical_condition']}.")

    if passenger["special_service"] != "None":
        score += 40
        reasons.append(f"Special service supported: {passenger['special_service']}.")

    if passenger["bags_checked_to_final"]:
        reasons.append(
            "Checked baggage can be through-tagged."
            if candidate["baggage_interline_supported"]
            else "Baggage requires manual reclaim and re-check."
        )

    baggage_status = "Protected"
    if passenger["bags_checked_to_final"] and candidate["is_partner"]:
        baggage_status = "Interline transfer required"
    if passenger["bags_checked_to_final"] and baggage_buffer > 20 and departure_delay < 120:
        baggage_status = "Tight transfer watch"
        score -= 25
        constraints.append("Baggage sortation is tight because the hub belt delay is elevated.")

    return {
        "flight_id": candidate["flight_id"],
        "carrier": candidate["carrier"],
        "is_partner": candidate["is_partner"],
        "departure": candidate["scheduled_departure"],
        "arrival": candidate["scheduled_arrival"],
        "assigned_cabin": assigned_cabin,
        "available_in_assigned_cabin": candidate["available_cabins"].get(assigned_cabin, 0),
        "score": score,
        "baggage_status": baggage_status,
        "connection_buffer_minutes": connection_buffer,
        "arrival_delay_minutes": arrival_delay,
        "departure_delay_minutes": departure_delay,
        "reasons": reasons,
        "constraints": constraints,
    }


def build_recovery_plan(scenario: dict[str, Any]) -> dict[str, Any]:
    flights = {flight["flight_id"]: flight for flight in scenario["flights"]}
    passengers: list[dict[str, Any]] = []

    for passenger in scenario["passengers"]:
        inbound = flights[passenger["inbound_flight_id"]]
        outbound = flights[passenger["outbound_flight_id"]]
        route_type = outbound["route_type"]
        mct = _minimum_connection_minutes(route_type, scenario)
        actual_connection_minutes = int((_dt(outbound["scheduled_departure"]) - _dt(inbound["estimated_arrival"])).total_seconds() // 60)
        is_at_risk = actual_connection_minutes < mct
        connection_gap = max(mct - actual_connection_minutes, 0)

        candidates = []
        for candidate in scenario["flights"]:
            if candidate["origin"] != scenario["hub_airport"]:
                continue
            if candidate["destination"] != passenger["destination"]:
                continue
            if candidate["flight_id"] == outbound["flight_id"]:
                continue
            candidate_result = _build_candidate(passenger, inbound, outbound, candidate, scenario)
            if candidate_result:
                candidates.append(candidate_result)

        candidates.sort(key=lambda item: item["score"], reverse=True)
        best_option = candidates[0] if candidates else None

        if not is_at_risk:
            best_option = {
                "flight_id": outbound["flight_id"],
                "carrier": outbound["carrier"],
                "is_partner": outbound["is_partner"],
                "departure": outbound["scheduled_departure"],
                "arrival": outbound["scheduled_arrival"],
                "assigned_cabin": passenger["booked_cabin"],
                "available_in_assigned_cabin": 0,
                "score": 0,
                "baggage_status": "Protected",
                "connection_buffer_minutes": max(actual_connection_minutes - mct, 0),
                "arrival_delay_minutes": 0,
                "departure_delay_minutes": 0,
                "reasons": ["Passenger remains legal on the original protected outbound."],
                "constraints": [],
            }
            recommendation = (
                f"Keep on original flight {outbound['flight_id']} in "
                f"{passenger['booked_cabin'].replace('_', ' ')}. "
                f"Connection remains legal."
            )
        elif best_option:
            partner_note = f" on partner {best_option['carrier']}" if best_option["is_partner"] else ""
            recommendation = (
                f"Protect on {best_option['flight_id']}{partner_note} in "
                f"{best_option['assigned_cabin'].replace('_', ' ')}. "
                f"Baggage status: {best_option['baggage_status']}."
            )
        else:
            recommendation = "No compliant same-day option. Move to overnight reaccommodation and manual service recovery."

        passenger_view = {
            **passenger,
            "inbound": inbound,
            "outbound": outbound,
            "minimum_connection_minutes": mct,
            "actual_connection_minutes": actual_connection_minutes,
            "risk_status": "At risk" if is_at_risk else "Protected",
            "connection_gap_minutes": connection_gap,
            "recommended_option": best_option,
            "candidate_options": candidates[:4],
            "recommendation": recommendation,
            "bag_status": (
                best_option["baggage_status"]
                if best_option
                else ("Manual reclaim and overnight storage likely" if passenger["baggage_count"] else "No checked baggage")
            ),
        }
        passengers.append(passenger_view)

    at_risk = [passenger for passenger in passengers if passenger["risk_status"] == "At risk"]
    protected = [passenger for passenger in passengers if passenger["risk_status"] == "Protected"]
    partner_recoveries = [p for p in at_risk if p["recommended_option"] and p["recommended_option"]["is_partner"]]
    baggage_watch = [p for p in at_risk if "Tight" in p["bag_status"] or "Manual" in p["bag_status"] or "Interline" in p["bag_status"]]

    return {
        "hub_airport": scenario["hub_airport"],
        "disruption": scenario["disruption"],
        "totals": {
            "passengers": len(passengers),
            "at_risk": len(at_risk),
            "protected": len(protected),
            "recoverable_same_day": len([p for p in at_risk if p["recommended_option"]]),
            "partner_recoveries": len(partner_recoveries),
            "baggage_watch": len(baggage_watch),
        },
        "top_risk_routes": _top_routes(at_risk),
        "passengers": sorted(
            passengers,
            key=lambda item: (
                item["risk_status"] != "At risk",
                -item["connection_gap_minutes"],
                -item["priority_score"],
            ),
        ),
    }


def _top_routes(passengers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    counts: dict[str, int] = {}
    for passenger in passengers:
        route = f"{passenger['inbound']['origin']}->{passenger['outbound']['destination']}"
        counts[route] = counts.get(route, 0) + 1
    top = [{"route": route, "count": count} for route, count in counts.items()]
    top.sort(key=lambda item: item["count"], reverse=True)
    return top[:5]


def answer_question(question: str, plan: dict[str, Any]) -> dict[str, Any]:
    llm_answer = _ollama_answer(question, plan)
    answer = llm_answer or _heuristic_answer(question, plan)
    return {
        "mode": "ollama" if llm_answer else "heuristic",
        "answer": answer,
        "suggested_questions": [
            "Which passengers are most at risk?",
            "Which recoveries use partner airlines?",
            "Where is baggage continuity at risk?",
        ],
    }


def _heuristic_answer(question: str, plan: dict[str, Any]) -> str:
    q = question.lower()
    passengers = plan["passengers"]
    at_risk = [p for p in passengers if p["risk_status"] == "At risk"]

    if "most at risk" in q or "at risk" in q:
        if not at_risk:
            return "No passengers are currently projected to misconnect."
        top = at_risk[0]
        return (
            f"{top['name']} is most at risk, short by {top['connection_gap_minutes']} minutes. "
            f"Current recommendation: {top['recommendation']}"
        )

    if "partner" in q:
        partner_recoveries = [p for p in at_risk if p["recommended_option"] and p["recommended_option"]["is_partner"]]
        if not partner_recoveries:
            return "No at-risk passengers currently require partner-airline protection."
        return "Partner-airline recoveries: " + ", ".join(
            f"{p['name']} on {p['recommended_option']['carrier']} {p['recommended_option']['flight_id']}"
            for p in partner_recoveries
        ) + "."

    if "baggage" in q or "bag" in q:
        baggage_watch = [p for p in at_risk if p["bag_status"] != "Protected"]
        if not baggage_watch:
            return "Checked baggage is currently protected for the at-risk passengers with recovery options."
        return "Baggage watch list: " + ", ".join(
            f"{p['name']} ({p['bag_status']})" for p in baggage_watch
        ) + "."

    if "business" in q or "cabin" in q or "class" in q:
        cabin_issues = [p for p in at_risk if p["recommended_option"] and p["recommended_option"]["assigned_cabin"] != p["booked_cabin"]]
        if not cabin_issues:
            return "Booked cabin is preserved for the currently recommended same-day recoveries."
        return "Cabin exceptions: " + ", ".join(
            f"{p['name']} from {p['booked_cabin']} to {p['recommended_option']['assigned_cabin']}"
            for p in cabin_issues
        ) + "."

    if "medical" in q or "health" in q or "wheelchair" in q:
        sensitive = [p for p in at_risk if p["medical_condition"] != "None" or p["special_service"] != "None"]
        if not sensitive:
            return "No medically sensitive or assisted passengers are currently in the at-risk set."
        return "Sensitive passengers under active protection: " + ", ".join(
            f"{p['name']} ({p['special_service']}, {p['medical_condition']})"
            for p in sensitive
        ) + "."

    if "why" in q and "recommend" in q:
        target = next((p for p in at_risk if p["recommended_option"]), None)
        if not target:
            return "There is no same-day recovery option to explain right now."
        option = target["recommended_option"]
        return (
            f"{option['flight_id']} was chosen for {target['name']} because it satisfies legal connection time, "
            f"supports {target['special_service']}, offers {option['assigned_cabin']}, and keeps baggage status at {option['baggage_status']}."
        )

    if "route" in q or "disrupt" in q:
        routes = plan["top_risk_routes"]
        if not routes:
            return "No route cluster currently stands out."
        return "Top disrupted routes: " + ", ".join(
            f"{item['route']} ({item['count']} pax)" for item in routes
        ) + "."

    return (
        f"Hub {plan['hub_airport']} has {plan['totals']['at_risk']} at-risk passengers, "
        f"{plan['totals']['partner_recoveries']} partner-airline recoveries, and "
        f"{plan['totals']['baggage_watch']} baggage-watch cases. "
        f"Ask about baggage, cabin class, partner protection, or medical handling."
    )


def _ollama_answer(question: str, plan: dict[str, Any]) -> str | None:
    model = os.environ.get("OLLAMA_MODEL")
    if not model:
        return None
    base_url = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    payload = {
        "model": model,
        "stream": False,
        "prompt": (
            "You are an airline disruption analyst. Answer clearly and prioritize passenger recovery, "
            "baggage continuity, partner-airline options, and cabin-class protection.\n\n"
            f"Scenario:\n{json.dumps(plan, indent=2)}\n\nQuestion: {question}"
        ),
    }
    try:
        response = httpx.post(f"{base_url}/api/generate", json=payload, timeout=30.0)
        response.raise_for_status()
        text = str(response.json().get("response", "")).strip()
        return text or None
    except Exception:
        return None
