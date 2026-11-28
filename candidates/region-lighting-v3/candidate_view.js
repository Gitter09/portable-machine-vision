/* Continuous exact-frame MJPEG; metadata reads are sequential with no success delay. */
(function () {
  "use strict";
  const stream = document.getElementById("inspection"),
    status = document.getElementById("status"),
    info = document.getElementById("info"),
    metrics = document.getElementById("metrics");
  let freshUntil = 0, failures = 0, retryAt = 0, statsAt = 0;
  function clear(message) {
    stream.hidden = true;
    stream.removeAttribute("src");
    freshUntil = 0;
    status.textContent = message;
    info.textContent = "No current frame-matched overlay.";
  }
  async function request(path) {
    const response = await fetch(path, {cache: "no-store", signal: AbortSignal.timeout(1500)});
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
  }
  stream.onerror = () => {
    retryAt = Date.now() + 1000;
    clear("Inspection stream disconnected; reconnecting automatically.");
  };
  async function poll() {
    try {
      const r = await request("/inspection.json");
      const age = Date.now() - Number(r.received_unix) * 1000;
      if (r.state !== "matched" || !Number.isFinite(age) || age < 0 || age > 500) {
        clear(`${r.state || "waiting"} — no current exact-frame inspection`);
      } else if (Date.now() >= retryAt) {
        if (!stream.getAttribute("src")) stream.src = "/inspection.mjpg";
        stream.hidden = false;
        freshUntil = Number(r.received_unix) * 1000 + 500;
        status.textContent = `Streaming exact frames: ${r.crop_status}. ${r.crop_reason || ""}`;
        info.textContent = "Entry zone navy; exit zone amber. Boxes belong only to their source frame. Repeated frames are not separate PCBs.";
      }
      if (Date.now() - statsAt > 1000) {
        statsAt = Date.now();
        const stats = await request("/stats.json");
        const number = value => Number.isFinite(value) ? value.toFixed(1) : "unavailable";
        metrics.textContent = `Camera: ${number(stats.decoded_arrival_fps)} FPS | Model calls: ${number(stats.board_metrics?.model_calls_per_second)}/s (session average; CPU reference during replay)`;
      }
      failures = 0;
    } catch (error) {
      failures++;
      clear(`Disconnected: ${error.message}. Retrying automatically.`);
      metrics.textContent = "Rates unavailable.";
    }
    setTimeout(poll, failures ? Math.min(3000, 150 * 2 ** Math.min(failures, 5)) : 0);
  }
  setInterval(() => {
    if (freshUntil && Date.now() > freshUntil) clear("Stale — stream hidden until fresh metadata arrives.");
  }, 50);
  poll();
})();
