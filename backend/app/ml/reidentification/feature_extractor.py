import os
import cv2
import numpy as np
import torch
from typing import Tuple, Optional, List, Dict, Any
from PIL import Image

try:
    from torchvision import transforms
    from app.ml.reidentification.osnet import osnet_x0_25
    HAS_TORCHVISION = True
except Exception:
    HAS_TORCHVISION = False


class LearnedOSNetExtractor:
    """
    Learned Deep Person Re-Identification Model: Omni-Scale Network (OSNet-x0_25)
    Trained on MSMT17 person re-identification benchmark dataset.
    Extracts 512-dimensional L2-normalized feature embeddings.
    """
    def __init__(self, output_dim: int = 512):
        self.output_dim = output_dim
        self.model_name = "OSNet-x0_25-MSMT17"
        self._model = None
        self._transform = None
        self._is_loaded = False
        self._face_cascade = None

    def _get_face_cascade(self):
        if self._face_cascade is None:
            cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
            if os.path.exists(cascade_path):
                self._face_cascade = cv2.CascadeClassifier(cascade_path)
        return self._face_cascade

    def _init_model(self):
        if self._model is not None or not HAS_TORCHVISION:
            return

        cache_dir = os.path.join(os.path.expanduser("~"), ".cache", "visiontrace_models")
        os.makedirs(cache_dir, exist_ok=True)
        weights_path = os.path.join(cache_dir, "osnet_x0_25_msmt17.pt")

        if not os.path.exists(weights_path):
            import urllib.request
            url = "https://huggingface.co/paulosantiago/osnet_x0_25_msmt17/resolve/main/osnet_x0_25_msmt17.pt"
            try:
                urllib.request.urlretrieve(url, weights_path)
            except Exception:
                pass

        if os.path.exists(weights_path):
            try:
                net = osnet_x0_25(num_classes=1041, pretrained=False)
                state = torch.load(weights_path, map_location="cpu")
                net.load_state_dict(state, strict=False)
                net.eval()
                self._model = net
                self._transform = transforms.Compose([
                    transforms.Resize((256, 128)),
                    transforms.ToTensor(),
                    transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
                ])
                self._is_loaded = True
            except Exception:
                self._is_loaded = False

    def is_learned_model_loaded(self) -> bool:
        self._init_model()
        return self._is_loaded

    def get_model_info(self) -> Dict[str, Any]:
        self._init_model()
        return {
            "model_name": self.model_name if self._is_loaded else "Handcrafted-Color-Histogram-Baseline (Unlearned)",
            "architecture": "Omni-Scale Network (OSNet-x0_25)" if self._is_loaded else "HSV Multi-Zone Histogram",
            "pretrained_dataset": "MSMT17" if self._is_loaded else "None (Heuristic)",
            "embedding_dimension": self.output_dim,
            "metric": "Cosine Similarity on L2-normalized 512-d feature vectors",
            "is_learned_model": self._is_loaded
        }

    def extract_embedding(self, crop_bgr: np.ndarray) -> np.ndarray:
        """
        Extracts 512-d deep feature embedding from person crop.
        Handles empty, small, or invalid crops safely.
        """
        if crop_bgr is None or crop_bgr.size == 0:
            return np.zeros(self.output_dim, dtype=np.float32)

        self._init_model()
        if self._is_loaded and self._model is not None and self._transform is not None:
            try:
                rgb = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2RGB)
                pil_img = Image.fromarray(rgb)
                tensor = self._transform(pil_img).unsqueeze(0)
                with torch.no_grad():
                    feat = self._model(tensor)[0].numpy()
                norm = float(np.linalg.norm(feat))
                if norm > 0:
                    return (feat / norm).astype(np.float32)
                return feat.astype(np.float32)
            except Exception:
                pass

        # Fallback heuristic if weights are unavailable
        return self._extract_color_baseline(crop_bgr)

    def _extract_color_baseline(self, crop_bgr: np.ndarray) -> np.ndarray:
        resized = cv2.resize(crop_bgr, (128, 256), interpolation=cv2.INTER_AREA)
        hsv = cv2.cvtColor(resized, cv2.COLOR_BGR2HSV)
        hist = cv2.calcHist([hsv], [0, 1, 2], None, [8, 8, 8], [0, 180, 0, 256, 0, 256]).flatten()
        if len(hist) < self.output_dim:
            padded = np.pad(hist, (0, self.output_dim - len(hist)))
        else:
            padded = hist[:self.output_dim]
        norm = np.linalg.norm(padded)
        return (padded / norm).astype(np.float32) if norm > 0 else padded.astype(np.float32)

    def aggregate_track_embeddings(self, embeddings_list: List[np.ndarray]) -> np.ndarray:
        """
        Aggregates multiple observations from a track into a robust centroid embedding.
        """
        valid = [e for e in embeddings_list if e is not None and np.linalg.norm(e) > 0]
        if not valid:
            return np.zeros(self.output_dim, dtype=np.float32)
        mean_vec = np.mean(valid, axis=0)
        norm = float(np.linalg.norm(mean_vec))
        if norm > 0:
            return (mean_vec / norm).astype(np.float32)
        return mean_vec.astype(np.float32)

    def detect_and_extract_face(self, crop_bgr: np.ndarray) -> Tuple[Optional[np.ndarray], Dict[str, Any]]:
        """
        Honest Face Extraction:
        Uses OpenCV Haar frontal face detector. Requires minimum face size of 32x32 px.
        Never fabricates a face match if no genuine face is detected.
        Returns: (face_embedding or None, diagnostic_dict)
        """
        if crop_bgr is None or crop_bgr.shape[0] < 45 or crop_bgr.shape[1] < 25:
            return None, {"status": "insufficient_resolution", "detail": "Crop too small for facial analysis"}

        cascade = self._get_face_cascade()
        if cascade is None:
            return None, {"status": "detector_unavailable", "detail": "Face detector cascade not loaded"}

        gray = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY)
        faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4, minSize=(32, 32))

        if len(faces) == 0:
            return None, {"status": "no_face_detected", "detail": "No frontal face detected in surveillance crop"}

        # Take largest detected face
        fx, fy, fw, fh = max(faces, key=lambda b: b[2] * b[3])
        # Note: Haar cascade detects face bounding boxes, but OSNet is a pedestrian Re-ID model.
        # Without a dedicated face recognition model (e.g. ArcFace/FaceNet), biometric face embeddings are disabled.
        return None, {
            "status": "face_detected_no_biometrics",
            "bbox": [int(fx), int(fy), int(fx + fw), int(fy + fh)],
            "resolution": f"{fw}x{fh}",
            "detail": "Frontal face detected by Haar cascade; biometric face embedding disabled (requires dedicated face recognition model)"
        }

    def extract_face_embedding(self, crop_bgr: np.ndarray) -> Optional[np.ndarray]:
        """Biometric face embeddings are disabled when only Haar detector is present."""
        return None

    @staticmethod
    def compute_similarity(emb1: np.ndarray, emb2: np.ndarray) -> float:
        """
        Calculates cosine similarity between two normalized embeddings, clamped to [0.0, 1.0].
        """
        if emb1 is None or emb2 is None:
            return 0.0
        n1 = np.linalg.norm(emb1)
        n2 = np.linalg.norm(emb2)
        if n1 == 0 or n2 == 0:
            return 0.0
        dot = float(np.dot(emb1, emb2) / (n1 * n2))
        return max(0.0, min(1.0, dot))

appearance_extractor = LearnedOSNetExtractor()
