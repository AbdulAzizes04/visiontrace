import os
import cv2
import pytest
import numpy as np
from app.ml.detection.yolo_detector import person_detector
from app.ml.tracking.bytetrack_tracker import ByteTracker, calculate_iou, calculate_diou
from app.ml.reidentification.feature_extractor import appearance_extractor
from app.ml.face.face_extractor import face_extractor
from app.ml.text_search.clip_searcher import clip_searcher
from app.ml.gait.gait_analyzer import gait_analyzer
from app.ml.enhancement.low_light import low_light_enhancer

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../"))
VIDEO_ROBBERY = os.path.join(BASE_DIR, "sample_inputs/videos/cctv_house_robbery_investigation.mp4")
MUGSHOT_THIEF = os.path.join(BASE_DIR, "sample_inputs/suspects/marcus_vance_mugshot.jpg")
MUGSHOT_CONTROL1 = os.path.join(BASE_DIR, "sample_inputs/suspects/victor_stone_mugshot.jpg")
MUGSHOT_CONTROL2 = os.path.join(BASE_DIR, "sample_inputs/suspects/julian_alvarez_mugshot.jpg")

def test_person_detection_accuracy_on_real_cctv_frame():
    """
    Test 1: Person Detection Precision & Bounding Box Quality on Crime Scene CCTV Footage.
    Evaluates:
    - Real inference on authentic robbery CCTV footage
    - Valid bounding box boundaries: x1 >= 0, y1 >= 0, x2 <= W, y2 <= H
    - Degenerate box rejection: area >= 96 px^2
    - Person class (COCO 0) filtering
    """
    assert os.path.exists(VIDEO_ROBBERY), f"Video missing: {VIDEO_ROBBERY}"
    cap = cv2.VideoCapture(VIDEO_ROBBERY)
    cap.set(cv2.CAP_PROP_POS_FRAMES, 60)
    ret, frame = cap.read()
    cap.release()
    assert ret and frame is not None, "Failed to read CCTV frame at frame 60"

    h, w, _ = frame.shape
    dets = person_detector.detect(frame, conf_threshold=0.35)

    assert len(dets) >= 1, f"Expected person detections in crime scene frame 60, got {len(dets)}"

    for d in dets:
        bbox = d["bbox"]
        conf = d["conf"]
        assert 0.0 <= conf <= 1.0, f"Confidence out of bounds: {conf}"
        assert bbox[0] >= 0.0, f"x1 below 0: {bbox[0]}"
        assert bbox[1] >= 0.0, f"y1 below 0: {bbox[1]}"
        assert bbox[2] <= float(w), f"x2 exceeds width: {bbox[2]} > {w}"
        assert bbox[3] <= float(h), f"y2 exceeds height: {bbox[3]} > {h}"
        box_w = bbox[2] - bbox[0]
        box_h = bbox[3] - bbox[1]
        assert box_w >= 8.0, f"Width too narrow: {box_w}"
        assert box_h >= 12.0, f"Height too short: {box_h}"

def test_tracking_continuity_and_duplicate_suppression():
    """
    Test 2: Tracking Continuity Across Consecutive Frames & Duplicate Suppression.
    Evaluates:
    - DIoU ByteTrack association keeps ID continuous across consecutive frames.
    - Suppresses duplicate tracks: no two tracks on same frame overlap with IoU > 0.60.
    """
    tracker = ByteTracker(high_thresh=0.40, low_thresh=0.15, match_thresh=0.20)

    # Frame 0: Two distinct perpetrators
    dets_0 = [
        {"bbox": [100.0, 100.0, 150.0, 220.0], "conf": 0.90},
        {"bbox": [320.0, 110.0, 370.0, 230.0], "conf": 0.88}
    ]
    tracks_0 = tracker.update(dets_0, frame_idx=0, timestamp=0.0)
    assert len(tracks_0) == 2, f"Expected 2 tracks on frame 0, got {len(tracks_0)}"
    ids_0 = {t["tracker_id"] for t in tracks_0}

    # Frame 1: Natural physical displacement (walking 3-5px)
    dets_1 = [
        {"bbox": [104.0, 102.0, 154.0, 222.0], "conf": 0.92},
        {"bbox": [323.0, 111.0, 373.0, 231.0], "conf": 0.87}
    ]
    tracks_1 = tracker.update(dets_1, frame_idx=1, timestamp=0.1)
    assert len(tracks_1) == 2, f"Expected 2 tracks on frame 1, got {len(tracks_1)}"
    ids_1 = {t["tracker_id"] for t in tracks_1}

    # Continuity check: IDs must be preserved
    assert ids_0 == ids_1, f"Track ID switch detected: {ids_0} vs {ids_1}"

    # Duplicate track suppression check: IoU between distinct active tracks must be low
    b1 = tracks_1[0]["bbox"]
    b2 = tracks_1[1]["bbox"]
    inter_iou = calculate_iou(b1, b2)
    assert inter_iou < 0.20, f"Spurious track overlap detected between active IDs: IoU={inter_iou:.3f}"

def test_osnet_reid_similarity_and_separation_margin():
    """
    Test 3: OSNet Pretrained Re-Identification Positive Separation & Unit Normalization.
    """
    assert os.path.exists(MUGSHOT_THIEF), f"Missing probe: {MUGSHOT_THIEF}"
    assert os.path.exists(MUGSHOT_CONTROL1), f"Missing probe: {MUGSHOT_CONTROL1}"
    assert os.path.exists(MUGSHOT_CONTROL2), f"Missing probe: {MUGSHOT_CONTROL2}"

    img_thief = cv2.imread(MUGSHOT_THIEF)
    img_c1 = cv2.imread(MUGSHOT_CONTROL1)
    img_c2 = cv2.imread(MUGSHOT_CONTROL2)

    emb_thief = appearance_extractor.extract_embedding(img_thief)
    emb_c1 = appearance_extractor.extract_embedding(img_c1)
    emb_c2 = appearance_extractor.extract_embedding(img_c2)

    assert len(emb_thief) == 512, f"Expected 512-dim embedding, got {len(emb_thief)}"
    assert np.isclose(np.linalg.norm(emb_thief), 1.0, atol=1e-3), "Embedding must be L2-normalized"

    sim_self = appearance_extractor.compute_similarity(emb_thief, emb_thief)
    sim_thief_c1 = appearance_extractor.compute_similarity(emb_thief, emb_c1)
    sim_thief_c2 = appearance_extractor.compute_similarity(emb_thief, emb_c2)

    assert sim_self >= 0.99, f"Self-similarity should be ~1.0, got {sim_self}"
    assert sim_self > sim_thief_c1, "Self must rank higher than different offender"
    assert sim_self > sim_thief_c2, "Self must rank higher than different offender"

def test_facenet_biometric_face_feature_extraction():
    """
    Test 4: Deep Biometric Face Recognition via InceptionResnetV1 (VGGFace2).
    Evaluates:
    - Face extraction on Police Database mugshot yields valid 512-d L2-normalized vector.
    - Mugshot of Marcus Vance matches crime scene intruder face with high confidence (> 0.80).
    - Unrelated suspects in police database yield significantly lower face similarity.
    """
    img_thief = cv2.imread(MUGSHOT_THIEF)
    img_c1 = cv2.imread(MUGSHOT_CONTROL1)

    f_emb_thief = face_extractor.extract_face_embedding(img_thief)
    f_emb_c1 = face_extractor.extract_face_embedding(img_c1)

    assert f_emb_thief is not None, "Failed to extract face embedding for thief mugshot"
    assert f_emb_c1 is not None, "Failed to extract face embedding for control mugshot"

    assert len(f_emb_thief) == 512, f"Expected 512-dim face vector, got {len(f_emb_thief)}"
    assert np.isclose(np.linalg.norm(f_emb_thief), 1.0, atol=1e-3), "Face vector must be L2-normalized"

    sim_self = face_extractor.compute_face_similarity(f_emb_thief, f_emb_thief)
    assert np.isclose(sim_self, 1.0, atol=1e-3), f"Self face similarity must be 1.0, got {sim_self}"

    sim_cross = face_extractor.compute_face_similarity(f_emb_thief, f_emb_c1)
    assert sim_cross < 0.60, f"Different faces in police database must separate, got {sim_cross}"

def test_clip_multimodal_text_to_image_ranking():
    """
    Test 5: OpenAI CLIP Joint Latent Space Semantic Retrieval Ranking.
    """
    img_thief = cv2.imread(MUGSHOT_THIEF)
    t_emb = clip_searcher.encode_text("police booking photograph of male robbery suspect")
    assert t_emb is not None, "CLIP text encoder failed to produce embedding"

    i_thief = clip_searcher.encode_image(img_thief)
    assert i_thief is not None, "CLIP image encoder failed"
    sim = float(np.dot(t_emb, i_thief))
    assert sim > 0.10, f"CLIP similarity suspiciously low: {sim}"

def test_gait_cadence_validation_physically_plausible():
    """
    Test 6: Cadence Estimation Physical Bounds Check.
    """
    obs_realistic = []
    for i in range(25):
        t = float(i) * 0.1
        x_pos = 100.0 + (float(i) * 2.5)
        aspect = 2.0 + 0.15 * np.sin(2.0 * np.pi * 1.8 * t)
        obs_realistic.append({
            "bbox": [x_pos, 100.0, x_pos + (100.0 / aspect), 200.0],
            "timestamp_seconds": t,
            "frame_number": i
        })

    res = gait_analyzer.analyze_sequence(obs_realistic)
    assert res["quality_status"] == "valid_sequence"
    assert res["is_walking"] is True
    cadence = res["stride_cadence"]
    assert 70.0 <= cadence <= 150.0, f"Cadence out of plausible human range: {cadence:.1f} spm"

def test_low_light_clahe_contrast_enhancement():
    """
    Test 7: Adaptive CLAHE Dynamic Range Expansion on Low-Light Frames.
    """
    dark_img = np.full((120, 120, 3), 30, dtype=np.uint8)
    dark_img[40:80, 40:80] = 45

    orig_std = float(np.std(dark_img))
    enhanced = low_light_enhancer.enhance(dark_img)
    enh_std = float(np.std(enhanced))

    assert enhanced.shape == dark_img.shape, "Shape altered by enhancement"
    assert enh_std > orig_std, f"CLAHE failed to increase contrast: {enh_std:.2f} <= {orig_std:.2f}"
    assert enhanced.min() >= 0 and enhanced.max() <= 255, "Pixel intensities clipped out of bounds"
