/* Real-time Web Audio Background Noise Removal + 5s Raw vs Denoised WAV Recorder. */

class AudioDenoiserEngine {
  constructor(rawCanvas, cleanCanvas, onMetrics) {
    this.rawCanvas = rawCanvas;
    this.cleanCanvas = cleanCanvas;
    this.rawCtx = rawCanvas.getContext("2d");
    this.cleanCtx = cleanCanvas.getContext("2d");
    this.onMetrics = onMetrics || (() => {});

    this.ctx = null;
    this.stream = null;
    this.active = false;
    this.rafId = null;

    this.hpFilter = null;
    this.lpFilter = null;
    this.compressor = null;
    this.gateGain = null;
    this.rawAnalyser = null;
    this.cleanAnalyser = null;

    this.highpassHz = 100;
    this.lowpassHz = 3800;
    this.gateThreshold = 0.028;
    this.noiseReductionEnabled = true;

    this.rawBuf = new Uint8Array(512);
    this.cleanBuf = new Uint8Array(512);
  }

  async start() {
    if (this.active) return true;
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: false,
        },
      });
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      this.ctx = new AudioCtx();
      const source = this.ctx.createMediaStreamSource(this.stream);

      this.rawAnalyser = this.ctx.createAnalyser();
      this.rawAnalyser.fftSize = 1024;

      this.hpFilter = this.ctx.createBiquadFilter();
      this.hpFilter.type = "highpass";
      this.hpFilter.frequency.value = this.highpassHz;

      this.lpFilter = this.ctx.createBiquadFilter();
      this.lpFilter.type = "lowpass";
      this.lpFilter.frequency.value = this.lowpassHz;

      this.compressor = this.ctx.createDynamicsCompressor();
      this.compressor.threshold.value = -24;
      this.compressor.knee.value = 18;
      this.compressor.ratio.value = 4;

      this.gateGain = this.ctx.createGain();
      this.gateGain.gain.value = 1.0;

      this.cleanAnalyser = this.ctx.createAnalyser();
      this.cleanAnalyser.fftSize = 1024;

      source.connect(this.rawAnalyser);
      source.connect(this.hpFilter);
      this.hpFilter.connect(this.lpFilter);
      this.lpFilter.connect(this.compressor);
      this.compressor.connect(this.gateGain);
      this.gateGain.connect(this.cleanAnalyser);

      this.active = true;
      this._renderLoop();
      return true;
    } catch (err) {
      console.warn("Microphone error:", err);
      return false;
    }
  }

  stop() {
    this.active = false;
    if (this.rafId) cancelAnimationFrame(this.rafId);
    if (this.stream) {
      this.stream.getTracks().forEach((t) => t.stop());
      this.stream = null;
    }
    if (this.ctx) {
      this.ctx.close().catch(() => {});
      this.ctx = null;
    }
    this._clearCanvas(this.rawCtx, this.rawCanvas, "#94a3b8", "Mic stopped");
    this._clearCanvas(this.cleanCtx, this.cleanCanvas, "#2dd4bf", "Denoised output idle");
  }

  /** Record a 4-second raw 16-bit PCM WAV sample from mic for live A/B denoising test. */
  async recordWavSample(durationSec = 4) {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    const ctx = new AudioCtx();
    const src = ctx.createMediaStreamSource(stream);
    const proc = ctx.createScriptProcessor(4096, 1, 1);
    const chunks = [];
    let totalLen = 0;

    proc.onaudioprocess = (e) => {
      const data = new Float32Array(e.inputBuffer.getChannelData(0));
      chunks.push(data);
      totalLen += data.length;
    };

    src.connect(proc);
    proc.connect(ctx.destination);

    await new Promise((r) => setTimeout(r, durationSec * 1000));

    proc.disconnect();
    src.disconnect();
    stream.getTracks().forEach((t) => t.stop());
    const sampleRate = ctx.sampleRate;
    await ctx.close().catch(() => {});

    const samples = new Float32Array(totalLen);
    let offset = 0;
    for (const c of chunks) {
      samples.set(c, offset);
      offset += c.length;
    }
    return this._encodeWav(samples, sampleRate);
  }

  _encodeWav(samples, sampleRate) {
    const buffer = new ArrayBuffer(44 + samples.length * 2);
    const view = new DataView(buffer);
    const writeStr = (off, str) => {
      for (let i = 0; i < str.length; i++) view.setUint8(off + i, str.charCodeAt(i));
    };
    writeStr(0, "RIFF");
    view.setUint32(4, 36 + samples.length * 2, true);
    writeStr(8, "WAVE");
    writeStr(12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, sampleRate, true);
    view.setUint32(28, sampleRate * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    writeStr(36, "data");
    view.setUint32(40, samples.length * 2, true);
    let pos = 44;
    for (let i = 0; i < samples.length; i++) {
      const s = Math.max(-1, Math.min(1, samples[i]));
      view.setInt16(pos, s < 0 ? s * 0x8000 : s * 0x7fff, true);
      pos += 2;
    }
    return new Blob([buffer], { type: "audio/wav" });
  }

  updateParams({ highpassHz, lowpassHz, gateThreshold, enabled }) {
    if (highpassHz !== undefined) {
      this.highpassHz = Number(highpassHz);
      if (this.hpFilter) this.hpFilter.frequency.value = this.highpassHz;
    }
    if (lowpassHz !== undefined) {
      this.lowpassHz = Number(lowpassHz);
      if (this.lpFilter) this.lpFilter.frequency.value = this.lowpassHz;
    }
    if (gateThreshold !== undefined) this.gateThreshold = Number(gateThreshold);
    if (enabled !== undefined) this.noiseReductionEnabled = Boolean(enabled);
  }

  _rms(bytes) {
    let sum = 0;
    for (let i = 0; i < bytes.length; i++) {
      const v = (bytes[i] - 128) / 128;
      sum += v * v;
    }
    return Math.sqrt(sum / bytes.length);
  }

  _clearCanvas(ctx, canvas, color, text) {
    ctx.fillStyle = "#071b3b";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.strokeStyle = "rgba(148,163,184,0.22)";
    ctx.beginPath();
    ctx.moveTo(0, canvas.height / 2);
    ctx.lineTo(canvas.width, canvas.height / 2);
    ctx.stroke();
    ctx.fillStyle = color;
    ctx.font = "12px 'JetBrains Mono', monospace";
    ctx.fillText(text, 12, 22);
  }

  _drawWave(ctx, canvas, data, color, label) {
    ctx.fillStyle = "#071b3b";
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    ctx.strokeStyle = color;
    ctx.lineWidth = 2;
    ctx.beginPath();
    const slice = canvas.width / data.length;
    for (let i = 0; i < data.length; i++) {
      const v = (data[i] - 128) / 128;
      const y = canvas.height / 2 + v * (canvas.height * 0.44);
      if (i === 0) ctx.moveTo(0, y);
      else ctx.lineTo(i * slice, y);
    }
    ctx.stroke();

    ctx.fillStyle = color;
    ctx.font = "600 11px 'JetBrains Mono', monospace";
    ctx.fillText(label, 10, 18);
  }

  _renderLoop() {
    if (!this.active) return;

    this.rawAnalyser.getByteTimeDomainData(this.rawBuf);
    const rawRms = this._rms(this.rawBuf);

    const targetGain =
      !this.noiseReductionEnabled || rawRms >= this.gateThreshold ? 1.0 : 0.08;
    const now = this.ctx.currentTime;
    this.gateGain.gain.setTargetAtTime(targetGain, now, 0.025);

    this.cleanAnalyser.getByteTimeDomainData(this.cleanBuf);
    const cleanRms = this._rms(this.cleanBuf);

    this._drawWave(this.rawCtx, this.rawCanvas, this.rawBuf, "#f59e0b", "RAW MIC INPUT");
    this._drawWave(
      this.cleanCtx,
      this.cleanCanvas,
      this.cleanBuf,
      "#2dd4bf",
      this.noiseReductionEnabled ? "FILTERED SPEECH OUTPUT" : "BYPASS (NO FILTER)"
    );

    const rawDb = 20 * Math.log10(Math.max(rawRms, 0.0005));
    const cleanDb = 20 * Math.log10(Math.max(cleanRms, 0.0005));
    const reductionDb = Math.max(0, rawDb - cleanDb);

    this.onMetrics({
      rawRms,
      cleanRms,
      reductionDb: reductionDb.toFixed(1),
      gateState: targetGain < 0.5 ? "Gated" : "Open",
    });

    this.rafId = requestAnimationFrame(() => this._renderLoop());
  }
}

window.AudioDenoiserEngine = AudioDenoiserEngine;
