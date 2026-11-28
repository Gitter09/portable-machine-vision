/* Separate diagnostic viewer: board model calls are never browser update counts. */
(function (root) {
  "use strict";
  const FRESH_MS = 500;
  function fresh(result, now = Date.now()) {
    const age = now - Number(result.received_unix) * 1000;
    return result.state === "matched" && Number.isFinite(age) && age >= -100 && age <= FRESH_MS;
  }
  function rate(times, now) {
    const recent = times.filter(t => now - t <= 5000);
    return recent.length > 1 ? (recent.length - 1) / Math.max(.001, (now - recent[0]) / 1000) : 0;
  }
  function metricText(stats, displayRate) {
    const number = v => Number.isFinite(v) ? v.toFixed(1) : "unavailable";
    const m = stats.board_metrics;
    return `Camera: ${number(stats.decoded_arrival_fps)} FPS | Board model calls: ${number(m?.model_calls_per_second)}/s (session average) | Receiver results: ${number(stats.metadata_results_per_second)}/s | Browser updates: ${number(displayRate)}/s`;
  }
  const api = { fresh, rate, metricText };
  if (typeof module !== "undefined") module.exports = api;
  if (typeof document === "undefined") return;
  const canvas = document.getElementById("canvas"), ctx = canvas.getContext("2d");
  const status = document.getElementById("status"), info = document.getElementById("info");
  const metrics = document.getElementById("metrics");
  let generation = 0, lastSequence = null, freshUntil = 0, samples = [], statsAt = 0;
  function clear(message) {
    generation++;
    freshUntil = 0;
    lastSequence = null;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    status.textContent = message;
    info.textContent = "No current frame-matched overlay.";
  }
  async function request(path) {
    const response = await fetch(path, {cache: "no-store", signal: AbortSignal.timeout(1500)});
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response;
  }
  function image(path) {
    return new Promise((resolve, reject) => {
      const im = new Image();
      const timer = setTimeout(() => {im.src = ""; reject(new Error("image timeout"));}, 1000);
      im.onload = () => {clearTimeout(timer); resolve(im);};
      im.onerror = () => {clearTimeout(timer); reject(new Error("image unavailable"));};
      im.src = path;
    });
  }
  function zone(bounds, colour) {
    if (!Array.isArray(bounds) || bounds.length !== 4) return;
    ctx.strokeStyle = colour;
    ctx.lineWidth = 2;
    ctx.strokeRect(bounds[0], bounds[1], bounds[2]-bounds[0], bounds[3]-bounds[1]);
  }
  async function poll() {
    const token = generation;
    try {
      const r = await (await request("/inspection.json")).json();
      if (!fresh(r)) {
        clear(`${r.state || "waiting"} — no current frame-matched inspection`);
      } else {
        // Advance the watchdog even when the camera supplies a repeated image hash.
        freshUntil = Number(r.received_unix) * 1000 + FRESH_MS;
        if (r.sequence !== lastSequence) {
          const im = await image(r.image_url);
          if (token === generation && fresh(r)) {
            ctx.clearRect(0, 0, 1280, 720);
            ctx.drawImage(im, 0, 0, 1280, 720);
            zone(r.pose?.exit_xyxy, "#dba827");
            zone(r.pose?.entry_xyxy, "#5c9fff");
            // A model result exists only for located frames.
            for (const d of r.crop_status === "located" ? r.detections : []) {
              const q = d.source_quad;
              ctx.strokeStyle = [0,3].includes(d.class_id) ? "#ff5959" : "#4dff98";
              ctx.lineWidth = 3; ctx.beginPath();
              q.forEach((p,i) => i ? ctx.lineTo(p[0],p[1]) : ctx.moveTo(p[0],p[1]));
              ctx.closePath(); ctx.stroke(); ctx.fillStyle = ctx.strokeStyle;
              ctx.font = "18px system-ui"; ctx.fillText(`${d.label} ${d.score.toFixed(2)}`,q[0][0],Math.max(20,q[0][1]-5));
            }
            lastSequence = r.sequence;
            samples.push(Date.now()); samples = samples.filter(t => Date.now()-t<=5000);
            status.textContent = `Exact frame #${r.sequence}: ${r.crop_status}. ${r.crop_reason || ""}`;
            info.textContent = `${r.processing_ms.toFixed(0)} ms processing (not optical latency). Entry zone blue; exit zone amber. Region visit ${r.pose?.region_pass_id ?? "none"}; not a persistent PCB identity.`;
          }
        }
      }
      if (Date.now() - statsAt > 1000) {
        statsAt = Date.now();
        const stats = await (await request("/stats.json")).json();
        metrics.textContent = metricText(stats, rate(samples,Date.now()));
      }
    } catch (error) {
      clear(`Disconnected: ${error.message}. Retrying automatically.`);
      metrics.textContent = "Rates unavailable: receiver disconnected.";
    }
    // No150ms post-download ceiling. Latest-only; never queue an image backlog.
    setTimeout(poll, 10);
  }
  setInterval(() => {
    if (freshUntil && Date.now() > freshUntil) clear("Stale — overlay cleared; waiting for a fresh inspected frame.");
  }, 50);
  poll();
})(globalThis);
