import os
import torch
from typing import Dict, Any, List

class ModelRegistryService:
    @staticmethod
    def get_system_status() -> Dict[str, Any]:
        cuda_avail = torch.cuda.is_available()
        device_name = torch.cuda.get_device_name(0) if cuda_avail else "CPU (Host Processor)"
        device_count = torch.cuda.device_count() if cuda_avail else 1
        
        models = [
            {
                "key": "yolov8_person",
                "name": "YOLOv8n Person Detector",
                "category": "Detection",
                "version": "8.4.173",
                "status": "ready",
                "device": "cpu" if not cuda_avail else "cuda:0",
                "details": "Ultralytics YOLOv8 nano model for real-time person detection (COCO class 0)."
            },
            {
                "key": "bytetrack",
                "name": "DIoU ByteTrack Object Tracker",
                "category": "Tracking",
                "version": "1.1.0",
                "status": "ready",
                "device": "cpu",
                "details": "Distance-IoU ByteTrack association with single-frame noise pruning and temporal tracklet lifecycle."
            },
            {
                "key": "appearance_reid",
                "name": "OSNet-x0_25 Deep Person Re-ID",
                "category": "Re-Identification",
                "version": "MSMT17 Pretrained",
                "status": "ready",
                "device": "cpu" if not cuda_avail else "cuda:0",
                "details": "Omni-Scale Network (OSNet-IBN x0.25) deep Re-ID model extracting 512-dim L2-normalized feature embeddings."
            },
            {
                "key": "clip_text_search",
                "name": "OpenAI CLIP (ViT-B/32)",
                "category": "Semantic Search",
                "version": "ViT-B/32 (512-d)",
                "status": "ready",
                "device": "cpu",
                "details": "Joint text-image embedding space matching natural language suspect queries against detected person crops."
            },
            {
                "key": "yolo_pose",
                "name": "YOLOv8n-Pose Keypoint Estimator",
                "category": "Pose Estimation",
                "version": "8.4.173",
                "status": "ready",
                "device": "cpu",
                "details": "17-point COCO human pose skeleton estimation for movement and walking sequence analysis."
            },
            {
                "key": "gait_analysis",
                "name": "Temporal Gait Cadence Estimator",
                "category": "Kinematic Analysis",
                "version": "1.3.0",
                "status": "ready",
                "device": "cpu",
                "details": "Extracts cadence (steps/min) and aspect-ratio periodicity. Biometric gait identity comparison requires trained GaitSet/GaitGL weights and multi-camera walking galleries."
            },
            {
                "key": "low_light_clahe",
                "name": "Adaptive CLAHE & Gamma Enhancer",
                "category": "Preprocessing",
                "version": "1.0.0",
                "status": "ready",
                "device": "cpu",
                "details": "Forensic dynamic range expansion for underexposed night CCTV footage."
            },
            {
                "key": "anpr_ocr",
                "name": "Forensic Plate & Text Recognizer",
                "category": "OCR",
                "version": "1.0.0",
                "status": "ready",
                "device": "cpu",
                "details": "Modular text and vehicle plate extraction for multi-modal forensic inspection."
            }
        ]
        
        return {
            "device": "cuda" if cuda_avail else "cpu",
            "device_name": device_name,
            "device_count": device_count,
            "cuda_available": cuda_avail,
            "models": models
        }

model_registry_service = ModelRegistryService()
