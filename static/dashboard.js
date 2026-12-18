const byId = (id) => document.getElementById(id);
const navItems = [...document.querySelectorAll(".nav-item")];
const pageTitles = { overview: "Dashboard", monitoring: "Live Monitoring", zones: "Zone Management", events: "Event History", reports: "Reports", settings: "Settings" };
const feeds = [byId("video-feed"), byId("monitor-feed")];
const browserCanvases = [byId("browser-overview-feed"), byId("browser-monitor-feed")];
let currentStatus = null;
let browserStream = null;
let browserSessionId = null;
let browserFrameUrl = null;
let browserStarting = false;
let browserOverlay = null;
let browserPreviewSession = null;
let browserDisplayFps = null;
let browserDisplayFrames = 0;
let browserDisplayWindowStarted = 0;
let lastBrowserMetricsSent = 0;
let currentPage = 1;
let currentZones = { restricted: [], monitoring: [] };
let draftPoints = [];
let editIndex = null;
let zoneObjectUrl = null;

function showView(name) {
  document.querySelectorAll(".view").forEach((view) => { view.hidden = view.id !== `view-${name}`; });
  navItems.forEach((item) => item.classList.toggle("active", item.dataset.view === name));
  byId("page-title").textContent = pageTitles[name] || "Dashboard";
  if (name === "zones") {
    loadZones();
    refreshZoneFrame();
  }
  if (name === "events") loadEventPage(1);
  if (name === "overview") loadRecentEvents();
  if (name === "settings") loadBlockedHoursSettings();
}

navItems.forEach((item) => item.addEventListener("click", () => showView(item.dataset.view)));
document.querySelectorAll("[data-open-view]").forEach((item) => item.addEventListener("click", () => showView(item.dataset.openView)));

async function requestJson(url, options = {}) {
  const response = await fetch(url, { cache: "no-store", ...options });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.error || `Request failed (${response.status})`);
  return body;
}

async function updateStatus() {
  try {
    const status = await requestJson("/api/status");
    currentStatus = status;
    const active = browserStarting || ["starting", "running", "stopping"].includes(status.state);
    byId("system-state").textContent = status.state.toUpperCase();
    byId("state-dot").className = `status-light ${status.state === "running" ? "" : status.state === "error" ? "error" : status.state === "starting" || status.state === "stopping" ? "warn" : "muted-light"}`;
    byId("camera-state").textContent = status.input_source === "video" ? "VIDEO FILE" : status.input_source === "browser" && status.camera_connected ? "BROWSER CAMERA" : status.camera_connected ? "CONNECTED" : "OFFLINE";
    byId("camera-dot").className = `status-light ${status.camera_connected ? "" : "muted-light"}`;
    byId("model-state").textContent = status.model_loaded ? "READY" : "NOT LOADED";
    byId("model-dot").className = `status-light ${status.model_loaded ? "" : "muted-light"}`;
    byId("people-count").textContent = status.people_visible ?? "--";
    byId("telemetry-people").textContent = status.people_visible ?? "--";
    byId("telemetry-camera").textContent = status.input_source === "video" ? "Uploaded video" : status.input_source === "browser" && status.camera_connected ? "Browser camera" : status.camera_connected ? "Connected" : "Offline";
    byId("telemetry-model").textContent = status.model_loaded ? "Ready" : "Not loaded";
    byId("frame-size").textContent = status.frame_width ? `${status.frame_width} × ${status.frame_height}` : "--";
    const inferenceFps = status.inference_fps ?? status.fps;
    const displayFps = status.display_fps ?? (status.input_source === "browser" ? browserDisplayFps : null);
    byId("telemetry-fps").textContent = displayFps == null ? "--" : Number(displayFps).toFixed(1);
    byId("telemetry-inference-fps").textContent = inferenceFps == null ? "--" : Number(inferenceFps).toFixed(1);
    byId("event-total").textContent = status.event_count;
    byId("restricted-total").textContent = status.event_counts.restricted_entries;
    byId("loiter-total").textContent = status.event_counts.loitering;
    byId("blocked-total").textContent = status.event_counts.blocked_hours;
    byId("fps-total").textContent = displayFps == null ? "--" : Number(displayFps).toFixed(1);
    byId("inference-fps-total").textContent = inferenceFps == null ? "--" : Number(inferenceFps).toFixed(1);
    document.querySelectorAll("[data-start]").forEach((button) => { button.disabled = active; });
    document.querySelectorAll("[data-stop]").forEach((button) => { button.disabled = !active; });
    byId("video-upload-form").querySelector("button[type=submit]").disabled = active;
    byId("overview-start").disabled = active;
    byId("overview-stop").disabled = !active;
    const message = status.last_error || (status.state === "running" ? "Detection and tracking are active." : status.state === "starting" ? "Loading model and connecting to camera..." : "Waiting for monitoring to start.");
    byId("error-message").textContent = message;
    byId("error-message").classList.toggle("error", status.state === "error");
    byId("monitor-feedback").textContent = message;
    byId("monitor-feedback").classList.toggle("error", status.state === "error");
    const browserActive = status.input_source === "browser" && active;
    feeds.forEach((feed) => { feed.hidden = browserActive; });
    browserCanvases.forEach((canvas) => { canvas.hidden = !browserActive; });
    const hasProcessedFrame = browserActive || status.camera_connected && status.display_fps != null;
    document.querySelectorAll(".monitor-placeholder").forEach((node) => { node.hidden = hasProcessedFrame; });
    byId("video-placeholder").hidden = hasProcessedFrame;
    if (status.state === "error") feeds.forEach((feed) => feed.removeAttribute("src"));
  } catch (error) {
    byId("system-state").textContent = "API UNAVAILABLE";
    byId("error-message").textContent = error.message;
    byId("monitor-feedback").textContent = error.message;
    byId("error-message").classList.add("error");
  }
}

async function startMonitoring() {
  if (browserStarting || browserStream || browserSessionId) return;
  browserStarting = true;
  byId("overview-start").disabled = true;
  document.querySelectorAll("[data-start]").forEach((button) => { button.disabled = true; });
  if (!navigator.mediaDevices?.getUserMedia) {
    const message = "Browser camera access requires HTTPS. Use the video-upload fallback instead.";
    byId("error-message").textContent = message;
    byId("monitor-feedback").textContent = message;
    browserStarting = false;
    await updateStatus();
    return;
  }
  try {
    browserStream = await navigator.mediaDevices.getUserMedia({
      audio: false,
      video: { width: { ideal: 640, max: 640 }, height: { ideal: 480, max: 480 },
        frameRate: { ideal: 30, max: 30 } },
    });
    const source = byId("browser-camera");
    source.srcObject = browserStream;
    await source.play();
    const session = await requestJson("/api/browser/start", { method: "POST" });
    browserSessionId = session.session_id;
    browserOverlay = null;
    browserDisplayFps = null;
    browserDisplayFrames = 0;
    browserDisplayWindowStarted = 0;
    browserPreviewSession = browserSessionId;
    requestAnimationFrame((timestamp) => drawBrowserPreview(timestamp, browserSessionId));
    await updateStatus();
    await waitForBrowserReady(browserSessionId);
    void sendBrowserFrames(browserSessionId).catch(async (error) => {
      if (!browserSessionId) return;
      const status = await requestJson("/api/status").catch(() => null);
      if (status?.state === "error") releaseBrowserCamera();
      byId("monitor-feedback").textContent = error.message;
      byId("monitor-feedback").classList.add("error");
    });
  } catch (error) {
    const failedSession = browserSessionId;
    releaseBrowserCamera();
    if (failedSession) {
      fetch("/api/browser/stop", { method: "POST", headers: { "X-Session-ID": failedSession }, keepalive: true });
    }
    await updateStatus();
    byId("error-message").textContent = error.message;
    byId("monitor-feedback").textContent = error.message;
    byId("monitor-feedback").classList.add("error");
  } finally {
    browserStarting = false;
    await updateStatus();
  }
}

async function stopMonitoring() {
  const sessionId = browserSessionId;
  releaseBrowserCamera();
  try {
    if (sessionId) {
      await requestJson("/api/browser/stop", {
        method: "POST", headers: { "X-Session-ID": sessionId },
      });
    } else {
      await requestJson("/api/monitoring/stop", { method: "POST" });
      feeds.forEach((feed) => feed.removeAttribute("src"));
    }
    await updateStatus();
  } catch (error) {
    byId("error-message").textContent = error.message;
  }
}

function releaseBrowserCamera() {
  if (browserStream) browserStream.getTracks().forEach((track) => track.stop());
  browserStream = null;
  byId("browser-camera").srcObject = null;
  browserPreviewSession = null;
  browserSessionId = null;
  browserOverlay = null;
  if (browserFrameUrl) URL.revokeObjectURL(browserFrameUrl);
  browserFrameUrl = null;
  feeds.forEach((feed) => feed.removeAttribute("src"));
}

function wait(milliseconds) { return new Promise((resolve) => setTimeout(resolve, milliseconds)); }

function drawBrowserPreview(timestamp, sessionId) {
  if (browserPreviewSession !== sessionId || !browserStream?.active) return;
  const video = byId("browser-camera");
  if (video.videoWidth && video.videoHeight) {
    for (const canvas of browserCanvases) {
      const context = canvas.getContext("2d", { alpha: false });
      if (canvas.width !== video.videoWidth || canvas.height !== video.videoHeight) {
        canvas.width = video.videoWidth;
        canvas.height = video.videoHeight;
      }
      const width = canvas.width;
      const height = canvas.height;
      context.drawImage(video, 0, 0, width, height);
      drawBrowserOverlay(context, width, height, browserOverlay);
    }
    browserDisplayFrames += 1;
    if (!browserDisplayWindowStarted) browserDisplayWindowStarted = timestamp;
    if (timestamp - browserDisplayWindowStarted >= 1000) {
      browserDisplayFps = browserDisplayFrames * 1000 / (timestamp - browserDisplayWindowStarted);
      browserDisplayFrames = 0;
      browserDisplayWindowStarted = timestamp;
      if (timestamp - lastBrowserMetricsSent >= 1000) {
        lastBrowserMetricsSent = timestamp;
        fetch("/api/browser/metrics", {
          method: "POST", headers: { "Content-Type": "application/json", "X-Session-ID": sessionId },
          body: JSON.stringify({ display_fps: browserDisplayFps }), keepalive: true,
        }).catch(() => {});
      }
    }
  }
  requestAnimationFrame((nextTimestamp) => drawBrowserPreview(nextTimestamp, sessionId));
}

function drawBrowserOverlay(context, width, height, overlay) {
  if (!overlay) return;
  for (const kind of ["monitoring", "restricted"]) {
    const color = kind === "restricted" ? "#f47779" : "#76c990";
    const names = overlay.zone_names?.[kind] || [];
    for (const [index, polygon] of (overlay.zones?.[kind] || []).entries()) {
      if (polygon.length < 3) continue;
      context.beginPath();
      polygon.forEach(([x, y], pointIndex) => pointIndex
        ? context.lineTo(x * width, y * height) : context.moveTo(x * width, y * height));
      context.closePath(); context.fillStyle = `${color}2c`; context.fill();
      context.strokeStyle = color; context.lineWidth = Math.max(2, width / 650); context.stroke();
      context.font = `bold ${Math.max(14, width / 65)}px sans-serif`; context.fillStyle = color;
      context.fillText(names[index] || `${kind} zone ${index + 1}`, polygon[0][0] * width + 8, polygon[0][1] * height + 24);
    }
  }
  const scaleX = width / overlay.frame_width;
  const scaleY = height / overlay.frame_height;
  for (const detection of overlay.boxes || []) {
    const [x1, y1, x2, y2] = detection.box;
    const left = x1 * scaleX; const top = y1 * scaleY;
    const boxWidth = (x2 - x1) * scaleX; const boxHeight = (y2 - y1) * scaleY;
    context.strokeStyle = detection.color; context.lineWidth = Math.max(2, width / 600);
    context.strokeRect(left, top, boxWidth, boxHeight);
    context.font = `600 ${Math.max(13, width / 75)}px sans-serif`;
    context.fillStyle = detection.color;
    context.fillText(`ID ${detection.track_id} · ${detection.label} · ${(detection.confidence * 100).toFixed(0)}%`, left, Math.max(16, top - 7));
  }
  const banners = overlay.banners || [];
  banners.forEach((banner, index) => {
    context.font = `600 ${Math.max(13, width / 75)}px sans-serif`;
    context.fillStyle = "#fff";
    context.fillText(banner.text, 12, height - 14 - index * 22);
  });
}

async function waitForBrowserReady(sessionId) {
  for (let attempt = 0; attempt < 120 && browserSessionId === sessionId; attempt += 1) {
    const status = await requestJson("/api/status");
    if (status.state === "running" && status.input_source === "browser") return;
    if (status.state === "error") throw new Error(status.last_error || "The inference engine failed to start.");
    await wait(500);
  }
  throw new Error("Timed out waiting for the detector. Try the video-upload fallback.");
}

async function sendBrowserFrames(sessionId) {
  const video = byId("browser-camera");
  const canvas = byId("browser-capture");
  const context = canvas.getContext("2d", { alpha: false });
  while (browserSessionId === sessionId && browserStream?.active) {
    const startedAt = performance.now();
    if (!video.videoWidth || !video.videoHeight) { await wait(200); continue; }
    const scale = Math.min(1, 640 / video.videoWidth, 480 / video.videoHeight);
    canvas.width = Math.round(video.videoWidth * scale);
    canvas.height = Math.round(video.videoHeight * scale);
    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    const jpeg = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.68));
    if (!jpeg) throw new Error("Could not capture a camera frame.");
    let response;
    try {
      response = await fetch("/api/browser/frame", {
        method: "POST", headers: { "Content-Type": "image/jpeg", "X-Session-ID": sessionId },
        body: jpeg, cache: "no-store",
      });
    } catch (error) {
      // A dropped request is a stream transport problem, not a reason to stop
      // the server-side monitoring session.  Keep the same session and retry.
      byId("monitor-feedback").textContent = "Camera connection interrupted; reconnecting...";
      byId("monitor-feedback").classList.add("error");
      await wait(500);
      continue;
    }
    if (!response.ok) {
      const result = await response.json().catch(() => ({}));
      if (response.status >= 500) {
        throw new Error(result.error || `Frame processing failed (${response.status}).`);
      }
      // A stopped/expired session is the only non-transient frame failure;
      // do not turn ordinary reconnects into a Stop request.
      if (response.status === 409 && /no longer active|not active/i.test(result.error || "")) {
        throw new Error(result.error || "The camera monitoring session is no longer active.");
      }
      byId("monitor-feedback").textContent = result.error || `Frame processing failed (${response.status}).`;
      byId("monitor-feedback").classList.add("error");
      await wait(500);
      continue;
    }
    const overlay = await response.json();
    if (browserSessionId !== sessionId) return;
    browserOverlay = overlay;
    if (overlay.inference_fps != null && overlay.inference_fps < 3) {
      byId("performance-note").textContent = "Inference is below 3 FPS on this server. Reduce other workload or use the video-upload fallback.";
    }
    await wait(Math.max(0, 200 - (performance.now() - startedAt)));
  }
}

byId("video-upload-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = byId("video-upload").files[0];
  if (!file) { byId("upload-message").textContent = "Choose an MP4, AVI, MOV, or MKV file."; return; }
  const body = new FormData(); body.append("video", file);
  byId("upload-message").textContent = "Uploading and starting inference...";
  try {
    await requestJson("/api/monitoring/upload", { method: "POST", body });
    const source = `/video_feed?upload=${Date.now()}`;
    feeds.forEach((feed) => { feed.src = source; });
    byId("upload-message").textContent = "Video is being analyzed by the same YOLO + ByteTrack pipeline.";
    await updateStatus();
  } catch (error) {
    byId("upload-message").textContent = error.message;
  }
});

byId("overview-start").addEventListener("click", startMonitoring);
byId("overview-stop").addEventListener("click", stopMonitoring);
document.querySelectorAll("[data-start]").forEach((button) => button.addEventListener("click", startMonitoring));
document.querySelectorAll("[data-stop]").forEach((button) => button.addEventListener("click", stopMonitoring));

function updateClock() {
  byId("clock").textContent = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "medium" }).format(new Date());
}

function eventQuery(page, perPage) {
  const params = new URLSearchParams({ page, per_page: perPage });
  const search = byId("event-search").value.trim();
  const type = byId("event-type").value;
  const start = byId("event-start").value;
  const end = byId("event-end").value;
  if (search) params.set("search", search);
  if (type) params.set("type", type);
  if (start) params.set("start", start);
  if (end) params.set("end", end);
  return params;
}

async function loadEventPage(page) {
  currentPage = page;
  const rows = byId("event-rows");
  try {
    const data = await requestJson(`/api/events?${eventQuery(page, 25)}`);
    rows.replaceChildren();
    if (!data.events.length) {
      const empty = document.createElement("tr");
      empty.innerHTML = '<td colspan="6" class="empty-cell">No records match these filters.</td>';
      rows.append(empty);
    }
    for (const event of data.events) {
      const row = document.createElement("tr");
      const values = [new Date(event.timestamp).toLocaleString(), `ID ${event.tracking_id}`, event.event_type.replaceAll("_", " "), event.zone || "Not recorded"];
      values.forEach((value) => { const cell = document.createElement("td"); cell.textContent = value; row.append(cell); });
      const status = document.createElement("td");
      const tag = document.createElement("span");
      tag.className = `status-tag ${event.status === "REVIEW" ? "review" : ""}`;
      tag.textContent = event.status;
      status.append(tag); row.append(status); rows.append(row);
      const actions = document.createElement("td");
      const remove = document.createElement("button");
      remove.type = "button"; remove.className = "button small-button"; remove.textContent = "Delete";
      remove.addEventListener("click", async () => {
        if (!window.confirm(`Permanently delete the ${event.event_type.replaceAll("_", " ")} record for ID ${event.tracking_id}?`)) return;
        try {
          await requestJson(`/api/events/${event.event_id}`, { method: "DELETE" });
          byId("event-message").textContent = "Event deleted from alerts.csv.";
          await updateStatus();
          await loadEventPage(currentPage);
          loadRecentEvents();
        } catch (error) {
          byId("event-message").textContent = error.message;
        }
      });
      actions.append(remove); row.append(actions);
    }
    byId("event-count").textContent = `${data.total} record${data.total === 1 ? "" : "s"}${data.skipped_rows ? ` · ${data.skipped_rows} unreadable` : ""}`;
    byId("page-label").textContent = `Page ${data.page}`;
    byId("previous-page").disabled = page <= 1;
    byId("next-page").disabled = page * data.per_page >= data.total;
  } catch (error) {
    rows.replaceChildren();
    const row = document.createElement("tr");
    row.innerHTML = `<td colspan="6" class="empty-cell"></td>`;
    row.firstElementChild.textContent = error.message;
    rows.append(row);
  }
}

byId("event-filters").addEventListener("submit", (event) => { event.preventDefault(); loadEventPage(1); });
byId("previous-page").addEventListener("click", () => loadEventPage(Math.max(1, currentPage - 1)));
byId("next-page").addEventListener("click", () => loadEventPage(currentPage + 1));
byId("clear-events").addEventListener("click", async () => {
  if (!window.confirm("Permanently delete every event record from alerts.csv? The CSV header will be kept.")) return;
  try {
    const result = await requestJson("/api/events", { method: "DELETE" });
    byId("event-message").textContent = `${result.deleted} event record${result.deleted === 1 ? "" : "s"} cleared.`;
    await updateStatus();
    await loadEventPage(1);
    loadRecentEvents();
  } catch (error) {
    byId("event-message").textContent = error.message;
  }
});

function eventSummary(event) {
  const time = new Date(event.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  const item = document.createElement("div");
  item.className = "recent-event";
  const stamp = document.createElement("span"); stamp.className = "recent-time"; stamp.textContent = time;
  const summary = document.createElement("span"); summary.className = "recent-summary";
  const title = document.createElement("strong"); title.textContent = event.event_type.replaceAll("_", " ");
  const detail = document.createElement("small"); detail.textContent = `ID ${event.tracking_id}${event.zone ? ` · ${event.zone}` : ""}`;
  summary.append(title, detail);
  const status = document.createElement("span"); status.className = `status-tag ${event.status === "REVIEW" ? "review" : ""}`; status.textContent = event.status;
  item.append(stamp, summary, status);
  return item;
}

async function loadRecentEvents() {
  const list = byId("recent-events");
  try {
    const data = await requestJson("/api/events?page=1&per_page=5");
    list.replaceChildren();
    if (!data.events.length) {
      const empty = document.createElement("p"); empty.className = "empty-state"; empty.textContent = "No event records in the log."; list.append(empty); return;
    }
    data.events.forEach((event) => list.append(eventSummary(event)));
  } catch (error) {
    list.textContent = error.message;
  }
}

async function loadZones() {
  try {
    currentZones = await requestJson("/api/zones");
    renderZoneList();
    drawZoneCanvas();
  } catch (error) {
    setZoneMessage(error.message, true);
  }
}

function defaultZoneLabel(kind, index) { return `${kind === "restricted" ? "Restricted" : "Monitoring"} Zone ${index + 1}`; }
function zoneLabel(kind, index) { return currentZones.names?.[kind]?.[index] || defaultZoneLabel(kind, index); }

function renderZoneList() {
  const list = byId("zone-list"); list.replaceChildren();
  for (const kind of ["restricted", "monitoring"]) {
    currentZones[kind].forEach((polygon, index) => {
      const item = document.createElement("div"); item.className = "zone-item";
      const text = document.createElement("span");
      const title = document.createElement("strong"); title.textContent = zoneLabel(kind, index);
      const meta = document.createElement("small"); meta.textContent = `${kind === "restricted" ? "Restricted" : "Monitoring"} · ${polygon.length} points`;
      text.append(title, meta);
      const controls = document.createElement("span"); controls.className = "zone-item-actions";
      const edit = document.createElement("button"); edit.type = "button"; edit.textContent = "Edit"; edit.title = `Edit ${zoneLabel(kind, index)}`;
      edit.addEventListener("click", () => {
        byId("zone-kind").value = kind; editIndex = index; draftPoints = polygon.map(([x, y]) => [x, y]);
        byId("zone-name").value = zoneLabel(kind, index); setZoneMessage(`Editing ${zoneLabel(kind, index)}. Finish the polygon to apply its points.`); drawZoneCanvas();
      });
      const remove = document.createElement("button"); remove.type = "button"; remove.className = "delete-zone"; remove.textContent = "Delete"; remove.title = `Delete ${zoneLabel(kind, index)}`;
      remove.addEventListener("click", async () => {
        const label = zoneLabel(kind, index);
        if (!window.confirm(`Permanently remove ${label}?`)) return;
        const previousZones = JSON.parse(JSON.stringify(currentZones));
        currentZones[kind].splice(index, 1);
        currentZones.names[kind].splice(index, 1);
        draftPoints = []; editIndex = null;
        renderZoneList(); drawZoneCanvas();
        try {
          currentZones = await requestJson("/api/zones", {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(currentZones),
          });
          renderZoneList(); drawZoneCanvas();
          setZoneMessage(`${label} removed and saved to zones.json.`);
        } catch (error) {
          currentZones = previousZones;
          renderZoneList(); drawZoneCanvas(); setZoneMessage(error.message, true);
        }
      });
      controls.append(edit, remove); item.append(text, controls); list.append(item);
    });
  }
  if (!currentZones.restricted.length && !currentZones.monitoring.length) {
    const empty = document.createElement("p"); empty.className = "empty-state"; empty.textContent = "No saved zones."; list.append(empty);
  }
}

function drawZoneCanvas() {
  const canvas = byId("zone-canvas"); const image = byId("zone-image"); const context = canvas.getContext("2d");
  if (!canvas.width || !canvas.height) { canvas.width = image.naturalWidth || 1280; canvas.height = image.naturalHeight || 720; }
  context.clearRect(0, 0, canvas.width, canvas.height);
  const width = canvas.width; const height = canvas.height;
  for (const kind of ["monitoring", "restricted"]) {
    const color = kind === "restricted" ? "#f47779" : "#76c990";
    currentZones[kind].forEach((polygon, index) => {
      if (editIndex === index && byId("zone-kind").value === kind) return;
      paintPolygon(context, polygon, color, width, height, zoneLabel(kind, index));
    });
  }
  if (draftPoints.length) paintPolygon(context, draftPoints, "#eab96b", width, height, "EDITING", true);
  byId("zone-hint").hidden = Boolean(image.src);
}

function paintPolygon(context, points, color, width, height, label, open = false) {
  context.beginPath();
  points.forEach(([x, y], index) => index ? context.lineTo(x * width, y * height) : context.moveTo(x * width, y * height));
  if (points.length > 2 && !open) context.closePath();
  context.fillStyle = `${color}2c`; context.strokeStyle = color; context.lineWidth = Math.max(2, width / 650); context.fill(); context.stroke();
  points.forEach(([x, y]) => { context.beginPath(); context.arc(x * width, y * height, Math.max(4, width / 250), 0, Math.PI * 2); context.fillStyle = color; context.fill(); });
  if (points.length) { context.font = `bold ${Math.max(14, width / 65)}px sans-serif`; context.fillStyle = color; context.fillText(label, points[0][0] * width + 8, points[0][1] * height + 24); }
}

byId("zone-image").addEventListener("load", () => {
  const image = byId("zone-image"); const canvas = byId("zone-canvas");
  canvas.width = image.naturalWidth; canvas.height = image.naturalHeight;
  byId("zone-stage").style.aspectRatio = `${image.naturalWidth} / ${image.naturalHeight}`;
  drawZoneCanvas();
});

async function refreshZoneFrame() {
  try {
    const response = await fetch("/api/zones/frame", { cache: "no-store" });
    if (!response.ok) { const result = await response.json(); throw new Error(result.error || "Could not capture a camera frame."); }
    if (zoneObjectUrl) URL.revokeObjectURL(zoneObjectUrl);
    zoneObjectUrl = URL.createObjectURL(await response.blob());
    byId("zone-image").src = zoneObjectUrl;
    setZoneMessage("Frame loaded. Draw zones by clicking points on the image.");
  } catch (error) {
    byId("zone-image").removeAttribute("src");
    byId("zone-hint").hidden = false;
    setZoneMessage(error.message, true);
  }
}

function setZoneMessage(text, isError = false) {
  const message = byId("zone-message"); message.textContent = text; message.classList.toggle("error", isError);
}

byId("zone-canvas").addEventListener("click", (event) => {
  const rect = event.currentTarget.getBoundingClientRect();
  if (!rect.width || !rect.height) return;
  draftPoints.push([(event.clientX - rect.left) / rect.width, (event.clientY - rect.top) / rect.height]);
  drawZoneCanvas();
});
byId("zone-kind").addEventListener("change", () => { draftPoints = []; editIndex = null; drawZoneCanvas(); });
byId("new-zone").addEventListener("click", () => {
  const kind = byId("zone-kind").value;
  draftPoints = []; editIndex = null;
  byId("zone-name").value = defaultZoneLabel(kind, currentZones[kind].length);
  setZoneMessage("Click at least three points, then finish the polygon."); drawZoneCanvas();
});
byId("clear-points").addEventListener("click", () => { draftPoints = []; editIndex = null; drawZoneCanvas(); });
byId("finish-zone").addEventListener("click", () => {
  if (draftPoints.length < 3) { setZoneMessage("A polygon needs at least three points.", true); return; }
  const kind = byId("zone-kind").value;
  const polygon = draftPoints.map(([x, y]) => [Number(x.toFixed(5)), Number(y.toFixed(5))]);
  const name = byId("zone-name").value.trim() || defaultZoneLabel(kind, editIndex === null ? currentZones[kind].length : editIndex);
  if (editIndex === null) {
    currentZones[kind].push(polygon);
    currentZones.names[kind].push(name);
  } else {
    currentZones[kind][editIndex] = polygon;
    currentZones.names[kind][editIndex] = name;
  }
  draftPoints = []; editIndex = null; renderZoneList(); drawZoneCanvas(); setZoneMessage("Polygon updated locally. Save changes to persist it.");
});
byId("zone-frame-refresh").addEventListener("click", refreshZoneFrame);
byId("reload-zones").addEventListener("click", () => { draftPoints = []; editIndex = null; loadZones(); });
byId("save-zones").addEventListener("click", async () => {
  try {
    currentZones = await requestJson("/api/zones", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(currentZones) });
    renderZoneList(); drawZoneCanvas(); setZoneMessage("Zones saved to zones.json.");
  } catch (error) { setZoneMessage(error.message, true); }
});

byId("report-filters").addEventListener("submit", async (event) => {
  event.preventDefault();
  const params = new URLSearchParams();
  if (byId("report-start").value) params.set("start", byId("report-start").value);
  if (byId("report-end").value) params.set("end", byId("report-end").value);
  if (byId("report-type").value) params.set("type", byId("report-type").value);
  const message = byId("report-message"); message.textContent = "Generating from the current event log..."; message.classList.remove("error");
  try {
    const response = await fetch(`/api/reports/export?${params}`, { cache: "no-store" });
    if (!response.ok) { const result = await response.json(); throw new Error(result.error || "Report generation failed."); }
    const blob = await response.blob(); const link = document.createElement("a"); link.href = URL.createObjectURL(blob);
    link.download = response.headers.get("Content-Disposition")?.match(/filename="?([^";]+)"?/)?.[1] || "binary_raiders_report.xlsx";
    link.click(); setTimeout(() => URL.revokeObjectURL(link.href), 60000); message.textContent = "Excel report downloaded.";
  } catch (error) { message.textContent = error.message; message.classList.add("error"); }
});

function showBlockedHoursSettings(settings) {
  byId("blocked-hours-enabled").checked = settings.enabled;
  byId("blocked-hours-start").value = settings.start;
  byId("blocked-hours-end").value = settings.end;
  const overnight = settings.start > settings.end ? " · overnight" : "";
  byId("blocked-hours-active").textContent = settings.enabled
    ? `Active: ${settings.start} to ${settings.end}${overnight}`
    : `Disabled · saved window ${settings.start} to ${settings.end}${overnight}`;
}

async function loadBlockedHoursSettings() {
  try {
    showBlockedHoursSettings(await requestJson("/api/settings/blocked-hours"));
    byId("blocked-hours-message").textContent = "Settings persist across dashboard restarts.";
    byId("blocked-hours-message").classList.remove("error");
  } catch (error) {
    byId("blocked-hours-message").textContent = error.message;
    byId("blocked-hours-message").classList.add("error");
  }
}

byId("blocked-hours-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const message = byId("blocked-hours-message");
  const settings = {
    enabled: byId("blocked-hours-enabled").checked,
    start: byId("blocked-hours-start").value,
    end: byId("blocked-hours-end").value,
  };
  try {
    showBlockedHoursSettings(await requestJson("/api/settings/blocked-hours", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(settings),
    }));
    message.textContent = "Schedule saved and applied to monitoring.";
    message.classList.remove("error");
  } catch (error) {
    message.textContent = error.message;
    message.classList.add("error");
  }
});

function updateClock() { byId("clock").textContent = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "medium" }).format(new Date()); }
updateClock(); updateStatus(); loadRecentEvents();
setInterval(updateClock, 1000); setInterval(updateStatus, 2000); setInterval(loadRecentEvents, 10000);
