import os
import cv2
import json
import time
import datetime
import traceback
import numpy as np
from sqlalchemy.orm import Session
from app.db.session import SessionLocal
from app.core.config import settings
from app.models.entities import (
    Video, ProcessingJob, ExtractedFrame, PersonTrack, TrackObservation,
    PersonCrop, AppearanceEmbedding, GaitSequence
)
from app.ml.detection.yolo_detector import person_detector
from app.ml.tracking.bytetrack_tracker import ByteTracker
from app.ml.reidentification.feature_extractor import appearance_extractor
from app.ml.text_search.clip_searcher import clip_searcher
from app.ml.pose.pose_estimator import pose_estimator
from app.ml.gait.gait_analyzer import gait_analyzer
from app.ml.enhancement.low_light import low_light_enhancer
from app.services.activity_service import activity_service

def add_job_log(job: ProcessingJob, level: str, message: str):
    try:
        logs = json.loads(job.logs_json) if job.logs_json else []
    except Exception:
        logs = []
    timestamp = datetime.datetime.utcnow().strftime("%H:%M:%S")
    logs.append({"timestamp": timestamp, "level": level, "message": message})
    job.logs_json = json.dumps(logs)

def process_video_job(job_id: str):
    db: Session = SessionLocal()
    job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
    if not job:
        db.close()
        return

    video = None
    try:

        job.status = "processing"
        job.stage = "inspecting"
        job.progress_pct = 5
        job.started_at = datetime.datetime.utcnow()
        add_job_log(job, "INFO", f"Starting video analysis job {job.id}")
        db.commit()

        video = db.query(Video).filter(Video.id == job.video_id).first()
        if not video or not os.path.exists(video.file_path):
            raise FileNotFoundError(f"Video file not found at {video.file_path if video else 'None'}")

        # Config extraction
        config = json.loads(job.config_json) if job.config_json else {}
        sample_rate = config.get("sample_rate", settings.FRAME_SAMPLE_RATE)
        enable_enhancement = config.get("enable_enhancement", False)
        
        # --- Stage 2: Video Inspection ---
        cap = cv2.VideoCapture(video.file_path)
        if not cap.isOpened():
            raise ValueError(f"Failed to open video file {video.filename}")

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

        add_job_log(job, "INFO", f"Video inspection complete: {width}x{height} @ {fps:.1f} fps, {duration:.2f}s ({total_frames} frames)")
        db.commit()

        # --- Stage 3: Frame Extraction & Object Tracking ---
        job.stage = "extracting_frames"
        job.progress_pct = 15
        add_job_log(job, "INFO", f"Extracting frames with sample rate 1/{sample_rate} and running YOLOv8 detection")
        db.commit()

        tracker = ByteTracker(high_thresh=0.45, low_thresh=0.15, match_thresh=0.20, min_hits=2)
        extracted_frame_records = []
        track_crops_map = {}  # tracker_id -> list of crop info
        track_observations_map = {}  # tracker_id -> list of obs dict

        frame_idx = 0
        processed_frames_count = 0

        while cap.isOpened():
            ret, frame = cap.read()
            if not ret:
                break

            if frame_idx % sample_rate == 0:
                timestamp = float(frame_idx / fps)
                
                # Optional low-light enhancement
                if enable_enhancement:
                    frame_to_process = low_light_enhancer.enhance(frame)
                else:
                    frame_to_process = frame

                # Save extracted frame
                frame_filename = f"{video.id}_f{frame_idx}.jpg"
                frame_path = os.path.join(settings.FRAMES_DIR, frame_filename)
                cv2.imwrite(frame_path, frame_to_process, [int(cv2.IMWRITE_JPEG_QUALITY), 85])

                # Database frame record
                frame_rec = ExtractedFrame(
                    video_id=video.id,
                    frame_number=frame_idx,
                    timestamp_seconds=round(timestamp, 2),
                    file_path=frame_path,
                    width=width,
                    height=height
                )
                db.add(frame_rec)
                db.flush()
                extracted_frame_records.append(frame_rec)

                # --- Stage 4: Person Detection ---
                dets = person_detector.detect(frame_to_process)

                # --- Stage 5: Person Tracking via ByteTrack ---
                active_tracks = tracker.update(dets, frame_idx, timestamp)

                # Record observations and extract crops
                for trk in active_tracks:
                    t_id = trk["tracker_id"]
                    bbox = trk["bbox"]  # [x1, y1, x2, y2]
                    
                    obs_dict = {
                        "frame_id": frame_rec.id,
                        "frame_number": frame_idx,
                        "timestamp_seconds": round(timestamp, 2),
                        "bbox": bbox,
                        "conf": trk["conf"]
                    }
                    track_observations_map.setdefault(t_id, []).append(obs_dict)

                    # Extract crop if valid bbox
                    x1 = max(0, int(bbox[0]))
                    y1 = max(0, int(bbox[1]))
                    x2 = min(width, int(bbox[2]))
                    y2 = min(height, int(bbox[3]))

                    if (x2 - x1) >= 20 and (y2 - y1) >= 30:
                        crop_img = frame_to_process[y1:y2, x1:x2]
                        if crop_img.size > 0:
                            crop_filename = f"crop_{video.id}_t{t_id}_f{frame_idx}.jpg"
                            crop_path = os.path.join(settings.CROPS_DIR, crop_filename)
                            cv2.imwrite(crop_path, crop_img)

                            # Quality score based on resolution and confidence
                            quality = min(1.0, ((x2 - x1) * (y2 - y1)) / 40000.0) * trk["conf"]
                            track_crops_map.setdefault(t_id, []).append({
                                "frame_id": frame_rec.id,
                                "crop_path": crop_path,
                                "crop_img": crop_img,
                                "bbox": [x1, y1, x2, y2],
                                "quality": round(quality, 3),
                                "timestamp": round(timestamp, 2)
                            })

                processed_frames_count += 1
                # Progress update
                progress = min(65, 15 + int((frame_idx / total_frames) * 50)) if total_frames > 0 else 40
                if job.progress_pct != progress:
                    job.progress_pct = progress
                    job.current_frame = frame_idx
                    db.commit()

            frame_idx += 1

        cap.release()
        add_job_log(job, "INFO", f"Frame extraction complete: {len(extracted_frame_records)} frames sampled, {len(track_observations_map)} person tracks identified")
        db.commit()

        # --- Stage 6: Persist Tracks, Observations & Embeddings ---
        job.stage = "extracting_embeddings"
        job.progress_pct = 70
        db.commit()

        created_tracks = []
        model_info = appearance_extractor.get_model_info()
        reid_model_name = model_info.get("model_name", "OSNet-x0_25-MSMT17")
        clip_available = clip_searcher.is_available()

        for t_id, obs_list in track_observations_map.items():
            # Filter out single-frame unconfirmed detections to eliminate track fragmentation noise
            if len(obs_list) < 2:
                continue

            first_ts = obs_list[0]["timestamp_seconds"]
            last_ts = obs_list[-1]["timestamp_seconds"]
            obs_count = len(obs_list)

            # Determine best representative crop
            crops = track_crops_map.get(t_id, [])
            best_crop = max(crops, key=lambda c: c["quality"]) if crops else None
            best_crop_path = best_crop["crop_path"] if best_crop else None

            data_qual = "high" if obs_count >= 15 else ("moderate" if obs_count >= 5 else "low")

            track_record = PersonTrack(
                video_id=video.id,
                investigation_id=video.investigation_id,
                tracker_id=t_id,
                first_timestamp=first_ts,
                last_timestamp=last_ts,
                observation_count=obs_count,
                best_crop_path=best_crop_path,
                data_quality=data_qual
            )
            db.add(track_record)
            db.flush()
            created_tracks.append(track_record)

            # Save observations
            for obs in obs_list:
                db_obs = TrackObservation(
                    track_id=track_record.id,
                    frame_id=obs["frame_id"],
                    frame_number=obs["frame_number"],
                    timestamp_seconds=obs["timestamp_seconds"],
                    bbox_x1=obs["bbox"][0],
                    bbox_y1=obs["bbox"][1],
                    bbox_x2=obs["bbox"][2],
                    bbox_y2=obs["bbox"][3],
                    confidence=obs["conf"]
                )
                db.add(db_obs)

            # Save crops and compute appearance & CLIP embeddings
            for c_info in crops[:5]:  # store up to 5 best quality crops per track
                person_crop_rec = PersonCrop(
                    track_id=track_record.id,
                    frame_id=c_info["frame_id"],
                    file_path=c_info["crop_path"],
                    bbox_x1=c_info["bbox"][0],
                    bbox_y1=c_info["bbox"][1],
                    bbox_x2=c_info["bbox"][2],
                    bbox_y2=c_info["bbox"][3],
                    quality_score=c_info["quality"]
                )
                db.add(person_crop_rec)
                db.flush()

                # Extract OSNet deep Re-ID embedding (512-d normalized)
                crop_emb = appearance_extractor.extract_embedding(c_info["crop_img"])
                emb_rec = AppearanceEmbedding(
                    track_id=track_record.id,
                    crop_id=person_crop_rec.id,
                    model_name=reid_model_name,
                    embedding_type="body",
                    vector_blob=crop_emb.tobytes(),
                    dimensions=len(crop_emb)
                )
                db.add(emb_rec)

                # Extract and store CLIP visual embedding for instant text search
                if clip_available:
                    clip_emb = clip_searcher.encode_image(c_info["crop_img"])
                    if clip_emb is not None:
                        clip_rec = AppearanceEmbedding(
                            track_id=track_record.id,
                            crop_id=person_crop_rec.id,
                            model_name="openai/clip-vit-base-patch32",
                            embedding_type="clip",
                            vector_blob=clip_emb.tobytes(),
                            dimensions=len(clip_emb)
                        )
                        db.add(clip_rec)

        db.commit()
        add_job_log(job, "INFO", f"Saved {len(created_tracks)} confirmed person tracks with {reid_model_name} and CLIP embeddings")

        # --- Stage 7: Gait Sequence Analysis ---
        job.stage = "analyzing_gait"
        job.progress_pct = 85
        db.commit()

        for track_record in created_tracks:
            t_id = track_record.tracker_id
            obs_list = track_observations_map.get(t_id, [])
            gait_result = gait_analyzer.analyze_sequence(obs_list)

            gait_seq = GaitSequence(
                track_id=track_record.id,
                sequence_data_json=json.dumps(gait_result),
                frame_count=gait_result.get("frame_count", 0),
                duration_seconds=gait_result.get("duration_seconds", 0.0),
                stride_cadence=gait_result.get("stride_cadence", 0.0),
                quality_status=gait_result.get("quality_status", "insufficient_frames")
            )
            db.add(gait_seq)

        db.commit()
        add_job_log(job, "INFO", "Gait sequence analysis and cadence estimation complete")

        # --- Stage 8: Activity Event Extraction ---
        job.stage = "analyzing_activity"
        job.progress_pct = 92
        db.commit()

        events = activity_service.extract_events_for_video(db, video.id, video.investigation_id)
        add_job_log(job, "INFO", f"Extracted {len(events)} activity timeline events (appearances, movements, proximities)")

        # --- Stage 9: Finalize Job ---
        video.status = "processed"
        job.status = "completed"
        job.stage = "completed"
        job.progress_pct = 100
        job.completed_at = datetime.datetime.utcnow()
        add_job_log(job, "INFO", "Video processing pipeline finished successfully")
        db.commit()

    except Exception as e:
        error_msg = f"{str(e)}\n{traceback.format_exc()}"
        job.status = "failed"
        job.error_message = str(e)
        add_job_log(job, "ERROR", f"Job failed: {str(e)}")
        if video:
            video.status = "failed"
        db.commit()
    finally:
        db.close()
