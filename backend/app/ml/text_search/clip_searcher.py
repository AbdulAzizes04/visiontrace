import re
import cv2
import numpy as np
from PIL import Image
from typing import List, Dict, Any, Optional, Tuple

# PyTorch 2.1 backwards-compatibility shim for transformers pytree registration
try:
    import torch.utils._pytree as _pytree
    if not hasattr(_pytree, "register_pytree_node") and hasattr(_pytree, "_register_pytree_node"):
        _pytree.register_pytree_node = lambda cls, f, u, serialized_type_name=None: _pytree._register_pytree_node(cls, f, u)
except Exception:
    pass

class CLIPSearcher:
    """
    Multi-Modal Text-to-Person Search using OpenAI CLIP (ViT-B/32).
    Maps text descriptions and person crops into a compatible 512-dimensional joint embedding space.
    """
    def __init__(self, model_name: str = "openai/clip-vit-base-patch32"):
        self.model_name = model_name
        self._model = None
        self._processor = None
        self._initialized = False
        self._load_attempted = False

    def _lazy_init(self):
        if self._load_attempted:
            return
        self._load_attempted = True
        try:
            from transformers import CLIPProcessor, CLIPModel
            self._processor = CLIPProcessor.from_pretrained(self.model_name)
            self._model = CLIPModel.from_pretrained(self.model_name)
            self._model.eval()
            self._initialized = True
        except Exception:
            self._initialized = False

    def is_available(self) -> bool:
        self._lazy_init()
        return self._initialized

    def get_model_info(self) -> Dict[str, Any]:
        self._lazy_init()
        return {
            "model_name": self.model_name if self._initialized else "Attribute-Heuristic-Fallback (Offline)",
            "architecture": "Vision Transformer (ViT-B/32)" if self._initialized else "Heuristic Rule Matcher",
            "joint_dimension": 512,
            "metric": "Cosine Similarity in joint vision-language latent space",
            "is_learned_model": self._initialized,
            "disclaimer": "Text search retrieves visually compatible candidates; it does not prove identity."
        }

    def encode_text(self, text: str) -> Optional[np.ndarray]:
        """
        Encodes query text into a normalized 512-d unit vector.
        """
        self._lazy_init()
        if not self._initialized:
            return None
        try:
            import torch
            inputs = self._processor(text=[text], return_tensors="pt", padding=True, truncation=True)
            with torch.no_grad():
                text_features = self._model.get_text_features(**inputs)
                norm = text_features.norm(p=2, dim=-1, keepdim=True)
                normalized = text_features / norm
                return normalized.cpu().numpy()[0].astype(np.float32)
        except Exception:
            return None

    def encode_image(self, image_bgr: np.ndarray) -> Optional[np.ndarray]:
        """
        Encodes a person crop into a normalized 512-d unit vector compatible with text features.
        """
        self._lazy_init()
        if not self._initialized or image_bgr is None or image_bgr.size == 0:
            return None
        try:
            import torch
            rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
            pil_img = Image.fromarray(rgb)
            inputs = self._processor(images=pil_img, return_tensors="pt")
            with torch.no_grad():
                image_features = self._model.get_image_features(**inputs)
                norm = image_features.norm(p=2, dim=-1, keepdim=True)
                normalized = image_features / norm
                return normalized.cpu().numpy()[0].astype(np.float32)
        except Exception:
            return None

    def _color_ratio(self, bgr_region: np.ndarray, color_name: str) -> float:
        """Compute fraction of pixels in a region matching a named color in HSV."""
        if bgr_region is None or bgr_region.size == 0:
            return 0.0
        hsv = cv2.cvtColor(bgr_region, cv2.COLOR_BGR2HSV)
        total = float(hsv.shape[0] * hsv.shape[1] + 1e-5)

        if color_name == "red":
            m1 = cv2.inRange(hsv, np.array([0, 65, 45]), np.array([12, 255, 255]))
            m2 = cv2.inRange(hsv, np.array([165, 65, 45]), np.array([180, 255, 255]))
            mask = cv2.bitwise_or(m1, m2)
        elif color_name == "orange":
            mask = cv2.inRange(hsv, np.array([11, 75, 60]), np.array([24, 255, 255]))
        elif color_name == "brown":
            mask = cv2.inRange(hsv, np.array([8, 45, 30]), np.array([24, 200, 150]))
        elif color_name == "yellow":
            mask = cv2.inRange(hsv, np.array([22, 65, 60]), np.array([38, 255, 255]))
        elif color_name == "green":
            mask = cv2.inRange(hsv, np.array([38, 50, 40]), np.array([85, 255, 255]))
        elif color_name == "blue":
            mask = cv2.inRange(hsv, np.array([92, 55, 40]), np.array([135, 255, 255]))
        elif color_name == "purple":
            mask = cv2.inRange(hsv, np.array([130, 45, 40]), np.array([165, 255, 255]))
        elif color_name == "pink":
            m1 = cv2.inRange(hsv, np.array([145, 35, 110]), np.array([175, 255, 255]))
            m2 = cv2.inRange(hsv, np.array([0, 35, 140]), np.array([10, 180, 255]))
            mask = cv2.bitwise_or(m1, m2)
        elif color_name == "black":
            mask = cv2.inRange(hsv, np.array([0, 0, 0]), np.array([180, 255, 62]))
        elif color_name == "dark":
            mask = cv2.inRange(hsv, np.array([0, 0, 0]), np.array([180, 255, 80]))
        elif color_name == "white":
            mask = cv2.inRange(hsv, np.array([0, 0, 185]), np.array([180, 45, 255]))
        elif color_name == "light":
            mask = cv2.inRange(hsv, np.array([0, 0, 170]), np.array([180, 60, 255]))
        elif color_name in ("grey", "gray"):
            mask = cv2.inRange(hsv, np.array([0, 0, 62]), np.array([180, 42, 185]))
        else:
            return 0.0

        return float(np.count_nonzero(mask)) / total

    def attribute_fallback_match(self, query_text: str, crop_bgr: np.ndarray) -> Tuple[float, str]:
        """
        Explicitly labeled offline heuristic rule-based visual attribute matcher.
        Used only if CLIP neural weights are unavailable.
        Focuses on the subject's center torso/legs to avoid wall/floor shadows.
        """
        if crop_bgr is None or crop_bgr.size == 0:
            return 0.0, "Empty crop"

        h, w, _ = crop_bgr.shape
        x1, x2 = int(w * 0.22), max(int(w * 0.78), int(w * 0.22) + 1)
        upper = crop_bgr[int(h * 0.16):max(int(h * 0.54), int(h * 0.16) + 1), x1:x2]
        lower = crop_bgr[int(h * 0.54):max(int(h * 0.90), int(h * 0.54) + 1), x1:x2]
        full = crop_bgr[int(h * 0.16):max(int(h * 0.90), int(h * 0.16) + 1), x1:x2]

        q = query_text.lower().replace("t-shirt", "shirt").replace("t shirt", "shirt").replace("tshirt", "shirt").replace("colour", "color")

        upper_words = ("shirt", "hoodie", "jacket", "coat", "top", "sweater", "blouse", "tee", "polo", "kurta", "blazer")
        lower_words = ("pant", "pants", "jean", "jeans", "trouser", "trousers", "short", "shorts", "skirt")
        full_words = ("dress", "suit", "robe", "gown", "outfit")

        wants_upper = any(word in q for word in upper_words)
        wants_lower = any(word in q for word in lower_words)
        wants_full = any(word in q for word in full_words)

        if wants_upper and not wants_lower:
            target_region, region_label = upper, "upper body"
        elif wants_lower and not wants_upper:
            target_region, region_label = lower, "lower body"
        elif wants_full:
            target_region, region_label = full, "full outfit"
        else:
            target_region, region_label = None, "upper/lower body"

        known_colors = ["red", "blue", "green", "yellow", "black", "dark", "white", "light", "grey", "gray", "orange", "brown", "purple", "pink"]
        asked_colors = [c for c in known_colors if c in q.split() or f" {c} " in f" {q} "]
        # Avoid double-counting grey/gray
        if "grey" in asked_colors and "gray" in asked_colors:
            asked_colors.remove("gray")

        if not asked_colors:
            return 0.15, "[Offline Color Heuristic]: No specific clothing color keyword detected in query"

        ratios = []
        matched_attributes = []
        for color in asked_colors:
            if target_region is not None:
                ratio = self._color_ratio(target_region, color)
                used_label = region_label
            else:
                r_up = self._color_ratio(upper, color)
                r_lo = self._color_ratio(lower, color)
                if r_up >= r_lo:
                    ratio, used_label = r_up, "upper body"
                else:
                    ratio, used_label = r_lo, "lower body"

            ratios.append(ratio)
            if ratio >= 0.18:
                matched_attributes.append(f"{color} on {used_label} ({int(round(ratio * 100))}% coverage)")

        avg_ratio = float(np.mean(ratios)) if ratios else 0.0
        max_ratio = float(np.max(ratios)) if ratios else 0.0

        # Smooth continuous scoring so the strongest real match stands out instead of flat ties
        if matched_attributes:
            score = 0.22 + (avg_ratio * 0.58) + (max_ratio * 0.22)
            explanation = f"[Offline Color Heuristic]: {'; '.join(matched_attributes)}"
        else:
            score = min(0.24, avg_ratio * 0.90)
            explanation = f"[Offline Color Heuristic]: Weak match for {', '.join(asked_colors)} (max {int(round(max_ratio * 100))}% coverage)"

        return round(min(0.95, max(0.0, score)), 3), explanation

clip_searcher = CLIPSearcher()
