/* Articulated 2D Canvas AI Sign Language Avatar with dynamic facial emotion expressions. */

class SignAvatar {
  constructor(canvas, captionEl, options = {}) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.captionEl = captionEl || null;
    this.onTokenChange = options.onTokenChange || null;
    this.speed = options.speed || 1.0;

    this.emotion = "neutral";
    this.currentToken = "READY";
    this.queue = [];
    this.queueIndex = 0;
    this.isPlaying = false;
    this.tokenElapsed = 0;
    this.tokenDuration = 1.05;
    this.globalTime = 0;

    // Logical pose state (interpolated smoothly at 60 FPS)
    this.cur = this._clonePose(window.SIGNS_DATA.poses.REST);
    this.target = this._clonePose(window.SIGNS_DATA.poses.REST);
    this.lastTs = performance.now();

    this._loop = this._loop.bind(this);
    requestAnimationFrame(this._loop);
  }

  _clonePose(p) {
    return {
      lw: [...p.lw],
      rw: [...p.rw],
      lf: [...p.lf],
      rf: [...p.rf],
      wave: p.wave || 0,
      bounce: p.bounce || 0,
      circle: p.circle || 0,
    };
  }

  setEmotion(expression = "neutral") {
    this.emotion = expression;
  }

  setSpeed(speed = 1.0) {
    this.speed = Math.max(0.4, Math.min(2.2, Number(speed) || 1.0));
  }

  showPose(label, durationSec = 1.2) {
    const key = String(label || "").trim().toUpperCase();
    const poses = window.SIGNS_DATA.poses;
    if (poses[key]) {
      this.target = this._clonePose(poses[key]);
    } else if (key.length === 1 && window.SIGNS_DATA.alphabet[key]) {
      this.target = {
        lw: [112, 286],
        rw: [222, 168],
        lf: [0.5, 0.5, 0.5, 0.5, 0.5],
        rf: [...window.SIGNS_DATA.alphabet[key]],
        wave: 4,
        bounce: 0,
        circle: 0,
      };
    } else {
      this.target = this._clonePose(poses.REST);
    }
    this.currentToken = key || "READY";
    if (this.captionEl) this.captionEl.textContent = this.currentToken;
    this.tokenDuration = durationSec;
    this.tokenElapsed = 0;
  }

  playText(text) {
    const raw = String(text || "").trim().toUpperCase();
    if (!raw) return [];

    // Preserve common multi-word signs
    const normalized = raw
      .replace(/THANK\s+YOU/g, "THANK_YOU")
      .replace(/I\s+LOVE\s+YOU/g, "I_LOVE_YOU");

    const words = normalized.match(/[A-Z0-9_']+/g) || [];
    const tokens = [];
    const poses = window.SIGNS_DATA.poses;
    const alpha = window.SIGNS_DATA.alphabet;

    for (const w of words) {
      const clean = w.replace(/_/g, " ");
      if (poses[clean]) {
        tokens.push({ label: clean, kind: "word", duration: 1.15 });
      } else {
        // Fingerspell unknown word (capped neatly for long words)
        const letters = clean.replace(/[^A-Z]/g, "").slice(0, 8);
        for (const ch of letters) {
          if (alpha[ch]) {
            tokens.push({ label: ch, word: clean, kind: "letter", duration: 0.52 });
          }
        }
      }
    }

    if (!tokens.length) return [];
    this.queue = tokens;
    this.queueIndex = 0;
    this.isPlaying = true;
    this._applyQueueItem(0);
    return tokens;
  }

  stop() {
    this.isPlaying = false;
    this.queue = [];
    this.showPose("REST", 1.0);
    if (this.captionEl) this.captionEl.textContent = "READY";
  }

  _applyQueueItem(idx) {
    const item = this.queue[idx];
    if (!item) return;
    this.showPose(item.label, item.duration);
    if (this.captionEl) {
      this.captionEl.textContent =
        item.kind === "letter" ? `${item.word}  [${item.label}]` : item.label;
    }
    if (this.onTokenChange) {
      this.onTokenChange(idx, this.queue);
    }
  }

  _lerp(a, b, t) {
    return a + (b - a) * t;
  }

  _solveElbow(sx, sy, wx, wy, len1, len2, bendDir) {
    const dx = wx - sx;
    const dy = wy - sy;
    const dist = Math.min(len1 + len2 - 2, Math.max(20, Math.hypot(dx, dy)));
    const a = (len1 * len1 - len2 * len2 + dist * dist) / (2 * dist);
    const h = Math.sqrt(Math.max(0, len1 * len1 - a * a));
    const mx = sx + (a * dx) / dist;
    const my = sy + (a * dy) / dist;
    return [mx + bendDir * (h * -dy) / dist, my + bendDir * (h * dx) / dist];
  }

  _drawHand(x, y, fingers, isRight, angleOffset = 0) {
    const ctx = this.ctx;
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate((isRight ? -0.1 : 0.1) + angleOffset);

    // Palm
    ctx.fillStyle = "#f2c6a0";
    ctx.strokeStyle = "#b5815c";
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.roundRect(-14, -18, 28, 26, 9);
    ctx.fill();
    ctx.stroke();

    // 5 Fingers: thumb, index, middle, ring, pinky
    const baseOffsets = isRight
      ? [
          { x: -13, y: -4, angle: -0.95, len: 18 },
          { x: -9, y: -17, angle: -0.18, len: 24 },
          { x: -2, y: -19, angle: -0.02, len: 27 },
          { x: 5, y: -17, angle: 0.14, len: 24 },
          { x: 11, y: -14, angle: 0.30, len: 19 },
        ]
      : [
          { x: 13, y: -4, angle: 0.95, len: 18 },
          { x: 9, y: -17, angle: 0.18, len: 24 },
          { x: 2, y: -19, angle: 0.02, len: 27 },
          { x: -5, y: -17, angle: -0.14, len: 24 },
          { x: -11, y: -14, angle: -0.30, len: 19 },
        ];

    for (let i = 0; i < 5; i++) {
      const ext = Math.max(0.08, Math.min(1, fingers[i] ?? 0.5));
      const f = baseOffsets[i];
      ctx.save();
      ctx.translate(f.x, f.y);
      ctx.rotate(f.angle);
      const drawLen = 6 + f.len * ext;
      ctx.fillStyle = "#f2c6a0";
      ctx.strokeStyle = "#b5815c";
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.roundRect(-3.4, -drawLen, 6.8, drawLen + 2, 3.5);
      ctx.fill();
      ctx.stroke();
      ctx.restore();
    }

    ctx.restore();
  }

  _drawFace(cx, cy) {
    const ctx = this.ctx;
    const emo = this.emotion;

    // Head shape
    ctx.fillStyle = "#f4cba6";
    ctx.strokeStyle = "#c08c65";
    ctx.lineWidth = 1.8;
    ctx.beginPath();
    ctx.ellipse(cx, cy, 42, 50, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();

    // Hair cap
    ctx.fillStyle = "#1e293b";
    ctx.beginPath();
    ctx.ellipse(cx, cy - 22, 43, 30, 0, Math.PI, Math.PI * 2);
    ctx.fill();
    ctx.beginPath();
    ctx.arc(cx - 26, cy - 16, 17, 0.4, Math.PI * 1.4);
    ctx.fill();
    ctx.beginPath();
    ctx.arc(cx + 26, cy - 16, 17, -0.4, Math.PI * 0.6);
    ctx.fill();

    // Eyebrows based on emotion
    ctx.strokeStyle = "#1e293b";
    ctx.lineWidth = 3;
    ctx.lineCap = "round";
    if (emo === "happy") {
      ctx.beginPath();
      ctx.moveTo(cx - 24, cy - 14);
      ctx.quadraticCurveTo(cx - 14, cy - 20, cx - 5, cy - 14);
      ctx.moveTo(cx + 5, cy - 14);
      ctx.quadraticCurveTo(cx + 14, cy - 20, cx + 24, cy - 14);
      ctx.stroke();
    } else if (emo === "urgent" || emo === "distressed") {
      ctx.beginPath();
      ctx.moveTo(cx - 24, cy - 17);
      ctx.lineTo(cx - 6, cy - 10);
      ctx.moveTo(cx + 6, cy - 10);
      ctx.lineTo(cx + 24, cy - 17);
      ctx.stroke();
    } else if (emo === "confused") {
      ctx.beginPath();
      ctx.moveTo(cx - 23, cy - 12);
      ctx.lineTo(cx - 6, cy - 12);
      ctx.moveTo(cx + 6, cy - 18);
      ctx.lineTo(cx + 23, cy - 13);
      ctx.stroke();
    } else {
      ctx.beginPath();
      ctx.moveTo(cx - 23, cy - 13);
      ctx.lineTo(cx - 6, cy - 13);
      ctx.moveTo(cx + 6, cy - 13);
      ctx.lineTo(cx + 23, cy - 13);
      ctx.stroke();
    }

    // Subtle periodic blink
    const blink = Math.sin(this.globalTime * 0.9) > 0.992;
    ctx.fillStyle = "#1e293b";
    if (blink) {
      ctx.lineWidth = 2.4;
      ctx.beginPath();
      ctx.moveTo(cx - 20, cy - 2);
      ctx.lineTo(cx - 8, cy - 2);
      ctx.moveTo(cx + 8, cy - 2);
      ctx.lineTo(cx + 20, cy - 2);
      ctx.stroke();
    } else {
      ctx.beginPath();
      ctx.ellipse(cx - 14, cy - 2, 4.2, emo === "urgent" ? 5.2 : 4.2, 0, 0, Math.PI * 2);
      ctx.ellipse(cx + 14, cy - 2, 4.2, emo === "urgent" ? 5.2 : 4.2, 0, 0, Math.PI * 2);
      ctx.fill();
    }

    // Soft blush for happy
    if (emo === "happy") {
      ctx.fillStyle = "rgba(239, 108, 108, 0.22)";
      ctx.beginPath();
      ctx.ellipse(cx - 24, cy + 12, 8, 5, 0, 0, Math.PI * 2);
      ctx.ellipse(cx + 24, cy + 12, 8, 5, 0, 0, Math.PI * 2);
      ctx.fill();
    }

    // Mouth based on emotion
    ctx.strokeStyle = "#8a4b38";
    ctx.lineWidth = 2.6;
    ctx.beginPath();
    if (emo === "happy") {
      ctx.arc(cx, cy + 13, 13, 0.15 * Math.PI, 0.85 * Math.PI);
      ctx.stroke();
    } else if (emo === "distressed") {
      ctx.fillStyle = "#8a4b38";
      ctx.ellipse(cx, cy + 23, 10, 7, 0, 0, Math.PI * 2);
      ctx.fill();
    } else if (emo === "urgent") {
      ctx.arc(cx, cy + 30, 12, 1.15 * Math.PI, 1.85 * Math.PI);
      ctx.stroke();
    } else if (emo === "confused") {
      ctx.moveTo(cx - 11, cy + 22);
      ctx.quadraticCurveTo(cx, cy + 17, cx + 11, cy + 24);
      ctx.stroke();
    } else {
      ctx.moveTo(cx - 11, cy + 20);
      ctx.quadraticCurveTo(cx, cy + 25, cx + 11, cy + 20);
      ctx.stroke();
    }
  }

  _loop(ts) {
    const dt = Math.min(0.05, (ts - this.lastTs) / 1000);
    this.lastTs = ts;
    this.globalTime += dt;

    // Advance queue playback
    if (this.isPlaying) {
      this.tokenElapsed += dt * this.speed;
      if (this.tokenElapsed >= this.tokenDuration) {
        this.queueIndex += 1;
        if (this.queueIndex < this.queue.length) {
          this._applyQueueItem(this.queueIndex);
        } else {
          this.isPlaying = false;
          this.target = this._clonePose(window.SIGNS_DATA.poses.REST);
          if (this.onTokenChange) {
            this.onTokenChange(this.queue.length, this.queue);
          }
        }
      }
    }

    // Smooth interpolation toward target pose
    const k = Math.min(1, dt * 8.5 * this.speed);
    this.cur.lw[0] = this._lerp(this.cur.lw[0], this.target.lw[0], k);
    this.cur.lw[1] = this._lerp(this.cur.lw[1], this.target.lw[1], k);
    this.cur.rw[0] = this._lerp(this.cur.rw[0], this.target.rw[0], k);
    this.cur.rw[1] = this._lerp(this.cur.rw[1], this.target.rw[1], k);
    for (let i = 0; i < 5; i++) {
      this.cur.lf[i] = this._lerp(this.cur.lf[i], this.target.lf[i], k);
      this.cur.rf[i] = this._lerp(this.cur.rf[i], this.target.rf[i], k);
    }
    this.cur.wave = this._lerp(this.cur.wave, this.target.wave || 0, k);
    this.cur.bounce = this._lerp(this.cur.bounce, this.target.bounce || 0, k);
    this.cur.circle = this._lerp(this.cur.circle, this.target.circle || 0, k);

    this._render();
    requestAnimationFrame(this._loop);
  }

  _render() {
    const ctx = this.ctx;
    const w = this.canvas.width;
    const h = this.canvas.height;
    ctx.clearRect(0, 0, w, h);

    // Scale logical 320x380 figure cleanly to canvas size
    const scale = Math.min(w / 320, h / 380);
    const ox = (w - 320 * scale) / 2;
    const oy = (h - 380 * scale) / 2;

    ctx.save();
    ctx.translate(ox, oy);
    ctx.scale(scale, scale);

    // Subtle emotion ring behind avatar head
    const ringColors = {
      neutral: "rgba(15, 118, 110, 0.10)",
      happy: "rgba(5, 150, 105, 0.15)",
      urgent: "rgba(180, 83, 9, 0.16)",
      distressed: "rgba(220, 38, 38, 0.20)",
      confused: "rgba(37, 99, 235, 0.14)",
    };
    ctx.fillStyle = ringColors[this.emotion] || ringColors.neutral;
    ctx.beginPath();
    ctx.arc(160, 118, 72 + Math.sin(this.globalTime * 2.2) * 3, 0, Math.PI * 2);
    ctx.fill();

    // Gentle idle breathing
    const breath = Math.sin(this.globalTime * 1.9) * 2.2;

    // Neck
    ctx.fillStyle = "#eac09a";
    ctx.fillRect(145, 144 + breath * 0.4, 30, 30);

    // Torso (clean accessible teal top)
    ctx.fillStyle = this.emotion === "distressed" ? "#991b1b" : "#0f766e";
    ctx.beginPath();
    ctx.roundRect(96, 168 + breath, 128, 165, 34);
    ctx.fill();

    // Subtle collar detail
    ctx.fillStyle = "#ffffff";
    ctx.beginPath();
    ctx.moveTo(140, 168 + breath);
    ctx.lineTo(160, 194 + breath);
    ctx.lineTo(180, 168 + breath);
    ctx.closePath();
    ctx.fill();

    // Head
    this._drawFace(160, 104 + breath * 0.6);

    // Animated wrist motion offsets
    const waveX = Math.sin(this.globalTime * 7.5 * this.speed) * this.cur.wave;
    const bounceY = Math.sin(this.globalTime * 7.0 * this.speed) * this.cur.bounce;
    const circX = Math.cos(this.globalTime * 5.8 * this.speed) * this.cur.circle;
    const circY = Math.sin(this.globalTime * 5.8 * this.speed) * this.cur.circle;

    const lShoulder = [104, 190 + breath];
    const rShoulder = [216, 190 + breath];
    const lWrist = [this.cur.lw[0] - waveX * 0.35, this.cur.lw[1] + bounceY * 0.5];
    const rWrist = [this.cur.rw[0] + waveX + circX, this.cur.rw[1] + bounceY + circY];

    const lElbow = this._solveElbow(lShoulder[0], lShoulder[1], lWrist[0], lWrist[1], 72, 68, -1);
    const rElbow = this._solveElbow(rShoulder[0], rShoulder[1], rWrist[0], rWrist[1], 72, 68, 1);

    // Draw arms
    const drawArm = (sh, el, wr) => {
      ctx.strokeStyle = this.emotion === "distressed" ? "#991b1b" : "#0f766e";
      ctx.lineWidth = 24;
      ctx.lineCap = "round";
      ctx.lineJoin = "round";
      ctx.beginPath();
      ctx.moveTo(sh[0], sh[1]);
      ctx.lineTo(el[0], el[1]);
      ctx.stroke();

      // Forearm (skin / cuff)
      ctx.strokeStyle = "#f2c6a0";
      ctx.lineWidth = 17;
      ctx.beginPath();
      ctx.moveTo(el[0], el[1]);
      ctx.lineTo(wr[0], wr[1]);
      ctx.stroke();
    };

    drawArm(lShoulder, lElbow, lWrist);
    drawArm(rShoulder, rElbow, rWrist);

    // Hands
    this._drawHand(lWrist[0], lWrist[1], this.cur.lf, false, -waveX * 0.01);
    this._drawHand(rWrist[0], rWrist[1], this.cur.rf, true, waveX * 0.014);

    ctx.restore();
  }
}

window.SignAvatar = SignAvatar;
