import numpy as np
from typing import List, Dict, Any, Tuple

def calculate_iou(boxA: List[float], boxB: List[float]) -> float:
    xA = max(boxA[0], boxB[0])
    yA = max(boxA[1], boxB[1])
    xB = min(boxA[2], boxB[2])
    yB = min(boxA[3], boxB[3])

    interArea = max(0, xB - xA) * max(0, yB - yA)
    boxAArea = max(0, boxA[2] - boxA[0]) * max(0, boxA[3] - boxA[1])
    boxBArea = max(0, boxB[2] - boxB[0]) * max(0, boxB[3] - boxB[1])

    unionArea = float(boxAArea + boxBArea - interArea)
    if unionArea <= 0:
        return 0.0
    return interArea / unionArea

def calculate_diou(boxA: List[float], boxB: List[float]) -> float:
    """Calculates Distance-IoU (DIoU) between two bounding boxes [x1, y1, x2, y2]."""
    xA = max(boxA[0], boxB[0])
    yA = max(boxA[1], boxB[1])
    xB = min(boxA[2], boxB[2])
    yB = min(boxA[3], boxB[3])

    interArea = max(0.0, xB - xA) * max(0.0, yB - yA)
    boxAArea = max(0.0, boxA[2] - boxA[0]) * max(0.0, boxA[3] - boxA[1])
    boxBArea = max(0.0, boxB[2] - boxB[0]) * max(0.0, boxB[3] - boxB[1])

    unionArea = float(boxAArea + boxBArea - interArea)
    if unionArea <= 0:
        return 0.0
    iou = interArea / unionArea

    # Center distance penalty
    c1 = ((boxA[0] + boxA[2]) / 2.0, (boxA[1] + boxA[3]) / 2.0)
    c2 = ((boxB[0] + boxB[2]) / 2.0, (boxB[1] + boxB[3]) / 2.0)
    rho2 = (c1[0] - c2[0]) ** 2 + (c1[1] - c2[1]) ** 2

    # Enclosing box diagonal
    enc_w = max(boxA[2], boxB[2]) - min(boxA[0], boxB[0])
    enc_h = max(boxA[3], boxB[3]) - min(boxA[1], boxB[1])
    c2_diag = enc_w ** 2 + enc_h ** 2

    diou = iou - (rho2 / c2_diag if c2_diag > 0 else 0.0)
    return float(diou)

class Tracklet:
    def __init__(self, track_id: int, bbox: List[float], conf: float, frame_idx: int, timestamp: float):
        self.track_id = track_id
        self.bbox = bbox  # [x1, y1, x2, y2]
        self.conf = conf
        self.start_frame = frame_idx
        self.last_frame = frame_idx
        self.start_timestamp = timestamp
        self.last_timestamp = timestamp
        self.observations_count = 1
        self.time_since_update = 0
        self.velocity = [0.0, 0.0]  # dx, dy of center
        self.state = "tentative"
        self.history = [bbox]

    def predict(self):
        cx = (self.bbox[0] + self.bbox[2]) / 2.0 + self.velocity[0]
        cy = (self.bbox[1] + self.bbox[3]) / 2.0 + self.velocity[1]
        w = self.bbox[2] - self.bbox[0]
        h = self.bbox[3] - self.bbox[1]
        self.bbox = [cx - w / 2.0, cy - h / 2.0, cx + w / 2.0, cy + h / 2.0]
        self.time_since_update += 1

    def update(self, bbox: List[float], conf: float, frame_idx: int, timestamp: float):
        old_cx = (self.bbox[0] + self.bbox[2]) / 2.0
        old_cy = (self.bbox[1] + self.bbox[3]) / 2.0
        new_cx = (bbox[0] + bbox[2]) / 2.0
        new_cy = (bbox[1] + bbox[3]) / 2.0

        alpha = 0.5
        self.velocity = [
            alpha * (new_cx - old_cx) + (1.0 - alpha) * self.velocity[0],
            alpha * (new_cy - old_cy) + (1.0 - alpha) * self.velocity[1]
        ]
        self.bbox = bbox
        self.conf = conf
        self.last_frame = frame_idx
        self.last_timestamp = timestamp
        self.observations_count += 1
        self.time_since_update = 0
        self.state = "confirmed"
        self.history.append(bbox)

class ByteTracker:
    def __init__(
        self,
        high_thresh: float = 0.45,
        low_thresh: float = 0.15,
        match_thresh: float = 0.20,
        max_lost_frames: int = 15,
        min_hits: int = 1
    ):
        self.high_thresh = high_thresh
        self.low_thresh = low_thresh
        self.match_thresh = match_thresh
        self.max_lost_frames = max_lost_frames
        self.min_hits = min_hits
        self.next_id = 1
        self.tracks: List[Tracklet] = []

    def update(self, detections: List[Dict[str, Any]], frame_idx: int, timestamp: float) -> List[Dict[str, Any]]:
        """
        Updates the tracker with detections for the current frame.
        detections: list of dicts with 'bbox' [x1, y1, x2, y2] and 'conf'
        Returns list of active confirmed tracks for this frame.
        """
        # Step 1: Predict positions
        for track in self.tracks:
            track.predict()

        high_dets = [d for d in detections if d["conf"] >= self.high_thresh]
        low_dets = [d for d in detections if self.low_thresh <= d["conf"] < self.high_thresh]

        # Step 2: First association on high-confidence detections
        matched_tracks = set()
        unmatched_high_dets = list(range(len(high_dets)))

        for d_idx, det in enumerate(high_dets):
            best_score = self.match_thresh
            best_t = -1
            for t_idx, track in enumerate(self.tracks):
                if t_idx in matched_tracks:
                    continue
                score = calculate_diou(track.bbox, det["bbox"])
                if score > best_score:
                    best_score = score
                    best_t = t_idx
            if best_t >= 0:
                self.tracks[best_t].update(det["bbox"], det["conf"], frame_idx, timestamp)
                matched_tracks.add(best_t)
                unmatched_high_dets.remove(d_idx)

        # Step 3: Second association on low-confidence detections
        for t_idx, track in enumerate(self.tracks):
            if t_idx not in matched_tracks and low_dets:
                best_score = 0.10
                best_d = -1
                for d_idx, det in enumerate(low_dets):
                    score = calculate_diou(track.bbox, det["bbox"])
                    if score > best_score:
                        best_score = score
                        best_d = d_idx
                if best_d >= 0:
                    track.update(low_dets[best_d]["bbox"], low_dets[best_d]["conf"], frame_idx, timestamp)
                    matched_tracks.add(t_idx)
                    low_dets.pop(best_d)

        # Step 4: Initialize new tentative tracks for unmatched high detections
        for d_idx in unmatched_high_dets:
            det = high_dets[d_idx]
            new_track = Tracklet(self.next_id, det["bbox"], det["conf"], frame_idx, timestamp)
            self.next_id += 1
            self.tracks.append(new_track)

        # Step 5: Prune tracks:
        # - tentative tracks lost for > 1 frame are pruned
        # - confirmed tracks lost for > max_lost_frames are pruned
        retained = []
        for t in self.tracks:
            if t.state == "tentative" and t.time_since_update > 1:
                continue
            if t.time_since_update > self.max_lost_frames:
                continue
            retained.append(t)
        self.tracks = retained

        # Emit active tracks updated in current frame (including confirmed ones)
        active_results = []
        for track in self.tracks:
            if track.time_since_update == 0 and (track.state == "confirmed" or self.min_hits <= 1):
                active_results.append({
                    "tracker_id": track.track_id,
                    "bbox": [round(c, 2) for c in track.bbox],
                    "conf": round(track.conf, 4),
                    "first_timestamp": round(track.start_timestamp, 2),
                    "last_timestamp": round(track.last_timestamp, 2),
                    "observations_count": track.observations_count
                })
        return active_results
