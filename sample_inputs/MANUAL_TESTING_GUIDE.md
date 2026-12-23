# VisionTrace AI — Complete Manual Testing & Verification Guide

This guide walks you through verifying the complete VisionTrace AI forensic video intelligence platform using the pre-seeded case and the sample inputs located in `sample_inputs/`.

---

## 1. Quick Start: Launching Backend & Frontend

### Terminal 1: Backend Server (FastAPI)
```powershell
cd backend
$env:PYTHONPATH="."
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
*API Interactive Swagger Docs:* [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

### Terminal 2: Frontend Client (Vite + React 19)
```powershell
cd frontend
npm run dev
```
*Application UI:* [http://localhost:5173/](http://localhost:5173/)

---

## 2. Authentication & Roles

Navigate to [http://localhost:5173/login](http://localhost:5173/login) and log in with either account:

| Role | Username | Password | Access Capabilities |
|---|---|---|---|
| **Investigator** | `investigator` | `investigator123` | Case creation, CCTV upload, suspect search, gait inspection, chatbot interrogation |
| **Administrator** | `admin` | `admin123` | Full access, system diagnostics, model status, audit logging |

---

## 3. Directory of Sample Inputs in Workspace

All sample input files are located in `c:\Vision Trace\Code\sample_inputs\`:

```text
sample_inputs/
├── videos/
│   ├── cctv_perimeter_daylight.mp4   # 12s daylight CCTV clip with 2 walking pedestrians (red & blue attire)
│   ├── cctv_night_lowlight.mp4       # 10s low-light night clip for testing CLAHE enhancement toggle
│   └── cctv_rapid_movement.mp4       # 8s fast movement clip triggering running activity detection
├── suspect_photos/
│   ├── suspect_red_jacket_frontal.jpg     # Target suspect probe (matches Track #1 / Red jacket)
│   ├── suspect_blue_jacket_frontal.jpg    # Target probe for second individual (Blue jacket)
│   └── innocent_bystander_green_attire.jpg # Negative control probe (tests low-similarity rejection)
├── sample_queries.md                 # Ready-to-copy text search queries and chatbot prompts
└── MANUAL_TESTING_GUIDE.md           # This step-by-step verification guide
```

---

## 4. Manual Testing Walkthrough

### Scenario A: Explore Pre-Seeded Demonstration Case (Instant)
1. After logging in, select **Incident #2026-B: Perimeter Gate Investigation** from the investigation switcher or dashboard.
2. Navigate to **Evidence Viewer** (`/evidence`):
   - Click **Play** to watch the synchronized CCTV footage.
   - Use the **-1 Frame** and **+1 Frame** buttons to step through frame-by-frame.
   - Adjust playback speed (0.25x, 0.5x, 1x, 2x).
   - Observe neon bounding boxes tracking the detected subjects.
   - Click **Capture Snapshot** to bookmark an observation into the investigation case.
3. Navigate to **Gait Analysis** (`/gait`):
   - Select detected tracks from the dropdown.
   - Inspect the estimated **cadence** (e.g., 108.4 steps/min).
   - Review sequence quality status (`sufficient_sequence`) and the legal safeguard notice.
4. Navigate to **Activity Timeline** (`/timeline`):
   - Filter by event type: *Appearances*, *Displacements (Walking/Running)*, *Proximity Interactions*.
   - Click any timestamp to jump the evidence viewer to that moment.
5. Navigate to **AI Chatbot** (`/chat`):
   - Ask: *"What events occurred in the footage?"*
   - Click the blue timestamp badge `[00:02]` in the bot's response to verify that the video seeks directly to that frame.
6. Navigate to **Reports** (`/reports`):
   - Click **Generate Forensic PDF Dossier**.
   - Download the generated PDF to review courtroom provenance metadata, track summaries, and investigator signature blocks.

---

### Scenario B: Upload a Fresh Video Investigation
1. Navigate to **New Investigation** (`/investigations/new`).
2. Enter:
   - **Case Title**: `Manual Field Test: North Perimeter`
   - **Description**: `Verification of automated ingestion and tracking pipeline`
   - **Camera Name**: `CAM-05-EAST`
   - **Camera Location**: `East Entrance Gate`
3. Drag & drop or select: `sample_inputs/videos/cctv_perimeter_daylight.mp4`.
4. Configure pipeline settings:
   - **Sample Rate**: `5` (samples 1 in every 5 frames for high throughput)
   - **Detection Confidence**: `0.35`
   - **Low-Light Enhancement**: Unchecked (standard daylight)
5. Click **Launch Forensic Analysis Pipeline**.
6. Follow the live progress bar through video inspection, YOLOv8 detection, ByteTrack tracking, embedding extraction, and cadence estimation.

---

### Scenario C: Suspect Search by Reference Photo
1. Select your active investigation.
2. Navigate to **Suspect Search** (`/search`).
3. Select **Photo-Based Reference Search**.
4. Upload `sample_inputs/suspect_photos/suspect_red_jacket_frontal.jpg`.
5. Set similarity threshold to `0.35`.
6. Click **Execute Suspect Search**:
   - **Expected**: Candidate tracks matching the red jacket appear at the top with similarity scores ~0.60–0.70.
   - Review component scores (Body appearance score, face comparison, gait notice).
   - Click **Flag Lead** to mark the suspect as an investigative lead.
7. Next, upload `sample_inputs/suspect_photos/innocent_bystander_green_attire.jpg`:
   - **Expected**: Significantly lower score (<0.35) or no candidates meeting threshold, proving forensic specificity.

---

### Scenario D: Suspect Search by Natural Language (CLIP / Semantic)
1. In **Suspect Search** (`/search`), switch to **Natural Language Text Query**.
2. Enter the query:
   ```text
   person wearing a red jacket and dark trousers
   ```
3. Set threshold to `0.30` and click **Search**:
   - **Expected**: Ranks candidates based on semantic clothing and visual attributes.
4. Try another query:
   ```text
   individual in blue jacket walking across area
   ```
   - **Expected**: Surfaces the blue jacket pedestrian.

---

### Scenario E: Low-Light Night CCTV with CLAHE Enhancement
1. Go to **New Investigation** (`/investigations/new`).
2. Upload `sample_inputs/videos/cctv_night_lowlight.mp4`.
3. Check the toggle: **Enable CLAHE Low-Light Enhancement**.
4. Launch pipeline and verify that dim ambient night frames are equalized, allowing YOLOv8 to successfully detect the walking subject under low illumination.

---

### Scenario F: High Velocity / Running Suspect Detection
1. Upload `sample_inputs/videos/cctv_rapid_movement.mp4`.
2. Inspect the **Activity Timeline** after processing:
   - Notice the event labeled **Running movement detected** triggered by high pixel displacement velocity (>65 px/s).
   - Inspect the **Gait Analysis** page to observe the accelerated stride frequency.

---

## 5. Automated Test Suite Reference

All automated tests can be verified at any time with:
```powershell
cd backend
$env:PYTHONPATH="."
pytest app/tests/test_forensic_suite.py -v
```

**Test Coverage Summary (13 Verified Tests):**
- `test_health_check`: System health and version verification
- `test_model_status`: Device accelerator and model readiness
- `test_auth_login`: JWT authentication and investigator role enforcement
- `test_investigation_lifecycle`: Case creation, retrieval, and listing
- `test_bytetrack_tracker`: Kalman filter bounding box association & ID persistence
- `test_appearance_feature_extractor`: 512-dim L2-normalized color & spatial embeddings
- `test_gait_analyzer_validation`: Sequence duration safeguards (<2.0s rejection)
- `test_chatbot_grounded_query`: Database-grounded query answering without hallucination
- `test_report_generation`: ReportLab courtroom-ready PDF compilation
- `test_video_upload_endpoint`: Video upload, SHA-256 hashing, camera association
- `test_suspect_search_endpoints`: Photo and text-based suspect search & status workflow
- `test_activity_events_and_evidence`: Activity event querying & evidence bookmarking
- `test_track_gait_endpoint`: Kinematic gait sequence and cadence API retrieval
