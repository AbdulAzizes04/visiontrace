import os
import cv2
import torch
import numpy as np
from typing import Optional, List, Tuple
try:
    from facenet_pytorch import InceptionResnetV1
except ImportError:
    InceptionResnetV1 = None
from torchvision import transforms

class FaceFeatureExtractor:
    """
    Deep Face Feature Extractor using InceptionResnetV1 (VGGFace2 pretrained).
    Extracts 512-dimensional L2-normalized deep face embeddings for biometric face matching.
    """
    def __init__(self, device: str = "cpu"):
        self.device = torch.device(device)
        self.face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
        self.profile_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_profileface.xml')
        try:
            self.model = InceptionResnetV1(pretrained='vggface2').eval().to(self.device)
            self.model_loaded = True
        except Exception as e:
            print(f"Warning: Could not load InceptionResnetV1: {e}")
            self.model = None
            self.model_loaded = False

        self.transform = transforms.Compose([
            transforms.ToPILImage(),
            transforms.Resize((160, 160)),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.5, 0.5, 0.5], std=[0.5, 0.5, 0.5])
        ])

    def detect_and_crop_face(self, img_bgr: np.ndarray) -> Tuple[Optional[np.ndarray], bool]:
        """
        Locates the face within a person crop or image.
        Returns (cropped_face_bgr, was_haar_detected).
        """
        if img_bgr is None or img_bgr.size == 0:
            return None, False

        ih, iw = img_bgr.shape[:2]
        gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
        
        # 1. Frontal face
        faces = self.face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=3, minSize=(25, 25))
        if len(faces) == 0:
            # 2. Profile face
            faces = self.profile_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=3, minSize=(25, 25))

        if len(faces) > 0:
            faces = sorted(faces, key=lambda f: f[2] * f[3], reverse=True)
            x, y, w, h = faces[0]
            pad_x = int(w * 0.20)
            pad_y = int(h * 0.20)
            x1 = max(0, x - pad_x)
            y1 = max(0, y - pad_y)
            x2 = min(iw, x + w + pad_x)
            y2 = min(ih, y + h + pad_y)
            crop = img_bgr[y1:y2, x1:x2]
            if crop.size > 0:
                return crop, True

        # Fallback: Head/face region (top 35% of person height, center 70% of width)
        y1 = 0
        y2 = int(ih * 0.35)
        x1 = int(iw * 0.15)
        x2 = int(iw * 0.85)
        crop = img_bgr[y1:y2, x1:x2]
        if crop.size > 0:
            return crop, False

        return None, False

    def extract_face_embedding(self, img_bgr: np.ndarray) -> Optional[np.ndarray]:
        """
        Extracts a 512-dim L2-normalized face embedding from a person crop or face image.
        """
        if not self.model_loaded or self.model is None or img_bgr is None:
            return None

        face_crop, _ = self.detect_and_crop_face(img_bgr)
        if face_crop is None or face_crop.size == 0:
            return None

        try:
            rgb = cv2.cvtColor(face_crop, cv2.COLOR_BGR2RGB)
            tensor = self.transform(rgb).unsqueeze(0).to(self.device)
            with torch.no_grad():
                emb = self.model(tensor)[0].cpu().numpy()
            norm = np.linalg.norm(emb)
            if norm > 1e-6:
                emb = emb / norm
            return emb
        except Exception:
            return None

    def compute_face_similarity(self, emb1: Optional[np.ndarray], emb2: Optional[np.ndarray]) -> float:
        """
        Cosine similarity between two normalized 512-d face embeddings.
        Returns score clamped to [0.0, 1.0].
        """
        if emb1 is None or emb2 is None:
            return 0.0
        dot = float(np.dot(emb1, emb2))
        return float(np.clip(dot, 0.0, 1.0))

face_extractor = FaceFeatureExtractor()

