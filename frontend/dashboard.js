const API_BASE = "https://pest-risk-app-1.onrender.com";

async function fetchPests() {
  const res = await fetch(`${API_BASE}/api/pests`);
  if (!res.ok) {
    throw new Error("Failed to fetch pest data");
  }
  return await res.json();
}

function riskColor(level) {
  if (level === 3) return "#d32f2f";
  if (level === 2) return "#f9a825";
  if (level === 1) return "#388e3c";
  return "#9e9e9e";
}

function renderDashboard(pests) {
  const container = document.getElementById("dashboard");
  container.innerHTML = "";
  pests.forEach((p) => {
    const card = document.createElement("div");
    card.className = "pest-card";
    card.style.borderLeft = `6px solid ${riskColor(p.risk_level ?? 0)}`;

    const title = document.createElement("h2");
    title.textContent = p.pest_name;

    const risk = document.createElement("p");
    risk.innerHTML = `<strong>Risk:</strong> ${p.risk_level ?? "N/A"}`;

    const reason = document.createElement("p");
    reason.innerHTML = `<strong>Why:</strong> ${p.reason ?? "No data"}`;

    card.appendChild(title);
    card.appendChild(risk);
    card.appendChild(reason);
    container.appendChild(card);
  });
}

async function init() {
  try {
    const pests = await fetchPests();
    renderDashboard(pests);
  } catch (err) {
    const container = document.getElementById("dashboard");
    container.innerHTML = `<p class="error">${err.message}</p>`;
  }
}

init();
