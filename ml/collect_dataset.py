"""Collect real webcam hand-landmark sequences for LSTM training.

Usage:
    pip install -r requirements-ml.txt
    python ml/collect_dataset.py --label HELLO --sequences 25 --frames 30
"""

from __future__ import annotations

import argparse
from pathlib import Path

import cv2  # type: ignore
import mediapipe as mp  # type: ignore
import numpy as np  # type: ignore

DATA_DIR = Path(__file__).resolve().parent / "data"


def extract_keypoints(results) -> np.ndarray:
    if results.multi_hand_landmarks:
        lm = results.multi_hand_landmarks[0].landmark
        wrist = lm[0]
        arr = np.array([[p.x - wrist.x, p.y - wrist.y, p.z - wrist.z] for p in lm], dtype=np.float32)
        scale = np.max(np.linalg.norm(arr, axis=1)) or 1.0
        return (arr / scale).flatten()
    return np.zeros(63, dtype=np.float32)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", required=True, help="Sign label (e.g. HELLO, HELP, WATER)")
    parser.add_argument("--sequences", type=int, default=20, help="Number of video clips to capture")
    parser.add_argument("--frames", type=int, default=30, help="Frames per gesture sequence")
    args = parser.parse_args()

    label = args.label.strip().upper()
    out_dir = DATA_DIR / label
    out_dir.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(0)
    mp_hands = mp.solutions.hands
    mp_draw = mp.solutions.drawing_utils

    with mp_hands.Hands(max_num_hands=1, min_detection_confidence=0.6, min_tracking_confidence=0.6) as hands:
        for seq in range(args.sequences):
            seq_dir = out_dir / str(seq)
            seq_dir.mkdir(exist_ok=True)
            for frame_idx in range(args.frames):
                ret, frame = cap.read()
                if not ret:
                    break
                frame = cv2.flip(frame, 1)
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                results = hands.process(rgb)

                if results.multi_hand_landmarks:
                    for hand_lm in results.multi_hand_landmarks:
                        mp_draw.draw_landmarks(frame, hand_lm, mp_hands.HAND_CONNECTIONS)

                status = f"GET READY: {label} clip {seq+1}/{args.sequences}" if frame_idx == 0 else f"Recording {label} [{seq+1}] frame {frame_idx+1}/{args.frames}"
                cv2.putText(frame, status, (16, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (15, 118, 110), 2)
                cv2.imshow("SignSense AI Collector (q to quit)", frame)

                if frame_idx == 0:
                    cv2.waitKey(1500)

                kp = extract_keypoints(results)
                np.save(seq_dir / f"{frame_idx}.npy", kp)

                if cv2.waitKey(10) & 0xFF == ord("q"):
                    cap.release()
                    cv2.destroyAllWindows()
                    return

    cap.release()
    cv2.destroyAllWindows()
    print(f"Saved {args.sequences} sequences for '{label}' in {out_dir}")


if __name__ == "__main__":
    main()