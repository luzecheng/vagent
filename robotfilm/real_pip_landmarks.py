"""One-time, CPU-only aperture measurement in the avatar lab's MediaPipe environment."""
from __future__ import annotations

import sys
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python
from mediapipe.tasks.python import vision


def measure(pack: Path, model: Path, start: int, stop: int) -> np.ndarray:
    """Return only the inner lip gap relative to eye distance. Discard all landmarks."""
    crops = np.load(pack / "circle_crops_25fps.npy", allow_pickle=False)
    options = vision.FaceLandmarkerOptions(
        base_options=python.BaseOptions(model_asset_path=str(model)),
        running_mode=vision.RunningMode.IMAGE,
        num_faces=1,
        min_face_detection_confidence=0.4,
        min_face_presence_confidence=0.4,
    )
    gaps = []
    with vision.FaceLandmarker.create_from_options(options) as detector:
        for index in range(start, stop):
            frame = cv2.imread(str(pack / "frames_25fps" / f"{index + 1:05d}.jpg"))
            x, y, size = map(int, crops[index, :3])
            if frame is None or frame[y:y + size, x:x + size].shape[:2] != (size, size):
                raise ValueError(f"Unreadable presenter crop at frame {index}")
            crop = cv2.resize(frame[y:y + size, x:x + size], (384, 384), interpolation=cv2.INTER_AREA)
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(crop, cv2.COLOR_BGR2RGB))
            response = detector.detect(image)
            if not response.face_landmarks:
                raise ValueError(f"No presenter at frame {index}")
            landmarks = response.face_landmarks[0]
            left, right, top, bottom = [landmarks[i] for i in (33, 263, 13, 14)]
            dx, dy = right.x - left.x, right.y - left.y
            gap = (bottom.y - top.y) * dx - (bottom.x - top.x) * dy
            gaps.append(max(0.0, gap / (dx * dx + dy * dy)))
    return np.asarray(gaps, dtype=np.float32)


if __name__ == "__main__":
    vector = measure(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]))
    np.save(sys.argv[5], vector, allow_pickle=False)
