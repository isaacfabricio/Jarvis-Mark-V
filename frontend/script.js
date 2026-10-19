const token = window.sessionStorage.getItem("jarvis.token") || window.prompt("Informe o JARVIS_TOKEN");
const ws = new WebSocket("ws://127.0.0.1:8000/ws");

if (token) window.sessionStorage.setItem("jarvis.token", token);

ws.onmessage = (event) => {
  const data = JSON.parse(event.data);

  if (data.tipo === "auth") {
    document.getElementById("status-text").innerText = data.status === "ok" ? "ONLINE" : "OFFLINE";
  }

  if (data.tipo === "telemetria") {
    const cpu = Math.round(data.cpu);
    const ram = Math.round(data.ram);

    document.getElementById("cpu-val").innerText = cpu + "%";
    document.getElementById("ram-val").innerText = ram + "%";
    document.getElementById("cpu-bar").style.width = cpu + "%";
    document.getElementById("ram-bar").style.width = ram + "%";
  }

  if (data.log) {
    const p = document.createElement("p");
    p.style.color = data.type === "user" ? "#fff" : "#00f3ff";
    p.textContent = `> ${data.log.toUpperCase()}`;
    const log = document.getElementById("terminal-log");
    log.appendChild(p);
    log.scrollTop = log.scrollHeight;
  }

  if (data.status) {
    document.getElementById("status-text").innerText = data.status;
    document.body.dataset.status = data.status.toLowerCase();
  }
};

ws.onopen = () => {
  if (!token) {
    ws.close(1000, "JARVIS_TOKEN ausente");
    return;
  }
  ws.send(JSON.stringify({ tipo: "auth", token, cliente: "hud" }));
};

ws.onclose = () => {
  document.getElementById("status-text").innerText = "OFFLINE";
  document.body.dataset.status = "offline";
};

// Relógio Stark
setInterval(() => {
  const now = new Date();
  document.getElementById("clock").innerText = now.toLocaleTimeString();
  document.getElementById("date").innerText = now
    .toLocaleDateString("en-GB")
    .replace(/\//g, " ");
}, 1000);
