const $ = (id) => document.getElementById(id);
const TRAITS = [
  ["intelligence", "Intelligence"], ["aggression", "Aggression"],
  ["sociability", "Sociability"], ["ambition", "Ambition"],
  ["empathy", "Empathy"], ["curiosity", "Curiosity"],
];
const RESOURCE_META = {
  food: ["🍖", "Food"], water: ["💧", "Water"], wood: ["🪵", "Wood"],
  stone: ["🪨", "Stone"], iron: ["▰", "Iron"],
};
const ART = {
  "food": { x: [168, 364, 558], y: 148, glow: "#ffda00" },
  "water": { x: [950, 1148, 1344], y: 148, glow: "#08d9ff" },
  "wood": { x: [168, 364, 558], y: 428, glow: "#61fb00" },
  "stone": { x: [950, 1148, 1344], y: 428, glow: "#dce8ff" },
  "iron": { x: [168, 364, 558], y: 712, glow: "#ff8612" },
  "general land": { x: [950, 1148, 1344], y: 712, glow: "#c7f451" },
};
const RESOURCE_ORDER = ["food", "water", "wood", "stone", "iron"];
let appState = null;
let activeChart = "population";
let zoom = 0.94;
let panX = 0;
let panY = 0;
let drag = null;

async function request(path, body) {
  const response = await fetch(path, body ? {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  } : {});
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
  return data;
}

function renderEvents(groups) {
  const list = $("event-list");
  list.replaceChildren();
  groups.forEach((group, index) => {
    const section = document.createElement("details");
    section.className = "year-group";
    section.open = index === groups.length - 1;
    const heading = document.createElement("summary");
    heading.className = "year-title";
    heading.textContent = `Year ${group.year} · ${group.events.length} event${group.events.length === 1 ? "" : "s"}`;
    section.append(heading);
    const ul = document.createElement("ul");
    for (const event of group.events) {
      const li = document.createElement("li");
      li.textContent = event;
      ul.append(li);
    }
    section.append(ul);
    list.append(section);
  });
  list.scrollTop = list.scrollHeight;
}

function renderMap(snapshot) {
  const layer = $("map-layer");
  layer.replaceChildren();
  const hexWidth = parseFloat(getComputedStyle(layer).getPropertyValue("--hex-width")) || 172;
  const hexHeight = parseFloat(getComputedStyle(layer).getPropertyValue("--hex-height")) || 148;
  for (const tile of snapshot.tiles) {
    const design = ART[tile.type] || ART["general land"];
    const hex = document.createElement("div");
    hex.className = "hex-tile";
    hex.title = tile.type.replace(/^./, (letter) => letter.toUpperCase());
    hex.style.left = `${hexWidth * (tile.q + tile.r / 2)}px`;
    hex.style.top = `${hexHeight * 0.75 * tile.r}px`;
    hex.style.setProperty("--glow", design.glow);
    const art = document.createElement("div");
    art.className = "hex-art";
    art.style.setProperty("--art-x", `${-design.x[tile.variant]}px`);
    art.style.setProperty("--art-y", `${-design.y * 0.9375}px`);
    hex.append(art);
    layer.append(hex);
  }
  layer.style.transform = `translate(calc(-50% + ${panX}px), calc(-50% + ${panY}px)) scale(${zoom})`;
  $("territory-count").textContent = snapshot.nodes.length;
}

function renderResources(snapshot) {
  const list = $("resources-list");
  list.replaceChildren();
  for (const key of RESOURCE_ORDER) {
    const row = document.createElement("div");
    row.className = "resource-row";
    row.dataset.resource = key;
    const icon = document.createElement("span");
    icon.className = "res-icon";
    icon.textContent = key === "general land" ? "🌿" : RESOURCE_META[key][0];
    const label = document.createElement("span");
    label.textContent = RESOURCE_META[key][1];
    const value = document.createElement("strong");
    value.textContent = Number(snapshot.reserves[key] || 0).toLocaleString(undefined, { maximumFractionDigits: 0 });
    row.append(icon, label, value);
    list.append(row);
  }
}

function renderAlerts(snapshot) {
  const waterMonths = Number(snapshot.water_shortage_streak || 0);
  const waterPercent = Math.min(100, waterMonths * 50);
  const foodMonths = Number(snapshot.food_shortage_last_eight || 0);
  const foodPercent = Math.min(100, foodMonths * 25);
  $("dehydration-value").textContent = `${waterPercent}%`;
  $("dehydration-bar").style.width = `${waterPercent}%`;
  $("dehydration-detail").textContent = waterMonths === 0
    ? "No current water shortage"
    : `${waterMonths} consecutive water-short month${waterMonths === 1 ? "" : "s"}`;
  $("hunger-value").textContent = `${foodPercent}%`;
  $("hunger-bar").style.width = `${foodPercent}%`;
  $("hunger-detail").textContent = `${foodMonths} food-short month${foodMonths === 1 ? "" : "s"} in the last 8`;
  $("dehydration-indicator").classList.toggle("alert", waterPercent >= 100);
  $("dehydration-indicator").classList.toggle("warning", waterPercent === 50);
  $("hunger-indicator").classList.toggle("alert", foodPercent >= 100);
  $("hunger-indicator").classList.toggle("warning", foodPercent >= 50 && foodPercent < 100);
}

function render(snapshot, eventLog) {
  appState = { snapshot, eventLog };
  $("year").textContent = snapshot.year;
  $("population").textContent = Number(snapshot.population).toLocaleString();
  $("settlements").textContent = snapshot.settlements;
  $("births").textContent = snapshot.births;
  $("deaths").textContent = snapshot.deaths;
  $("inequality").textContent = Number(snapshot.resource_inequality).toFixed(1);
  renderEvents(eventLog);
  renderMap(snapshot);
  renderResources(snapshot);
  renderAlerts(snapshot);
  drawChart();
}

function chartSeries() {
  const history = appState?.snapshot.chart_history || [];
  if (activeChart === "population") return [{ name: "Population", color: "#26d7ff", values: history.map((p) => p.population) }];
  if (activeChart === "settlements") return [{ name: "Settlements", color: "#34e887", values: history.map((p) => p.settlements) }];
  if (activeChart === "life-expectancy") return [{ name: "Observed average lifespan", color: "#ffc45b", values: history.map((p) => p.average_lifespan_years) }];
  return [
    { name: "Births", color: "#31e97e", values: history.map((p) => p.births) },
    { name: "Deaths", color: "#ff657c", values: history.map((p) => p.deaths) },
  ];
}

function drawChart() {
  const canvas = $("chart");
  const bounds = canvas.getBoundingClientRect();
  if (!bounds.width || !bounds.height) return;
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.round(bounds.width * ratio);
  canvas.height = Math.round(bounds.height * ratio);
  const ctx = canvas.getContext("2d");
  ctx.scale(ratio, ratio);
  const width = bounds.width;
  const height = bounds.height;
  const margin = { left: 44, right: 20, top: 14, bottom: 32 };
  const graphW = width - margin.left - margin.right;
  const graphH = height - margin.top - margin.bottom;
  const history = appState?.snapshot.chart_history || [{ year: 0 }];
  const series = chartSeries();
  const maxYear = Math.max(10, ...history.map((item) => item.year));
  const maxValue = Math.max(1, ...series.flatMap((item) => item.values).filter(Number.isFinite));
  const yTop = Math.ceil(maxValue / (maxValue > 12 ? 10 : 5)) * (maxValue > 12 ? 10 : 5) || 1;
  const ticks = 5;
  ctx.font = "12px Segoe UI,Arial,sans-serif";
  ctx.textAlign = "right";
  ctx.textBaseline = "middle";
  for (let i = 0; i <= ticks; i++) {
    const y = margin.top + graphH * i / ticks;
    ctx.strokeStyle = "#1b2e4e";
    ctx.beginPath(); ctx.moveTo(margin.left, y); ctx.lineTo(width - margin.right, y); ctx.stroke();
    ctx.fillStyle = "#d3dceb";
    ctx.fillText(String(Math.round(yTop * (ticks - i) / ticks)), margin.left - 8, y);
  }
  ctx.strokeStyle = "#9db2d1";
  ctx.beginPath(); ctx.moveTo(margin.left, margin.top); ctx.lineTo(margin.left, height - margin.bottom); ctx.lineTo(width - margin.right, height - margin.bottom); ctx.stroke();
  ctx.textAlign = "center";
  ctx.textBaseline = "top";
  const xTicks = Math.min(10, maxYear);
  for (let i = 0; i <= xTicks; i++) {
    const year = Math.round(maxYear * i / xTicks);
    const x = margin.left + graphW * year / maxYear;
    ctx.fillStyle = "#d3dceb";
    ctx.fillText(String(year), x, height - margin.bottom + 7);
  }
  ctx.fillStyle = "#d3dceb";
  ctx.fillText("Year", margin.left + graphW / 2, height - 14);
  for (const line of series) {
    ctx.strokeStyle = line.color;
    ctx.fillStyle = line.color;
    ctx.lineWidth = 2;
    ctx.beginPath();
    let hasPreviousPoint = false;
    line.values.forEach((value, index) => {
      if (!Number.isFinite(value)) { hasPreviousPoint = false; return; }
      const year = history[index]?.year ?? index;
      const x = margin.left + graphW * year / maxYear;
      const y = margin.top + graphH * (1 - value / yTop);
      if (hasPreviousPoint) ctx.lineTo(x, y); else ctx.moveTo(x, y);
      hasPreviousPoint = true;
    });
    ctx.stroke();
    line.values.forEach((value, index) => {
      if (!Number.isFinite(value)) return;
      const year = history[index]?.year ?? index;
      const x = margin.left + graphW * year / maxYear;
      const y = margin.top + graphH * (1 - value / yTop);
      ctx.beginPath(); ctx.arc(x, y, 3.5, 0, Math.PI * 2); ctx.fill();
    });
  }
  if (activeChart === "life-expectancy" && !series[0].values.some(Number.isFinite)) {
    ctx.fillStyle = "#9aaac6";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText("No observed deaths yet", margin.left + graphW / 2, margin.top + graphH / 2);
  }
  if (series.length > 1 || activeChart === "life-expectancy") {
    let x = margin.left + 10;
    for (const line of series) {
      ctx.fillStyle = line.color; ctx.fillRect(x, 4, 9, 9);
      ctx.fillStyle = "#e7edf8"; ctx.textAlign = "left"; ctx.textBaseline = "top";
      ctx.fillText(line.name, x + 14, 2); x += 92;
    }
  }
}

function buildSettings() {
  const root = $("trait-fields");
  root.replaceChildren();
  for (const [key, label] of TRAITS) {
    const wrapper = document.createElement("div");
    wrapper.className = "trait-field";
    const title = document.createElement("label");
    title.htmlFor = `trait-${key}`;
    title.textContent = label;
    const controls = document.createElement("div");
    controls.className = "trait-controls";
    const slider = document.createElement("input");
    slider.type = "range"; slider.min = "0"; slider.max = "100"; slider.step = "1"; slider.id = `trait-${key}`;
    const number = document.createElement("input");
    number.type = "number"; number.min = "0"; number.max = "100"; number.step = "1";
    number.id = `trait-number-${key}`; number.setAttribute("aria-label", `${label} value`); number.required = true;
    slider.addEventListener("input", () => { number.value = slider.value; });
    number.addEventListener("input", () => {
      if (number.value !== "" && number.validity.valid) slider.value = number.value;
    });
    number.addEventListener("change", () => {
      if (number.value === "") number.value = slider.value;
      else {
        number.value = String(Math.max(0, Math.min(100, Number(number.value))));
        slider.value = number.value;
      }
    });
    controls.append(slider, number);
    wrapper.append(title, controls);
    root.append(wrapper);
  }
}

$("advance").addEventListener("click", async () => {
  const button = $("advance");
  button.disabled = true;
  try { const data = await request("/api/advance", {}); render(data.snapshot, data.event_log); }
  catch (error) { window.alert(error.message); }
  finally { button.disabled = false; }
});

$("restart-simulation").addEventListener("click", async () => {
  const button = $("restart-simulation");
  button.disabled = true;
  try {
    const data = await request("/api/reset", {});
    zoom = 0.94;
    panX = 0;
    panY = 0;
    activeChart = "population";
    document.querySelectorAll(".tab").forEach((tab) => {
      tab.classList.toggle("active", tab.dataset.chart === activeChart);
    });
    render(data.snapshot, data.event_log);
    fillSettings(data.snapshot.attributes);
    $("settings-dialog").showModal();
  } catch (error) { window.alert(error.message); }
  finally { button.disabled = false; }
});

$("open-settings").addEventListener("click", () => {
  fillSettings(appState.snapshot.attributes);
  $("settings-dialog").showModal();
});

$("begin-simulation").addEventListener("click", () => {
  $("intro-dialog").close();
  fillSettings(appState.snapshot.attributes);
  $("settings-dialog").showModal();
});

function fillSettings(attributes) {
  for (const [key] of TRAITS) {
    $(`trait-${key}`).value = attributes[key];
    $(`trait-number-${key}`).value = Number(attributes[key]).toFixed(0);
  }
}

$("save-settings").addEventListener("click", async (event) => {
  event.preventDefault();
  const form = $("settings-form");
  if (!form.reportValidity()) return;
  const values = Object.fromEntries(TRAITS.map(([key]) => [key, Number($(`trait-number-${key}`).value)]));
  try {
    const data = await request("/api/attributes", values);
    $("settings-dialog").close();
    render(data.snapshot, data.event_log);
  } catch (error) { window.alert(error.message); }
});

document.querySelectorAll(".tab").forEach((tab) => tab.addEventListener("click", () => {
  document.querySelectorAll(".tab").forEach((item) => item.classList.remove("active"));
  tab.classList.add("active");
  activeChart = tab.dataset.chart;
  drawChart();
}));

function changeZoom(factor) { zoom = Math.max(0.05, Math.min(2.2, zoom * factor)); $("map-layer").style.transform = `translate(calc(-50% + ${panX}px), calc(-50% + ${panY}px)) scale(${zoom})`; }
$("zoom-in").addEventListener("click", () => changeZoom(1.18));
$("zoom-out").addEventListener("click", () => changeZoom(1 / 1.18));
$("reset-map").addEventListener("click", () => { zoom = 0.94; panX = 0; panY = 0; if (appState) renderMap(appState.snapshot); });
$("map-stage").addEventListener("wheel", (event) => { event.preventDefault(); changeZoom(event.deltaY < 0 ? 1.1 : 1 / 1.1); }, { passive: false });
$("map-stage").addEventListener("pointerdown", (event) => {
  if (event.button !== 0) return;
  drag = { x: event.clientX, y: event.clientY, panX, panY };
  event.currentTarget.setPointerCapture(event.pointerId);
  event.currentTarget.classList.add("dragging");
});
$("map-stage").addEventListener("pointermove", (event) => {
  if (!drag) return;
  panX = drag.panX + event.clientX - drag.x;
  panY = drag.panY + event.clientY - drag.y;
  changeZoom(1);
});
$("map-stage").addEventListener("pointerup", (event) => { drag = null; event.currentTarget.classList.remove("dragging"); });
$("map-stage").addEventListener("pointercancel", () => { drag = null; $("map-stage").classList.remove("dragging"); });
window.addEventListener("resize", drawChart);

async function start() {
  buildSettings();
  try {
    const data = await request("/api/state");
    render(data.snapshot, data.event_log);
    fillSettings(data.snapshot.attributes);
    $("intro-dialog").showModal();
  } catch (error) {
    document.body.innerHTML = `<main style="padding:2rem;color:#fff">Could not load simulation: ${error.message}</main>`;
  }
}
start();
