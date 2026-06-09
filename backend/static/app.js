const state = {
  scenario: null,
  selectedPassengerId: null,
};

const elements = {
  heroMetrics: document.getElementById("heroMetrics"),
  summaryCards: document.getElementById("summaryCards"),
  routeList: document.getElementById("routeList"),
  passengerList: document.getElementById("passengerList"),
  detailPane: document.getElementById("detailPane"),
  chatMessages: document.getElementById("chatMessages"),
  chatMode: document.getElementById("chatMode"),
  chatForm: document.getElementById("chatForm"),
  chatInput: document.getElementById("chatInput"),
  chips: document.querySelectorAll(".chip"),
};

function fmtMinutes(value) {
  const minutes = Number(value || 0);
  const hours = Math.floor(minutes / 60);
  const mins = minutes % 60;
  return hours ? `${hours}h ${mins}m` : `${mins}m`;
}

function addMessage(role, text) {
  const div = document.createElement("div");
  div.className = `message ${role}`;
  div.textContent = text;
  elements.chatMessages.appendChild(div);
  elements.chatMessages.scrollTop = elements.chatMessages.scrollHeight;
}

function renderHero(plan) {
  elements.heroMetrics.innerHTML = `
    <div class="metric">
      <div class="metric-label">Hub</div>
      <div class="metric-value">${plan.hub_airport}</div>
      <div class="metric-note">${plan.disruption.type}</div>
    </div>
    <div class="metric">
      <div class="metric-label">Event</div>
      <div class="metric-value">${plan.disruption.code}</div>
      <div class="metric-note">${plan.disruption.summary}</div>
    </div>
  `;
}

function renderSummary(plan) {
  const totals = plan.totals;
  elements.summaryCards.innerHTML = `
    <article class="metric">
      <div class="metric-label">Tracked passengers</div>
      <div class="metric-value">${totals.passengers}</div>
      <div class="metric-note">Inbound to outbound itineraries at the hub</div>
    </article>
    <article class="metric">
      <div class="metric-label">At risk</div>
      <div class="metric-value alert">${totals.at_risk}</div>
      <div class="metric-note">Passengers likely to misconnect</div>
    </article>
    <article class="metric">
      <div class="metric-label">Protected</div>
      <div class="metric-value good">${totals.protected}</div>
      <div class="metric-note">Passengers still within legal connect time</div>
    </article>
    <article class="metric">
      <div class="metric-label">Same-day recovery</div>
      <div class="metric-value">${totals.recoverable_same_day}</div>
      <div class="metric-note">At-risk passengers with a recommended same-day option</div>
    </article>
    <article class="metric">
      <div class="metric-label">Partner protections</div>
      <div class="metric-value">${totals.partner_recoveries}</div>
      <div class="metric-note">Recoveries relying on alliance or interline partners</div>
    </article>
    <article class="metric">
      <div class="metric-label">Baggage watch</div>
      <div class="metric-value alert">${totals.baggage_watch}</div>
      <div class="metric-note">Passengers needing baggage continuity monitoring</div>
    </article>
  `;

  elements.routeList.innerHTML = plan.top_risk_routes.length
    ? plan.top_risk_routes.map((route) => `<article class="route-item"><strong>${route.route}</strong><span>${route.count} pax</span></article>`).join("")
    : `<article class="route-item"><strong>No concentrated route issue</strong><span>Stable</span></article>`;
}

function renderPassengers(plan) {
  elements.passengerList.innerHTML = plan.passengers.map((passenger) => {
    const isActive = passenger.passenger_id === state.selectedPassengerId;
    const badgeClass = passenger.risk_status === "At risk" ? "risk" : "safe";
    const optionText = passenger.recommended_option ? passenger.recommended_option.flight_id : "Manual handling";
    const cabinText = passenger.recommended_option
      ? `${passenger.booked_cabin} -> ${passenger.recommended_option.assigned_cabin}`
      : `${passenger.booked_cabin} cabin`;
    return `
      <article class="passenger-item ${isActive ? "active" : ""}" data-id="${passenger.passenger_id}">
        <div>
          <strong>${passenger.name}</strong>
          <span>${passenger.inbound.flight_id} to ${passenger.outbound.flight_id} | ${passenger.special_service}</span>
        </div>
        <div>
          <strong>${passenger.destination}</strong>
          <span>Priority ${passenger.priority_score} | ${cabinText}</span>
        </div>
        <div>
          <span class="badge ${badgeClass}">${passenger.risk_status}</span>
          <span>${passenger.connection_gap_minutes ? fmtMinutes(passenger.connection_gap_minutes) + " short" : "Within connect window"}</span>
        </div>
        <div>
          <strong>${optionText}</strong>
          <span>${passenger.bag_status}</span>
        </div>
      </article>
    `;
  }).join("");

  document.querySelectorAll(".passenger-item").forEach((item) => {
    item.addEventListener("click", () => selectPassenger(item.dataset.id));
  });
}

function renderDetail(passenger) {
  const options = passenger.candidate_options.length
    ? passenger.candidate_options.map((option) => `
        <article class="option-card">
          <strong>${option.flight_id} | ${option.carrier}${option.is_partner ? " partner" : ""}</strong>
          <div>${option.departure} to ${option.arrival}</div>
          <div>${option.assigned_cabin} cabin | ${option.available_in_assigned_cabin} seats | score ${option.score}</div>
          <div>Baggage: ${option.baggage_status}</div>
          <ul>${option.reasons.map((reason) => `<li>${reason}</li>`).join("")}</ul>
          ${option.constraints.length ? `<ul>${option.constraints.map((reason) => `<li>${reason}</li>`).join("")}</ul>` : ""}
        </article>
      `).join("")
    : `<article class="option-card"><strong>No same-day option</strong><div>Escalate to overnight reaccommodation workflow.</div></article>`;

  elements.detailPane.innerHTML = `
    <article class="detail-card">
      <h3>${passenger.name}</h3>
      <p>${passenger.recommendation}</p>
      <div class="detail-grid">
        <div class="metric">
          <div class="metric-label">Inbound</div>
          <div class="metric-value">${passenger.inbound.flight_id}</div>
          <div class="metric-note">ETA ${passenger.inbound.estimated_arrival}</div>
        </div>
        <div class="metric">
          <div class="metric-label">Protected outbound</div>
          <div class="metric-value">${passenger.outbound.flight_id}</div>
          <div class="metric-note">Departs ${passenger.outbound.scheduled_departure}</div>
        </div>
        <div class="metric">
          <div class="metric-label">Minimum connect time</div>
          <div class="metric-value">${fmtMinutes(passenger.minimum_connection_minutes)}</div>
          <div class="metric-note">Actual ${fmtMinutes(Math.max(passenger.actual_connection_minutes, 0))}</div>
        </div>
        <div class="metric">
          <div class="metric-label">Special service</div>
          <div class="metric-value">${passenger.special_service}</div>
          <div class="metric-note">Tier ${passenger.loyalty_tier}</div>
        </div>
        <div class="metric">
          <div class="metric-label">Cabin + bags</div>
          <div class="metric-value">${passenger.booked_cabin}</div>
          <div class="metric-note">${passenger.baggage_count} checked bag(s) | ${passenger.bag_status}</div>
        </div>
        <div class="metric">
          <div class="metric-label">Health profile</div>
          <div class="metric-value">${passenger.medical_condition === "None" ? "Standard" : "Sensitive"}</div>
          <div class="metric-note">${passenger.medical_condition}</div>
        </div>
      </div>
    </article>
    <article class="detail-card">
      <h3>Recovery candidates</h3>
      <div class="option-list">${options}</div>
    </article>
  `;
}

async function selectPassenger(passengerId) {
  const response = await fetch(`/api/passengers/${passengerId}`);
  const passenger = await response.json();
  if (!response.ok) {
    return;
  }
  state.selectedPassengerId = passengerId;
  renderPassengers(state.scenario);
  renderDetail(passenger);
}

async function ask(question) {
  addMessage("user", question);
  elements.chatInput.value = "";
  const response = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
  const data = await response.json();
  elements.chatMode.textContent = `Mode: ${data.mode}`;
  addMessage("assistant", data.answer);
}

async function loadScenario() {
  const response = await fetch("/api/scenario");
  const plan = await response.json();
  state.scenario = plan;
  state.selectedPassengerId = plan.passengers[0]?.passenger_id || null;
  renderHero(plan);
  renderSummary(plan);
  renderPassengers(plan);
  if (state.selectedPassengerId) {
    await selectPassenger(state.selectedPassengerId);
  }
}

elements.chatForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = elements.chatInput.value.trim();
  if (!question) return;
  await ask(question);
});

elements.chips.forEach((chip) => {
  chip.addEventListener("click", async () => ask(chip.dataset.question));
});

loadScenario();
