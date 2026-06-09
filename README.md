# AirlineDisruptionManagement

Standalone hub-disruption management app for airlines.

## What it does

- simulates a disruption at a hub airport
- identifies inbound passengers at risk of missing their onward flight
- recommends best same-day recovery options based on legal connect time, delay impact, seat availability, and passenger priority
- accounts for checked baggage continuity, tight transfer belts, and interline baggage handling
- evaluates partner-airline options when mainline capacity is constrained
- protects cabin class where possible and flags downgrade exceptions
- considers medical conditions, wheelchair needs, minors, and other special-service constraints
- provides a chat-style copilot for operational questions
- runs locally with built-in sample data
- can optionally use a local Ollama model by setting `OLLAMA_MODEL`

## Run locally

```bash
cd /Users/amitsethi/Downloads/AirlineDisruptionManagement/backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 app.py
```

Open `http://127.0.0.1:8091`

## Sample scenario

The seeded scenario models a disruption at `YYZ` with delayed inbound flights from `YOW`, `YUL`, and `LGA`, impacting onward passengers connecting to `YVR`, `SFO`, and `LHR`.

## Optional local model

```bash
export OLLAMA_MODEL=llama3.2
export OLLAMA_BASE_URL=http://127.0.0.1:11434
python3 app.py
```
