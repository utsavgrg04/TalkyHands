/* Built-in sign glossary, synthetic 21-point landmarks, and avatar pose keyframes. */

window.SIGNS_DATA = {
  // Canonical finger patterns: [thumb, index, middle, ring, pinky] (0 = curled, 1 = extended)
  builtins: [
    { label: "HELLO", phrase: "Hello, nice to meet you!", phrase_hi: "नमस्ते, आपसे मिलकर अच्छा लगा!", category: "Greeting", emergency: false, pattern: [1.0, 1.0, 1.0, 1.0, 1.0], spread: 0.90 },
    { label: "THANK YOU", phrase: "Thank you very much!", phrase_hi: "आपका बहुत धन्यवाद!", category: "Polite", emergency: false, pattern: [0.92, 1.0, 1.0, 0.95, 0.9], spread: 0.55 },
    { label: "PLEASE", phrase: "Please help me with this.", phrase_hi: "कृपया इसमें मेरी मदद करें।", category: "Polite", emergency: false, pattern: [0.8, 0.88, 0.88, 0.88, 0.88], spread: 0.28 },
    { label: "YES", phrase: "Yes, I agree.", phrase_hi: "हाँ, मैं सहमत हूँ।", category: "Daily", emergency: false, pattern: [0.15, 0.0, 0.0, 0.0, 0.0], spread: 0.15 },
    { label: "NO", phrase: "No, thank you.", phrase_hi: "नहीं, धन्यवाद।", category: "Daily", emergency: false, pattern: [0.65, 0.9, 0.9, 0.0, 0.0], spread: 0.45 },
    { label: "HELP", phrase: "I need help immediately!", phrase_hi: "मुझे तुरंत मदद चाहिए!", category: "Emergency", emergency: true, pattern: [1.0, 0.0, 0.0, 0.0, 0.0], spread: 0.25 },
    { label: "EMERGENCY", phrase: "EMERGENCY! Please call for assistance right now!", phrase_hi: "आपातकाल! कृपया तुरंत सहायता बुलाएं!", category: "Emergency", emergency: true, pattern: [1.0, 1.0, 0.0, 0.0, 0.0], spread: 0.60 },
    { label: "DOCTOR", phrase: "I need to see a doctor.", phrase_hi: "मुझे डॉक्टर से मिलना है।", category: "Emergency", emergency: true, pattern: [0.1, 1.0, 1.0, 0.0, 0.0], spread: 0.35 },
    { label: "PAIN", phrase: "I am experiencing strong pain.", phrase_hi: "मुझे बहुत तेज़ दर्द हो रहा है।", category: "Emergency", emergency: true, pattern: [0.0, 1.0, 0.0, 0.0, 0.0], spread: 0.20 },
    { label: "WATER", phrase: "May I please have some water?", phrase_hi: "क्या मुझे थोड़ा पानी मिल सकता है?", category: "Health", emergency: false, pattern: [0.05, 1.0, 1.0, 1.0, 0.0], spread: 0.75 },
    { label: "STOP", phrase: "Please stop right now.", phrase_hi: "कृपया अभी रुक जाएं।", category: "Control", emergency: false, pattern: [0.35, 1.0, 1.0, 1.0, 1.0], spread: 0.35 },
    { label: "GOOD", phrase: "That is good.", phrase_hi: "यह बहुत अच्छा है।", category: "Daily", emergency: false, pattern: [0.9, 0.2, 0.2, 0.2, 0.2], spread: 0.30 },
    { label: "SORRY", phrase: "I am sorry.", phrase_hi: "मुझे माफ़ कीजिए।", category: "Polite", emergency: false, pattern: [0.6, 0.1, 0.1, 0.1, 0.1], spread: 0.20 },
    { label: "I LOVE YOU", phrase: "I love you.", phrase_hi: "मैं तुमसे प्यार करता हूँ।", category: "Emotion", emergency: false, pattern: [1.0, 1.0, 0.0, 0.0, 1.0], spread: 0.70 },
  ],

  // Pose targets for the articulated 2D Canvas avatar.
  // Coordinates are relative to canvas center-shoulder reference (320x380 logical space).
  poses: {
    REST: {
      lw: [110, 290], rw: [210, 290],
      lf: [0.6, 0.7, 0.7, 0.7, 0.7], rf: [0.6, 0.7, 0.7, 0.7, 0.7],
      wave: 0,
    },
    HELLO: {
      lw: [108, 285], rw: [248, 128],
      lf: [0.6, 0.7, 0.7, 0.7, 0.7], rf: [1, 1, 1, 1, 1],
      wave: 18,
    },
    "THANK YOU": {
      lw: [115, 280], rw: [195, 165],
      lf: [0.5, 0.5, 0.5, 0.5, 0.5], rf: [1, 1, 1, 1, 1],
      wave: 10,
    },
    PLEASE: {
      lw: [115, 285], rw: [160, 222],
      lf: [0.5, 0.6, 0.6, 0.6, 0.6], rf: [0.9, 1, 1, 1, 1],
      circle: 14,
    },
    HELP: {
      lw: [148, 232], rw: [162, 206],
      lf: [0.9, 1, 1, 1, 1], rf: [1, 0.05, 0.05, 0.05, 0.05],
      bounce: 12,
    },
    EMERGENCY: {
      lw: [72, 132], rw: [248, 132],
      lf: [1, 1, 0.05, 0.05, 0.05], rf: [1, 1, 0.05, 0.05, 0.05],
      wave: 20,
    },
    YES: {
      lw: [112, 285], rw: [224, 198],
      lf: [0.5, 0.5, 0.5, 0.5, 0.5], rf: [0.1, 0.05, 0.05, 0.05, 0.05],
      bounce: 14,
    },
    NO: {
      lw: [112, 285], rw: [228, 182],
      lf: [0.5, 0.5, 0.5, 0.5, 0.5], rf: [0.6, 0.95, 0.95, 0.05, 0.05],
      wave: 8,
    },
    WATER: {
      lw: [114, 286], rw: [182, 152],
      lf: [0.5, 0.5, 0.5, 0.5, 0.5], rf: [0.05, 1, 1, 1, 0.05],
      bounce: 7,
    },
    DOCTOR: {
      lw: [132, 244], rw: [152, 236],
      lf: [0.8, 0.9, 0.9, 0.9, 0.9], rf: [0.1, 1, 1, 0.05, 0.05],
      bounce: 8,
    },
    PAIN: {
      lw: [136, 224], rw: [184, 224],
      lf: [0.05, 1, 0.05, 0.05, 0.05], rf: [0.05, 1, 0.05, 0.05, 0.05],
      wave: 10,
    },
    STOP: {
      lw: [120, 242], rw: [212, 178],
      lf: [0.8, 0.9, 0.9, 0.9, 0.9], rf: [0.3, 1, 1, 1, 1],
      bounce: 5,
    },
    GOOD: {
      lw: [114, 286], rw: [226, 204],
      lf: [0.5, 0.5, 0.5, 0.5, 0.5], rf: [1, 0.1, 0.1, 0.1, 0.1],
      bounce: 8,
    },
    SORRY: {
      lw: [114, 286], rw: [162, 222],
      lf: [0.5, 0.5, 0.5, 0.5, 0.5], rf: [0.6, 0.08, 0.08, 0.08, 0.08],
      circle: 12,
    },
    "I LOVE YOU": {
      lw: [110, 280], rw: [240, 146],
      lf: [0.5, 0.5, 0.5, 0.5, 0.5], rf: [1, 1, 0.05, 0.05, 1],
      wave: 10,
    },
    CLASS: {
      lw: [112, 212], rw: [208, 212],
      lf: [0.7, 0.7, 0.7, 0.7, 0.7], rf: [0.7, 0.7, 0.7, 0.7, 0.7],
      circle: 10,
    },
    HOME: {
      lw: [114, 284], rw: [188, 168],
      lf: [0.5, 0.5, 0.5, 0.5, 0.5], rf: [0.2, 0.35, 0.35, 0.35, 0.35],
      wave: 6,
    },
    WAIT: {
      lw: [104, 228], rw: [216, 228],
      lf: [0.8, 0.9, 0.9, 0.9, 0.9], rf: [0.8, 0.9, 0.9, 0.9, 0.9],
      wave: 4,
    },
    CALL: {
      lw: [114, 284], rw: [208, 134],
      lf: [0.5, 0.5, 0.5, 0.5, 0.5], rf: [1, 0.08, 0.08, 0.08, 1],
      wave: 8,
    },
    ROOM: {
      lw: [120, 212], rw: [200, 212],
      lf: [0.4, 1, 1, 1, 1], rf: [0.4, 1, 1, 1, 1],
      bounce: 5,
    },
    TOMORROW: {
      lw: [114, 284], rw: [206, 152],
      lf: [0.5, 0.5, 0.5, 0.5, 0.5], rf: [1, 0.1, 0.1, 0.1, 0.1],
      wave: 10,
    },
  },

  // Alphabet finger patterns for fingerspelling unknown words
  alphabet: {
    A: [0.9, 0.05, 0.05, 0.05, 0.05],
    B: [0.1, 1, 1, 1, 1],
    C: [0.65, 0.6, 0.6, 0.6, 0.6],
    D: [0.25, 1, 0.15, 0.15, 0.15],
    E: [0.1, 0.25, 0.25, 0.25, 0.25],
    F: [0.35, 0.3, 1, 1, 1],
    G: [0.7, 1, 0.05, 0.05, 0.05],
    H: [0.2, 1, 1, 0.05, 0.05],
    I: [0.1, 0.05, 0.05, 0.05, 1],
    J: [0.1, 0.05, 0.05, 0.05, 1],
    K: [0.6, 1, 1, 0.05, 0.05],
    L: [1, 1, 0.05, 0.05, 0.05],
    M: [0.1, 0.2, 0.2, 0.2, 0.05],
    N: [0.1, 0.2, 0.2, 0.05, 0.05],
    O: [0.45, 0.45, 0.45, 0.45, 0.45],
    P: [0.5, 1, 0.8, 0.05, 0.05],
    Q: [0.8, 0.9, 0.05, 0.05, 0.05],
    R: [0.1, 1, 0.95, 0.05, 0.05],
    S: [0.3, 0.05, 0.05, 0.05, 0.05],
    T: [0.4, 0.15, 0.05, 0.05, 0.05],
    U: [0.1, 1, 1, 0.05, 0.05],
    V: [0.1, 1, 1, 0.05, 0.05],
    W: [0.1, 1, 1, 1, 0.05],
    X: [0.1, 0.6, 0.05, 0.05, 0.05],
    Y: [1, 0.05, 0.05, 0.05, 1],
    Z: [0.1, 1, 0.05, 0.05, 0.05],
  },

  /** Build a valid 63-float synthetic MediaPipe 21-point hand vector from a 5-finger pattern + spread. */
  buildSyntheticLandmarks(pattern = [1, 1, 1, 1, 1], jitter = 0.012, spread = 0.5) {
    const pts = [];
    const j = () => (Math.random() - 0.5) * jitter;
    // 0: wrist
    pts.push([0.5 + j(), 0.85 + j(), 0]);
    const mcpX = [0.38, 0.42, 0.50, 0.58, 0.66];
    const mcpY = [0.74, 0.62, 0.60, 0.62, 0.66];
    const s = Math.max(0, Math.min(1, spread));
    // Tip horizontal spacing scales to match backend spread cue: (dist(8,12)+dist(12,16))/2/palm_scale
    const fanDelta = (0.045 + s * 0.095); // ~0.045 (closed) to ~0.14 (wide open)

    for (let f = 0; f < 5; f++) {
      const ext = Math.max(0, Math.min(1, pattern[f] ?? 0.5));
      const bx = mcpX[f];
      const by = mcpY[f];
      if (f === 0) {
        const txSpan = 0.21 * ext;
        pts.push([bx + 0.02 + j(), by + 0.05 + j(), 0]);
        pts.push([bx - 0.02 * ext + j(), by - 0.02 + j(), 0]);
        pts.push([bx - 0.03 - 0.10 * ext + j(), by - 0.05 - 0.03 * ext + j(), 0]);
        pts.push([bx - 0.02 - txSpan + j(), by - 0.06 - 0.07 * ext + j(), 0]);
      } else {
        const fingerOffset = (f - 2) * fanDelta * ext;
        const tx = 0.50 + fingerOffset;
        const pipY = by - 0.07 - 0.04 * ext;
        const tipRatio = 0.90 + ext * 0.42;
        const pipToWristY = 0.85 - pipY;
        const tipY = 0.85 - pipToWristY * tipRatio;
        const dipY = pipY + (tipY - pipY) * 0.55;
        pts.push([bx + j(), by + j(), 0]);
        pts.push([bx + (tx - bx) * 0.35 + j(), pipY + j(), 0]);
        pts.push([bx + (tx - bx) * 0.72 + j(), dipY + j(), -0.02 * (1 - ext)]);
        pts.push([tx + j(), tipY + j(), -0.04 * (1 - ext)]);
      }
    }
    return pts.flat();
  },

  sampleLecture:
    "Welcome everyone to today's AI and Accessibility lecture. Today we will focus on how MediaPipe extracts twenty-one hand landmarks in real time and passes them into an LSTM neural network for dynamic sign language recognition. Accuracy and low latency are the two most important metrics for assistive communication systems. A CNN model can also extract spatial features from frames before feeding sequences into the LSTM. Remember to submit your dataset collection assignment by Friday before 5 PM. Please read Chapter 4 on transformer architectures and prepare for next week's quiz. FastAPI with WebSocket support helps broadcast real-time captions and notifications with minimal delay.",
};
