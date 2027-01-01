"""Train a CNN/1D-Conv + LSTM Sign Language Classifier on collected MediaPipe landmarks.

Usage:
    pip install -r requirements-ml.txt
    python ml/train_lstm.py

Outputs:
    ml/model.keras  (automatically detected by backend/services/recognizer.py on restart!)
    ml/labels.json
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np  # type: ignore
from sklearn.model_selection import train_test_split  # type: ignore
from tensorflow.keras.layers import LSTM, Conv1D, Dense, Dropout, MaxPooling1D  # type: ignore
from tensorflow.keras.models import Sequential  # type: ignore
from tensorflow.keras.utils import to_categorical  # type: ignore

ML_DIR = Path(__file__).resolve().parent
DATA_DIR = ML_DIR / "data"
SEQUENCE_LENGTH = 30
FEATURE_DIM = 63


def load_dataset():
    labels = sorted([p.name for p in DATA_DIR.iterdir() if p.is_dir()])
    label_map = {label: i for i, label in enumerate(labels)}
    sequences, y = [], []

    for label in labels:
        for seq_dir in sorted((DATA_DIR / label).iterdir()):
            if not seq_dir.is_dir():
                continue
            window = []
            for idx in range(SEQUENCE_LENGTH):
                fpath = seq_dir / f"{idx}.npy"
                if fpath.exists():
                    window.append(np.load(fpath))
            if len(window) == SEQUENCE_LENGTH:
                sequences.append(window)
                y.append(label_map[label])

    X = np.array(sequences, dtype=np.float32)
    y_cat = to_categorical(y, num_classes=len(labels)).astype(np.float32)
    return X, y_cat, labels


def build_cnn_lstm_model(num_classes: int) -> Sequential:
    model = Sequential(
        [
            Conv1D(64, kernel_size=3, activation="relu", input_shape=(SEQUENCE_LENGTH, FEATURE_DIM)),
            MaxPooling1D(pool_size=2),
            LSTM(64, return_sequences=True, activation="tanh"),
            Dropout(0.25),
            LSTM(128, return_sequences=False, activation="tanh"),
            Dropout(0.30),
            Dense(64, activation="relu"),
            Dense(num_classes, activation="softmax"),
        ]
    )
    model.compile(optimizer="adam", loss="categorical_crossentropy", metrics=["categorical_accuracy"])
    return model


def main() -> None:
    if not DATA_DIR.exists():
        print(f"No dataset found at {DATA_DIR}. Run `python ml/collect_dataset.py --label HELLO` first.")
        return

    X, y, labels = load_dataset()
    if len(X) < 4 or len(labels) < 2:
        print("Need at least 2 sign classes and 4 sequences to train.")
        return

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
    model = build_cnn_lstm_model(len(labels))
    model.summary()

    model.fit(X_train, y_train, validation_data=(X_test, y_test), epochs=60, batch_size=8)
    loss, acc = model.evaluate(X_test, y_test, verbose=0)
    print(f"Validation Accuracy: {acc * 100:.2f}% (loss={loss:.4f})")

    model.save(ML_DIR / "model.keras")
    (ML_DIR / "labels.json").write_text(json.dumps(labels, indent=2), encoding="utf-8")
    print(f"Saved model to {ML_DIR / 'model.keras'} and labels to {ML_DIR / 'labels.json'}")


if __name__ == "__main__":
    main()