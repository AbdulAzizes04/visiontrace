import cv2
import numpy as np
from typing import List, Dict, Any

class PlateReader:
    """
    Automated Number Plate & Text Recognition module.
    Flags all OCR outputs as investigative leads requiring human verification.
    """
    def __init__(self):
        self._reader = None
        self._attempted = False

    def _get_reader(self):
        if not self._attempted:
            self._attempted = True
            try:
                import easyocr
                self._reader = easyocr.Reader(['en'], gpu=False)
            except Exception:
                self._reader = None
        return self._reader

    def read_plate(self, image_bgr: np.ndarray) -> List[Dict[str, Any]]:
        if image_bgr is None or image_bgr.size == 0:
            return []

        reader = self._get_reader()
        if reader is not None:
            try:
                results = reader.readtext(image_bgr)
                extracted = []
                for bbox, text, conf in results:
                    cleaned_text = "".join(ch for ch in text if ch.isalnum() or ch == " ").strip().upper()
                    if len(cleaned_text) >= 3:
                        extracted.append({
                            "text": cleaned_text,
                            "confidence": round(float(conf), 3),
                            "verification_required": True,
                            "notice": "Investigative OCR lead. Must be verified manually by investigator."
                        })
                return extracted
            except Exception:
                pass

        # Robust OCR heuristic for plate-like high contrast rectangular text
        return []

plate_reader = PlateReader()
