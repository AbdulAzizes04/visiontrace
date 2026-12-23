import os
import json
from typing import List, Dict, Any

# Resolve absolute path to project root
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../"))
VIDEOS_DIR = os.path.join(BASE_DIR, "sample_inputs/videos")
SUSPECTS_DIR = os.path.join(BASE_DIR, "sample_inputs/suspects")
CASE_DIR = os.path.join(BASE_DIR, "sample_inputs/cases/case_clay_bank_lobby")
CASE_MANIFEST_PATH = os.path.join(CASE_DIR, "case_manifest.json")

# Dynamic default CCTV video (picks first available real/clay video in sample_inputs/videos/)
PREFERRED_VIDEOS = [
    "clay_bank_suspect_walk.mp4",
    "real_face_gait_walking.mp4",
    "real_lobby_walking_cctv.mp4",
    "real_pedestrian_walkway_cctv.mp4",
    "real_outdoor_walking_cctv.mp4",
    "cctv_house_robbery_investigation.mp4",
]


def _pick_default_video() -> str:
    for fn in PREFERRED_VIDEOS:
        p = os.path.join(VIDEOS_DIR, fn)
        if os.path.exists(p):
            return p
    if os.path.isdir(VIDEOS_DIR):
        for fn in sorted(os.listdir(VIDEOS_DIR)):
            if fn.lower().endswith((".mp4", ".avi", ".mov", ".mkv", ".webm")):
                return os.path.join(VIDEOS_DIR, fn)
    return os.path.join(VIDEOS_DIR, "clay_bank_suspect_walk.mp4")


CCTV_VIDEO_PATH = _pick_default_video()

# Dynamic suspect profiles matching whatever images currently exist in sample_inputs/suspects/
_SUSPECT_DEFS: List[Dict[str, Any]] = [
    {
        "suspect_id": "SUSPECT_CLAY_01",
        "name": "Clay Bank Suspect (Red Hoodie + Backpack)",
        "filename": "clay_bank_suspect_probe.jpg",
        "notes": "Synthetic soft-clay bank lobby suspect reference image.",
    },
    {
        "suspect_id": "SUSPECT_REAL_01",
        "name": "Corridor Subject (Frontal Probe)",
        "filename": "real_suspect_probe.jpg",
        "notes": "Real frontal person reference crop from real_face_gait_walking.mp4.",
    },
    {
        "suspect_id": "SUSPECT_001",
        "name": "Marcus 'Ghost' Vance",
        "filename": "marcus_vance_mugshot.jpg",
        "notes": "Legacy sample suspect profile.",
    },
]

SUSPECT_IMAGES: List[Dict[str, Any]] = [
    {
        "suspect_id": s["suspect_id"],
        "name": s["name"],
        "image_paths": [os.path.join(SUSPECTS_DIR, s["filename"])],
        "notes": s["notes"],
    }
    for s in _SUSPECT_DEFS
    if os.path.exists(os.path.join(SUSPECTS_DIR, s["filename"]))
]

OUTPUT_DIRECTORY = os.path.join(BASE_DIR, "outputs/investigations")
DETECTION_CONFIDENCE = 0.30
FRAME_SAMPLING_INTERVAL = 3
REID_MATCH_THRESHOLD = 0.35
SUPPORTER_PROXIMITY_THRESHOLD = 2.5
MIN_TRACK_OBSERVATIONS = 2
INVESTIGATION_TITLE = "Soft-Clay Bank Lobby Walkthrough (5 Characters)"


def validate_config() -> Dict[str, Any]:
    """
    Validates available sample CCTV video and suspect photographs dynamically.
    Never crashes on deleted legacy sample files; always picks existing assets cleanly.
    """
    video_path = _pick_default_video()
    if not os.path.exists(video_path):
        raise FileNotFoundError(
            f"No sample CCTV video found in '{VIDEOS_DIR}'. Upload a video via the UI or place an .mp4 file there."
        )

    validated_suspects: List[Dict[str, Any]] = []
    for s in SUSPECT_IMAGES:
        valid_paths = [p for p in s.get("image_paths", []) if os.path.exists(p)]
        if valid_paths:
            validated_suspects.append({
                "suspect_id": s["suspect_id"],
                "name": s["name"],
                "image_paths": valid_paths,
                "notes": s.get("notes", ""),
            })

    # Fallback: scan sample_inputs/suspects for any image file
    if not validated_suspects and os.path.isdir(SUSPECTS_DIR):
        idx = 1
        for fn in sorted(os.listdir(SUSPECTS_DIR)):
            if fn.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                validated_suspects.append({
                    "suspect_id": f"SUSPECT_{idx:03d}",
                    "name": os.path.splitext(fn)[0].replace("_", " ").title(),
                    "image_paths": [os.path.join(SUSPECTS_DIR, fn)],
                    "notes": "Auto-discovered suspect reference image.",
                })
                idx += 1

    os.makedirs(OUTPUT_DIRECTORY, exist_ok=True)

    case_meta = {}
    if os.path.exists(CASE_MANIFEST_PATH):
        try:
            with open(CASE_MANIFEST_PATH, "r", encoding="utf-8") as f:
                case_meta = json.load(f)
        except Exception:
            pass

    return {
        "video_path": video_path,
        "suspects": validated_suspects,
        "output_dir": OUTPUT_DIRECTORY,
        "output_directory": OUTPUT_DIRECTORY,
        "detection_confidence": DETECTION_CONFIDENCE,
        "sampling_interval": FRAME_SAMPLING_INTERVAL,
        "frame_sampling_interval": FRAME_SAMPLING_INTERVAL,
        "reid_threshold": REID_MATCH_THRESHOLD,
        "supporter_proximity_threshold": SUPPORTER_PROXIMITY_THRESHOLD,
        "title": case_meta.get("case_title", INVESTIGATION_TITLE),
        "case_manifest": case_meta,
    }
