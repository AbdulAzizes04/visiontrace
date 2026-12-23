import os
import cv2
import json
import shutil
import time
import datetime
import logging
import numpy as np
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import SessionLocal
from app.config.investigation_config import (
    validate_config,
    CCTV_VIDEO_PATH,
    SUSPECT_IMAGES,
    OUTPUT_DIRECTORY,
    DETECTION_CONFIDENCE,
    FRAME_SAMPLING_INTERVAL,
    REID_MATCH_THRESHOLD,
    MIN_TRACK_OBSERVATIONS,
    INVESTIGATION_TITLE
)
from app.models.entities import (
    User, Investigation, Video, Camera, ProcessingJob, ExtractedFrame,
    PersonTrack, TrackObservation, PersonCrop, AppearanceEmbedding,
    GaitSequence, SuspectSearch, SuspectCandidate, ActivityEvent,
    EvidenceItem, GeneratedReport
)
from app.ml.detection.yolo_detector import person_detector
from app.ml.tracking.bytetrack_tracker import ByteTracker
from app.ml.reidentification.feature_extractor import appearance_extractor
from app.ml.face.face_extractor import face_extractor
from app.ml.text_search.clip_searcher import clip_searcher
from app.ml.gait.gait_analyzer import gait_analyzer
from app.services.activity_service import activity_service
from app.reporting.report_generator import InvestigationReportGenerator, format_ts
from app.core.file_utils import to_web_url

logger = logging.getLogger("visiontrace.investigation_engine")


class AutomatedInvestigationEngine:
    """
    Automated CCTV Investigation Engine:
    Processes configured CCTV footage, tracks all individuals, executes OSNet multi-suspect
    re-identification, generates chronological activity timelines, produces forensic evidence
    frames, exports JSON metadata, and compiles formal ReportLab PDF investigation reports.
    """

    def __init__(self, investigation_id: str = "investigation_001"):
        self.investigation_id = investigation_id

    def setup_directories(self, base_output_dir: str, suspects: List[Dict[str, Any]]) -> Dict[str, str]:
        """
        Builds the standardized folder structure:
        outputs/investigations/<id>/
            metadata.json, summary.json, investigation_report.pdf
            suspects/<SUSPECT_ID>/
                reference_images/
                candidate_matches/
                activity_timeline/
                evidence/
                report/
            processed_video/
            logs/
        """
        inv_dir = os.path.join(base_output_dir, self.investigation_id)
        os.makedirs(inv_dir, exist_ok=True)

        paths = {
            "root": inv_dir,
            "processed_video": os.path.join(inv_dir, "processed_video"),
            "logs": os.path.join(inv_dir, "logs"),
            "suspects_root": os.path.join(inv_dir, "suspects"),
            "frames": os.path.join(inv_dir, "processed_video", "frames"),
            "crops": os.path.join(inv_dir, "processed_video", "crops")
        }

        for p in paths.values():
            os.makedirs(p, exist_ok=True)

        suspect_dirs = {}
        for s in suspects:
            sid = s["suspect_id"]
            s_base = os.path.join(paths["suspects_root"], sid)
            dirs = {
                "base": s_base,
                "reference_images": os.path.join(s_base, "reference_images"),
                "candidate_matches": os.path.join(s_base, "candidate_matches"),
                "activity_timeline": os.path.join(s_base, "activity_timeline"),
                "evidence": os.path.join(s_base, "evidence"),
                "report": os.path.join(s_base, "report")
            }
            for d in dirs.values():
                os.makedirs(d, exist_ok=True)
            suspect_dirs[sid] = dirs

        paths["suspect_dirs"] = suspect_dirs
        return paths

    def run_investigation(
        self,
        config_override: Optional[Dict[str, Any]] = None,
        log_callback: Optional[Any] = None
    ) -> Dict[str, Any]:
        start_time = time.time()

        def log(msg: str, level: str = "INFO"):
            logger.info(msg)
            print(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] [{level}] {msg}")
            if log_callback:
                try:
                    log_callback(level, msg)
                except Exception:
                    pass

        log(f"================================================================================")
        log(f"  VISIONTRACE AI — AUTOMATED INVESTIGATION ENGINE STARTING")
        log(f"  Investigation ID: {self.investigation_id}")
        log(f"================================================================================")

        # 1. Validation
        cfg = validate_config() if config_override is None else config_override
        if config_override and "investigation_id" in config_override:
            self.investigation_id = config_override["investigation_id"]
        video_path = cfg["video_path"]
        suspects = cfg["suspects"]
        sample_interval = cfg.get("sampling_interval", FRAME_SAMPLING_INTERVAL)
        conf_thresh = cfg.get("detection_confidence", DETECTION_CONFIDENCE)
        reid_thresh = cfg.get("reid_threshold", REID_MATCH_THRESHOLD)
        base_output_dir = cfg.get("output_dir", OUTPUT_DIRECTORY)
        title = cfg.get("title", INVESTIGATION_TITLE)

        log(f"Input CCTV Video: {video_path}")
        log(f"Configured Suspects: {len(suspects)} targets")
        for s in suspects:
            log(f"  - {s['suspect_id']}: {s['name']} ({len(s['image_paths'])} ref images)")

        # 2. Directory structure setup
        dirs = self.setup_directories(base_output_dir, suspects)
        inv_dir = dirs["root"]
        file_log_handler = logging.FileHandler(os.path.join(dirs["logs"], "investigation.log"), mode='w')
        file_log_handler.setLevel(logging.DEBUG)
        logger.addHandler(file_log_handler)

        # 3. Database session and base records
        db: Session = SessionLocal()
        try:
            # Ensure an investigator user exists
            admin_user = db.query(User).filter(User.username == "admin").first()
            if not admin_user:
                admin_user = User(
                    username="admin",
                    email="investigator@visiontrace.internal",
                    hashed_password="hashed_admin_password",
                    full_name="Lead Forensic Investigator",
                    role="admin"
                )
                db.add(admin_user)
                db.flush()

            # Ensure investigation record
            inv = db.query(Investigation).filter(Investigation.id == self.investigation_id).first()
            if not inv:
                inv = Investigation(
                    id=self.investigation_id,
                    title=title,
                    description=f"Automated CCTV investigation for {os.path.basename(video_path)} with {len(suspects)} configured suspects.",
                    status="active",
                    creator_id=admin_user.id
                )
                db.add(inv)
                db.flush()
            else:
                inv.title = title
                inv.status = "active"

            # Clean previous run data for this investigation to maintain strict idempotence
            db.query(SuspectCandidate).filter(
                SuspectCandidate.search_id.in_(
                    db.query(SuspectSearch.id).filter(SuspectSearch.investigation_id == self.investigation_id)
                )
            ).delete(synchronize_session=False)
            db.query(SuspectSearch).filter(SuspectSearch.investigation_id == self.investigation_id).delete(synchronize_session=False)
            db.query(ActivityEvent).filter(ActivityEvent.investigation_id == self.investigation_id).delete(synchronize_session=False)
            db.query(EvidenceItem).filter(EvidenceItem.investigation_id == self.investigation_id).delete(synchronize_session=False)
            db.query(GeneratedReport).filter(GeneratedReport.investigation_id == self.investigation_id).delete(synchronize_session=False)

            # Ensure camera record
            cam = db.query(Camera).filter(Camera.investigation_id == self.investigation_id).first()
            if not cam:
                cam = Camera(
                    investigation_id=self.investigation_id,
                    name="CAM-01-HALLWAY",
                    location="Main Corridor North"
                )
                db.add(cam)
                db.flush()

            # Ensure video record
            vid_id = f"vid_{self.investigation_id}"
            video = db.query(Video).filter(Video.id == vid_id).first()
            if not video:
                video = Video(
                    id=vid_id,
                    investigation_id=self.investigation_id,
                    camera_id=cam.id,
                    filename=os.path.basename(video_path),
                    original_name=os.path.basename(video_path),
                    file_path=video_path,
                    status="processing"
                )
                db.add(video)
                db.flush()
            else:
                video.file_path = video_path
                video.status = "processing"

            # Create or update processing job record
            job = db.query(ProcessingJob).filter(ProcessingJob.video_id == vid_id).first()
            if not job:
                job = ProcessingJob(
                    video_id=vid_id,
                    investigation_id=self.investigation_id,
                    status="processing",
                    stage="inspecting_video",
                    progress_pct=5
                )
                db.add(job)
                db.flush()
            else:
                job.status = "processing"
                job.stage = "inspecting_video"
                job.progress_pct = 5

            db.commit()

            # 4. Inspect Video with OpenCV
            log("Opening and inspecting CCTV video container...")
            cap = cv2.VideoCapture(video_path)
            if not cap.isOpened():
                raise ValueError(f"Could not open video file: {video_path}")

            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            fps = float(cap.get(cv2.CAP_PROP_FPS))
            if fps <= 0 or np.isnan(fps):
                fps = 25.0
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            duration = float(total_frames / fps) if fps > 0 else 0.0

            video.frame_count = total_frames
            video.fps = round(fps, 2)
            video.duration = round(duration, 2)
            video.resolution = f"{width}x{height}"
            job.total_frames = total_frames
            db.commit()

            log(f"Video Info: {width}x{height} @ {fps:.1f} FPS, {duration:.2f}s duration ({total_frames} frames)")

            # 5. Person Detection & Tracking (YOLOv8 + ByteTrack)
            job.stage = "tracking_and_detection"
            job.progress_pct = 15
            db.commit()

            log(f"Executing YOLOv8 Person Detection and ByteTrack (Interval: 1/{sample_interval})...")
            tracker = ByteTracker(high_thresh=0.45, low_thresh=0.15, match_thresh=0.20, min_hits=2)
            track_crops_map: Dict[int, List[Dict[str, Any]]] = {}
            track_observations_map: Dict[int, List[Dict[str, Any]]] = {}
            frame_records: List[ExtractedFrame] = []
            sampled_frames_map: Dict[int, np.ndarray] = {}

            # Clean previous frames/tracks for this video
            db.query(PersonTrack).filter(PersonTrack.video_id == vid_id).delete(synchronize_session=False)
            db.query(ExtractedFrame).filter(ExtractedFrame.video_id == vid_id).delete(synchronize_session=False)
            db.commit()

            frame_idx = 0
            processed_count = 0
            total_detections_count = 0

            while cap.isOpened():
                ret, frame = cap.read()
                if not ret:
                    break

                if frame_idx % sample_interval == 0:
                    ts = float(frame_idx / fps)

                    # Save extracted frame record
                    frame_filename = f"{vid_id}_f{frame_idx}.jpg"
                    frame_path = os.path.join(dirs["frames"], frame_filename)
                    cv2.imwrite(frame_path, frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])

                    frame_rec = ExtractedFrame(
                        video_id=vid_id,
                        frame_number=frame_idx,
                        timestamp_seconds=round(ts, 2),
                        file_path=frame_path,
                        width=width,
                        height=height
                    )
                    db.add(frame_rec)
                    db.flush()
                    frame_records.append(frame_rec)
                    sampled_frames_map[frame_idx] = frame

                    # Person Detection (YOLOv8)
                    dets = person_detector.detect(frame, conf_threshold=conf_thresh)
                    total_detections_count += len(dets)

                    # ByteTrack update
                    active_tracks = tracker.update(dets, frame_idx, ts)

                    for trk in active_tracks:
                        t_id = trk["tracker_id"]
                        bbox = trk["bbox"]  # [x1, y1, x2, y2]
                        obs = {
                            "frame_id": frame_rec.id,
                            "frame_number": frame_idx,
                            "timestamp_seconds": round(ts, 2),
                            "bbox": bbox,
                            "conf": trk["conf"]
                        }
                        track_observations_map.setdefault(t_id, []).append(obs)

                        # Extract high quality crop
                        x1 = max(0, int(bbox[0]))
                        y1 = max(0, int(bbox[1]))
                        x2 = min(width, int(bbox[2]))
                        y2 = min(height, int(bbox[3]))
                        cw = x2 - x1
                        ch = y2 - y1

                        if cw >= 20 and ch >= 30:
                            crop_img = frame[y1:y2, x1:x2]
                            if crop_img.size > 0:
                                crop_filename = f"crop_{vid_id}_t{t_id}_f{frame_idx}.jpg"
                                crop_path = os.path.join(dirs["crops"], crop_filename)
                                cv2.imwrite(crop_path, crop_img)

                                quality = min(1.0, (cw * ch) / 40000.0) * trk["conf"]
                                track_crops_map.setdefault(t_id, []).append({
                                    "frame_id": frame_rec.id,
                                    "frame_number": frame_idx,
                                    "crop_path": crop_path,
                                    "crop_img": crop_img,
                                    "bbox": [x1, y1, x2, y2],
                                    "quality": round(quality, 3),
                                    "timestamp": round(ts, 2)
                                })

                    processed_count += 1
                    if processed_count % 50 == 0:
                        prog = min(60, 15 + int((frame_idx / total_frames) * 45))
                        job.progress_pct = prog
                        job.current_frame = frame_idx
                        db.commit()
                        log(f"  Frame {frame_idx}/{total_frames} ({prog}%): {len(active_tracks)} tracks currently active")

                frame_idx += 1

            cap.release()
            log(f"Detection and tracking complete: {processed_count} frames analyzed, {total_detections_count} person detections, {len(track_observations_map)} raw tracklets.")

            # 6. Track Persistence & Feature Extraction (OSNet)
            job.stage = "extracting_embeddings"
            job.progress_pct = 65
            db.commit()

            reid_info = appearance_extractor.get_model_info()
            reid_model_name = reid_info.get("model_name", "OSNet-x0_25-MSMT17")
            log(f"Extracting appearance embeddings with {reid_model_name}...")

            created_tracks: List[PersonTrack] = []
            track_embeddings_cache: Dict[int, List[np.ndarray]] = {}
            track_face_cache: Dict[int, List[np.ndarray]] = {}

            for t_id, obs_list in track_observations_map.items():
                if len(obs_list) < MIN_TRACK_OBSERVATIONS:
                    continue  # Ignore single-frame transient noise

                first_ts = obs_list[0]["timestamp_seconds"]
                last_ts = obs_list[-1]["timestamp_seconds"]
                crops = track_crops_map.get(t_id, [])
                best_crop = max(crops, key=lambda c: c["quality"]) if crops else None
                best_crop_path = best_crop["crop_path"] if best_crop else None

                dur = last_ts - first_ts
                qual = "high" if len(obs_list) >= 15 else ("moderate" if len(obs_list) >= 5 else "low")

                track_rec = PersonTrack(
                    video_id=vid_id,
                    investigation_id=self.investigation_id,
                    tracker_id=t_id,
                    first_timestamp=first_ts,
                    last_timestamp=last_ts,
                    observation_count=len(obs_list),
                    best_crop_path=best_crop_path,
                    data_quality=qual
                )
                db.add(track_rec)
                db.flush()
                created_tracks.append(track_rec)

                # Persist observations
                for obs in obs_list:
                    t_obs = TrackObservation(
                        track_id=track_rec.id,
                        frame_id=obs["frame_id"],
                        frame_number=obs["frame_number"],
                        timestamp_seconds=obs["timestamp_seconds"],
                        bbox_x1=obs["bbox"][0],
                        bbox_y1=obs["bbox"][1],
                        bbox_x2=obs["bbox"][2],
                        bbox_y2=obs["bbox"][3],
                        confidence=obs["conf"]
                    )
                    db.add(t_obs)

                # Extract and store OSNet embeddings for up to 6 best crops
                best_crops = sorted(crops, key=lambda c: c["quality"], reverse=True)[:6]
                vectors_for_track = []
                for c_info in best_crops:
                    p_crop = PersonCrop(
                        track_id=track_rec.id,
                        frame_id=c_info["frame_id"],
                        file_path=c_info["crop_path"],
                        bbox_x1=c_info["bbox"][0],
                        bbox_y1=c_info["bbox"][1],
                        bbox_x2=c_info["bbox"][2],
                        bbox_y2=c_info["bbox"][3],
                        quality_score=c_info["quality"]
                    )
                    db.add(p_crop)
                    db.flush()

                    emb = appearance_extractor.extract_embedding(c_info["crop_img"])
                    vectors_for_track.append(emb)

                    emb_rec = AppearanceEmbedding(
                        track_id=track_rec.id,
                        crop_id=p_crop.id,
                        model_name=reid_model_name,
                        embedding_type="body",
                        vector_blob=emb.tobytes(),
                        dimensions=len(emb)
                    )
                    db.add(emb_rec)

                track_embeddings_cache[t_id] = vectors_for_track

                # Extract FaceNet face embeddings from track's best crops
                face_vectors_for_track = []
                for c_info in best_crops:
                    f_emb = face_extractor.extract_face_embedding(c_info["crop_img"])
                    if f_emb is not None:
                        face_vectors_for_track.append(f_emb)
                track_face_cache[t_id] = face_vectors_for_track

                # Kinematic cadence estimation
                gait_res = gait_analyzer.analyze_sequence(obs_list)
                gait_seq = GaitSequence(
                    track_id=track_rec.id,
                    sequence_data_json=json.dumps(gait_res),
                    frame_count=gait_res.get("frame_count", 0),
                    duration_seconds=gait_res.get("duration_seconds", 0.0),
                    stride_cadence=gait_res.get("stride_cadence", 0.0),
                    quality_status=gait_res.get("quality_status", "insufficient_frames")
                )
                db.add(gait_seq)

            db.commit()
            log(f"Persisted {len(created_tracks)} confirmed person tracks with OSNet Re-ID embeddings and gait cadence.")

            # 7. Suspect Matching & Candidate Identification
            job.stage = "matching_suspects"
            job.progress_pct = 75
            db.commit()

            log("Executing multi-suspect prototype matching against CCTV tracks...")
            suspect_match_results: Dict[str, Dict[str, Any]] = {}
            candidate_records_to_add: List[SuspectCandidate] = []

            for s in suspects:
                sid = s["suspect_id"]
                s_name = s["name"]
                s_dirs = dirs["suspect_dirs"][sid]

                log(f"Analyzing target {sid} ({s_name})...")
                # Copy reference photos into investigation suspect directory
                ref_embeddings = []
                ref_face_embeddings = []
                dest_ref_paths = []
                for p in s["image_paths"]:
                    dest_p = os.path.join(s_dirs["reference_images"], os.path.basename(p))
                    if not os.path.exists(dest_p):
                        shutil.copyfile(p, dest_p)
                    dest_ref_paths.append(dest_p)

                    ref_bgr = cv2.imread(dest_p)
                    if ref_bgr is not None:
                        emb = appearance_extractor.extract_embedding(ref_bgr)
                        ref_embeddings.append(emb)
                        f_emb = face_extractor.extract_face_embedding(ref_bgr)
                        if f_emb is not None:
                            ref_face_embeddings.append(f_emb)

                if not ref_embeddings:
                    log(f"Warning: Could not extract embeddings for {sid}; skipping matching.", "WARNING")
                    continue

                # Compute normalized prototype representation across all reference images
                prototype_emb = np.mean(ref_embeddings, axis=0)
                norm = np.linalg.norm(prototype_emb)
                if norm > 1e-6:
                    prototype_emb = prototype_emb / norm

                prototype_face_emb = None
                if ref_face_embeddings:
                    prototype_face_emb = np.mean(ref_face_embeddings, axis=0)
                    f_norm = np.linalg.norm(prototype_face_emb)
                    if f_norm > 1e-6:
                        prototype_face_emb = prototype_face_emb / f_norm

                # Create search record in DB
                search_rec = SuspectSearch(
                    investigation_id=self.investigation_id,
                    user_id=admin_user.id,
                    search_type="photo",
                    query_text=f"Automated prototype matching: {s_name}",
                    reference_image_path=dest_ref_paths[0] if dest_ref_paths else None,
                    threshold=reid_thresh
                )
                db.add(search_rec)
                db.flush()

                # Score each track against suspect prototype
                candidates = []
                for track_rec in created_tracks:
                    t_id = track_rec.tracker_id
                    t_vectors = track_embeddings_cache.get(t_id, [])
                    if not t_vectors:
                        continue

                    crop_sims = [appearance_extractor.compute_similarity(prototype_emb, v) for v in t_vectors]
                    centroid = appearance_extractor.aggregate_track_embeddings(t_vectors)
                    centroid_sim = appearance_extractor.compute_similarity(prototype_emb, centroid)
                    body_score = float(max(max(crop_sims), centroid_sim))

                    # Face similarity matching
                    t_faces = track_face_cache.get(t_id, [])
                    face_score = 0.0
                    if prototype_face_emb is not None and t_faces:
                        f_sims = [face_extractor.compute_face_similarity(prototype_face_emb, fv) for fv in t_faces]
                        face_score = float(max(f_sims))
                        face_score = max(0.0, min(1.0, face_score))

                    # Fused score: Face Recognition is the primary forensic biometric identifier.
                    # In criminal investigations, when facial biometrics are extracted, FaceNet
                    # carries dominant weighting (70% face, 30% body) so identity is driven by face recognition,
                    # even when clothing during the robbery differs from the police mugshot.
                    if face_score >= 0.60:
                        combined_score = round(0.70 * face_score + 0.30 * body_score, 4)
                    elif face_score > 0.0:
                        combined_score = round(0.50 * face_score + 0.50 * body_score, 4)
                    else:
                        combined_score = round(body_score, 4)

                    candidates.append({
                        "tracker_id": t_id,
                        "track_id": track_rec.id,
                        "score": combined_score,
                        "body_score": round(body_score, 4),
                        "face_score": round(face_score, 4),
                        "first_timestamp": track_rec.first_timestamp,
                        "last_timestamp": track_rec.last_timestamp,
                        "observation_count": track_rec.observation_count,
                        "best_crop_path": track_rec.best_crop_path,
                        "data_quality": track_rec.data_quality
                    })

                # Sort by score descending
                candidates.sort(key=lambda x: x["score"], reverse=True)

                # Persist candidates to DB
                for rank_idx, cand in enumerate(candidates, start=1):
                    # Classification
                    if cand["score"] >= 0.45:
                        review_st = "flagged_investigative_lead"
                    elif cand["score"] >= reid_thresh:
                        review_st = "candidate_match"
                    else:
                        review_st = "unreviewed"

                    if cand["face_score"] >= 0.75:
                        match_verdict = "POSITIVE FACIAL BIOMETRIC IDENTIFICATION"
                    elif cand["face_score"] >= 0.50:
                        match_verdict = "PROBABLE FACIAL RECOGNITION LEAD"
                    else:
                        match_verdict = "UNMATCHED FACE / APPEARANCE LEAD"

                    cand_rec = SuspectCandidate(
                        search_id=search_rec.id,
                        suspect_id=sid,
                        track_id=cand["track_id"],
                        total_score=cand["score"],
                        body_score=cand["body_score"],
                        face_score=cand["face_score"],
                        gait_score=0.0,
                        explanation=(
                            f"Rank #{rank_idx} match for {s_name}: Fused Score {cand['score']:.3f} | "
                            f"FACE BIOMETRICS: {cand['face_score']:.1%} (FaceNet InceptionResnetV1) | "
                            f"Body Re-ID: {cand['body_score']:.1%} across {cand['observation_count']} frames. [{match_verdict}]"
                            if cand["face_score"] > 0 else
                            f"Rank #{rank_idx} match for {s_name}: Body Re-ID Score {cand['body_score']:.3f} across {cand['observation_count']} frames (Face occluded)."
                        ),
                        review_status=review_st
                    )
                    db.add(cand_rec)
                    candidate_records_to_add.append(cand_rec)

                    # Update person track with top suspect similarity metrics
                    if rank_idx == 1:
                        target_track_obj = db.query(PersonTrack).filter(PersonTrack.id == cand["track_id"]).first()
                        if target_track_obj:
                            target_track_obj.face_similarity = cand["face_score"]
                            target_track_obj.appearance_similarity = cand["body_score"]

                    # Save candidate match image into suspect folder if in top 3
                    if rank_idx <= 3 and cand["best_crop_path"] and os.path.exists(cand["best_crop_path"]):
                        out_cand_crop = os.path.join(
                            s_dirs["candidate_matches"],
                            f"rank{rank_idx}_track_{cand['tracker_id']}_score_{cand['score']:.3f}.jpg"
                        )
                        shutil.copyfile(cand["best_crop_path"], out_cand_crop)

                top_match = candidates[0] if candidates else None
                top_score_str = f"Track #{top_match['tracker_id']} (score: {top_match['score']:.3f})" if top_match else "None"
                log(f"  Matched target {sid}: Top candidate = {top_score_str}")

                suspect_match_results[sid] = {
                    "suspect_id": sid,
                    "name": s_name,
                    "image_paths": dest_ref_paths,
                    "notes": s.get("notes", ""),
                    "candidates": candidates
                }

            db.commit()

            # 8. Activity Event Extraction & Suspect Association
            job.stage = "extracting_activity"
            job.progress_pct = 85
            db.commit()

            log("Reconstructing chronological activity events...")
            raw_events = activity_service.extract_events_for_video(db, vid_id, self.investigation_id)

            # Map track_id to matched suspects
            track_to_suspect: Dict[str, str] = {}
            for sid, s_res in suspect_match_results.items():
                top_cand = s_res["candidates"][0] if s_res["candidates"] else None
                if top_cand and top_cand["score"] >= reid_thresh:
                    track_to_suspect[top_cand["track_id"]] = sid

            # Update event suspect tags
            for ev in raw_events:
                if ev.track_id and ev.track_id in track_to_suspect:
                    ev.suspect_id = track_to_suspect[ev.track_id]

            db.commit()

            # Export suspect-specific activity timelines
            for sid, s_dirs in dirs["suspect_dirs"].items():
                s_events = [
                    {
                        "event_type": ev.event_type,
                        "timestamp_seconds": ev.timestamp_seconds,
                        "duration_seconds": ev.duration_seconds,
                        "method": ev.method,
                        "confidence": ev.confidence,
                        "details": json.loads(ev.details_json) if ev.details_json else {}
                    }
                    for ev in raw_events if ev.suspect_id == sid
                ]
                timeline_path = os.path.join(s_dirs["activity_timeline"], "timeline.json")
                with open(timeline_path, "w", encoding="utf-8") as f:
                    json.dump({"suspect_id": sid, "events": s_events}, f, indent=2)

            log(f"Extracted {len(raw_events)} activity timeline events; associated with suspects.")

            # 8b. Suspect Supporter & Co-Traveler Analysis
            log("Executing spatio-temporal co-presence and supporter analysis...")
            supporter_thresh = cfg.get("supporter_proximity_threshold", 2.2)

            for sid, s_res in suspect_match_results.items():
                s_dirs = dirs["suspect_dirs"][sid]
                candidates = s_res.get("candidates", [])
                top_cands = [c for c in candidates if c["score"] >= reid_thresh][:2]
                if not top_cands and candidates and candidates[0]["score"] >= 0.30:
                    top_cands = [candidates[0]]

                detected_supporters = []
                for s_cand in top_cands:
                    s_tid = s_cand["tracker_id"]
                    s_obs = track_observations_map.get(s_tid, [])
                    if not s_obs:
                        continue
                    s_obs_by_f = {o["frame_number"]: o for o in s_obs}

                    for other_track in created_tracks:
                        o_tid = other_track.tracker_id
                        if o_tid == s_tid:
                            continue
                        o_obs = track_observations_map.get(o_tid, [])
                        if not o_obs:
                            continue
                        o_obs_by_f = {o["frame_number"]: o for o in o_obs}

                        common_f = sorted(set(s_obs_by_f.keys()) & set(o_obs_by_f.keys()))
                        if len(common_f) < 4:
                            continue

                        # Compute frame-by-frame distances and velocity alignment
                        distances_norm = []
                        distances_px = []
                        centers_s = []
                        centers_o = []
                        for f in common_f:
                            bs = s_obs_by_f[f]["bbox"]
                            bo = o_obs_by_f[f]["bbox"]
                            cs = ((bs[0] + bs[2]) / 2.0, (bs[1] + bs[3]) / 2.0)
                            co = ((bo[0] + bo[2]) / 2.0, (bo[1] + bo[3]) / 2.0)
                            hs = max(1.0, bs[3] - bs[1])
                            ho = max(1.0, bo[3] - bo[1])
                            havg = (hs + ho) / 2.0
                            d_px = float(np.sqrt((cs[0] - co[0])**2 + (cs[1] - co[1])**2))
                            d_norm = float(d_px / havg)
                            distances_norm.append(d_norm)
                            distances_px.append(d_px)
                            centers_s.append(cs)
                            centers_o.append(co)

                        avg_d = float(np.mean(distances_norm))
                        min_d = float(np.min(distances_norm))
                        start_ts = s_obs_by_f[common_f[0]]["timestamp_seconds"]
                        end_ts = s_obs_by_f[common_f[-1]]["timestamp_seconds"]
                        co_duration = float(end_ts - start_ts)

                        # Trajectory alignment (cosine similarity of displacement vectors)
                        align_scores = []
                        for k in range(len(common_f) - 1):
                            vs = np.array([centers_s[k+1][0] - centers_s[k][0], centers_s[k+1][1] - centers_s[k][1]])
                            vo = np.array([centers_o[k+1][0] - centers_o[k][0], centers_o[k+1][1] - centers_o[k][1]])
                            norm_s = np.linalg.norm(vs)
                            norm_o = np.linalg.norm(vo)
                            if norm_s > 1.0 and norm_o > 1.0:
                                cos_sim = np.dot(vs, vo) / (norm_s * norm_o)
                                align_scores.append(float(cos_sim))

                        avg_align = float(np.mean(align_scores)) if align_scores else 0.5
                        norm_align = max(0.0, min(1.0, (avg_align + 1.0) / 2.0))

                        if avg_d <= supporter_thresh:
                            prox_factor = max(0.0, 1.0 - (avg_d / 2.5))
                            dur_factor = min(1.0, len(common_f) / 15.0)
                            supporter_score = round(0.40 * prox_factor + 0.35 * norm_align + 0.25 * dur_factor, 3)

                            if supporter_score >= 0.40 or (avg_d <= 1.0 and len(common_f) >= 6):
                                if supporter_score >= 0.60 or (avg_d <= 0.8 and len(common_f) >= 10):
                                    role = "Primary Co-Traveler / Supporter"
                                elif supporter_score >= 0.48:
                                    role = "Proximity Associate / Companion"
                                else:
                                    role = "Interaction Contact"

                                # Pick best frame for dual evidence snapshot (closest distance)
                                best_idx = int(np.argmin(distances_norm))
                                best_f = common_f[best_idx]
                                best_ts = s_obs_by_f[best_f]["timestamp_seconds"]

                                base_frame = sampled_frames_map.get(best_f)
                                snap_path = None
                                if base_frame is not None:
                                    annotated = base_frame.copy()
                                    bs = [int(v) for v in s_obs_by_f[best_f]["bbox"]]
                                    bo = [int(v) for v in o_obs_by_f[best_f]["bbox"]]

                                    # Draw Suspect in RED
                                    cv2.rectangle(annotated, (bs[0], bs[1]), (bs[2], bs[3]), (0, 0, 235), 2)
                                    cv2.putText(annotated, f"SUSPECT: {s_res['name']}", (bs[0], max(15, bs[1] - 6)),
                                                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 235), 1, cv2.LINE_AA)

                                    # Draw Supporter in AMBER
                                    cv2.rectangle(annotated, (bo[0], bo[1]), (bo[2], bo[3]), (0, 165, 255), 2)
                                    cv2.putText(annotated, f"ASSOCIATE #{o_tid}", (bo[0], max(15, bo[1] - 6)),
                                                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 165, 255), 1, cv2.LINE_AA)

                                    # Draw connector line
                                    cs_pt = (int((bs[0]+bs[2])/2), int((bs[1]+bs[3])/2))
                                    co_pt = (int((bo[0]+bo[2])/2), int((bo[1]+bo[3])/2))
                                    cv2.line(annotated, cs_pt, co_pt, (0, 220, 255), 1, cv2.LINE_AA)
                                    mid_pt = (int((cs_pt[0]+co_pt[0])/2), int((cs_pt[1]+co_pt[1])/2) - 4)
                                    cv2.putText(annotated, f"~{avg_d*1.7:.1f}m", mid_pt,
                                                cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1, cv2.LINE_AA)

                                    # Top & bottom banners
                                    cv2.rectangle(annotated, (0, 0), (width, 28), (15, 23, 42), -1)
                                    cv2.putText(annotated, f"VISIONTRACE AI | SUPPORTER ANALYSIS | {s_res['name']} & Track #{o_tid} | TS: {format_ts(best_ts)}",
                                                (10, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)

                                    cv2.rectangle(annotated, (0, height - 22), (width, height), (15, 23, 42), -1)
                                    cv2.putText(annotated, f"ROLE: {role.upper()} | CO-MOVEMENT: {co_duration:.1f}s | ALIGNMENT: {norm_align*100:.0f}% | SCORE: {supporter_score*100:.0f}%",
                                                (10, height - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (148, 163, 184), 1, cv2.LINE_AA)

                                    snap_fn = f"supporter_track_{o_tid}_with_{sid}_ts_{best_ts:.1f}.jpg"
                                    snap_path = os.path.join(s_dirs["evidence"], snap_fn)
                                    cv2.imwrite(snap_path, annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 90])

                                    # Mirror to storage/crops for static serving
                                    storage_crops_dir = os.path.join(settings.BASE_DIR, "storage", "crops")
                                    try:
                                        shutil.copyfile(snap_path, os.path.join(storage_crops_dir, snap_fn))
                                    except Exception:
                                        pass

                                    # Register EvidenceItem
                                    ev_supporter = EvidenceItem(
                                        investigation_id=self.investigation_id,
                                        suspect_id=sid,
                                        track_id=other_track.id,
                                        frame_id=s_obs_by_f[best_f]["frame_id"],
                                        video_id=vid_id,
                                        title=f"Supporter Evidence: Track #{o_tid} ({role})",
                                        notes=f"Identified as {role} accompanying {s_res['name']}. Co-movement duration: {co_duration:.1f}s, Avg proximity: ~{avg_d*1.7:.1f}m, Trajectory alignment: {norm_align*100:.0f}%.",
                                        image_path=snap_path,
                                        timestamp_seconds=best_ts,
                                        similarity_score=supporter_score
                                    )
                                    db.add(ev_supporter)

                                # Register ActivityEvent
                                supp_desc = f"Observed as {role} moving alongside {s_res['name']} for {co_duration:.1f}s at ~{avg_d*1.7:.1f}m distance."
                                supp_event = ActivityEvent(
                                    investigation_id=self.investigation_id,
                                    video_id=vid_id,
                                    track_id=other_track.id,
                                    suspect_id=sid,
                                    event_type="suspect_supporter_interaction",
                                    timestamp_seconds=start_ts,
                                    duration_seconds=co_duration,
                                    confidence=supporter_score,
                                    method="spatiotemporal_proximity_and_trajectory_alignment",
                                    details_json=json.dumps({
                                        "supporter_tracker_id": o_tid,
                                        "suspect_tracker_id": s_tid,
                                        "role": role,
                                        "score": supporter_score,
                                        "avg_distance_meters": round(avg_d * 1.7, 2),
                                        "min_distance_meters": round(min_d * 1.7, 2),
                                        "trajectory_alignment_pct": round(norm_align * 100, 1),
                                        "shared_frames": len(common_f),
                                        "evidence_snapshot": snap_path,
                                        "description": supp_desc
                                    })
                                )
                                db.add(supp_event)
                                raw_events.append(supp_event)

                                detected_supporters.append({
                                    "tracker_id": o_tid,
                                    "track_id": other_track.id,
                                    "role": role,
                                    "score": supporter_score,
                                    "co_presence_duration": round(co_duration, 1),
                                    "start_timestamp": round(start_ts, 1),
                                    "end_timestamp": round(end_ts, 1),
                                    "avg_distance_meters": round(avg_d * 1.7, 2),
                                    "trajectory_alignment_pct": round(norm_align * 100, 1),
                                    "shared_frames": len(common_f),
                                    "best_crop_url": to_web_url(other_track.best_crop_path),
                                    "evidence_snapshot_url": to_web_url(snap_path) if snap_path else None,
                                    "explanation": supp_desc
                                })

                detected_supporters.sort(key=lambda x: x["score"], reverse=True)
                s_res["supporters"] = detected_supporters
                log(f"  Target {sid}: Identified {len(detected_supporters)} potential supporters / co-travelers.")

            db.commit()

            # 9. Evidence Frame Generation
            job.stage = "generating_evidence"
            job.progress_pct = 90
            db.commit()

            log("Generating visual evidence frames with annotated overlays...")
            evidence_items_created: List[Dict[str, Any]] = []

            for sid, s_res in suspect_match_results.items():
                s_dirs = dirs["suspect_dirs"][sid]
                candidates = s_res["candidates"]
                top_cands = [c for c in candidates if c["score"] >= reid_thresh][:2]
                if not top_cands and candidates:
                    top_cands = [candidates[0]]  # include highest lead

                for cand in top_cands:
                    t_id = cand["tracker_id"]
                    score = cand["score"]
                    obs_list = track_observations_map.get(t_id, [])
                    if not obs_list:
                        continue

                    # Pick mid or highest quality observation frame
                    chosen_obs = obs_list[len(obs_list) // 2]
                    f_num = chosen_obs["frame_number"]
                    ts = chosen_obs["timestamp_seconds"]
                    bbox = chosen_obs["bbox"]

                    # Load frame from sampled frames
                    base_frame = sampled_frames_map.get(f_num)
                    if base_frame is None:
                        continue

                    annotated = base_frame.copy()
                    x1, y1, x2, y2 = [int(v) for v in bbox]

                    # Draw bounding box
                    box_color = (0, 220, 100) if score >= 0.45 else (0, 200, 255)
                    cv2.rectangle(annotated, (x1, y1), (x2, y2), box_color, 2)

                    # Top banner
                    banner_h = 32
                    cv2.rectangle(annotated, (0, 0), (width, banner_h), (15, 23, 42), -1)
                    f_score = cand.get("face_score", 0.0)
                    b_score = cand.get("body_score", score)
                    header_txt = f"VISIONTRACE AI | {format_ts(ts)} | {s_res['name']} | Fused: {score:.3f} (Face: {f_score:.3f}, ReID: {b_score:.3f})"
                    cv2.putText(annotated, header_txt, (10, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)

                    # Bottom footer
                    cv2.rectangle(annotated, (0, height - 24), (width, height), (15, 23, 42), -1)
                    footer_txt = f"INVESTIGATIVE LEAD | TRACK #{t_id} | FACE SCORE: {f_score:.3f} | REID SCORE: {b_score:.3f}"
                    cv2.putText(annotated, footer_txt, (10, height - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (148, 163, 184), 1, cv2.LINE_AA)

                    # Save evidence frame
                    ev_filename = f"evidence_track_{t_id}_{sid}_ts_{ts:.1f}.jpg"
                    ev_path = os.path.join(s_dirs["evidence"], ev_filename)
                    cv2.imwrite(ev_path, annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 90])

                    # Persist EvidenceItem in DB
                    ev_notes = (
                        f"Identified candidate appearance with Fused Score {score:.3f} (Face Biometric: {f_score:.3f}, Body Re-ID: {b_score:.3f}) at timestamp {format_ts(ts)}."
                        if f_score > 0 else
                        f"Identified candidate appearance with Body Re-ID similarity {b_score:.3f} at timestamp {format_ts(ts)}."
                    )
                    ev_item = EvidenceItem(
                        investigation_id=self.investigation_id,
                        suspect_id=sid,
                        track_id=cand["track_id"],
                        frame_id=chosen_obs["frame_id"],
                        video_id=vid_id,
                        title=f"Appearance Evidence: {s_res['name']} (Track #{t_id})",
                        notes=ev_notes,
                        image_path=ev_path,
                        timestamp_seconds=ts,
                        similarity_score=score
                    )
                    db.add(ev_item)

                    evidence_items_created.append({
                        "image_path": ev_path,
                        "title": ev_item.title,
                        "timestamp_seconds": ts,
                        "suspect_id": sid,
                        "similarity_score": score
                    })

            db.commit()
            log(f"Preserved {len(evidence_items_created)} visual evidence snapshots.")

            # 10. PDF Report Generation
            job.stage = "compiling_reports"
            job.progress_pct = 95
            db.commit()

            log("Generating Consolidated Report and Individual Suspect Dossiers via ReportLab...")

            # Format activity events for report generator
            formatted_events = []
            for ev in raw_events:
                desc = ev.event_type
                t_id_val = "N/A"
                if ev.details_json:
                    try:
                        d = json.loads(ev.details_json)
                        desc = d.get("description", ev.event_type)
                        t_id_val = d.get("tracker_id", "N/A")
                    except Exception:
                        pass
                formatted_events.append({
                    "timestamp_seconds": ev.timestamp_seconds,
                    "suspect_id": ev.suspect_id or "General",
                    "tracker_id": t_id_val,
                    "description": desc,
                    "method": ev.method
                })

            # Consolidated Report Payload
            consolidated_payload = {
                "metadata": {
                    "investigation_id": self.investigation_id,
                    "title": title,
                    "timestamp": datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC"),
                    "sampling_interval": sample_interval,
                    "detection_confidence": conf_thresh,
                    "reid_threshold": reid_thresh
                },
                "video": {
                    "file_path": video_path,
                    "resolution": f"{width}x{height}",
                    "fps": fps,
                    "duration": duration,
                    "total_frames": total_frames,
                    "processed_frames": processed_count
                },
                "detection_summary": {
                    "total_detections": total_detections_count,
                    "avg_track_duration": float(np.mean([t.last_timestamp - t.first_timestamp for t in created_tracks])) if created_tracks else 0.0
                },
                "suspects": list(suspect_match_results.values()),
                "tracks": [
                    {
                        "tracker_id": t.tracker_id,
                        "first_timestamp": t.first_timestamp,
                        "last_timestamp": t.last_timestamp,
                        "observation_count": t.observation_count,
                        "data_quality": t.data_quality
                    } for t in created_tracks
                ],
                "activity_events": formatted_events,
                "evidence_items": evidence_items_created
            }

            consolidated_pdf_path = os.path.join(inv_dir, "investigation_report.pdf")
            InvestigationReportGenerator.generate_consolidated_report(consolidated_payload, consolidated_pdf_path)
            log(f"Consolidated Report compiled: {consolidated_pdf_path}")

            # Register consolidated report in DB
            db_rep = GeneratedReport(
                investigation_id=self.investigation_id,
                user_id=admin_user.id,
                title=f"Consolidated Investigation Report: {self.investigation_id}",
                file_path=consolidated_pdf_path,
                status="completed",
                metadata_json=json.dumps({"type": "consolidated", "pages": 4})
            )
            db.add(db_rep)

            # Individual Suspect Dossier Reports
            for sid, s_res in suspect_match_results.items():
                s_dirs = dirs["suspect_dirs"][sid]
                s_pdf_path = os.path.join(s_dirs["report"], "suspect_report.pdf")
                InvestigationReportGenerator.generate_suspect_report(s_res, consolidated_payload["metadata"], s_pdf_path)
                log(f"Individual Suspect Dossier compiled: {s_pdf_path}")

                db_s_rep = GeneratedReport(
                    investigation_id=self.investigation_id,
                    user_id=admin_user.id,
                    title=f"Suspect Dossier Report: {s_res['name']} ({sid})",
                    file_path=s_pdf_path,
                    status="completed",
                    metadata_json=json.dumps({"type": "suspect_dossier", "suspect_id": sid})
                )
                db.add(db_s_rep)

            db.commit()

            # 11. Metadata & Summary JSON Export
            log("Exporting structured metadata.json and summary.json...")
            meta_export = {
                "investigation_id": self.investigation_id,
                "title": title,
                "created_at": datetime.datetime.utcnow().isoformat(),
                "cctv_video": {
                    "path": video_path,
                    "resolution": f"{width}x{height}",
                    "fps": fps,
                    "total_frames": total_frames,
                    "duration_seconds": duration,
                    "sampling_interval": sample_interval
                },
                "algorithms": {
                    "detection": "YOLOv8n",
                    "tracking": "ByteTrack (DIoU matching)",
                    "reid": reid_model_name,
                    "reporting": "ReportLab Automated Forensic Suite"
                },
                "thresholds": {
                    "detection_confidence": conf_thresh,
                    "reid_similarity": reid_thresh,
                    "min_track_observations": MIN_TRACK_OBSERVATIONS
                },
                "configured_suspects": [
                    {
                        "suspect_id": s["suspect_id"],
                        "name": s["name"],
                        "reference_images": s["image_paths"],
                        "notes": s.get("notes", "")
                    }
                    for s in suspects
                ]
            }

            with open(os.path.join(inv_dir, "metadata.json"), "w", encoding="utf-8") as f:
                json.dump(meta_export, f, indent=2)

            summary_export = {
                "investigation_id": self.investigation_id,
                "status": "COMPLETED",
                "execution_time_seconds": round(time.time() - start_time, 2),
                "metrics": {
                    "frames_processed": processed_count,
                    "total_person_detections": total_detections_count,
                    "confirmed_tracks_count": len(created_tracks),
                    "activity_events_count": len(raw_events),
                    "evidence_items_count": len(evidence_items_created)
                },
                "suspect_rankings": {
                    sid: [
                        {
                            "rank": idx,
                            "tracker_id": c["tracker_id"],
                            "similarity_score": c["score"],
                            "body_score": c.get("body_score", c["score"]),
                            "face_score": c.get("face_score", 0.0),
                            "time_window": f"{format_ts(c['first_timestamp'])} - {format_ts(c['last_timestamp'])}",
                            "observation_count": c["observation_count"]
                        }
                        for idx, c in enumerate(s_res["candidates"][:3], start=1)
                    ]
                    for sid, s_res in suspect_match_results.items()
                },
                "suspect_supporters": {
                    sid: s_res.get("supporters", [])
                    for sid, s_res in suspect_match_results.items()
                },
                "generated_reports": {
                    "consolidated_pdf": consolidated_pdf_path,
                    "suspect_pdfs": {
                        sid: os.path.join(dirs["suspect_dirs"][sid]["report"], "suspect_report.pdf")
                        for sid in suspect_match_results.keys()
                    }
                }
            }

            with open(os.path.join(inv_dir, "summary.json"), "w", encoding="utf-8") as f:
                json.dump(summary_export, f, indent=2)

            # Finalize Job & Video status
            video.status = "processed"
            job.status = "completed"
            job.stage = "completed"
            job.progress_pct = 100
            job.completed_at = datetime.datetime.utcnow()
            db.commit()

            elapsed = time.time() - start_time
            log(f"================================================================================")
            log(f"  INVESTIGATION EXECUTION COMPLETED IN {elapsed:.2f} SECONDS")
            log(f"  Outputs Saved to: {inv_dir}")
            log(f"  Consolidated Report: {consolidated_pdf_path}")
            log(f"================================================================================")

            return summary_export

        except Exception as e:
            logger.exception("Investigation execution failed")
            log(f"Investigation execution failed: {str(e)}", "ERROR")
            if 'job' in locals() and job:
                job.status = "failed"
                job.error_message = str(e)
                db.commit()
            raise
        finally:
            db.close()


investigation_engine = AutomatedInvestigationEngine()
