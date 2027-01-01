/* TalkyHands v2.0 — Main Frontend Application Controller.
 * Auth + Dashboard + Two-Way Conversation + Live Translator (2-hand + debounce + hold SOS)
 * + Avatar & WebSocket Alerts + Smart Notes & Flashcards + Custom Sign Trainer
 * + Web Audio & WAV A/B Denoiser + Actionable Emergency SOS + Offline Sync.
 */

const TOKEN_KEY = "talkyhands_token_v2";
const QUEUE_KEY = "talkyhands_offline_queue_v2";
const CACHE_SIGNS_KEY = "talkyhands_signs_cache_v2";

const state = {
  token: localStorage.getItem(TOKEN_KEY) || "",
  user: null,
  language: "en-IN",
  simulatedOffline: false,
  allSigns: [],
  customSamples: [],
  lastEmotion: { emotion: "Calm", expression: "neutral", speech_rate: 0.96, speech_pitch: 1.0, emoji: "😌" },
  lastNote: null,
  ws: null,
  wsRetryTimer: null,
  lectureRecognition: null,
  lectureActive: false,
  conversation: [],
  frameHistory: [],
  sosHoldTimer: null,
  sosHoldInterval: null,
  syncQueue: loadQueue(),
};

window.TALKYHANDS_STATE = state;

function loadQueue() {
  try {
    return JSON.parse(localStorage.getItem(QUEUE_KEY)) || { custom_signs: [], notes: [], emergencies: [], translations: [] };
  } catch {
    return { custom_signs: [], notes: [], emergencies: [], translations: [] };
  }
}

function saveQueue() {
  localStorage.setItem(QUEUE_KEY, JSON.stringify(state.syncQueue));
  updateOfflineUI();
}

function queueCount() {
  return (
    (state.syncQueue.custom_signs || []).length +
    (state.syncQueue.notes || []).length +
    (state.syncQueue.emergencies || []).length +
    (state.syncQueue.translations || []).length
  );
}

function isOffline() {
  return state.simulatedOffline || !navigator.onLine;
}

const $ = (id) => document.getElementById(id);

function showToast(msg, kind = "default") {
  const stack = $("toast-stack");
  if (!stack) return;
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.textContent = msg;
  stack.appendChild(el);
  setTimeout(() => el.remove(), 3500);
}

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function speakWithEmotion(text, emo = state.lastEmotion, lang = state.language) {
  if (!("speechSynthesis" in window) || !text) return;
  try {
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = lang || "en-IN";
    u.rate = Number(emo.speech_rate) || 0.96;
    u.pitch = Number(emo.speech_pitch) || 1.0;
    window.speechSynthesis.speak(u);
  } catch {
    // ignore speech synthesis issues
  }
}

async function apiFetch(path, options = {}) {
  if (isOffline()) throw new Error("OFFLINE_MODE");
  const headers = new Headers(options.headers || {});
  if (state.token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${state.token}`);
  }
  const res = await fetch(path, { ...options, headers });
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const json = await res.json();
      msg = json.detail || msg;
    } catch {
      const errText = await res.text();
      if (errText) msg = errText;
    }
    throw new Error(msg);
  }
  return res.json();
}

// ---------- Offline Fallback Engines ----------

function localExtractFingers(lm) {
  if (!lm || lm.length < 63) return [0.5, 0.5, 0.5, 0.5, 0.5];
  const dist = (i, j) => Math.hypot(lm[i * 3] - lm[j * 3], lm[i * 3 + 1] - lm[j * 3 + 1], (lm[i * 3 + 2] || 0) - (lm[j * 3 + 2] || 0));
  const thumbExt = Math.max(0, Math.min(1, (dist(4, 17) / Math.max(dist(2, 17), 1e-4) - 0.85) / 0.75));
  const pairs = [[8, 6], [12, 10], [16, 14], [20, 18]];
  return [
    thumbExt,
    ...pairs.map(([tip, pip]) => Math.max(0, Math.min(1, (dist(tip, 0) / Math.max(dist(pip, 0), 1e-4) - 0.9) / 0.42))),
  ];
}

function localPredict(landmarks) {
  const fingers = localExtractFingers(landmarks);
  const pool = state.allSigns.length ? state.allSigns : window.SIGNS_DATA.builtins;
  let best = null;
  let bestConf = -1;
  for (const s of pool) {
    const pat = s.pattern || [0.5, 0.5, 0.5, 0.5, 0.5];
    const diff = pat.reduce((acc, p, i) => acc + Math.abs(fingers[i] - p), 0) / 5;
    const conf = Math.max(0, Math.min(0.95, 1 - diff * 1.12));
    if (conf > bestConf) {
      bestConf = conf;
      best = s;
    }
  }
  const chosen = best || window.SIGNS_DATA.builtins[0];
  const phrase = state.language.startsWith("hi") ? (chosen.phrase_hi || chosen.phrase) : chosen.phrase;
  return {
    prediction: {
      label: chosen.label,
      phrase,
      phrase_en: chosen.phrase,
      category: chosen.category || "Daily",
      emergency: Boolean(chosen.emergency),
      confidence: Number(Math.max(0.45, bestConf).toFixed(3)),
      source: "offline_geometric",
      finger_states: fingers.map((x) => Number(x.toFixed(2))),
      top_alternatives: [],
    },
    emotion: localEmotion(chosen.phrase, chosen.label),
    auto_emergency_suggested: Boolean(chosen.emergency),
  };
}

function localEmotion(text = "", sign = "") {
  const s = `${text} ${sign}`.toLowerCase();
  if (/(emergency|pain|fire|danger|breathe|hurt|sos|ambulance|दर्द|आपातकाल|खतरा)/.test(s)) {
    return { emotion: "Distressed", expression: "distressed", emoji: "🚨", confidence: 0.84, speech_rate: 1.24, speech_pitch: 1.22, reasons: ["Urgent local cue"] };
  }
  if (/(help|urgent|now|stop|doctor|alert|quick|मदद|डॉक्टर|तुरंत)/.test(s)) {
    return { emotion: "Urgent", expression: "urgent", emoji: "⚡", confidence: 0.78, speech_rate: 1.18, speech_pitch: 1.12, reasons: ["High-priority local cue"] };
  }
  if (/(thank|love|good|hello|happy|nice|नमस्ते|धन्यवाद|अच्छा)/.test(s)) {
    return { emotion: "Happy", expression: "happy", emoji: "😊", confidence: 0.76, speech_rate: 1.04, speech_pitch: 1.16, reasons: ["Positive local cue"] };
  }
  if (/(\?|where|what|why|sorry|lost|confused|कहाँ|क्या)/.test(s)) {
    return { emotion: "Confused", expression: "confused", emoji: "🤔", confidence: 0.72, speech_rate: 0.90, speech_pitch: 1.08, reasons: ["Question / unsure cue"] };
  }
  return { emotion: "Calm", expression: "neutral", emoji: "😌", confidence: 0.70, speech_rate: 0.96, speech_pitch: 1.0, reasons: ["Offline baseline"] };
}

function localCorrect(text) {
  const map = { hlop: "help", hlp: "help", wter: "water", docter: "doctor", hospitl: "hospital", pls: "please", u: "you", thnk: "thank" };
  const changes = [];
  const fixed = text.trim().split(/\s+/).map((tok) => {
    const low = tok.toLowerCase().replace(/[^a-z']/g, "");
    if (map[low]) {
      changes.push({ from: tok, to: map[low], type: "spelling" });
      return map[low];
    }
    return tok.toLowerCase();
  });
  let sentence = fixed.join(" ");
  if (sentence) sentence = sentence[0].toUpperCase() + sentence.slice(1) + (/[.!?।]$/.test(sentence) ? "" : ".");
  return { original: text, corrected: sentence, changes, grammar_applied: true, confidence: 0.86, engine: "offline_rules" };
}

function localSummarizeNotes(transcript, customTitle = "") {
  const sents = transcript.split(/(?<=[.!?।])\s+/).filter((x) => x.trim().length > 5);
  const actions = sents.filter((s) => /(submit|due|deadline|friday|monday|exam|quiz|read|bring|prepare)/i.test(s));
  return {
    title: customTitle || "Offline Classroom Note",
    summary: sents.slice(0, 2).join(" ") || transcript.slice(0, 180),
    key_points: sents.slice(0, 4),
    action_items: actions.slice(0, 4),
    glossary: [{ term: "Offline Note", sign_token: "CLASS", definition: "Drafted locally; will sync to FastAPI when back online." }],
    quiz: [{ question: "What is the main topic of this note?", answer: sents[0] || transcript.slice(0, 100) }],
    raw_transcript: transcript,
    engine: "offline_local",
    created_at: new Date().toISOString(),
  };
}

// ---------- Auth & Profile ----------

function showAuthScreen(open) {
  $("auth-screen").classList.toggle("open", open);
}

function showAuthError(msg) {
  const el = $("auth-error");
  if (!msg) {
    el.style.display = "none";
    el.textContent = "";
    return;
  }
  el.style.display = "block";
  el.textContent = msg;
}

function applyUserUI(user) {
  state.user = user;
  if (!user) return;
  const initials = (user.name || "U").trim().split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase();
  $("sidebar-user-avatar").textContent = initials;
  $("sidebar-user-name").textContent = user.name || "User";
  $("sidebar-user-role").textContent = user.role || "Member";
  $("dash-greeting").textContent = `Welcome back, ${(user.name || "User").split(" ")[0]}!`;
  setLanguage(user.preferred_lang || state.language, false);

  const contactText = user.emergency_contact_phone
    ? `${user.emergency_contact_name || "Emergency Contact"} (${user.emergency_contact_phone})`
    : "No contact saved yet — click Edit Contact to configure SMS/WhatsApp SOS.";
  $("sos-contact-banner").textContent = `Configured contact: ${contactText}`;
  $("dash-emergency-card").innerHTML = user.emergency_contact_phone
    ? `<strong style="color:var(--ink);">${escapeHtml(user.emergency_contact_name || "Emergency Contact")}</strong><br><span class="mono">${escapeHtml(user.emergency_contact_phone)}</span><br><span style="font-size:0.74rem;color:var(--emerald);font-weight:700;">● Ready for instant SMS &amp; WhatsApp GPS SOS</span>`
    : `<span style="color:var(--amber);font-weight:600;">No emergency contact phone configured yet.</span><br>Add one so SOS alerts open pre-addressed to your family or caregiver.`;
}

function setLanguage(lang, showNotice = true) {
  state.language = lang === "hi-IN" ? "hi-IN" : "en-IN";
  $("lang-btn-en").classList.toggle("active", state.language === "en-IN");
  $("lang-btn-hi").classList.toggle("active", state.language === "hi-IN");
  $("convo-lang-pill").textContent = `Language: ${state.language === "hi-IN" ? "हिंदी (HI)" : "EN (IN)"}`;
  if (showNotice) {
    showToast(state.language === "hi-IN" ? "Hindi (हिंदी) mode active" : "English (India) mode active", "success");
  }
}

async function handleAuthSuccess(data) {
  state.token = data.token;
  localStorage.setItem(TOKEN_KEY, data.token);
  applyUserUI(data.user);
  showAuthError("");
  showAuthScreen(false);
  await Promise.all([loadDashboard(), loadSigns(), loadNotifications(), loadNotes(), loadEmergencyLogs()]);
  connectWebSocket();
  showToast(`Welcome, ${data.user.name}!`, "success");
}

function openProfileModal() {
  if (!state.user) return;
  $("prof-name").value = state.user.name || "";
  $("prof-role").value = state.user.role || "Student / User";
  $("prof-lang").value = state.user.preferred_lang || state.language;
  $("prof-em-name").value = state.user.emergency_contact_name || "";
  $("prof-em-phone").value = state.user.emergency_contact_phone || "";
  $("profile-modal").classList.add("open");
}

async function restoreSession() {
  if (!state.token) {
    showAuthScreen(true);
    return false;
  }
  try {
    const res = await apiFetch("/api/auth/me");
    applyUserUI(res.user);
    showAuthScreen(false);
    return true;
  } catch {
    state.token = "";
    localStorage.removeItem(TOKEN_KEY);
    showAuthScreen(true);
    return false;
  }
}

// ---------- Navigation ----------

function switchView(viewName) {
  document.querySelectorAll(".view-panel").forEach((el) => el.classList.remove("active"));
  document.querySelectorAll(".nav-tab").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === viewName);
  });
  const target = $(`view-${viewName}`);
  if (target) target.classList.add("active");
  if (viewName === "dashboard") loadDashboard();
}

// ---------- Engines ----------

let miniAvatar = null;
let heroAvatar = null;
let convoAvatar = null;
let camera = null;
let denoiser = null;

function renderGlossQueue(activeIdx, queue) {
  const container = $("avatar-gloss-queue");
  container.innerHTML = "";
  queue.forEach((item, idx) => {
    const span = document.createElement("span");
    span.className = "gloss-token" + (idx === activeIdx ? " active" : idx < activeIdx ? " done" : "");
    span.textContent = item.label;
    container.appendChild(span);
  });
}

function initEngines() {
  miniAvatar = new window.SignAvatar($("mini-avatar-canvas"), $("mini-avatar-caption"));
  convoAvatar = new window.SignAvatar($("convo-avatar-canvas"), $("convo-avatar-caption"));
  heroAvatar = new window.SignAvatar($("hero-avatar-canvas"), $("hero-avatar-caption"), {
    onTokenChange: renderGlossQueue,
  });

  camera = new window.SignCamera($("webcam-video"), $("landmark-canvas"), {
    onStatus: (msg) => {
      $("camera-status-text").textContent = msg;
      $("hud-mode").textContent = camera.active ? "LIVE TRACKING" : "STANDBY";
    },
    onLandmarks: (flat, speed, sequence, handCount) => {
      $("hud-source").textContent = `${handCount} HAND${handCount > 1 ? "S" : ""} · 21 PTS`;
      runRecognition(flat, speed, { fromWebcam: true, sequence });
    },
  });

  denoiser = new window.AudioDenoiserEngine($("wave-raw"), $("wave-clean"), (m) => {
    $("metric-nr").textContent = `${m.reductionDb} dB`;
    $("metric-gate").textContent = m.gateState;
  });
  denoiser.stop();
}

// ---------- Dashboard ----------

async function loadDashboard() {
  try {
    const data = await apiFetch("/api/dashboard/summary");
    $("kpi-translations").textContent = data.counts.translations;
    $("kpi-custom-signs").textContent = data.counts.custom_signs;
    $("kpi-notes").textContent = data.counts.notes;
    $("kpi-alerts").textContent = data.counts.notifications + data.counts.emergencies;
    $("kpi-avg-conf").textContent = `Avg confidence: ${Math.round((data.avg_confidence || 0) * 100)}%`;
    $("kpi-em-count").textContent = `${data.counts.emergencies} emergency incident(s)`;
    $("dash-ai-pill").textContent = data.ai.configured ? `AI Engine: ${data.ai.model}` : "AI Engine: Offline Local Ready";
    $("dash-model-pill").textContent = `Model: ${data.model.engine_label}`;

    // Emotion bars
    const barsEl = $("dash-emotion-bars");
    const entries = Object.entries(data.emotion_breakdown || {});
    const total = entries.reduce((acc, [, v]) => acc + v, 0) || 1;
    barsEl.innerHTML = entries.length
      ? entries.map(([emo, cnt]) => {
          const pct = Math.round((cnt / total) * 100);
          return `<div class="bar-row"><strong>${escapeHtml(emo)}</strong><div class="bar-track"><div class="bar-fill ${emo.toLowerCase()}" style="width:${pct}%"></div></div><span class="mono" style="text-align:right;font-size:0.74rem;">${cnt}</span></div>`;
        }).join("")
      : `<div class="empty-state">No translation emotions logged yet.</div>`;

    // Top signs
    const topEl = $("dash-top-signs");
    topEl.innerHTML = (data.top_signs || []).length
      ? data.top_signs.map((s) => `<span class="stat-tag">${escapeHtml(s.label)} <span>${s.count}</span></span>`).join("")
      : `<div class="empty-state">Sign or translate to build sign frequency stats.</div>`;

    // Recent translations
    const trEl = $("dash-recent-translations");
    trEl.innerHTML = (data.recent_translations || []).length
      ? data.recent_translations.map((t) => `<div class="log-item"><strong>${escapeHtml(t.corrected_text)}</strong><br><span class="mono" style="font-size:0.68rem;color:var(--ink-muted);">${escapeHtml(t.raw_gloss)} · ${escapeHtml(t.emotion)} · ${escapeHtml(t.source)}</span></div>`).join("")
      : `<div class="empty-state">No translations yet.</div>`;

    // Recent notes
    const rnEl = $("dash-recent-notes");
    rnEl.innerHTML = (data.recent_notes || []).length
      ? data.recent_notes.map((n) => `<div class="log-item"><strong>${escapeHtml(n.title)}</strong><br><span class="mono" style="font-size:0.68rem;color:var(--ink-muted);">${new Date(n.created_at).toLocaleString()}</span></div>`).join("")
      : `<div class="empty-state">No classroom notes saved yet.</div>`;
  } catch {
    $("dash-ai-pill").textContent = "AI Engine: Offline Mode";
  }
}

// ---------- Offline Status & Auto-Sync ----------

function updateOfflineUI() {
  const chip = $("btn-offline-toggle");
  const label = $("offline-label");
  const badge = $("sync-badge");
  const offline = isOffline();
  chip.classList.toggle("offline", offline);
  label.textContent = state.simulatedOffline ? "Offline (Sim)" : offline ? "Offline" : "Online";
  const count = queueCount();
  if (count > 0) {
    badge.style.display = "inline";
    badge.textContent = `(${count})`;
  } else {
    badge.style.display = "none";
  }
}

async function flushOfflineQueue() {
  if (isOffline() || queueCount() === 0) return;
  try {
    const res = await apiFetch("/api/sync", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(state.syncQueue),
    });
    state.syncQueue = { custom_signs: [], notes: [], emergencies: [], translations: [] };
    saveQueue();
    const s = res.synced;
    showToast(`Synced: ${s.custom_signs} signs, ${s.notes} notes, ${s.translations} translations, ${s.emergencies} SOS`, "success");
    await Promise.all([loadDashboard(), loadSigns(), loadNotes(), loadEmergencyLogs()]);
  } catch {
    // Keep queued
  }
}

// ---------- Live Recognition, Debounce & SOS Hold Countdown ----------

function cancelSosHold() {
  clearInterval(state.sosHoldInterval);
  clearTimeout(state.sosHoldTimer);
  state.sosHoldInterval = null;
  state.sosHoldTimer = null;
  $("sos-hold-banner").classList.remove("open");
}

function startSosCountdown(label, phrase) {
  if (state.sosHoldTimer) return;
  let secs = 3;
  $("sos-hold-banner").classList.add("open");
  $("sos-hold-text").textContent = `${label} sign detected! Triggering SOS in ${secs}s…`;
  state.sosHoldInterval = setInterval(() => {
    secs -= 1;
    if (secs > 0) $("sos-hold-text").textContent = `${label} sign detected! Triggering SOS in ${secs}s…`;
  }, 1000);
  state.sosHoldTimer = setTimeout(() => {
    cancelSosHold();
    triggerEmergency("Sign-Triggered SOS", phrase);
  }, 3000);
}

async function runRecognition(landmarks, gestureSpeed = 0.35, opts = {}) {
  const fromWebcam = Boolean(opts.fromWebcam);
  let result;
  try {
    result = await apiFetch("/api/recognize", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        landmarks,
        gesture_speed: gestureSpeed,
        language: state.language,
        sequence: opts.sequence || null,
      }),
    });
  } catch {
    result = localPredict(landmarks);
  }

  const pred = result.prediction;
  const emo = result.emotion;
  state.lastEmotion = emo;

  $("hud-predicted-label").textContent = pred.label;
  $("hud-predicted-conf").textContent = `${Math.round(pred.confidence * 100)}%`;
  if (!fromWebcam) {
    $("hud-source").textContent = pred.source.replace(/_/g, " ").toUpperCase();
  }

  const alts = (pred.top_alternatives || []).map((a) => `${a.label} ${Math.round(a.confidence * 100)}%`).join(" · ");
  $("hud-alternatives").textContent = alts || "Top match";

  (pred.finger_states || []).forEach((v, i) => {
    const fill = $(`fb-${i}`);
    if (fill) fill.style.width = `${Math.round(Math.max(0, Math.min(1, v)) * 100)}%`;
  });

  applyEmotionUI(emo);
  miniAvatar.setEmotion(emo.expression);
  miniAvatar.showPose(pred.label, 1.4);
  heroAvatar.setEmotion(emo.expression);

  // Temporal stability debouncing for webcam (requires 2 matching consecutive frames)
  let acceptToken = !fromWebcam;
  if (fromWebcam) {
    state.frameHistory.push(pred.label);
    if (state.frameHistory.length > 3) state.frameHistory.shift();
    const stable = state.frameHistory.length >= 2 && state.frameHistory.slice(-2).every((x) => x === pred.label);
    if (stable && pred.confidence >= 0.65) acceptToken = true;
  }

  if (acceptToken) {
    const glossEl = $("gloss-input");
    const cur = glossEl.value.trim();
    const lastWord = cur.split(/\s+/).slice(-1)[0];
    if (!fromWebcam || lastWord !== pred.label) {
      glossEl.value = cur ? `${cur} ${pred.label}` : pred.label;
    }
    if ($("chk-auto-speak").checked && (!fromWebcam || pred.confidence >= 0.72)) {
      speakWithEmotion(pred.phrase || pred.label, emo, state.language);
    }
    if (result.auto_emergency_suggested && pred.label === "EMERGENCY") {
      startSosCountdown(pred.label, pred.phrase);
    }
  }
}

function applyEmotionUI(emo) {
  $("emo-emoji").textContent = emo.emoji || "😌";
  $("emo-label").textContent = emo.emotion || "Calm";
  $("emo-reason").textContent = (emo.reasons && emo.reasons[0]) || "Baseline prosody";
  $("emo-conf").textContent = `Confidence: ${Math.round((emo.confidence || 0.7) * 100)}%`;
  $("emo-prosody").textContent = `rate ${(emo.speech_rate || 0.96).toFixed(2)} · pitch ${(emo.speech_pitch || 1.0).toFixed(2)}`;
}

async function runErrorCorrection(rawOverride = null, target = "translator") {
  const raw = (rawOverride !== null ? rawOverride : $("gloss-input").value).trim();
  if (!raw) return showToast("Enter or sign a few words first.", "warn");

  let data;
  try {
    data = await apiFetch("/api/correct", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: raw, language: state.language, save_history: true }),
    });
  } catch {
    data = localCorrect(raw);
    state.syncQueue.translations.push({
      raw_gloss: raw,
      corrected_text: data.corrected,
      language: state.language,
      emotion: state.lastEmotion.emotion || "Calm",
      confidence: data.confidence || 0.86,
      source: "offline_rules",
    });
    saveQueue();
  }

  let emo = localEmotion(data.corrected);
  try {
    emo = await apiFetch("/api/emotion", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: data.corrected }),
    });
  } catch {
    // use localEmotion
  }
  state.lastEmotion = emo;

  if (target === "translator") {
    $("correction-output").style.display = "block";
    $("correction-text").textContent = data.corrected;
    $("correction-engine").textContent = data.engine === "gemini_ai" ? "Gemini AI" : "Offline Rules";
    $("correction-conf").textContent = `${Math.round((data.confidence || 0.94) * 100)}%`;

    const diffsEl = $("correction-diffs");
    diffsEl.innerHTML = "";
    if (data.changes && data.changes.length) {
      data.changes.forEach((c) => {
        const tag = document.createElement("span");
        tag.className = "diff-tag";
        tag.textContent = `${c.from} → ${c.to}`;
        diffsEl.appendChild(tag);
      });
    } else {
      const tag = document.createElement("span");
      tag.className = "diff-tag";
      tag.textContent = "Clean grammar";
      diffsEl.appendChild(tag);
    }
    applyEmotionUI(emo);
    miniAvatar.setEmotion(emo.expression);
  }
  return { data, emo };
}

// ---------- Two-Way Conversation ----------

function appendConvoBubble(side, text, meta) {
  const feed = $("convo-feed");
  const empty = feed.querySelector(".empty-state");
  if (empty) empty.remove();

  const div = document.createElement("div");
  div.className = `convo-bubble ${side}`;
  div.innerHTML = `<span class="convo-bubble-meta">${escapeHtml(meta)}</span>${escapeHtml(text)}`;
  feed.appendChild(div);
  feed.scrollTop = feed.scrollHeight;
  state.conversation.push({ side, text, meta });
}

function renderConvoSignPad() {
  const pad = $("convo-sign-pad");
  if (!pad) return;
  pad.innerHTML = "";
  const items = state.allSigns.slice(0, 10);
  items.forEach((s) => {
    const btn = document.createElement("button");
    btn.className = "sign-chip" + (s.emergency ? " emergency" : s.is_custom ? " custom" : "");
    btn.innerHTML = `<span class="sign-chip-label">${escapeHtml(s.label)}</span><span class="sign-chip-cat">${escapeHtml(s.category)}</span>`;
    btn.addEventListener("click", () => {
      const cur = $("convo-signer-input").value.trim();
      $("convo-signer-input").value = cur ? `${cur} ${s.label}` : s.label;
    });
    pad.appendChild(btn);
  });
}

// ---------- Signs Loading & Demo Pad ----------

async function loadSigns() {
  try {
    const data = await apiFetch("/api/signs");
    state.allSigns = data.signs || [];
    localStorage.setItem(CACHE_SIGNS_KEY, JSON.stringify(state.allSigns));
    $("pill-engine").textContent = `Engine: ${data.model.engine_label}`;
    $("pill-classes").textContent = `${data.model.total_classes} signs ready`;
  } catch {
    try {
      state.allSigns = JSON.parse(localStorage.getItem(CACHE_SIGNS_KEY)) || window.SIGNS_DATA.builtins;
    } catch {
      state.allSigns = window.SIGNS_DATA.builtins;
    }
    $("pill-engine").textContent = "Engine: Offline Local";
    $("pill-classes").textContent = `${state.allSigns.length} cached signs`;
  }
  renderDemoSignPad();
  renderConvoSignPad();
  renderCustomSignsList();
}

function renderDemoSignPad() {
  const pad = $("demo-sign-pad");
  pad.innerHTML = "";
  state.allSigns.forEach((s) => {
    const btn = document.createElement("button");
    btn.className = "sign-chip" + (s.emergency ? " emergency" : s.is_custom ? " custom" : "");
    btn.innerHTML = `<span class="sign-chip-label">${escapeHtml(s.label)}</span><span class="sign-chip-cat">${escapeHtml(s.category)}</span>`;
    btn.addEventListener("click", () => {
      const lm = window.SIGNS_DATA.buildSyntheticLandmarks(s.pattern || [1, 1, 1, 1, 1], 0.008, s.spread ?? 0.5);
      runRecognition(lm, s.emergency ? 0.82 : 0.35, { fromWebcam: false });
    });
    pad.appendChild(btn);
  });
}

function renderCustomSignsList() {
  const container = $("custom-signs-list");
  const customs = state.allSigns.filter((s) => s.is_custom);
  if (!customs.length) {
    container.innerHTML = `<div class="empty-state">No custom signs trained yet. Teach one above!</div>`;
    return;
  }
  container.innerHTML = "";
  customs.forEach((s) => {
    const div = document.createElement("div");
    div.className = "log-item";
    div.style.display = "flex";
    div.style.justifyContent = "space-between";
    div.style.alignItems = "center";
    div.innerHTML = `<div><strong>${escapeHtml(s.label)}</strong> · ${escapeHtml(s.phrase)}<br><span class="mono" style="font-size:0.7rem;color:var(--ink-muted);">${escapeHtml(s.category)} · ${s.sample_count} sample(s)</span></div>`;
    const del = document.createElement("button");
    del.className = "btn btn-sm";
    del.textContent = "Delete";
    del.addEventListener("click", async () => {
      try {
        await apiFetch(`/api/signs/${encodeURIComponent(s.label)}`, { method: "DELETE" });
        showToast(`Deleted custom sign "${s.label}"`, "success");
        loadSigns();
      } catch {
        showToast("Reconnect to delete server-side custom signs.", "warn");
      }
    });
    div.appendChild(del);
    container.appendChild(div);
  });
}

// ---------- Sign-to-Notification & WebSockets ----------

function connectWebSocket() {
  const pill = $("ws-status-pill");
  if (isOffline()) {
    pill.textContent = "Alerts WS: offline";
    return;
  }
  if (state.ws && state.ws.readyState === WebSocket.OPEN) return;
  const proto = location.protocol === "https:" ? "wss" : "ws";
  try {
    state.ws = new WebSocket(`${proto}://${location.host}/ws/notifications`);
    state.ws.onopen = () => {
      pill.textContent = "Alerts WS: live";
    };
    state.ws.onmessage = (evt) => {
      try {
        const msg = JSON.parse(evt.data);
        if (msg.type === "notification" && msg.data) loadNotifications(msg.data);
        else if (msg.type === "emergency") {
          loadEmergencyLogs();
          loadNotifications(msg.notification);
        }
      } catch {
        // ignore
      }
    };
    state.ws.onclose = () => {
      pill.textContent = "Alerts WS: reconnecting…";
      clearTimeout(state.wsRetryTimer);
      if (!isOffline()) {
        state.wsRetryTimer = setTimeout(connectWebSocket, 4000);
      }
    };
  } catch {
    pill.textContent = "Alerts WS: unavailable";
  }
}

async function loadNotifications(autoPlayItem = null) {
  let list = [];
  try {
    const res = await apiFetch("/api/notifications");
    list = res.notifications || [];
  } catch {
    list = [];
  }
  const container = $("notif-list");
  if (!list.length) {
    container.innerHTML = `<div class="empty-state">No notifications yet. Push or simulate one above!</div>`;
    return;
  }
  container.innerHTML = "";
  list.forEach((n, idx) => {
    const card = document.createElement("div");
    const isCritical = n.priority === "critical" || n.emotion === "Distressed";
    card.className = "notif-item" + (isCritical ? " critical" : idx === 0 && autoPlayItem ? " active" : "");
    card.innerHTML = `
      <div class="notif-meta">
        <span><span class="notif-sender">${escapeHtml(n.sender)}</span> · ${escapeHtml(n.channel)}</span>
        <span class="mono">${escapeHtml(n.emotion)}</span>
      </div>
      <p class="notif-msg">${escapeHtml(n.message)}</p>
      <div class="btn-row" style="justify-content:space-between;">
        <span class="mono" style="font-size:0.68rem;color:var(--ink-muted);">Gloss: ${escapeHtml((n.gloss || []).slice(0, 6).join(" · "))}</span>
        <button class="btn btn-sm btn-soft">Sign Alert</button>
      </div>`;
    card.querySelector("button").addEventListener("click", () => playNotificationOnAvatar(n));
    container.appendChild(card);
  });
  if (autoPlayItem) playNotificationOnAvatar(autoPlayItem);
}

function playNotificationOnAvatar(n) {
  const emoKey = String(n.emotion || "Calm").toLowerCase();
  const mapped = emoKey === "calm" ? "neutral" : emoKey;
  heroAvatar.setEmotion(mapped);
  $("avatar-text-input").value = n.message;
  heroAvatar.playText(n.gloss && n.gloss.length ? n.gloss.join(" ") : n.message);
  showToast(`Signing alert from ${n.sender}`, mapped === "distressed" ? "danger" : "success");
}

async function sendNotification(sender, channel, message) {
  if (!message.trim()) return;
  try {
    const res = await apiFetch("/api/notifications", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sender, channel, message }),
    });
    switchView("avatar");
    playNotificationOnAvatar(res.notification);
    await loadNotifications();
  } catch {
    const emo = localEmotion(message);
    playNotificationOnAvatar({ sender, channel, message, emotion: emo.emotion, gloss: message.toUpperCase().split(/\s+/).slice(0, 8) });
    showToast("Offline: played notification locally on avatar.", "warn");
  }
}

// ---------- Smart Classroom Notes + Flashcards ----------

function renderStructuredNote(note) {
  state.lastNote = note;
  $("note-empty-state").style.display = "none";
  $("note-content").style.display = "block";
  $("btn-export-note-md").disabled = false;
  $("btn-copy-notes").disabled = false;

  $("note-out-title").textContent = note.title || "Structured Lecture Notes";
  $("note-out-meta").textContent = `${(note.key_points || []).length} points · ${(note.action_items || []).length} tasks · ${(note.glossary || []).length} terms · ${(note.quiz || []).length} flashcards`;
  $("note-out-summary").textContent = note.summary || "";

  const kp = $("note-out-points");
  kp.innerHTML = "";
  (note.key_points || []).forEach((p) => {
    const li = document.createElement("li");
    li.textContent = p;
    kp.appendChild(li);
  });

  const act = $("note-out-actions");
  act.innerHTML = "";
  if (note.action_items && note.action_items.length) {
    note.action_items.forEach((a) => {
      const li = document.createElement("li");
      li.textContent = a;
      act.appendChild(li);
    });
  } else {
    act.innerHTML = `<li style="color:var(--ink-muted);">No explicit deadlines or assignments detected.</li>`;
  }

  const gl = $("note-out-glossary");
  gl.innerHTML = "";
  (note.glossary || []).forEach((g) => {
    const card = document.createElement("div");
    card.className = "glossary-card";
    card.innerHTML = `
      <div class="glossary-card-top">
        <span class="glossary-term">${escapeHtml(g.term)}</span>
        <button class="btn btn-sm btn-soft" style="padding:0.18rem 0.45rem;font-size:0.7rem;">Sign</button>
      </div>
      <p class="glossary-def">${escapeHtml(g.definition)}</p>`;
    card.querySelector("button").addEventListener("click", () => {
      switchView("avatar");
      $("avatar-text-input").value = g.term;
      heroAvatar.setEmotion("neutral");
      heroAvatar.playText(g.sign_token || g.term);
    });
    gl.appendChild(card);
  });

  const qz = $("note-out-quiz");
  qz.innerHTML = "";
  (note.quiz || []).forEach((item) => {
    const card = document.createElement("div");
    card.className = "quiz-card";
    card.innerHTML = `<p class="quiz-q">${escapeHtml(item.question)}</p><p class="quiz-a">${escapeHtml(item.answer)}</p><button type="button" class="btn btn-sm" style="margin-top:6px;">Reveal Answer</button>`;
    const btn = card.querySelector("button");
    btn.addEventListener("click", () => {
      const open = card.classList.toggle("revealed");
      btn.textContent = open ? "Hide Answer" : "Reveal Answer";
    });
    qz.appendChild(card);
  });
}

async function generateNotes() {
  const transcript = $("lecture-transcript").value.trim();
  const title = $("note-title-input").value.trim();
  if (transcript.length < 10) return showToast("Paste or dictate at least one lecture sentence.", "warn");
  try {
    const res = await apiFetch("/api/notes/summarize", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ transcript, title, language: state.language, save: true }),
    });
    renderStructuredNote(res.note);
    showToast(`Notes generated (${res.note.engine === "gemini_ai" ? "Gemini AI" : "Local Engine"})!`, "success");
    await loadNotes();
  } catch {
    const localNote = localSummarizeNotes(transcript, title);
    state.syncQueue.notes.push({ transcript, title, language: state.language, save: true });
    saveQueue();
    renderStructuredNote(localNote);
    showToast("Offline: notes generated locally & queued for sync.", "warn");
  }
}

async function loadNotes() {
  const container = $("saved-notes-list");
  try {
    const res = await apiFetch("/api/notes");
    const notes = res.notes || [];
    if (!notes.length) {
      container.innerHTML = `<div class="empty-state">No saved notes yet.</div>`;
      return;
    }
    container.innerHTML = "";
    notes.forEach((n) => {
      const row = document.createElement("div");
      row.className = "saved-note-item";
      row.innerHTML = `<div><strong style="font-size:0.86rem;">${escapeHtml(n.title)}</strong><br><span style="font-size:0.72rem;color:var(--ink-muted);">${new Date(n.created_at).toLocaleString()}</span></div>`;
      const del = document.createElement("button");
      del.className = "btn btn-sm";
      del.textContent = "Delete";
      del.addEventListener("click", async (e) => {
        e.stopPropagation();
        await apiFetch(`/api/notes/${n.id}`, { method: "DELETE" });
        loadNotes();
      });
      row.addEventListener("click", () => renderStructuredNote(n));
      row.appendChild(del);
      container.appendChild(row);
    });
  } catch {
    container.innerHTML = `<div class="empty-state">Offline — queued notes will sync when reconnected.</div>`;
  }
}

function buildMarkdown(note) {
  const lines = [
    `# ${note.title}`,
    "",
    "## Summary",
    note.summary || "",
    "",
    "## Key Takeaways",
    ...(note.key_points || []).map((p) => `- ${p}`),
    "",
    "## Action Items & Deadlines",
    ...(note.action_items || []).map((a) => `- [ ] ${a}`),
    "",
    "## Key Glossary",
    ...(note.glossary || []).map((g) => `- **${g.term}**: ${g.definition}`),
    "",
    "## Quick Revision Flashcards",
    ...(note.quiz || []).map((q) => `- **Q:** ${q.question}\n  - **A:** ${q.answer}`),
  ];
  return lines.join("\n");
}

// ---------- Emergency SOS ----------

async function getLocationCoords() {
  return new Promise((resolve) => {
    if (!navigator.geolocation) {
      return resolve({ latitude: null, longitude: null, location_label: "Location unavailable" });
    }
    const timer = setTimeout(
      () => resolve({ latitude: 28.6139, longitude: 77.2090, location_label: "Estimated campus zone (timeout fallback)" }),
      1800
    );
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        clearTimeout(timer);
        resolve({
          latitude: Number(pos.coords.latitude.toFixed(5)),
          longitude: Number(pos.coords.longitude.toFixed(5)),
          location_label: "Live browser GPS",
        });
      },
      () => {
        clearTimeout(timer);
        resolve({ latitude: null, longitude: null, location_label: "GPS permission declined" });
      },
      { timeout: 1600 }
    );
  });
}

let activeSosMessage = "";

async function triggerEmergency(alertType, message) {
  activeSosMessage = `${alertType}. ${message}`;
  $("sos-overlay").classList.add("open");
  $("sos-overlay-title").textContent = alertType;
  $("sos-overlay-msg").textContent = message;
  $("sos-overlay-sms").textContent = "Fetching GPS & preparing dispatch links…";

  speakWithEmotion(activeSosMessage, { speech_rate: 1.18, speech_pitch: 1.15 }, state.language);
  const loc = await getLocationCoords();
  $("gps-readout").textContent = loc.latitude !== null ? `GPS: ${loc.latitude}, ${loc.longitude}` : `Location: ${loc.location_label}`;

  const contactPhone = (state.user && state.user.emergency_contact_phone) || "";
  const payload = {
    alert_type: alertType,
    message,
    latitude: loc.latitude,
    longitude: loc.longitude,
    location_label: loc.location_label,
    emotion: "Distressed",
    contact_phone: contactPhone,
  };

  try {
    const res = await apiFetch("/api/emergency", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    $("sos-overlay-id").textContent = res.incident.incident_id;
    $("sos-overlay-sms").textContent = res.sms_preview;
    $("sos-link-call").href = res.tel_uri || "tel:112";
    $("sos-link-wa").href = res.whatsapp_url;
    $("sos-link-sms").href = res.sms_uri;
    if (res.maps_url) {
      $("sos-link-maps").href = res.maps_url;
      $("sos-link-maps").style.display = "inline-flex";
    } else {
      $("sos-link-maps").style.display = "none";
    }
    await loadEmergencyLogs();
    await loadNotifications();
  } catch {
    state.syncQueue.emergencies.push(payload);
    saveQueue();
    const smsText = `[OFFLINE SOS] ${alertType}: ${message} | Location: ${loc.location_label}`;
    const enc = encodeURIComponent(smsText);
    const digits = contactPhone.replace(/[^0-9]/g, "");
    $("sos-overlay-id").textContent = "SOS-OFFLINE";
    $("sos-overlay-sms").textContent = smsText;
    $("sos-link-wa").href = digits ? `https://wa.me/${digits}?text=${enc}` : `https://wa.me/?text=${enc}`;
    $("sos-link-sms").href = digits ? `sms:+${digits}?body=${enc}` : `sms:?body=${enc}`;
    $("sos-link-maps").style.display = "none";
  }
}

async function loadEmergencyLogs() {
  const el = $("emergency-logs-list");
  try {
    const res = await apiFetch("/api/emergency/logs");
    const logs = res.logs || [];
    if (!logs.length) {
      el.innerHTML = `<div class="empty-state">No emergency incidents triggered.</div>`;
      return;
    }
    el.innerHTML = logs
      .map(
        (l) => `
      <div class="log-item">
        <strong style="color:#991b1b;">${escapeHtml(l.incident_id)}</strong> · ${escapeHtml(l.alert_type)}
        <br><span>${escapeHtml(l.message)}</span>
        <br><span class="mono" style="font-size:0.7rem;color:var(--ink-muted);">${escapeHtml(l.location_label)} · ${new Date(l.created_at).toLocaleString()}</span>
      </div>`
      )
      .join("");
  } catch {
    el.innerHTML = `<div class="empty-state">Offline — queued emergency alerts will sync automatically.</div>`;
  }
}

// ---------- Event Bindings ----------

function bindEvents() {
  // Auth mode tabs
  document.querySelectorAll("[data-auth-mode]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const mode = btn.dataset.authMode;
      $("auth-tab-login").classList.toggle("active", mode === "login");
      $("auth-tab-register").classList.toggle("active", mode === "register");
      $("form-login").style.display = mode === "login" ? "flex" : "none";
      $("form-register").style.display = mode === "register" ? "flex" : "none";
      showAuthError("");
    });
  });

  $("form-login").addEventListener("submit", async (e) => {
    e.preventDefault();
    showAuthError("");
    try {
      const data = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: $("login-email").value.trim(),
          password: $("login-password").value,
        }),
      }).then(async (r) => {
        const j = await r.json();
        if (!r.ok) throw new Error(j.detail || "Login failed.");
        return j;
      });
      await handleAuthSuccess(data);
    } catch (err) {
      showAuthError(err.message);
    }
  });

  $("form-register").addEventListener("submit", async (e) => {
    e.preventDefault();
    showAuthError("");
    try {
      const data = await fetch("/api/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: $("reg-name").value.trim(),
          email: $("reg-email").value.trim(),
          password: $("reg-password").value,
          role: $("reg-role").value,
          preferred_lang: state.language,
          emergency_contact_phone: $("reg-em-phone").value.trim(),
        }),
      }).then(async (r) => {
        const j = await r.json();
        if (!r.ok) throw new Error(j.detail || "Registration failed.");
        return j;
      });
      await handleAuthSuccess(data);
    } catch (err) {
      showAuthError(err.message);
    }
  });

  $("btn-demo-login").addEventListener("click", async () => {
    showAuthError("");
    $("login-email").value = "demo@talkyhands.ai";
    $("login-password").value = "Talky@2026";
    try {
      const data = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: "demo@talkyhands.ai", password: "Talky@2026" }),
      }).then(async (r) => {
        const j = await r.json();
        if (!r.ok) throw new Error(j.detail || "Demo login failed.");
        return j;
      });
      await handleAuthSuccess(data);
    } catch (err) {
      showAuthError(err.message);
    }
  });

  // Profile modal
  $("btn-user-profile").addEventListener("click", openProfileModal);
  $("btn-dash-edit-profile").addEventListener("click", openProfileModal);
  $("btn-sos-edit-contact").addEventListener("click", openProfileModal);
  $("btn-close-profile").addEventListener("click", () => $("profile-modal").classList.remove("open"));
  $("form-profile").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await apiFetch("/api/auth/profile", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: $("prof-name").value.trim(),
          role: $("prof-role").value,
          preferred_lang: $("prof-lang").value,
          emergency_contact_name: $("prof-em-name").value.trim(),
          emergency_contact_phone: $("prof-em-phone").value.trim(),
        }),
      });
      applyUserUI(res.user);
      $("profile-modal").classList.remove("open");
      showToast("Profile & emergency contact saved!", "success");
    } catch (err) {
      showToast(`Save failed: ${err.message}`, "danger");
    }
  });

  $("btn-logout").addEventListener("click", async () => {
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
    } catch {
      // ignore
    }
    state.token = "";
    state.user = null;
    localStorage.removeItem(TOKEN_KEY);
    $("profile-modal").classList.remove("open");
    showAuthScreen(true);
    showToast("Logged out cleanly.");
  });

  // Language switch
  document.querySelectorAll("[data-lang]").forEach((btn) => {
    btn.addEventListener("click", () => setLanguage(btn.dataset.lang));
  });

  // Nav
  document.querySelectorAll("[data-view]").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });
  document.querySelectorAll("[data-view-jump], [data-view-link]").forEach((el) => {
    el.addEventListener("click", (e) => {
      e.preventDefault();
      switchView(el.dataset.viewJump || el.dataset.viewLink);
    });
  });

  $("btn-dash-refresh").addEventListener("click", loadDashboard);

  // Offline toggle
  $("btn-offline-toggle").addEventListener("click", () => {
    state.simulatedOffline = !state.simulatedOffline;
    updateOfflineUI();
    if (state.simulatedOffline) {
      showToast("Simulated Offline Mode ON — local engine & queue active.", "warn");
    } else {
      showToast("Back online — syncing queued items…", "success");
      flushOfflineQueue();
      connectWebSocket();
    }
  });
  window.addEventListener("online", () => {
    updateOfflineUI();
    flushOfflineQueue();
    connectWebSocket();
  });
  window.addEventListener("offline", updateOfflineUI);

  // Camera
  $("btn-camera-toggle").addEventListener("click", async () => {
    if (camera.active) {
      camera.stop();
      $("btn-camera-toggle").textContent = "Start Camera";
      $("camera-placeholder").style.display = "flex";
      cancelSosHold();
    } else {
      const ok = await camera.start();
      if (ok) {
        $("btn-camera-toggle").textContent = "Stop Camera";
        $("camera-placeholder").style.display = "none";
      }
    }
  });
  $("btn-cancel-sos-hold").addEventListener("click", cancelSosHold);

  // Translator actions
  $("btn-correct-text").addEventListener("click", () => runErrorCorrection(null, "translator"));
  $("btn-clear-transcript").addEventListener("click", () => {
    $("gloss-input").value = "";
    $("correction-output").style.display = "none";
    window.speechSynthesis?.cancel();
  });
  $("btn-speak-text").addEventListener("click", () => {
    const text = $("correction-output").style.display !== "none"
      ? $("correction-text").textContent
      : $("gloss-input").value.trim();
    speakWithEmotion(text, state.lastEmotion, state.language);
  });
  $("btn-send-to-avatar").addEventListener("click", () => {
    const text = $("correction-output").style.display !== "none"
      ? $("correction-text").textContent
      : $("gloss-input").value.trim();
    if (!text) return showToast("Enter or sign text first.", "warn");
    switchView("avatar");
    $("avatar-text-input").value = text;
    heroAvatar.setEmotion(state.lastEmotion.expression || "neutral");
    heroAvatar.playText(text);
  });

  // Two-Way Conversation
  $("btn-convo-signer-send").addEventListener("click", async () => {
    const raw = $("convo-signer-input").value.trim();
    if (!raw) return;
    const res = await runErrorCorrection(raw, "convo");
    const corrected = res ? res.data.corrected : raw;
    const emo = res ? res.emo : state.lastEmotion;
    appendConvoBubble("signer", corrected, `SIGNER · ${emo.emotion} · ${new Date().toLocaleTimeString()}`);
    speakWithEmotion(corrected, emo, state.language);
    convoAvatar.setEmotion(emo.expression || "neutral");
    $("convo-signer-input").value = "";
  });

  $("btn-convo-hearing-send").addEventListener("click", () => {
    const msg = $("convo-hearing-input").value.trim();
    if (!msg) return;
    appendConvoBubble("hearing", msg, `HEARING · ${new Date().toLocaleTimeString()}`);
    const emo = localEmotion(msg);
    convoAvatar.setEmotion(emo.expression || "neutral");
    convoAvatar.playText(msg);
    $("convo-hearing-input").value = "";
  });

  $("btn-convo-hearing-mic").addEventListener("click", () => {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) return showToast("SpeechRecognition is supported in Chrome/Edge.", "warn");
    const rec = new SR();
    rec.lang = state.language;
    showToast(`Listening (${state.language})…`);
    rec.onresult = (e) => {
      const text = e.results[0][0].transcript;
      $("convo-hearing-input").value = text;
      $("btn-convo-hearing-send").click();
    };
    rec.start();
  });

  $("btn-convo-clear").addEventListener("click", () => {
    state.conversation = [];
    $("convo-feed").innerHTML = `<div class="empty-state">Conversation cleared. Ready for next dialogue!</div>`;
  });

  $("btn-convo-copy").addEventListener("click", async () => {
    if (!state.conversation.length) return showToast("Nothing to copy yet.", "warn");
    const text = state.conversation.map((m) => `[${m.meta}] ${m.text}`).join("\n");
    await navigator.clipboard.writeText(text);
    showToast("Conversation transcript copied!", "success");
  });

  // Avatar & Notifications
  $("btn-avatar-play").addEventListener("click", () => {
    const txt = $("avatar-text-input").value.trim();
    if (txt) heroAvatar.playText(txt);
  });
  $("btn-avatar-stop").addEventListener("click", () => {
    heroAvatar.stop();
    $("avatar-gloss-queue").innerHTML = "";
  });
  $("avatar-speed").addEventListener("change", (e) => heroAvatar.setSpeed(e.target.value));
  document.querySelectorAll("[data-emo-test]").forEach((btn) => {
    btn.addEventListener("click", () => {
      heroAvatar.setEmotion(btn.dataset.emoTest);
      miniAvatar.setEmotion(btn.dataset.emoTest);
    });
  });

  $("btn-avatar-mic").addEventListener("click", () => {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) return showToast("SpeechRecognition is supported in Chrome/Edge.", "warn");
    const rec = new SR();
    rec.lang = state.language;
    showToast(`Listening (${state.language})…`);
    rec.onresult = (e) => {
      const text = e.results[0][0].transcript;
      $("avatar-text-input").value = text;
      heroAvatar.playText(text);
    };
    rec.start();
  });

  document.querySelectorAll("[data-sim-notif]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const [sender, channel, message] = btn.dataset.simNotif.split("|");
      sendNotification(sender, channel, message);
    });
  });
  $("btn-send-notif").addEventListener("click", () => {
    sendNotification(
      $("notif-sender").value.trim() || "App",
      $("notif-channel").value,
      $("notif-message").value.trim()
    );
    $("notif-message").value = "";
  });

  // Classroom Notes
  $("btn-load-sample-lecture").addEventListener("click", () => {
    $("note-title-input").value = "AI & Accessibility — MediaPipe + LSTM";
    $("lecture-transcript").value = window.SIGNS_DATA.sampleLecture;
  });
  $("btn-generate-notes").addEventListener("click", generateNotes);
  $("btn-clear-lecture").addEventListener("click", () => {
    $("lecture-transcript").value = "";
    $("note-title-input").value = "";
  });
  $("btn-export-note-md").addEventListener("click", () => {
    if (!state.lastNote) return;
    const blob = new Blob([buildMarkdown(state.lastNote)], { type: "text/markdown" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${(state.lastNote.title || "talkyhands_notes").toLowerCase().replace(/[^a-z0-9]+/g, "_")}.md`;
    a.click();
  });
  $("btn-copy-notes").addEventListener("click", async () => {
    if (!state.lastNote) return;
    await navigator.clipboard.writeText(buildMarkdown(state.lastNote));
    showToast("Notes copied as Markdown!", "success");
  });

  $("btn-lecture-mic").addEventListener("click", () => {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) return showToast("Use Chrome/Edge for live SpeechRecognition, or Load Sample Lecture.", "warn");
    if (state.lectureActive && state.lectureRecognition) {
      state.lectureRecognition.stop();
      return;
    }
    const rec = new SR();
    rec.continuous = true;
    rec.interimResults = false;
    rec.lang = state.language;
    state.lectureRecognition = rec;
    rec.onstart = () => {
      state.lectureActive = true;
      $("btn-lecture-mic").textContent = "Stop Captions";
      $("lecture-status").textContent = `Listening (${state.language})…`;
    };
    rec.onresult = (e) => {
      let chunk = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        if (e.results[i].isFinal) chunk += e.results[i][0].transcript + " ";
      }
      if (chunk) {
        const el = $("lecture-transcript");
        el.value = (el.value + " " + chunk).trim();
      }
    };
    rec.onend = () => {
      state.lectureActive = false;
      $("btn-lecture-mic").textContent = "Start Live Captions";
      $("lecture-status").textContent = "Captions stopped — ready to generate notes";
    };
    rec.start();
  });

  // Custom Sign Trainer
  const updateSampleCount = () => {
    $("train-sample-status").textContent = `Captured samples: ${state.customSamples.length}`;
  };
  $("btn-capture-webcam-sample").addEventListener("click", () => {
    if (!camera.lastLandmarks) return showToast("Start the webcam in Live Translator first, or use a Preset.", "warn");
    state.customSamples.push([...camera.lastLandmarks]);
    updateSampleCount();
    showToast("Captured live hand landmark sample!", "success");
  });
  $("btn-capture-burst").addEventListener("click", async () => {
    if (!camera.lastLandmarks) return showToast("Start the webcam in Live Translator first!", "warn");
    for (let i = 0; i < 3; i++) {
      if (camera.lastLandmarks) state.customSamples.push([...camera.lastLandmarks]);
      updateSampleCount();
      showToast(`Captured sample ${i + 1}/3`, "success");
      await new Promise((r) => setTimeout(r, 450));
    }
  });
  document.querySelectorAll("[data-preset-sample]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const pattern = btn.dataset.presetSample.split(",").map(Number);
      for (let i = 0; i < 3; i++) {
        state.customSamples.push(window.SIGNS_DATA.buildSyntheticLandmarks(pattern, 0.014, 0.55));
      }
      updateSampleCount();
      showToast("Added 3 synthetic landmark samples for training.", "success");
    });
  });
  $("btn-clear-samples").addEventListener("click", () => {
    state.customSamples = [];
    updateSampleCount();
  });
  $("btn-save-trained-sign").addEventListener("click", async () => {
    const label = $("train-label").value.trim().toUpperCase();
    const phrase = $("train-phrase").value.trim();
    const category = $("train-category").value;
    if (!label || !phrase) return showToast("Enter both a Sign Label and Spoken Phrase.", "warn");
    if (!state.customSamples.length) return showToast("Capture or add at least 1 landmark sample.", "warn");
    const payload = { label, phrase, category, samples: state.customSamples };
    try {
      await apiFetch("/api/signs/train", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      showToast(`Trained "${label}" — live in Translator & Two-Way Talk!`, "success");
      state.customSamples = [];
      updateSampleCount();
      $("train-label").value = "";
      $("train-phrase").value = "";
      await loadSigns();
    } catch {
      state.syncQueue.custom_signs.push(payload);
      saveQueue();
      state.allSigns.push({ label, phrase, category, emergency: category === "Emergency", is_custom: true, sample_count: payload.samples.length, pattern: [1, 1, 0, 0, 1], spread: 0.55 });
      renderDemoSignPad();
      renderConvoSignPad();
      renderCustomSignsList();
      state.customSamples = [];
      updateSampleCount();
      showToast(`Offline: "${label}" added locally & queued to sync.`, "warn");
    }
  });
  $("btn-export-dataset").addEventListener("click", async () => {
    try {
      const data = await apiFetch("/api/signs/export");
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "talkyhands_custom_dataset.json";
      a.click();
    } catch {
      showToast("Connect to backend to export dataset JSON.", "warn");
    }
  });

  // Audio Denoiser + 4s A/B Test
  $("btn-audio-toggle").addEventListener("click", async () => {
    if (denoiser.active) {
      denoiser.stop();
      $("btn-audio-toggle").textContent = "Start Mic Filter";
      $("metric-gate").textContent = "Idle";
    } else {
      const ok = await denoiser.start();
      if (ok) $("btn-audio-toggle").textContent = "Stop Mic Filter";
      else showToast("Microphone unavailable or permission denied.", "warn");
    }
  });
  $("chk-denoise-enabled").addEventListener("change", (e) => denoiser.updateParams({ enabled: e.target.checked }));
  const updateBand = () => {
    const hp = $("rng-hp").value;
    const lp = $("rng-lp").value;
    const gate = (Number($("rng-gate").value) / 1000).toFixed(3);
    $("val-hp").textContent = `${hp} Hz`;
    $("val-lp").textContent = `${lp} Hz`;
    $("val-gate").textContent = gate;
    $("metric-band").textContent = `${hp}–${lp} Hz`;
    denoiser.updateParams({ highpassHz: hp, lowpassHz: lp, gateThreshold: gate });
  };
  $("rng-hp").addEventListener("input", updateBand);
  $("rng-lp").addEventListener("input", updateBand);
  $("rng-gate").addEventListener("input", updateBand);

  $("btn-record-ab").addEventListener("click", async () => {
    const btn = $("btn-record-ab");
    btn.disabled = true;
    btn.textContent = "Recording 4s…";
    $("ab-status").textContent = "Speak normally with background noise for 4 seconds…";
    try {
      const rawBlob = await denoiser.recordWavSample(4);
      $("ab-raw-player").src = URL.createObjectURL(rawBlob);
      const fd = new FormData();
      fd.append("file", rawBlob, "mic_sample.wav");
      fd.append("highpass_hz", $("rng-hp").value);
      fd.append("lowpass_hz", $("rng-lp").value);
      fd.append("gate_strength", "0.80");
      const res = await apiFetch("/api/audio/denoise", { method: "POST", body: fd });
      const bin = atob(res.audio_base64);
      const bytes = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      $("ab-clean-player").src = URL.createObjectURL(new Blob([bytes], { type: "audio/wav" }));
      $("ab-players").style.display = "grid";
      $("ab-status").textContent = `Measured noise-floor drop: ${res.metrics.noise_floor_reduction_db} dB · Gated: ${res.metrics.gated_frames_pct}% · SNR delta: +${res.metrics.estimated_snr_gain_db} dB`;
      showToast("A/B denoised recording ready!", "success");
    } catch (err) {
      $("ab-status").textContent = `Could not complete A/B recording: ${err.message}`;
    } finally {
      btn.disabled = false;
      btn.textContent = "Record 4s & Denoise";
    }
  });

  $("btn-denoise-wav").addEventListener("click", async () => {
    const file = $("wav-upload-input").files[0];
    if (!file) return showToast("Choose a 16-bit PCM .wav file first.", "warn");
    const fd = new FormData();
    fd.append("file", file);
    fd.append("highpass_hz", $("rng-hp").value);
    fd.append("lowpass_hz", $("rng-lp").value);
    fd.append("gate_strength", "0.78");
    try {
      const res = await apiFetch("/api/audio/denoise", { method: "POST", body: fd });
      const bin = atob(res.audio_base64);
      const bytes = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      $("wav-audio-player").src = URL.createObjectURL(new Blob([bytes], { type: "audio/wav" }));
      $("wav-metrics-text").textContent = `Duration: ${res.metrics.duration_sec}s · Gated: ${res.metrics.gated_frames_pct}% · Floor drop: ${res.metrics.noise_floor_reduction_db} dB · SNR: ${res.metrics.snr_before_db} → ${res.metrics.snr_after_db} dB`;
      $("wav-denoise-result").style.display = "block";
      showToast("WAV denoised by FastAPI DSP engine!", "success");
    } catch (err) {
      showToast(`Denoise failed: ${err.message}`, "danger");
    }
  });

  // Emergency SOS
  $("btn-header-sos").addEventListener("click", () => switchView("emergency"));
  $("btn-trigger-main-sos").addEventListener("click", () =>
    triggerEmergency("General SOS", "Emergency! I am deaf/hard-of-hearing and need immediate assistance.")
  );
  document.querySelectorAll(".sos-card").forEach((card) => {
    card.addEventListener("click", () => triggerEmergency(card.dataset.sosType, card.dataset.sosMsg));
  });
  $("btn-sos-repeat-voice").addEventListener("click", () => {
    speakWithEmotion(activeSosMessage, { speech_rate: 1.18, speech_pitch: 1.15 }, state.language);
  });
  $("btn-sos-stop-close").addEventListener("click", () => {
    window.speechSynthesis?.cancel();
    $("sos-overlay").classList.remove("open");
  });
}

// ---------- Boot ----------

async function boot() {
  initEngines();
  bindEvents();
  updateOfflineUI();

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }

  const loggedIn = await restoreSession();
  if (loggedIn) {
    await Promise.all([loadDashboard(), loadSigns(), loadNotifications(), loadNotes(), loadEmergencyLogs()]);
    connectWebSocket();
  }
}

document.addEventListener("DOMContentLoaded", boot);
