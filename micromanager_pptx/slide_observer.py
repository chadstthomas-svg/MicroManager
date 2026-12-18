"""CPU execution of the pinned three-frame observer. No camera or desktop access."""

import hashlib
import os
from pathlib import Path

import cv2
import numpy as np

DIGEST = "03ceb5ce5abe294a5035286043de60d06a00aa4cbdd3aa81bddc6e3de3d7c0a8"
LABELS = ("idle", "wait", "review_region", "review_page", "inspect_overlay")


def measure(root, key):
    with Path(os.environ["MICROMANAGER_OBSERVER"]).open("rb") as f:
        raw = f.read(1024**2)
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("Observer checksum mismatch")
    net = cv2.dnn.readNetFromONNX(np.frombuffer(raw, np.uint8))

    def gray(name):
        return cv2.cvtColor(
            cv2.imdecode(
                np.frombuffer((root / name).read_bytes(), np.uint8), cv2.IMREAD_COLOR
            ),
            cv2.COLOR_BGR2GRAY,
        )

    frames = [
        gray(f"approved-{key}.png"),
        gray(f"draft-{key}.png"),
        gray(f"stable-{key}.png"),
    ]
    mask = cv2.threshold(cv2.absdiff(frames[0], frames[1]), 32, 255, cv2.THRESH_BINARY)[
        1
    ]
    x, y, w, h = cv2.boundingRect(mask)
    if cv2.countNonZero(mask) < 32 or w * h >= 0.25 * 960 * 540:
        raise ValueError("No reliable detail crop")
    dx, dy = max(16, w // 2), max(16, h // 2)

    def infer(images):
        tensor = (
            np.stack(
                [cv2.resize(a, (64, 64), interpolation=cv2.INTER_AREA) for a in images]
            )[None].astype(np.float32)
            / 255
        )
        net.setInput(tensor)
        logits = net.forward().reshape(5)
        if not np.isfinite(logits).all():
            raise ValueError("Invalid model output")
        values = np.exp(logits - logits.max())
        idx = int(values.argmax())
        label = LABELS[idx]
        confidence = float(values[idx] / values.sum())
        advice = label if confidence >= 0.70 else "verify_state"
        if label == "idle" and np.abs(np.diff(tensor, axis=1)).max() > 0.12:
            advice = "verify_state"
        if (label.startswith("review") or label == "inspect_overlay") and np.abs(
            tensor[0, 2] - tensor[0, 1]
        ).max() > 0.12:
            advice = "wait"
        return {"label": label, "advice": advice, "score": round(confidence, 4)}

    return infer(frames), infer(
        [
            a[
                max(y - dy, 0) : min(540, y + h + dy),
                max(x - dx, 0) : min(960, x + w + dx),
            ]
            for a in frames
        ]
    )
