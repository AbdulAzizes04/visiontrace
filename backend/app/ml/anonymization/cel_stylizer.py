import os
import cv2
import numpy as np
from typing import Optional
from app.core.config import settings


class CelCartoonStylizer:
    """
    Privacy-Preserving Anime / Cel-Cartoon Video & Frame Stylizer.

    Generates a separate anonymized review copy using:
    1. Multi-pass bilateral filtering to flatten photographic skin/face textures
    2. K-means / quantized cel-shading color bands for anime aesthetic
    3. Adaptive threshold ink-line edge overlay
    4. Optional extra face-region softening via Haar cascade so real facial biometrics
       are obscured while preserving silhouette, clothing color, posture, and gait.

    FORENSIC INTEGRITY GUARANTEE:
    The original evidence file and its SHA-256 content hash are NEVER modified.
    All stylized derivatives are stored separately under storage/videos/anonymized/.
    """

    def __init__(self):
        self._face_cascade = None

    def _get_face_cascade(self):
        if self._face_cascade is None:
            try:
                cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
                if os.path.exists(cascade_path):
                    self._face_cascade = cv2.CascadeClassifier(cascade_path)
            except Exception:
                self._face_cascade = None
        return self._face_cascade

    def stylize_frame(self, frame_bgr: np.ndarray, blur_faces: bool = True) -> np.ndarray:
        """
        Converts a single BGR frame into a crisp anime/cel-cartoon anonymized image.
        """
        if frame_bgr is None or frame_bgr.size == 0:
            return frame_bgr

        h, w = frame_bgr.shape[:2]

        # Downscale slightly for faster bilateral filtering on large frames
        scale = 1.0
        if w > 960:
            scale = 960.0 / float(w)
            work = cv2.resize(frame_bgr, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
        else:
            work = frame_bgr.copy()

        # 1. Edge-preserving smoothing (cel-shaded flat regions)
        smooth = work
        for _ in range(3):
            smooth = cv2.bilateralFilter(smooth, d=7, sigmaColor=55, sigmaSpace=55)

        # 2. Fast color quantization (anime cel-shading palette bands, 16-level step)
        step = 24
        quantized = ((smooth // step) * step + step // 2).astype(np.uint8)

        # Slightly boost saturation in HSV for a clean anime look
        hsv = cv2.cvtColor(quantized, cv2.COLOR_BGR2HSV).astype(np.float32)
        hsv[:, :, 1] = np.clip(hsv[:, :, 1] * 1.22, 0, 255)
        hsv[:, :, 2] = np.clip(hsv[:, :, 2] * 1.05, 0, 255)
        cel_color = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)

        # 3. Crisp ink-line edges via adaptive threshold
        gray = cv2.cvtColor(work, cv2.COLOR_BGR2GRAY)
        gray_blur = cv2.medianBlur(gray, 5)
        edges = cv2.adaptiveThreshold(
            gray_blur,
            255,
            cv2.ADAPTIVE_THRESH_MEAN_C,
            cv2.THRESH_BINARY,
            blockSize=9,
            C=6,
        )
        edges_bgr = cv2.cvtColor(edges, cv2.COLOR_GRAY2BGR)
        cartoon = cv2.bitwise_and(cel_color, edges_bgr)

        # 4. Extra privacy anonymization on detected frontal faces (pixelated cel-mask)
        if blur_faces:
            cascade = self._get_face_cascade()
            if cascade is not None:
                faces = cascade.detectMultiScale(gray, scaleFactor=1.12, minNeighbors=4, minSize=(20, 20))
                for (fx, fy, fw, fh) in faces:
                    pad_x = int(fw * 0.15)
                    pad_y = int(fh * 0.15)
                    x1 = max(0, fx - pad_x)
                    y1 = max(0, fy - pad_y)
                    x2 = min(cartoon.shape[1], fx + fw + pad_x)
                    y2 = min(cartoon.shape[0], fy + fh + pad_y)
                    roi = cartoon[y1:y2, x1:x2]
                    if roi.size > 0:
                        # Strong cel-pixelation so real facial features cannot be reconstructed
                        px_w = max(4, (x2 - x1) // 8)
                        px_h = max(4, (y2 - y1) // 8)
                        tiny = cv2.resize(roi, (px_w, px_h), interpolation=cv2.INTER_LINEAR)
                        masked = cv2.resize(tiny, (x2 - x1, y2 - y1), interpolation=cv2.INTER_NEAREST)
                        cartoon[y1:y2, x1:x2] = masked

        if scale != 1.0:
            cartoon = cv2.resize(cartoon, (w, h), interpolation=cv2.INTER_LINEAR)

        # Subtle privacy watermark (does not touch original evidence)
        cv2.rectangle(cartoon, (0, 0), (w, 26), (11, 16, 32), -1)
        cv2.putText(
            cartoon,
            "ANONYMIZED ANIME/CEL VIEW  |  ORIGINAL EVIDENCE UNMODIFIED (READ-ONLY)",
            (10, 17),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.46,
            (34, 211, 238),
            1,
            cv2.LINE_AA,
        )
        return cartoon

    def generate_anime_video(self, source_video_path: str, output_video_path: str, max_frames: Optional[int] = None) -> str:
        """
        Reads the original video strictly read-only and writes a separate anime/cel-cartoon
        MP4 derivative to output_video_path. Never modifies source_video_path.
        """
        if not os.path.exists(source_video_path):
            raise FileNotFoundError(f"Source video not found: {source_video_path}")

        os.makedirs(os.path.dirname(output_video_path), exist_ok=True)
        cap = cv2.VideoCapture(source_video_path)
        if not cap.isOpened():
            raise ValueError(f"Cannot open source video: {source_video_path}")

        fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
        if fps <= 0 or np.isnan(fps):
            fps = 25.0
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

        # Try browser-friendly H.264/avc1 first, fall back to mp4v
        writer = None
        for codec in ("avc1", "H264", "mp4v"):
            fourcc = cv2.VideoWriter_fourcc(*codec)
            candidate = cv2.VideoWriter(output_video_path, fourcc, fps, (w, h))
            if candidate.isOpened():
                writer = candidate
                break
            candidate.release()

        if writer is None:
            cap.release()
            raise RuntimeError("Could not initialize video writer for anonymized anime view.")

        count = 0
        try:
            while cap.isOpened():
                ret, frame = cap.read()
                if not ret:
                    break
                stylized = self.stylize_frame(frame, blur_faces=True)
                writer.write(stylized)
                count += 1
                if max_frames and count >= max_frames:
                    break
        finally:
            cap.release()
            writer.release()

        return output_video_path

    def render_anime_frame_jpeg(self, source_video_path: str, timestamp_seconds: float = 0.0) -> bytes:
        """
        Renders a single anonymized anime/cel-cartoon frame at the given timestamp as JPEG bytes.
        """
        if not os.path.exists(source_video_path):
            raise FileNotFoundError(f"Source video not found: {source_video_path}")

        cap = cv2.VideoCapture(source_video_path)
        if not cap.isOpened():
            raise ValueError(f"Cannot open source video: {source_video_path}")

        try:
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
            target_frame = max(0, int(timestamp_seconds * fps))
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            if total_frames > 0:
                target_frame = min(target_frame, total_frames - 1)
            cap.set(cv2.CAP_PROP_POS_FRAMES, target_frame)
            ret, frame = cap.read()
            if not ret or frame is None:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ret, frame = cap.read()
            if not ret or frame is None:
                raise ValueError("Unable to decode frame from video.")

            stylized = self.stylize_frame(frame, blur_faces=True)
            ok, encoded = cv2.imencode(".jpg", stylized, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
            if not ok:
                raise RuntimeError("Failed to encode stylized frame.")
            return encoded.tobytes()
        finally:
            cap.release()


cel_stylizer = CelCartoonStylizer()
