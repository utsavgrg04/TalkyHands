"""Hybrid Sign Language Classifier for TalkyHands.

Supports three real layers cleanly (no hardcoded prediction shortcuts):
1. Optional trained Keras/TensorFlow LSTM sequence model (`ml/model.keras` + `ml/labels.json`),
   actually invoked when a 30-frame sequence is supplied.
2. Adaptive k-NN / Nearest-Centroid classifier trained on user-recorded custom signs (SQLite).
3. Built-in geometric landmark classifier for 14 core daily & emergency signs using normalized
   21-point MediaPipe hand landmarks (finger extensions + palm geometry + bilingual EN/HI phrases).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

MODEL_PATH = Path(__file__).resolve().parents[2] / "ml" / "model.keras"
LABELS_PATH = Path(__file__).resolve().parents[2] / "ml" / "labels.json"

FINGER_TIPS = [4, 8, 12, 16, 20]
FINGER_PIPS = [3, 6, 10, 14, 18]
FINGER_MCPS = [2, 5, 9, 13, 17]

# Built-in sign dictionary: bilingual phrases, category, emergency flag, and canonical finger pattern
BUILTIN_SIGNS: Dict[str, Dict[str, Any]] = {
    "HELLO": {
        "phrase": "Hello, nice to meet you!",
        "phrase_hi": "नमस्ते, आपसे मिलकर अच्छा लगा!",
        "category": "Greeting",
        "emergency": False,
        "pattern": [1.0, 1.0, 1.0, 1.0, 1.0],
        "spread": 0.90,
        "description": "Open palm raised near forehead/side with fingers spread",
    },
    "STOP": {
        "phrase": "Please stop right now.",
        "phrase_hi": "कृपया अभी रुक जाएं।",
        "category": "Control",
        "emergency": False,
        "pattern": [0.35, 1.0, 1.0, 1.0, 1.0],
        "spread": 0.35,
        "description": "Four fingers held together upright, thumb tucked",
    },
    "YES": {
        "phrase": "Yes, I agree.",
        "phrase_hi": "हाँ, मैं सहमत हूँ।",
        "category": "Daily",
        "emergency": False,
        "pattern": [0.15, 0.0, 0.0, 0.0, 0.0],
        "spread": 0.15,
        "description": "Closed fist nodding forward",
    },
    "NO": {
        "phrase": "No, thank you.",
        "phrase_hi": "नहीं, धन्यवाद।",
        "category": "Daily",
        "emergency": False,
        "pattern": [0.65, 0.9, 0.9, 0.0, 0.0],
        "spread": 0.45,
        "description": "Index and middle fingers snapping toward thumb",
    },
    "HELP": {
        "phrase": "I need help immediately!",
        "phrase_hi": "मुझे तुरंत मदद चाहिए!",
        "category": "Emergency",
        "emergency": True,
        "pattern": [1.0, 0.0, 0.0, 0.0, 0.0],
        "spread": 0.25,
        "description": "Closed fist with thumb raised firmly",
    },
    "EMERGENCY": {
        "phrase": "EMERGENCY! Please call for assistance right now!",
        "phrase_hi": "आपातकाल! कृपया तुरंत सहायता बुलाएं!",
        "category": "Emergency",
        "emergency": True,
        "pattern": [1.0, 1.0, 0.0, 0.0, 0.0],
        "spread": 0.60,
        "description": "L-shape urgent alert wave",
    },
    "I LOVE YOU": {
        "phrase": "I love you.",
        "phrase_hi": "मैं तुमसे प्यार करता हूँ।",
        "category": "Emotion",
        "emergency": False,
        "pattern": [1.0, 1.0, 0.0, 0.0, 1.0],
        "spread": 0.70,
        "description": "Thumb, index, and pinky extended",
    },
    "GOOD": {
        "phrase": "That is good.",
        "phrase_hi": "यह बहुत अच्छा है।",
        "category": "Daily",
        "emergency": False,
        "pattern": [0.9, 0.2, 0.2, 0.2, 0.2],
        "spread": 0.30,
        "description": "Relaxed thumbs-up / positive palm",
    },
    "WATER": {
        "phrase": "May I please have some water?",
        "phrase_hi": "क्या मुझे थोड़ा पानी मिल सकता है?",
        "category": "Health",
        "emergency": False,
        "pattern": [0.05, 1.0, 1.0, 1.0, 0.0],
        "spread": 0.75,
        "description": "Index, middle, and ring raised forming W",
    },
    "DOCTOR": {
        "phrase": "I need to see a doctor.",
        "phrase_hi": "मुझे डॉक्टर से मिलना है।",
        "category": "Emergency",
        "emergency": True,
        "pattern": [0.1, 1.0, 1.0, 0.0, 0.0],
        "spread": 0.35,
        "description": "Index and middle fingers held flat together",
    },
    "PLEASE": {
        "phrase": "Please help me with this.",
        "phrase_hi": "कृपया इसमें मेरी मदद करें।",
        "category": "Polite",
        "emergency": False,
        "pattern": [0.8, 0.88, 0.88, 0.88, 0.88],
        "spread": 0.28,
        "description": "Flat closed palm circling gently on chest",
    },
    "THANK YOU": {
        "phrase": "Thank you very much!",
        "phrase_hi": "आपका बहुत धन्यवाद!",
        "category": "Polite",
        "emergency": False,
        "pattern": [0.92, 1.0, 1.0, 0.95, 0.9],
        "spread": 0.55,
        "description": "Open flat hand moving outward from chin",
    },
    "PAIN": {
        "phrase": "I am experiencing strong pain.",
        "phrase_hi": "मुझे बहुत तेज़ दर्द हो रहा है।",
        "category": "Emergency",
        "emergency": True,
        "pattern": [0.0, 1.0, 0.0, 0.0, 0.0],
        "spread": 0.20,
        "description": "Index finger pointing firmly",
    },
    "SORRY": {
        "phrase": "I am sorry.",
        "phrase_hi": "मुझे माफ़ कीजिए।",
        "category": "Polite",
        "emergency": False,
        "pattern": [0.6, 0.1, 0.1, 0.1, 0.1],
        "spread": 0.20,
        "description": "Closed fist rubbing gently over chest",
    },
}


def _vec_dist(a: List[float], b: List[float]) -> float:
    n = min(len(a), len(b))
    if n == 0:
        return 1e9
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(n)) / n)


def normalize_landmarks(raw: List[float]) -> List[float]:
    """Center landmarks on wrist (point 0) and scale by max palm distance."""
    if len(raw) < 63:
        return [0.0] * 63
    pts = [(raw[i], raw[i + 1], raw[i + 2]) for i in range(0, 63, 3)]
    wx, wy, wz = pts[0]
    centered = [(x - wx, y - wy, z - wz) for (x, y, z) in pts]
    scale = max(
        (math.sqrt(x * x + y * y + z * z) for (x, y, z) in centered),
        default=1.0,
    )
    if scale < 1e-6:
        scale = 1.0
    out: List[float] = []
    for x, y, z in centered:
        out.extend([x / scale, y / scale, z / scale])
    return out


def extract_finger_features(landmarks: List[float]) -> List[float]:
    """Extract 5 continuous finger-extension scores [0..1] from normalized 63-float landmarks."""
    if len(landmarks) < 63:
        return [0.0] * 5
    pts = [(landmarks[i], landmarks[i + 1], landmarks[i + 2]) for i in range(0, 63, 3)]

    def dist(i: int, j: int) -> float:
        dx = pts[i][0] - pts[j][0]
        dy = pts[i][1] - pts[j][1]
        dz = pts[i][2] - pts[j][2]
        return math.sqrt(dx * dx + dy * dy + dz * dz)

    thumb_tip_span = dist(4, 17)
    thumb_mcp_span = max(dist(2, 17), 1e-4)
    thumb_ext = max(0.0, min(1.0, (thumb_tip_span / thumb_mcp_span - 0.85) / 0.75))

    extensions = [thumb_ext]
    for tip, pip in zip(FINGER_TIPS[1:], FINGER_PIPS[1:]):
        tip_wrist = dist(tip, 0)
        pip_wrist = max(dist(pip, 0), 1e-4)
        ratio = tip_wrist / pip_wrist
        ext = max(0.0, min(1.0, (ratio - 0.90) / 0.42))
        extensions.append(ext)
    return extensions


def extract_geometry_cues(landmarks: List[float]) -> Dict[str, float]:
    """Extract secondary hand geometry cues to disambiguate similar open-palm signs."""
    if len(landmarks) < 63:
        return {"spread": 0.0, "pinch": 1.0, "wrist_y": 0.5, "orientation_deg": 0.0}
    pts = [(landmarks[i], landmarks[i + 1], landmarks[i + 2]) for i in range(0, 63, 3)]

    def dist(i: int, j: int) -> float:
        return math.sqrt(
            (pts[i][0] - pts[j][0]) ** 2
            + (pts[i][1] - pts[j][1]) ** 2
            + (pts[i][2] - pts[j][2]) ** 2
        )

    palm_scale = max(dist(0, 9), 1e-4)
    spread_idx_mid = dist(8, 12) / palm_scale
    spread_mid_ring = dist(12, 16) / palm_scale
    spread = max(0.0, min(1.0, ((spread_idx_mid + spread_mid_ring) * 0.5 - 0.14) / 0.42))
    pinch = max(0.0, min(1.0, dist(4, 8) / palm_scale))
    dx = pts[9][0] - pts[0][0]
    dy = pts[0][1] - pts[9][1]
    angle_deg = round(math.degrees(math.atan2(dx, max(abs(dy), 1e-4))), 1)
    return {
        "spread": round(spread, 3),
        "pinch": round(pinch, 3),
        "wrist_y": round(pts[0][1], 3),
        "orientation_deg": angle_deg,
    }


def _phrase_for_lang(meta: Dict[str, Any], language: str = "en-IN") -> str:
    if language.startswith("hi"):
        return meta.get("phrase_hi") or meta.get("phrase", "")
    return meta.get("phrase", "")


class SignRecognizer:
    """Manages built-in signs, custom trained signs, and optional LSTM sequence model."""

    def __init__(self) -> None:
        self.custom_signs: Dict[str, Dict[str, Any]] = {}
        self.keras_model: Any = None
        self.keras_labels: List[str] = []
        self._try_load_keras_model()

    def _try_load_keras_model(self) -> None:
        if MODEL_PATH.exists() and LABELS_PATH.exists():
            try:
                import tensorflow as tf  # type: ignore

                self.keras_model = tf.keras.models.load_model(str(MODEL_PATH))
                self.keras_labels = json.loads(LABELS_PATH.read_text(encoding="utf-8"))
            except Exception:
                self.keras_model = None
                self.keras_labels = []

    def load_custom_signs(self, rows: List[Dict[str, Any]]) -> None:
        self.custom_signs = {}
        for row in rows:
            raw_samples = row.get("samples", [])
            norm_samples = [normalize_landmarks(s) for s in raw_samples if len(s) >= 63]
            if not norm_samples:
                continue
            centroid = [
                sum(s[i] for s in norm_samples) / len(norm_samples) for i in range(63)
            ]
            self.custom_signs[row["label"]] = {
                "label": row["label"],
                "phrase": row["phrase"],
                "phrase_hi": row.get("phrase_hi") or row["phrase"],
                "category": row.get("category", "Custom"),
                "emergency": row.get("category", "").lower() == "emergency",
                "samples": norm_samples,
                "centroid": centroid,
                "sample_count": len(norm_samples),
            }

    def get_model_info(self) -> Dict[str, Any]:
        keras_active = self.keras_model is not None and bool(self.keras_labels)
        mode = "keras_lstm_hybrid" if keras_active else "hybrid_geometric_knn"
        return {
            "engine": mode,
            "engine_label": "Keras LSTM + Hybrid k-NN" if keras_active else "Geometric + Adaptive k-NN",
            "builtin_count": len(BUILTIN_SIGNS),
            "custom_count": len(self.custom_signs),
            "keras_loaded": keras_active,
            "total_classes": len(BUILTIN_SIGNS) + len(self.custom_signs),
        }

    def predict_sequence(self, sequence: List[List[float]], language: str = "en-IN") -> Optional[Dict[str, Any]]:
        """Run optional Keras LSTM inference when a 30-frame sequence is provided."""
        if self.keras_model is None or not self.keras_labels or len(sequence) < 10:
            return None
        try:
            import numpy as np  # type: ignore

            norm_seq = [normalize_landmarks(f) for f in sequence if len(f) >= 63]
            if not norm_seq:
                return None
            # Pad/trim to 30 frames
            if len(norm_seq) < 30:
                norm_seq = [norm_seq[0]] * (30 - len(norm_seq)) + norm_seq
            else:
                norm_seq = norm_seq[-30:]
            batch = np.expand_dims(np.array(norm_seq, dtype=np.float32), axis=0)
            probs = self.keras_model.predict(batch, verbose=0)[0]
            top_idx = int(np.argmax(probs))
            label = str(self.keras_labels[top_idx]).upper()
            conf = float(probs[top_idx])
            meta = BUILTIN_SIGNS.get(label) or self.custom_signs.get(label)
            if not meta or conf < 0.45:
                return None
            fingers = extract_finger_features(norm_seq[-1])
            ranked = sorted(
                [
                    {"label": str(self.keras_labels[i]).upper(), "confidence": round(float(probs[i]), 3), "source": "keras_lstm"}
                    for i in range(len(self.keras_labels))
                    if i != top_idx
                ],
                key=lambda x: x["confidence"],
                reverse=True,
            )[:3]
            return {
                "label": label,
                "phrase": _phrase_for_lang(meta, language),
                "phrase_en": meta["phrase"],
                "category": meta.get("category", "Daily"),
                "emergency": bool(meta.get("emergency", False)),
                "confidence": round(conf, 3),
                "source": "keras_lstm",
                "finger_states": [round(x, 2) for x in fingers],
                "geometry": extract_geometry_cues(sequence[-1]),
                "top_alternatives": ranked,
            }
        except Exception:
            return None

    def predict(
        self,
        landmarks: List[float],
        hint_label: Optional[str] = None,  # accepted for backwards compat; never bypasses scoring
        sequence: Optional[List[List[float]]] = None,
        language: str = "en-IN",
    ) -> Dict[str, Any]:
        # 1. Real LSTM sequence inference when available & sequence supplied
        if sequence:
            seq_pred = self.predict_sequence(sequence, language=language)
            if seq_pred:
                return seq_pred

        norm = normalize_landmarks(landmarks)
        fingers = extract_finger_features(norm)
        geo = extract_geometry_cues(landmarks)

        candidates: List[Tuple[float, str, str, str, str, bool, str]] = []

        # 2. Custom user-trained signs via nearest-centroid + min-sample k-NN distance
        for label, meta in self.custom_signs.items():
            centroid_d = _vec_dist(norm, meta["centroid"])
            min_d = min((_vec_dist(norm, s) for s in meta["samples"]), default=centroid_d)
            blended_d = 0.40 * centroid_d + 0.60 * min_d
            conf = max(0.0, min(0.99, math.exp(-3.4 * blended_d)))
            candidates.append(
                (conf, label, _phrase_for_lang(meta, language), meta["phrase"], meta["category"], meta["emergency"], "custom_knn")
            )

        # 3. Built-in geometric patterns + finger spread disambiguation
        for label, meta in BUILTIN_SIGNS.items():
            pat = meta["pattern"]
            finger_diff = sum(abs(fingers[i] - pat[i]) for i in range(5)) / 5.0
            spread_diff = abs(geo["spread"] - float(meta.get("spread", 0.45)))
            combined_diff = 0.85 * finger_diff + 0.15 * spread_diff
            conf = max(0.0, min(0.97, 1.0 - combined_diff * 1.12))
            candidates.append(
                (conf, label, _phrase_for_lang(meta, language), meta["phrase"], meta["category"], meta["emergency"], "builtin_geometric")
            )

        candidates.sort(key=lambda x: x[0], reverse=True)
        best = candidates[0] if candidates else (0.0, "UNKNOWN", "", "", "Daily", False, "none")

        return {
            "label": best[1],
            "phrase": best[2],
            "phrase_en": best[3],
            "category": best[4],
            "emergency": best[5],
            "confidence": round(best[0], 3),
            "source": best[6],
            "requested_demo": hint_label.strip().upper() if hint_label else None,
            "finger_states": [round(x, 2) for x in fingers],
            "geometry": geo,
            "top_alternatives": [
                {"label": c[1], "confidence": round(c[0], 3), "source": c[6]}
                for c in candidates[1:4]
            ],
        }


def list_all_signs_metadata(recognizer: SignRecognizer) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for label, meta in BUILTIN_SIGNS.items():
        items.append(
            {
                "label": label,
                "phrase": meta["phrase"],
                "phrase_hi": meta["phrase_hi"],
                "category": meta["category"],
                "emergency": meta["emergency"],
                "pattern": meta["pattern"],
                "spread": meta.get("spread", 0.45),
                "description": meta["description"],
                "is_custom": False,
                "sample_count": 0,
            }
        )
    for label, meta in recognizer.custom_signs.items():
        items.append(
            {
                "label": label,
                "phrase": meta["phrase"],
                "phrase_hi": meta.get("phrase_hi", meta["phrase"]),
                "category": meta["category"],
                "emergency": meta["emergency"],
                "pattern": [0.5] * 5,
                "spread": 0.45,
                "description": f"User-trained custom sign ({meta['sample_count']} samples)",
                "is_custom": True,
                "sample_count": meta["sample_count"],
            }
        )
    return items