# VisionTrace AI — Sample Test Queries & Interrogation Prompts

This document provides ready-to-use search queries, suspect photo match expectations, and interrogation chatbot prompts designed for testing the VisionTrace AI platform.

---

## 1. Suspect Search — Photo-Based Matching

Upload the corresponding image from `sample_inputs/suspect_photos/` on the **Suspect Search** page:

| Probe Image | Target Track in Demo Footage | Target Attire | Expected Result |
|---|---|---|---|
| `suspect_red_jacket_frontal.jpg` | Track #1 / Track #8 | Red Jacket, Dark Pants | **High Match (Score ~0.60–0.70)**. Ranked at top of candidates. |
| `suspect_blue_jacket_frontal.jpg` | Track #2 / Track #4 | Navy/Blue Top, Dark Trousers | **High Match (Score ~0.55–0.68)**. Ranked at top for second individual. |
| `innocent_bystander_green_attire.jpg` | None (Negative Control) | Green Windbreaker, Beige Pants | **Low Match (<0.35)**. Filtered out by default threshold (0.40) or marked low similarity. |

---

## 2. Suspect Search — Natural Language Text Queries (CLIP)

Switch to **Natural Language Text Query** mode in the Suspect Search interface and test the following queries:

### Query 1: Red Jacket Suspect
```text
person wearing a red jacket and dark trousers
```
- **Target**: Suspect walking from left to right.
- **Expected Result**: Returns candidate tracks matching the red upper garment profile.

### Query 2: Blue Shirt Pedestrian
```text
individual wearing dark blue jacket walking across walkway
```
- **Target**: Second pedestrian walking right to left.
- **Expected Result**: Ranks Track #2 / blue attire candidate as the primary match.

### Query 3: Generic Dark Clothing
```text
person walking alone in dark clothing
```
- **Target**: All active tracks.
- **Expected Result**: Evaluates candidate tracks across the perimeter security area.

---

## 3. Investigation Chatbot — Grounded Interrogation Queries

On the **AI Chatbot** page (`/chat`), test the following queries to verify hallucination-free, database-grounded forensic reasoning:

### Prompt 1: Event Summary
```text
What events and incidents occurred in the CCTV footage?
```
- **Expected Output**: Chronological breakdown of appearance events, trajectory classifications (walking/running), and proximity interactions with clickable timestamp badges (e.g. `[00:02]`, `[00:07]`).

### Prompt 2: Track Spatial Query
```text
Where was track 1 seen in the footage and what was its movement pattern?
```
- **Expected Output**: Specific timestamps, entry coordinates, duration on camera, and trajectory velocity.

### Prompt 3: Proximity & Interaction Check
```text
Did any detected individuals approach or interact with each other?
```
- **Expected Output**: Report on spatial proximity events between intersecting trajectories.

### Prompt 4: Gait & Cadence Verification
```text
What is the estimated gait cadence for the detected individuals?
```
- **Expected Output**: Step frequencies (e.g., ~108–114 steps/min), sequence quality status, and reminder that photographs cannot establish a gait baseline.

---

## 4. Manual Video Upload Scenarios

Use the **New Investigation** page (`/investigations/new`) to test ingestion and automatic AI analysis:

1. **Scenario A (Daylight Standard):**
   - File: `sample_inputs/videos/cctv_perimeter_daylight.mp4`
   - Settings: Sample Rate = 5, Conf Threshold = 0.35, Enhancement = Disabled.
   - Tests: YOLOv8 person detection, ByteTrack ID consistency, color histogram extraction, gait oscillation cadence.

2. **Scenario B (Low-Light Night CLAHE):**
   - File: `sample_inputs/videos/cctv_night_lowlight.mp4`
   - Settings: Sample Rate = 5, Enable CLAHE Low-Light Enhancement = **Checked/Enabled**.
   - Tests: Adaptive histogram equalization improving detection on dimly lit CCTV frames.

3. **Scenario C (Rapid Movement / Running):**
   - File: `sample_inputs/videos/cctv_rapid_movement.mp4`
   - Settings: Sample Rate = 4, Conf Threshold = 0.30.
   - Tests: High velocity movement classification, running activity event generation in timeline.
