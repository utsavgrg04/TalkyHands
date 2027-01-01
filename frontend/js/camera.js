/* Webcam + MediaPipe Hands tracker (2-hand support + 30-frame sequence buffer + motion velocity). */

class SignCamera {
  constructor(videoEl, canvasEl, options = {}) {
    this.video = videoEl;
    this.canvas = canvasEl;
    this.ctx = canvasEl.getContext("2d");
    this.onLandmarks = options.onLandmarks || (() => {});
    this.onStatus = options.onStatus || (() => {});

    this.stream = null;
    this.active = false;
    this.hands = null;
    this.lastSendTs = 0;
    this.prevWrist = null;
    this.lastLandmarks = null;
    this.sequenceBuffer = [];
    this.rafId = null;
    this.processingFrame = false;
  }

  async _loadMediaPipeScript(url) {
    if (document.querySelector(`script[src="${url}"]`)) return;
    await new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = url;
      s.crossOrigin = "anonymous";
      s.onload = resolve;
      s.onerror = reject;
      document.head.appendChild(s);
    });
  }

  async start() {
    if (this.active) return true;
    try {
      this.onStatus("Requesting camera…");
      this.stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 }, height: { ideal: 400 }, facingMode: "user" },
        audio: false,
      });
      this.video.srcObject = this.stream;
      await this.video.play();

      this.canvas.width = this.video.videoWidth || 640;
      this.canvas.height = this.video.videoHeight || 400;
      this.active = true;

      if (navigator.onLine && !window.Hands) {
        try {
          this.onStatus("Loading MediaPipe Hands (2-hand mode)…");
          await this._loadMediaPipeScript("https://cdn.jsdelivr.net/npm/@mediapipe/hands/hands.js");
          await this._loadMediaPipeScript("https://cdn.jsdelivr.net/npm/@mediapipe/drawing_utils/drawing_utils.js");
        } catch (_err) {
          this.onStatus("Camera live (offline: use Demo Pad or Trainer presets)");
          return true;
        }
      }

      if (window.Hands && !this.hands) {
        this.hands = new window.Hands({
          locateFile: (file) => `https://cdn.jsdelivr.net/npm/@mediapipe/hands/${file}`,
        });
        this.hands.setOptions({
          maxNumHands: 2,
          modelComplexity: 1,
          minDetectionConfidence: 0.65,
          minTrackingConfidence: 0.6,
        });
        this.hands.onResults((results) => this._handleResults(results));
      }

      this.onStatus(this.hands ? "MediaPipe 2-hand tracking active" : "Camera live (no ML CDN)");
      this._tick();
      return true;
    } catch (err) {
      this.onStatus("Camera unavailable — use Demo Sign Pad below");
      console.warn("Camera start failed:", err);
      return false;
    }
  }

  stop() {
    this.active = false;
    if (this.rafId) cancelAnimationFrame(this.rafId);
    this.rafId = null;
    if (this.stream) {
      this.stream.getTracks().forEach((t) => t.stop());
      this.stream = null;
    }
    this.video.srcObject = null;
    this.sequenceBuffer = [];
    this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
    this.onStatus("Camera off");
  }

  async _tick() {
    if (!this.active) return;
    if (this.hands && this.video.readyState >= 2 && !this.processingFrame) {
      this.processingFrame = true;
      try {
        await this.hands.send({ image: this.video });
      } catch (_err) {
        // Ignore transient frame errors
      } finally {
        this.processingFrame = false;
      }
    }
    this.rafId = requestAnimationFrame(() => this._tick());
  }

  _handleResults(results) {
    this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
    if (!results.multiHandLandmarks || !results.multiHandLandmarks.length) {
      this.lastLandmarks = null;
      return;
    }

    // Draw all detected hands (up to 2)
    results.multiHandLandmarks.forEach((lm, idx) => {
      const color = idx === 0 ? "#2dd4bf" : "#60a5fa";
      if (window.drawConnectors && window.HAND_CONNECTIONS) {
        window.drawConnectors(this.ctx, lm, window.HAND_CONNECTIONS, {
          color,
          lineWidth: 2.5,
        });
      }
      if (window.drawLandmarks) {
        window.drawLandmarks(this.ctx, lm, {
          color: "#ffffff",
          fillColor: idx === 0 ? "#0f766e" : "#1d4ed8",
          radius: 3.5,
          lineWidth: 1.4,
        });
      }
    });

    const primary = results.multiHandLandmarks[0];
    const flat = [];
    for (const p of primary) {
      flat.push(p.x, p.y, p.z || 0);
    }
    this.lastLandmarks = flat;
    this.sequenceBuffer.push(flat);
    if (this.sequenceBuffer.length > 30) this.sequenceBuffer.shift();

    let speed = 0.25;
    if (this.prevWrist) {
      const dx = primary[0].x - this.prevWrist.x;
      const dy = primary[0].y - this.prevWrist.y;
      speed = Math.min(1, Math.hypot(dx, dy) * 14);
    }
    this.prevWrist = { x: primary[0].x, y: primary[0].y };

    const now = performance.now();
    if (now - this.lastSendTs > 420) {
      this.lastSendTs = now;
      this.onLandmarks(flat, speed, [...this.sequenceBuffer], results.multiHandLandmarks.length);
    }
  }
}

window.SignCamera = SignCamera;
