import os
import cv2
import numpy as np
from typing import List, Dict, Any, Tuple
from ultralytics import YOLO
from app.core.config import settings

class YOLOPersonDetector:
    def __init__(self, model_name: str = None, conf_threshold: float = None):
        self.model_name = model_name or settings.YOLO_MODEL_NAME
        self.conf_threshold = conf_threshold or settings.DETECTION_CONF_THRESHOLD
        self._model = None

    @property
    def model(self):
        if self._model is None:
            model_path = self.model_name
            if not os.path.isabs(model_path):
                candidate = os.path.join(settings.BASE_DIR, model_path)
                if os.path.exists(candidate):
                    model_path = candidate
            self._model = YOLO(model_path)
        return self._model

    def get_model_info(self) -> Dict[str, Any]:
        """Returns verified detector metadata and effective inference parameters."""
        return {
            "model_name": self.model_name,
            "target_class": "person (COCO 0)",
            "conf_threshold": self.conf_threshold,
            "iou_threshold": settings.IOU_THRESHOLD,
            "device": settings.DEVICE,
            "framework": "Ultralytics YOLOv8"
        }

    def detect(self, image: np.ndarray, conf_threshold: float = None) -> List[Dict[str, Any]]:
        """
        Detect persons in an OpenCV BGR image with boundary clipping and validation.
        Returns list of dicts: {'bbox': [x1, y1, x2, y2], 'conf': float, 'class_id': 0, 'class_name': 'person'}
        """
        if image is None or image.size == 0:
            return []

        h, w = image.shape[:2]
        effective_conf = conf_threshold if conf_threshold is not None else self.conf_threshold
        try:
            results = self.model.predict(
                source=image,
                classes=[0],  # 0 is person in COCO
                conf=effective_conf,
                iou=settings.IOU_THRESHOLD,
                verbose=False,
                device=settings.DEVICE
            )
            
            detections = []
            if len(results) > 0 and results[0].boxes is not None:
                boxes = results[0].boxes
                for box in boxes:
                    xyxy = box.xyxy[0].cpu().numpy().tolist()
                    conf = float(box.conf[0].cpu().numpy())
                    cls_id = int(box.cls[0].cpu().numpy())

                    # Clip bounding box strictly to image dimensions
                    x1 = max(0.0, min(float(w - 1), float(xyxy[0])))
                    y1 = max(0.0, min(float(h - 1), float(xyxy[1])))
                    x2 = max(0.0, min(float(w - 1), float(xyxy[2])))
                    y2 = max(0.0, min(float(h - 1), float(xyxy[3])))

                    # Reject degenerate/sub-pixel detections
                    if (x2 - x1) < 8.0 or (y2 - y1) < 12.0:
                        continue
                    
                    detections.append({
                        "bbox": [round(x1, 2), round(y1, 2), round(x2, 2), round(y2, 2)],
                        "conf": round(conf, 4),
                        "class_id": cls_id,
                        "class_name": "person"
                    })
            return detections
        except Exception as e:
            return []

person_detector = YOLOPersonDetector()
