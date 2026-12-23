import json
import numpy as np
from typing import List, Dict, Any, Optional, Tuple
from app.core.config import settings

class GaitAnalyzer:
    """
    Kinematic Gait Cadence and Stride Estimator.
    Extracts periodic leg oscillation frequency (cadence in steps/min) from walking sequences.
    Enforces judicial forensic standards: does not claim biometric identity verification from cadence alone.
    """
    def __init__(
        self,
        min_frames: int = settings.GAIT_MIN_WALKING_FRAMES,
        min_duration: float = settings.GAIT_MIN_WALKING_SECONDS
    ):
        self.min_frames = min_frames
        self.min_duration = min_duration

    def get_model_info(self) -> Dict[str, Any]:
        return {
            "module_name": "Kinematic Gait Cadence & Trajectory Estimator",
            "capability": "Temporal stride cadence frequency (steps/min)",
            "biometric_identity_status": "Unavailable (No dedicated gait-recognition model installed)",
            "min_walking_seconds": self.min_duration,
            "disclaimer": "Cadence estimation is an investigative kinematic indicator and must never be used as sole proof of legal identity."
        }

    def analyze_sequence(self, observations: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Analyze a sequence of track observations to estimate stride cadence.
        observations: list of dicts with 'bbox', 'timestamp_seconds', 'frame_number'
        """
        if not observations or len(observations) < self.min_frames:
            return {
                "quality_status": "insufficient_frames",
                "frame_count": len(observations) if observations else 0,
                "duration_seconds": 0.0,
                "stride_cadence": 0.0,
                "is_walking": False,
                "explanation": f"Track has {len(observations) if observations else 0} observations, below the minimum required {self.min_frames} frames (approx {self.min_duration}s) for valid gait analysis."
            }

        first_ts = observations[0]["timestamp_seconds"]
        last_ts = observations[-1]["timestamp_seconds"]
        duration = max(0.0, last_ts - first_ts)

        if duration < self.min_duration:
            return {
                "quality_status": "insufficient_duration",
                "frame_count": len(observations),
                "duration_seconds": round(duration, 2),
                "stride_cadence": 0.0,
                "is_walking": False,
                "explanation": f"Observation duration ({duration:.2f}s) is shorter than required minimum continuous walking duration ({self.min_duration}s)."
            }

        # Check displacement to ensure person is walking, not standing in place
        centers_x = [(obs["bbox"][0] + obs["bbox"][2]) / 2.0 for obs in observations]
        centers_y = [(obs["bbox"][1] + obs["bbox"][3]) / 2.0 for obs in observations]
        
        total_dx = abs(centers_x[-1] - centers_x[0])
        total_dy = abs(centers_y[-1] - centers_y[0])
        total_displacement = (total_dx**2 + total_dy**2) ** 0.5
        
        # Average height of bbox for scale normalization
        avg_height = np.mean([obs["bbox"][3] - obs["bbox"][1] for obs in observations])
        norm_displacement = total_displacement / max(1.0, avg_height)

        if norm_displacement < 0.35:
            # Stationary / standing
            return {
                "quality_status": "stationary_track",
                "frame_count": len(observations),
                "duration_seconds": round(duration, 2),
                "stride_cadence": 0.0,
                "is_walking": False,
                "explanation": "Person is predominantly standing or stationary; insufficient continuous walking trajectory to extract cyclic gait pattern."
            }

        # Aspect ratio oscillation to measure stride cadence (steps/second)
        aspect_ratios = [
            (obs["bbox"][2] - obs["bbox"][0]) / max(1.0, (obs["bbox"][3] - obs["bbox"][1]))
            for obs in observations
        ]
        
        # Count peaks in aspect ratio variations (leg spread cycle)
        diffs = np.diff(aspect_ratios)
        peaks = np.where((diffs[:-1] > 0) & (diffs[1:] < 0))[0]
        step_count = len(peaks)
        cadence = (step_count / max(0.5, duration)) * 60.0  # steps per minute

        # Extract normalized gait temporal feature vector
        temporal_feature = np.array(aspect_ratios, dtype=np.float32)
        if len(temporal_feature) > 30:
            temporal_feature = np.interp(np.linspace(0, len(temporal_feature)-1, 30), np.arange(len(temporal_feature)), temporal_feature)
        elif len(temporal_feature) < 30:
            temporal_feature = np.pad(temporal_feature, (0, 30 - len(temporal_feature)), mode='edge')
        
        norm = np.linalg.norm(temporal_feature)
        if norm > 0:
            temporal_feature /= norm

        return {
            "quality_status": "valid_sequence",
            "frame_count": len(observations),
            "duration_seconds": round(duration, 2),
            "stride_cadence": round(cadence, 1),
            "is_walking": True,
            "temporal_vector": temporal_feature.tolist(),
            "explanation": f"Valid walking sequence identified with {len(observations)} frames across {duration:.2f}s (~{cadence:.1f} steps/min)."
        }

    def compare_gait(
        self,
        candidate_gait: Dict[str, Any],
        reference_gait: Optional[Dict[str, Any]]
    ) -> Tuple[Optional[float], str, str]:
        """
        Compares candidate gait against reference.
        Never fabricates biometric similarity. Clearly distinguishes between cadence estimation and biometric identity.
        Returns: (similarity_score, method_status, explanation)
        """
        if reference_gait is None or not reference_gait.get("is_walking"):
            return (
                None,
                "reference_unavailable",
                "Reference gait unavailable. A 2-3 second continuous walking video sequence of the suspect is required for gait comparison. Still photographs cannot provide a gait baseline."
            )

        if not candidate_gait.get("is_walking"):
            return (
                None,
                "candidate_unsuitable",
                f"Candidate gait comparison unavailable: {candidate_gait.get('explanation')}"
            )

        # Honest biometric reporting:
        # Cadence comparison can be provided as an observational kinematic delta,
        # but biometric identity comparison is explicitly flagged as unavailable.
        cadence_cand = candidate_gait.get("stride_cadence", 0.0)
        cadence_ref = reference_gait.get("stride_cadence", 0.0)
        cadence_diff = abs(cadence_cand - cadence_ref)

        return (
            None,
            "biometric_model_unavailable",
            f"Gait biometric identity matching unavailable: No learned gait-recognition network (e.g. GaitSet/GaitGL) is installed. Kinematic observation: Candidate cadence is {cadence_cand:.1f} spm vs reference {cadence_ref:.1f} spm (delta: {cadence_diff:.1f} spm). Human forensic corroboration required."
        )

gait_analyzer = GaitAnalyzer()
