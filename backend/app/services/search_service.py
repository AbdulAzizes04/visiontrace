import os
import json
import cv2
import numpy as np
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from app.models.entities import (
    SuspectSearch, SuspectCandidate, PersonTrack, TrackObservation,
    AppearanceEmbedding, GaitSequence, Video
)
from app.ml.reidentification.feature_extractor import appearance_extractor
from app.ml.face.face_extractor import face_extractor
from app.ml.text_search.clip_searcher import clip_searcher
from app.services.explainability_service import build_explainability_breakdown
from app.ml.gait.gait_analyzer import gait_analyzer
from app.core.file_utils import to_web_url


def _format_human_join(items: List[str]) -> str:
    if not items:
        return "appearance"
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return ", ".join(items[:-1]) + f" and {items[-1]}"


def _estimate_relative_height_ratio(crop_or_obs_aspect: float) -> float:
    """Normalizes bounding box aspect ratio (height/width) as a proxy for body proportion/build."""
    return float(np.clip(crop_or_obs_aspect, 1.0, 4.5))


class SuspectSearchService:
    @staticmethod
    def _extract_track_aspect_ratio(db: Session, track: PersonTrack) -> Optional[float]:
        obs_list = db.query(TrackObservation).filter(
            TrackObservation.track_id == track.id
        ).all()
        ratios = []
        for o in obs_list:
            w = max(1.0, o.bbox_x2 - o.bbox_x1)
            h = max(1.0, o.bbox_y2 - o.bbox_y1)
            ratios.append(h / w)
        if ratios:
            return float(np.median(ratios))
        if track.best_crop_path and os.path.exists(track.best_crop_path):
            crop = cv2.imread(track.best_crop_path)
            if crop is not None and crop.shape[1] > 0:
                return float(crop.shape[0] / crop.shape[1])
        return None

    @staticmethod
    def _extract_reference_gait_from_video(ref_video_path: str) -> Optional[Dict[str, Any]]:
        if not ref_video_path or not os.path.exists(ref_video_path):
            return None
        from app.ml.detection.yolo_detector import person_detector
        cap = cv2.VideoCapture(ref_video_path)
        if not cap.isOpened():
            return None
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
        obs = []
        idx = 0
        try:
            while cap.isOpened() and len(obs) < 40:
                ret, frame = cap.read()
                if not ret:
                    break
                if idx % 3 == 0:
                    dets = person_detector.detect(frame)
                    if dets:
                        best = max(dets, key=lambda d: d["conf"])
                        obs.append({
                            "bbox": best["bbox"],
                            "timestamp_seconds": round(idx / max(1.0, fps), 2),
                            "frame_number": idx,
                        })
                idx += 1
        finally:
            cap.release()
        if len(obs) >= 5:
            return gait_analyzer.analyze_sequence(obs)
        return None

    @staticmethod
    def search_by_photo(
        db: Session,
        investigation_id: str,
        user_id: str,
        reference_image_path: str,
        threshold: float = 0.40,
        reference_gait_video_path: Optional[str] = None,
        reference_height_cm: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Multi-modal suspect search across all person tracks in an investigation.
        Combines:
          1. Face Matching (FaceNet InceptionResnetV1 VGGFace2) when face is detectable
          2. Body Appearance Re-Identification (OSNet-x0_25 MSMT17)
          3. Gait Similarity (when reference walking video or cadence baseline is supplied)
          4. Relative Height / Build Proportion Similarity (image-plane aspect ratio comparison)

        Produces one unified confidence score and human-readable lead label such as:
          "73% match, based on body and gait"
        Treats every output strictly as decision support, never as a final verdict.
        """
        ref_bgr = cv2.imread(reference_image_path)
        if ref_bgr is None:
            raise ValueError("Failed to load reference image file.")

        reid_info = appearance_extractor.get_model_info()
        model_name = reid_info.get("model_name", "OSNet-x0_25-MSMT17")

        # 1. Body appearance reference embedding
        ref_emb = appearance_extractor.extract_embedding(ref_bgr)

        # 2. Face biometric reference embedding (FaceNet VGGFace2 if loaded)
        ref_face_emb = face_extractor.extract_face_embedding(ref_bgr)
        _, ref_face_diag = face_extractor.detect_and_crop_face(ref_bgr)

        # 3. Reference proportion / height ratio (height/width if full-body photo)
        ref_h, ref_w = ref_bgr.shape[:2]
        ref_aspect = float(ref_h / max(1, ref_w))
        ref_is_full_body = ref_aspect >= 1.55

        # 4. Optional reference gait from video clip
        ref_gait = None
        if reference_gait_video_path:
            ref_gait = SuspectSearchService._extract_reference_gait_from_video(reference_gait_video_path)

        search_rec = SuspectSearch(
            investigation_id=investigation_id,
            user_id=user_id,
            search_type="photo",
            query_text=f"Multi-modal photo search: {os.path.basename(reference_image_path)}",
            reference_image_path=reference_image_path,
            threshold=threshold,
        )
        db.add(search_rec)
        db.flush()

        tracks = db.query(PersonTrack).filter(PersonTrack.investigation_id == investigation_id).all()
        candidates = []

        for track in tracks:
            # --- Body Appearance (OSNet) ---
            embs = db.query(AppearanceEmbedding).filter(
                AppearanceEmbedding.track_id == track.id,
                AppearanceEmbedding.embedding_type == "body",
            ).all()

            track_vectors = []
            for e in embs:
                vec = np.frombuffer(e.vector_blob, dtype=np.float32)
                if len(vec) == len(ref_emb):
                    track_vectors.append(vec)

            if not track_vectors and track.best_crop_path and os.path.exists(track.best_crop_path):
                crop_bgr = cv2.imread(track.best_crop_path)
                if crop_bgr is not None:
                    track_vectors.append(appearance_extractor.extract_embedding(crop_bgr))

            if not track_vectors:
                continue

            crop_sims = [appearance_extractor.compute_similarity(ref_emb, v) for v in track_vectors]
            centroid = appearance_extractor.aggregate_track_embeddings(track_vectors)
            centroid_sim = appearance_extractor.compute_similarity(ref_emb, centroid)
            body_score = float(max(max(crop_sims), centroid_sim))

            # --- Face Matching (FaceNet InceptionResnetV1) ---
            face_score: Optional[float] = None
            face_status = "unavailable"
            face_msg = "Face comparison unavailable"
            track_crop_bgr = (
                cv2.imread(track.best_crop_path)
                if track.best_crop_path and os.path.exists(track.best_crop_path)
                else None
            )
            if ref_face_emb is not None and track_crop_bgr is not None:
                track_face_emb = face_extractor.extract_face_embedding(track_crop_bgr)
                _, trk_face_detected = face_extractor.detect_and_crop_face(track_crop_bgr)
                if track_face_emb is not None and trk_face_detected:
                    face_score = round(face_extractor.compute_face_similarity(ref_face_emb, track_face_emb), 3)
                    face_status = "matched" if face_score >= 0.55 else "low_similarity"
                    face_msg = f"FaceNet VGGFace2 similarity {round(face_score * 100)}%"
                else:
                    face_status = "cctv_face_unresolved"
                    face_msg = "CCTV crop lacks clear frontal face for reliable biometric match"
            elif not face_extractor.model_loaded:
                face_status = "model_unavailable"
                face_msg = "FaceNet model not loaded in runtime"
            else:
                face_status = "no_ref_face"
                face_msg = "No clear face detected in reference photo"

            # --- Gait Similarity ---
            gait_score: Optional[float] = None
            gait_status = "reference_video_required"
            gait_msg = "No walking reference clip provided (still photo cannot supply gait)"
            gait_seq = db.query(GaitSequence).filter(GaitSequence.track_id == track.id).first()
            if ref_gait and ref_gait.get("is_walking") and gait_seq and gait_seq.quality_status == "valid_sequence":
                try:
                    cand_gait = json.loads(gait_seq.sequence_data_json) if gait_seq.sequence_data_json else {}
                except Exception:
                    cand_gait = {}
                ref_vec = np.array(ref_gait.get("temporal_vector", []), dtype=np.float32)
                cand_vec = np.array(cand_gait.get("temporal_vector", []), dtype=np.float32)
                cad_diff = abs(float(ref_gait.get("stride_cadence", 0.0)) - float(cand_gait.get("stride_cadence", 0.0)))
                cad_sim = max(0.0, 1.0 - (cad_diff / 80.0))
                if len(ref_vec) == len(cand_vec) and len(ref_vec) > 0 and np.linalg.norm(ref_vec) > 0 and np.linalg.norm(cand_vec) > 0:
                    vec_sim = float(np.clip(np.dot(ref_vec, cand_vec) / (np.linalg.norm(ref_vec) * np.linalg.norm(cand_vec)), 0.0, 1.0))
                    gait_score = round(0.55 * cad_sim + 0.45 * vec_sim, 3)
                else:
                    gait_score = round(cad_sim, 3)
                gait_status = "kinematic_match"
                gait_msg = f"Kinematic gait cadence/cycle similarity {round(gait_score * 100)}% (decision support)"
            elif gait_seq and gait_seq.quality_status == "valid_sequence":
                gait_status = "track_valid_no_ref"
                gait_msg = f"Track has valid gait ({gait_seq.stride_cadence:.1f} spm); upload walking clip to fuse gait"

            # --- Relative Height / Build Proportion ---
            height_score: Optional[float] = None
            height_status = "unavailable"
            height_msg = "Height/build comparison requires full-body reference or calibration"
            trk_aspect = SuspectSearchService._extract_track_aspect_ratio(db, track)
            if trk_aspect is not None and ref_is_full_body:
                diff = abs(_estimate_relative_height_ratio(trk_aspect) - _estimate_relative_height_ratio(ref_aspect))
                height_score = round(float(np.clip(1.0 - (diff / 1.8), 0.0, 1.0)), 3)
                height_status = "estimated_proportion"
                height_msg = f"Relative height/build proportion similarity {round(height_score * 100)}% (uncalibrated image plane)"
            elif trk_aspect is not None and reference_height_cm is not None:
                # Use rough human proportion heuristic relative to average 170cm
                expected_ar = 2.0 + ((reference_height_cm - 170.0) / 60.0)
                diff = abs(_estimate_relative_height_ratio(trk_aspect) - _estimate_relative_height_ratio(expected_ar))
                height_score = round(float(np.clip(1.0 - (diff / 1.8), 0.0, 1.0)), 3)
                height_status = "estimated_from_input_cm"
                height_msg = f"Proportion estimate vs {reference_height_cm:.0f} cm input: {round(height_score * 100)}%"

            # --- Dynamic Multi-Modal Confidence Fusion ---
            # Base weights for available modalities; re-normalized to sum to 1.0
            modality_weights = {
                "face": (0.40, face_score),
                "body": (0.35, body_score),
                "gait": (0.15, gait_score),
                "height": (0.10, height_score),
            }
            active_modalities: List[str] = []
            weighted_sum = 0.0
            total_weight = 0.0
            formula_parts: List[str] = []

            for mod_name, (w, sc) in modality_weights.items():
                if sc is not None:
                    active_modalities.append(mod_name)
                    weighted_sum += w * sc
                    total_weight += w

            total_score = round(weighted_sum / total_weight, 3) if total_weight > 0 else round(body_score, 3)
            for mod_name in active_modalities:
                w = modality_weights[mod_name][0] / total_weight
                formula_parts.append(f"{w:.2f}*{mod_name}")
            ranking_method = " + ".join(formula_parts)

            pct = int(round(total_score * 100))
            basis_str = _format_human_join(active_modalities)
            confidence_label = f"{pct}% match, based on {basis_str}"

            explanation = (
                f"{confidence_label}. "
                f"Body (OSNet): {round(body_score * 100)}%. "
                f"Face: {face_msg}. "
                f"Gait: {gait_msg}. "
                f"Height/build: {height_msg}. "
                f"Decision support lead only — human review required."
            )

            # Save track-level cached similarity cues
            track.appearance_similarity = round(body_score, 3)
            if face_score is not None:
                track.face_similarity = face_score
            if gait_score is not None:
                track.gait_similarity = gait_score
            if trk_aspect is not None:
                track.relative_height_ratio = round(trk_aspect, 2)

            if total_score >= threshold:
                candidate = SuspectCandidate(
                    search_id=search_rec.id,
                    track_id=track.id,
                    total_score=total_score,
                    body_score=round(body_score, 3),
                    face_score=face_score if face_score is not None else 0.0,
                    gait_score=gait_score if gait_score is not None else 0.0,
                    height_score=height_score if height_score is not None else 0.0,
                    text_score=0.0,
                    confidence_label=confidence_label,
                    explanation=explanation,
                    review_status="unreviewed",
                )
                db.add(candidate)
                candidates.append((
                    total_score, candidate, track, face_score, gait_score, height_score,
                    face_status, gait_status, height_status, active_modalities, ranking_method
                ))

        db.commit()
        candidates.sort(key=lambda x: x[0], reverse=True)

        candidate_responses = []
        for (
            score, cand, trk, f_score, g_score, h_score,
            f_status, g_status, h_status, act_mods, r_method
        ) in candidates:
            video = db.query(Video).filter(Video.id == trk.video_id).first()
            camera_name = video.camera.name if (video and video.camera) else "Default CCTV Camera"
            crop_url = to_web_url(trk.best_crop_path)

            candidate_responses.append({
                "id": cand.id,
                "search_id": search_rec.id,
                "track_id": trk.id,
                "tracker_id": trk.tracker_id,
                "total_score": cand.total_score,
                "body_score": cand.body_score,
                "face_score": f_score,
                "gait_score": g_score,
                "height_score": h_score,
                "text_score": cand.text_score,
                "confidence_label": cand.confidence_label,
                "active_modalities": act_mods,
                "face_status": f_status,
                "gait_status": g_status,
                "height_status": h_status,
                "ranking_method": r_method,
                "explanation": cand.explanation,
                "explainability": build_explainability_breakdown(
                    search_type="photo",
                    total_score=cand.total_score,
                    body_score=cand.body_score,
                    face_score=f_score,
                    gait_score=g_score,
                    height_score=h_score,
                    face_status=f_status,
                    gait_status=g_status,
                    height_status=h_status,
                    confidence_label=cand.confidence_label,
                    explanation=cand.explanation,
                ),
                "review_status": cand.review_status,
                "reviewer_notes": cand.reviewer_notes,
                "reviewed_by": cand.reviewed_by,
                "reviewed_at": cand.reviewed_at,
                "first_timestamp": trk.first_timestamp,
                "last_timestamp": trk.last_timestamp,
                "best_crop_url": crop_url,
                "video_id": trk.video_id,
                "camera_name": camera_name,
                "data_quality": trk.data_quality,
            })

        return {
            "search_id": search_rec.id,
            "search_type": "photo",
            "query": os.path.basename(reference_image_path),
            "candidates": candidate_responses,
            "model_name": f"{model_name} + FaceNet VGGFace2 + Gait + Height Proportion Fusion",
            "ranking_formula": "Dynamic weighted fusion (face 0.40, body 0.35, gait 0.15, height 0.10) re-normalized over available signals",
            "disclaimer": "Confidence scores are decision-support leads requiring human review, never a final verdict of identity.",
        }

    @staticmethod
    def search_by_text(
        db: Session,
        investigation_id: str,
        user_id: str,
        query_text: str,
        threshold: float = 0.20,
    ) -> Dict[str, Any]:
        """
        Text-based suspect search across detected tracks using CLIP embeddings or visual attribute matching.
        """
        search_rec = SuspectSearch(
            investigation_id=investigation_id,
            user_id=user_id,
            search_type="text",
            query_text=query_text,
            threshold=threshold,
        )
        db.add(search_rec)
        db.flush()

        tracks = db.query(PersonTrack).filter(PersonTrack.investigation_id == investigation_id).all()
        candidates = []

        is_clip = clip_searcher.is_available()
        text_emb = clip_searcher.encode_text(query_text) if is_clip else None
        model_info = clip_searcher.get_model_info()

        for track in tracks:
            clip_embs = db.query(AppearanceEmbedding).filter(
                AppearanceEmbedding.track_id == track.id,
                AppearanceEmbedding.embedding_type == "clip",
            ).all()

            if clip_embs and text_emb is not None:
                sims = [
                    float(np.dot(text_emb, np.frombuffer(e.vector_blob, dtype=np.float32)))
                    for e in clip_embs
                ]
                raw_score = max(sims) if sims else 0.0
                text_score = max(0.0, min(1.0, raw_score))
                explanation = f"OpenAI CLIP ViT-B/32 semantic cosine similarity: {text_score:.3f} for query '{query_text}'."
            elif track.best_crop_path and os.path.exists(track.best_crop_path):
                crop_bgr = cv2.imread(track.best_crop_path)
                if crop_bgr is None:
                    continue
                if text_emb is not None:
                    img_emb = clip_searcher.encode_image(crop_bgr)
                    if img_emb is not None:
                        text_score = max(0.0, min(1.0, float(np.dot(text_emb, img_emb))))
                        explanation = f"OpenAI CLIP ViT-B/32 semantic cosine similarity: {text_score:.3f} for query '{query_text}'."
                    else:
                        text_score, explanation = clip_searcher.attribute_fallback_match(query_text, crop_bgr)
                else:
                    text_score, explanation = clip_searcher.attribute_fallback_match(query_text, crop_bgr)
            else:
                continue

            text_score = round(text_score, 3)
            used_clip = (text_emb is not None and "CLIP" in explanation)
            confidence_label = (
                f"{int(round(text_score * 100))}% match, based on text description (CLIP)"
                if used_clip
                else f"{int(round(text_score * 100))}% match, based on clothing color heuristic"
            )
            if text_score >= threshold:
                candidate = SuspectCandidate(
                    search_id=search_rec.id,
                    track_id=track.id,
                    total_score=text_score,
                    body_score=0.0,
                    face_score=0.0,
                    gait_score=0.0,
                    height_score=0.0,
                    text_score=text_score,
                    confidence_label=confidence_label,
                    explanation=f"{explanation} Decision support only — does not prove identity.",
                    review_status="unreviewed",
                )
                db.add(candidate)
                candidates.append((text_score, candidate, track))

        db.commit()
        candidates.sort(key=lambda x: x[0], reverse=True)

        candidate_responses = []
        for score, cand, trk in candidates:
            video = db.query(Video).filter(Video.id == trk.video_id).first()
            camera_name = video.camera.name if (video and video.camera) else "Default CCTV Camera"
            crop_url = to_web_url(trk.best_crop_path)

            candidate_responses.append({
                "id": cand.id,
                "search_id": search_rec.id,
                "track_id": trk.id,
                "tracker_id": trk.tracker_id,
                "total_score": cand.total_score,
                "body_score": cand.body_score,
                "face_score": None,
                "gait_score": None,
                "height_score": None,
                "text_score": cand.text_score,
                "confidence_label": cand.confidence_label,
                "active_modalities": ["text description"],
                "face_status": "not_applicable",
                "gait_status": "not_applicable",
                "height_status": "not_applicable",
                "ranking_method": "OpenAI CLIP ViT-B/32 Cosine Similarity",
                "explanation": cand.explanation,
                "explainability": build_explainability_breakdown(
                    search_type="text",
                    total_score=cand.total_score,
                    text_score=cand.text_score,
                    confidence_label=cand.confidence_label,
                    explanation=cand.explanation,
                    query_text=query_text,
                ),
                "review_status": cand.review_status,
                "reviewer_notes": cand.reviewer_notes,
                "reviewed_by": cand.reviewed_by,
                "reviewed_at": cand.reviewed_at,
                "first_timestamp": trk.first_timestamp,
                "last_timestamp": trk.last_timestamp,
                "best_crop_url": crop_url,
                "video_id": trk.video_id,
                "camera_name": camera_name,
                "data_quality": trk.data_quality,
            })

        return {
            "search_id": search_rec.id,
            "search_type": "text",
            "query": query_text,
            "candidates": candidate_responses,
            "model_name": model_info.get("model_name"),
            "ranking_formula": "Cosine similarity in joint 512-d CLIP ViT-B/32 space",
            "disclaimer": "Text search retrieves visually compatible decision-support leads; it does not prove identity.",
        }


suspect_search_service = SuspectSearchService()
