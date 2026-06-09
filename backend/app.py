from pathlib import Path

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from disruption_engine import answer_question, build_recovery_plan
from sample_data import load_sample_scenario


BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
CURRENT_PLAN = build_recovery_plan(load_sample_scenario())

app = FastAPI(
    title="AirlineDisruptionManagement",
    version="0.1.0",
    description="Hub disruption management app for protecting inbound passengers onto outbound flights.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/assets", StaticFiles(directory=STATIC_DIR), name="assets")


class ChatRequest(BaseModel):
    question: str


@app.get("/")
def root():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/scenario")
def scenario():
    return CURRENT_PLAN


@app.get("/api/passengers/{passenger_id}")
def passenger_detail(passenger_id: str):
    passenger = next((item for item in CURRENT_PLAN["passengers"] if item["passenger_id"] == passenger_id), None)
    if not passenger:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Passenger not found.")
    return passenger


@app.post("/api/chat")
def chat(request: ChatRequest):
    return answer_question(request.question, CURRENT_PLAN)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="0.0.0.0", port=8091, log_level="info")
