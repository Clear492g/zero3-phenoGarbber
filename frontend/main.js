const statusEl = document.getElementById("status");
const thermalImg = document.getElementById("thermal");
const channels = ["480", "550", "660", "720", "840", "rgb"];
const saveBtn = document.getElementById("save-btn");
const saveResult = document.getElementById("save-result");
const autoInput = document.getElementById("auto-interval");
const autoApply = document.getElementById("auto-apply");
const autoToggle = document.getElementById("auto-toggle");
const autoStatus = document.getElementById("auto-status");
const weatherStatus = document.getElementById("weather-status");
const weatherList = document.getElementById("weather-list");

let autoEnabled = false;

function connectThermal() {
  const ws = new WebSocket(getWsUrl("/ws/thermal"));
  ws.onopen = () => setStatus("Thermal connected");
  ws.onclose = () => setStatus("Thermal closed, retrying", true) || retry(connectThermal);
  ws.onerror = () => setStatus("Thermal error, retrying", true) || retry(connectThermal);
  ws.onmessage = (event) => {
    try {
      const msg = JSON.parse(event.data);
      if (msg.channel === "thermal") {
        thermalImg.src = `data:${msg.mime};base64,${msg.data}`;
      }
    } catch (e) {
      console.warn("thermal message parse error", e);
    }
  };
}

function connectMultispec() {
  const ws = new WebSocket(getWsUrl("/ws/multispec"));
  ws.onopen = () => setStatus("Multispectral connected");
  ws.onclose = () => setStatus("Multispectral closed, retrying", true) || retry(connectMultispec);
  ws.onerror = () => setStatus("Multispectral error, retrying", true) || retry(connectMultispec);
  ws.onmessage = (event) => {
    try {
      const msg = JSON.parse(event.data);
      if (channels.includes(msg.channel)) {
        const img = document.getElementById(msg.channel);
        if (img) {
          img.src = `data:${msg.mime};base64,${msg.data}`;
        }
      }
    } catch (e) {
      console.warn("multispec message parse error", e);
    }
  };
}

function connectWeather() {
  const ws = new WebSocket(getWsUrl("/ws/weather"));
  ws.onopen = () => updateWeatherStatus({ connected: false });
  ws.onclose = () => {
    updateWeatherStatus({ connected: false });
    retry(connectWeather, 2000);
  };
  ws.onerror = () => {
    updateWeatherStatus({ connected: false });
    retry(connectWeather, 2000);
  };
  ws.onmessage = (event) => {
    try {
      const msg = JSON.parse(event.data);
      updateWeatherStatus(msg);
    } catch (e) {
      console.warn("weather message parse error", e);
    }
  };
}

function updateWeatherStatus(msg) {
  if (!msg || !msg.connected) {
    weatherStatus.textContent = "Weather sensor not connected";
    weatherList.innerHTML = "";
    return;
  }
  weatherStatus.textContent = "Weather sensor online";
  const d = msg.data || {};
  const lines = [
    `Wind speed: ${d.wind_speed ?? "-"} m/s`,
    `Wind direction: ${d.wind_direction ?? "-"} deg`,
    `Humidity: ${d.humidity ?? "-"} %`,
    `Temperature: ${d.temperature ?? "-"} C`,
    `Noise: ${d.noise ?? "-"} dB`,
    `PM2.5: ${d.pm25 ?? "-"} ug/m3`,
    `PM10: ${d.pm10 ?? "-"} ug/m3`,
    `Pressure: ${d.pressure ?? "-"} kPa`,
    `Illuminance: ${d.illuminance ?? "-"} lux`,
    `Rainfall: ${d.rainfall ?? "-"} mm`,
  ];
  weatherList.innerHTML = lines.map((l) => `<li>${l}</li>`).join("");
}

function setStatus(text, warn = false) {
  statusEl.textContent = text;
  statusEl.style.color = warn ? "#f0a500" : "#91a0b7";
}

function retry(fn, delay = 1500) {
  setTimeout(fn, delay);
}

function getWsUrl(path) {
  const loc = window.location;
  const proto = loc.protocol === "https:" ? "wss" : "ws";
  return `${proto}://${loc.host}${path}`;
}

async function saveSnapshot() {
  saveBtn.disabled = true;
  saveBtn.textContent = "Saving...";
  saveResult.textContent = "";
  try {
    const resp = await fetch("/api/save", { method: "POST" });
    const data = await resp.json();
    const paths = Object.values(data).filter(Boolean);
    saveResult.textContent = paths.length ? "Saved: " + paths.join(" | ") : "No frames saved";
  } catch (e) {
    saveResult.textContent = "Save failed: " + e.toString();
  } finally {
    saveBtn.disabled = false;
    saveBtn.textContent = "Save current frame";
  }
}

async function loadAutoSave() {
  try {
    const resp = await fetch("/api/auto_save");
    const data = await resp.json();
    const val = data.interval_ms ?? 0;
    autoEnabled = !!data.enabled;
    autoInput.value = val;
    updateAutoStatus();
    localStorage.setItem("auto_save_interval_ms", val);
    localStorage.setItem("auto_save_enabled", autoEnabled ? "1" : "0");
  } catch (e) {
    autoStatus.textContent = "Auto-save status unavailable";
  }
}

async function applyAutoSave() {
  const val = parseInt(autoInput.value || "0", 10);
  const interval = isNaN(val) ? 0 : Math.max(0, val);
  try {
    const resp = await fetch("/api/auto_save", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ interval_ms: interval })
    });
    const data = await resp.json();
    const applied = data.interval_ms ?? interval;
    autoInput.value = applied;
    localStorage.setItem("auto_save_interval_ms", applied);
    updateAutoStatus();
  } catch (e) {
    autoStatus.textContent = "Failed to set auto-save interval";
  }
}

async function toggleAutoSave() {
  if (!autoEnabled) {
    const val = parseInt(autoInput.value || "0", 10);
    if (isNaN(val) || val <= 0) {
      autoStatus.textContent = "Set interval > 0 before starting";
      return;
    }
    try {
      const resp = await fetch("/api/auto_save/start", { method: "POST" });
      const data = await resp.json();
      autoEnabled = !!data.enabled;
      localStorage.setItem("auto_save_enabled", autoEnabled ? "1" : "0");
      updateAutoStatus();
    } catch (e) {
      autoStatus.textContent = "Failed to start auto-save";
    }
  } else {
    try {
      const resp = await fetch("/api/auto_save/stop", { method: "POST" });
      const data = await resp.json();
      autoEnabled = !!data.enabled;
      localStorage.setItem("auto_save_enabled", autoEnabled ? "1" : "0");
      updateAutoStatus();
    } catch (e) {
      autoStatus.textContent = "Failed to stop auto-save";
    }
  }
}

function updateAutoStatus() {
  const interval = autoInput.value || "0";
  autoStatus.textContent = autoEnabled && parseInt(interval, 10) > 0
    ? `Auto-save every ${interval} ms`
    : "Auto-save disabled";
  autoToggle.textContent = autoEnabled ? "Stop auto-save" : "Start auto-save";
}

saveBtn.addEventListener("click", saveSnapshot);
autoApply.addEventListener("click", applyAutoSave);
autoToggle.addEventListener("click", toggleAutoSave);

const storedInterval = localStorage.getItem("auto_save_interval_ms");
if (storedInterval) {
  autoInput.value = storedInterval;
}
connectThermal();
connectMultispec();
connectWeather();
loadAutoSave();

