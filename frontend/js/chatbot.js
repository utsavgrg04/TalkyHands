/* ==========================================
   TALKYHANDS AI CHATBOT
   Floating Bottom-Right Assistant (v2.0)
   - Fixed header avatar path
   - Multi-turn conversation history
   - Clean Gemini / Offline status badge
   ========================================== */

(function () {
  if (document.getElementById("bot-toggle")) return;

  const style = document.createElement("style");
  style.textContent = `
    #bot-toggle {
      position: fixed;
      right: 24px;
      bottom: 24px;
      z-index: 99999;
      width: 68px;
      height: 68px;
      padding: 0;
      border: 3px solid #ffffff;
      border-radius: 50%;
      background: linear-gradient(135deg, #d8fff3, #a4f4e3);
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      overflow: hidden;
      box-shadow: 0 8px 25px rgba(0, 80, 90, 0.25);
      transition: transform 0.22s ease, box-shadow 0.22s ease;
    }
    #bot-toggle:hover {
      transform: translateY(-4px) scale(1.05);
      box-shadow: 0 12px 30px rgba(0, 80, 90, 0.35);
    }
    #bot-toggle img {
      width: 100%;
      height: 100%;
      object-fit: cover;
      border-radius: 50%;
    }
    #bot-box {
      position: fixed;
      right: 24px;
      bottom: 104px;
      z-index: 99998;
      width: min(370px, calc(100vw - 28px));
      height: min(490px, calc(100vh - 135px));
      display: flex;
      flex-direction: column;
      background: #ffffff;
      color: #10213f;
      border: 1px solid #dce8f1;
      border-radius: 20px;
      box-shadow: 0 15px 45px rgba(5, 25, 55, 0.22);
      font-family: 'Plus Jakarta Sans', sans-serif;
      overflow: hidden;
      animation: botAppear 0.22s ease;
    }
    #bot-box[hidden] { display: none; }
    @keyframes botAppear {
      from { opacity: 0; transform: translateY(12px); }
      to { opacity: 1; transform: translateY(0); }
    }
    #bot-header {
      display: flex;
      align-items: center;
      gap: 11px;
      padding: 13px 14px;
      background: linear-gradient(135deg, #071b3b, #0c3154);
      color: #ffffff;
    }
    #bot-header img {
      width: 44px;
      height: 44px;
      object-fit: cover;
      border-radius: 50%;
      background: #ffffff;
      border: 2px solid rgba(255,255,255,0.25);
    }
    #bot-header-info { flex: 1; min-width: 0; }
    #bot-header-info strong { display: block; font-size: 14px; font-weight: 700; }
    #bot-status { display: block; margin-top: 2px; font-size: 11px; color: #9cefe1; }
    #bot-close {
      border: 0;
      background: rgba(255,255,255,0.14);
      color: #ffffff;
      width: 30px;
      height: 30px;
      border-radius: 50%;
      cursor: pointer;
      font-size: 18px;
      line-height: 1;
    }
    #bot-close:hover { background: rgba(255,255,255,0.24); }
    #bot-quick {
      display: flex;
      gap: 6px;
      padding: 8px 12px 0;
      background: #f5f9ff;
      flex-wrap: wrap;
    }
    .bot-chip {
      border: 1px solid #d2e4ec;
      background: #ffffff;
      color: #0d4a57;
      border-radius: 999px;
      padding: 4px 10px;
      font-size: 11px;
      font-weight: 600;
      cursor: pointer;
    }
    .bot-chip:hover { background: #ddf5f5; border-color: #079da5; }
    #bot-log {
      flex: 1;
      min-height: 0;
      overflow-y: auto;
      padding: 13px;
      display: flex;
      flex-direction: column;
      gap: 10px;
      background: #f5f9ff;
    }
    .bot-msg {
      padding: 10px 13px;
      border-radius: 14px 14px 14px 3px;
      max-width: 86%;
      background: #e0f5f1;
      color: #12364a;
      align-self: flex-start;
      font-size: 13px;
      line-height: 1.5;
      white-space: pre-wrap;
      overflow-wrap: anywhere;
    }
    .bot-msg.me {
      background: #078f91;
      color: #ffffff;
      align-self: flex-end;
      border-radius: 14px 14px 3px 14px;
    }
    .bot-msg.bot-error { background: #fff0f0; color: #a32d36; }
    .bot-meta {
      display: block;
      margin-top: 4px;
      font-size: 10px;
      opacity: 0.65;
    }
    #bot-form {
      display: flex;
      align-items: center;
      gap: 8px;
      padding: 11px 12px;
      background: #ffffff;
      border-top: 1px solid #e2eaf0;
    }
    #bot-input {
      flex: 1;
      min-width: 0;
      padding: 10px 12px;
      border: 1px solid #d2e0e9;
      border-radius: 10px;
      outline: none;
      font-size: 13px;
      font-family: inherit;
    }
    #bot-input:focus {
      border-color: #079c9d;
      box-shadow: 0 0 0 3px rgba(7,156,157,0.10);
    }
    #bot-send {
      border: 0;
      border-radius: 10px;
      background: #07999a;
      color: #ffffff;
      padding: 10px 14px;
      font-weight: 600;
      font-size: 13px;
      cursor: pointer;
    }
    #bot-send:hover { background: #087d80; }
    #bot-send:disabled { opacity: 0.6; cursor: not-allowed; }
    @media (max-width: 600px) {
      #bot-toggle { right: 14px; bottom: 14px; width: 60px; height: 60px; }
      #bot-box { right: 10px; bottom: 84px; width: calc(100vw - 20px); height: min(460px, calc(100vh - 110px)); }
    }
  `;
  document.head.appendChild(style);

  document.body.insertAdjacentHTML(
    "beforeend",
    `
    <button id="bot-toggle" type="button" aria-label="Open TalkyHands AI Assistant" aria-expanded="false" title="TalkyHands AI Assistant">
      <img src="/static/js/chatbot-robot.png" alt="TalkyHands Robot" />
    </button>
    <div id="bot-box" hidden>
      <div id="bot-header">
        <img src="/static/js/chatbot-robot.png" alt="TalkyHands Assistant" />
        <div id="bot-header-info">
          <strong>TalkyHands Assistant</strong>
          <span id="bot-status">● Ready · EN / हिंदी support</span>
        </div>
        <button id="bot-close" type="button" aria-label="Close chatbot">×</button>
      </div>
      <div id="bot-quick">
        <button type="button" class="bot-chip" data-q="How does Two-Way Talk work?">Two-Way Talk</button>
        <button type="button" class="bot-chip" data-q="How to trigger Emergency SOS?">SOS Help</button>
        <button type="button" class="bot-chip" data-q="How to train a custom sign?">Train Sign</button>
      </div>
      <div id="bot-log" aria-live="polite"></div>
      <form id="bot-form">
        <input id="bot-input" type="text" placeholder="Ask in English, Hindi or Hinglish..." aria-label="Your question" maxlength="360" autocomplete="off" />
        <button id="bot-send" type="submit">Send</button>
      </form>
    </div>
    `
  );

  const $ = (id) => document.getElementById(id);
  const toggle = $("bot-toggle");
  const box = $("bot-box");
  const close = $("bot-close");
  const log = $("bot-log");
  const form = $("bot-form");
  const input = $("bot-input");
  const send = $("bot-send");
  const statusEl = $("bot-status");
  const history = [];

  function addMessage(message, mine, options = {}) {
    const div = document.createElement("div");
    div.className = mine ? "bot-msg me" : "bot-msg";
    if (options.error) div.classList.add("bot-error");
    div.textContent = message;
    if (!mine && options.badge) {
      const meta = document.createElement("span");
      meta.className = "bot-meta";
      meta.textContent = options.badge;
      div.appendChild(meta);
    }
    log.appendChild(div);
    log.scrollTop = log.scrollHeight;
  }

  function openBot() {
    box.hidden = false;
    toggle.setAttribute("aria-expanded", "true");
    input.focus();
  }

  function closeBot() {
    box.hidden = true;
    toggle.setAttribute("aria-expanded", "false");
    toggle.focus();
  }

  toggle.addEventListener("click", () => (box.hidden ? openBot() : closeBot()));
  close.addEventListener("click", closeBot);

  async function sendQuestion(message) {
    if (!message) return;
    addMessage(message, true);
    input.value = "";
    send.disabled = true;
    send.textContent = "...";
    const lang = (window.TALKYHANDS_STATE && window.TALKYHANDS_STATE.language) || "en-IN";

    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message,
          history: history.slice(-6),
          language: lang,
        }),
      });
      if (!response.ok) throw new Error("Server error: " + response.status);
      const data = await response.json();
      const modeLabel = data.mode === "gemini_ai" ? "Gemini AI" : "Local Assistant";
      statusEl.textContent = `● ${modeLabel} · EN / हिंदी support`;
      history.push({ role: "user", text: message });
      history.push({ role: "assistant", text: data.reply });
      addMessage(data.reply, false, { badge: modeLabel });
    } catch (_error) {
      addMessage(
        "I'm currently offline. Try the Dashboard, Demo Sign Pad, Avatar, or Emergency SOS — all work locally!",
        false,
        { error: true, badge: "Offline" }
      );
      statusEl.textContent = "● Offline mode";
    } finally {
      send.disabled = false;
      send.textContent = "Send";
      input.focus();
    }
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    sendQuestion(input.value.trim());
  });

  document.querySelectorAll(".bot-chip").forEach((btn) => {
    btn.addEventListener("click", () => sendQuestion(btn.dataset.q || ""));
  });

  addMessage(
    "Hi! Welcome to TalkyHands. Ask me anything in English, Hindi, or Hinglish.",
    false,
    { badge: "Ready" }
  );
})();
