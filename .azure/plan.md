# AirlineDisruptionManagement Plan

Status: Local scaffold ready

Mode: New application

Goal:
Create a standalone disruption-management app for airlines that helps a disrupted inbound passenger at a hub airport get seamlessly connected to the best outbound recovery option.

Primary user journey:
- An operations user or agent loads a disrupted hub scenario
- The app identifies inbound passengers at risk of misconnection
- The app recommends recovery paths for the outbound journey
- The app explains why a recommendation was chosen and what tradeoffs exist

Initial scope:
- FastAPI backend with disruption, passenger, itinerary, and recovery recommendation APIs
- Browser UI with operations dashboard and passenger recovery detail view
- Rule-based connection engine for minimum connection time, delay buffer, seat availability, and priority weighting
- Chat-style copilot panel for follow-up operational questions
- Sample airline data for hub disruption simulation

Key entities:
- Airports
- Flights
- Passengers
- Itineraries
- Disruption events
- Recovery options

Decision assumptions:
- Standalone app in `/Users/amitsethi/Downloads/AirlineDisruptionManagement`
- Local-first implementation
- Free default analyst mode with heuristics and optional local Ollama integration
- Focus on hub disruption triage rather than full reservation-system integration

Deferred:
- Live airline PSS integration
- Real-time messaging and notification delivery
- Crew and aircraft recovery optimization
- Azure deployment artifacts
